#!/usr/bin/env python3
"""Servidor inf:// da Infinitum Network (v1).

Protocolo:
  pedido:   uma linha  ->  inf://dominio.inf/caminho\r\n
  resposta: uma linha de status, depois o conteudo
            OK <tipo>\r\n<conteudo>
            MOVED <endereco novo>\r\n
            NOTFOUND\r\n
            ERROR <mensagem>\r\n

Uso:
  python inf_server.py                 # porta 1414, pasta ./sites
  python inf_server.py --port 1414 --sites ./sites --host 0.0.0.0

Cada site e uma pasta dentro de ./sites com o nome do dominio:
  sites/portal.inf/index.teia
  sites/portal.inf/site.style
  sites/portal.inf/_moved      (opcional: "caminho_antigo endereco_novo" por linha)
"""

import argparse
import hashlib
import os
import socket
import ssl
import subprocess
import sys
import threading
from pathlib import Path

PORTA_PADRAO = 1414
MAX_PEDIDO = 1024        # bytes
TEMPO_LIMITE = 10        # segundos

TIPOS = {
    ".teia": "teia",
    ".style": "style",
    ".txt": "txt",
    ".png": "png",
    ".jpg": "jpg",
    ".jpeg": "jpg",
    ".gif": "gif",
    ".webp": "webp",
    ".ogg": "ogg",
    ".mp3": "mp3",
    ".mp4": "mp4",
    ".webm": "webm",
}

SITE_EXEMPLO = {
    "index.teia": """@title Portal da Infinitum
@use site.style

# Bem-vindo a Infinitum Network
Esta e a primeira pagina da rede, servida pelo protocolo inf://.

## Por onde comecar
* Leia sobre a rede
* Registre seu dominio .inf
* Crie sua pagina em Teia

=> portal.inf/sobre.teia Sobre a Infinitum
=> registro.inf Registrar um dominio

---
! Rede em fase de testes.
// Este comentario nao aparece na pagina.
""",
    "sobre.teia": """@title Sobre
@use site.style
@style
heading: cyan
@end

# Sobre a Infinitum
Uma internet nova, com protocolo, linguagem, navegador e dominios proprios.

> Feita do zero, uma linha por vez.

=> portal.inf Voltar ao inicio
""",
    "site.style": """background: black
text: white
link: green
heading: green
font: mono
width: 70
align: left
""",
}


def log(msg):
    print(msg, flush=True)


# ---------- certificado TLS ----------

def garantir_certificado(pasta):
    """Cria um certificado autoassinado na primeira vez (precisa do openssl)."""
    pasta.mkdir(parents=True, exist_ok=True)
    cert = pasta / "cert.pem"
    chave = pasta / "key.pem"
    if cert.exists() and chave.exists():
        return cert, chave
    log("Criando certificado TLS (primeira vez)...")
    try:
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
             "-keyout", str(chave), "-out", str(cert),
             "-days", "3650", "-subj", "/CN=infinitum"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        sys.exit("Erro: openssl nao encontrado. No Termux rode: pkg install openssl-tool")
    except subprocess.CalledProcessError:
        sys.exit("Erro: o openssl nao conseguiu criar o certificado.")
    os.chmod(chave, 0o600)
    return cert, chave


def impressao_digital(cert_path):
    """SHA-256 do certificado, o valor que o registro .inf vai guardar."""
    der = ssl.PEM_cert_to_DER_cert(cert_path.read_text())
    return hashlib.sha256(der).hexdigest()


# ---------- pedidos ----------

def ler_linha(conn):
    dados = b""
    while not dados.endswith(b"\r\n") and not dados.endswith(b"\n"):
        pedaco = conn.recv(256)
        if not pedaco:
            break
        dados += pedaco
        if len(dados) > MAX_PEDIDO:
            return None
    return dados.decode("utf-8", errors="replace").strip()


def interpretar(pedido):
    """'inf://portal.inf/a/b' -> ('portal.inf', 'a/b'). None se invalido."""
    if not pedido or not pedido.startswith("inf://"):
        return None
    resto = pedido[len("inf://"):]
    dominio, _, caminho = resto.partition("/")
    dominio = dominio.lower()
    if ":" in dominio:                     # aceita inf://site.inf:1414/...
        dominio = dominio.split(":", 1)[0]
    if not dominio.endswith(".inf") or len(dominio) < 5:
        return None
    if not all(c.isalnum() or c in "-." for c in dominio):
        return None
    return dominio, caminho.split("?", 1)[0].split("#", 1)[0]


def checar_moved(pasta_site, caminho):
    arquivo = pasta_site / "_moved"
    if not arquivo.is_file():
        return None
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        partes = linha.split()
        if len(partes) == 2 and partes[0].strip("/") == caminho.strip("/"):
            return partes[1]
    return None


def resolver(pasta_sites, dominio, caminho):
    """Devolve (status, tipo_ou_info, bytes)."""
    pasta_site = (pasta_sites / dominio).resolve()
    if not pasta_site.is_dir() or pasta_site.parent != pasta_sites:
        return "NOTFOUND", None, b""

    destino = checar_moved(pasta_site, caminho)
    if destino:
        return "MOVED", destino, b""

    alvo = (pasta_site / caminho).resolve()
    # bloqueia ../ para fora da pasta do site
    if alvo != pasta_site and pasta_site not in alvo.parents:
        return "NOTFOUND", None, b""
    if alvo.is_dir():
        alvo = alvo / "index.teia"
    if not alvo.is_file() or alvo.name.startswith("_"):
        return "NOTFOUND", None, b""

    tipo = TIPOS.get(alvo.suffix.lower())
    if tipo is None:
        return "NOTFOUND", None, b""
    return "OK", tipo, alvo.read_bytes()


def atender(conn, endereco, pasta_sites):
    try:
        conn.settimeout(TEMPO_LIMITE)
        pedido = ler_linha(conn)
        info = interpretar(pedido)
        if info is None:
            conn.sendall(b"ERROR pedido invalido\r\n")
            log(f"{endereco[0]}  pedido invalido: {pedido!r}")
            return
        dominio, caminho = info
        status, extra, corpo = resolver(pasta_sites, dominio, caminho)
        cabecalho = status if extra is None else f"{status} {extra}"
        conn.sendall(cabecalho.encode() + b"\r\n" + corpo)
        log(f"{endereco[0]}  inf://{dominio}/{caminho}  ->  {cabecalho}")
    except (socket.timeout, ssl.SSLError, ConnectionError) as e:
        log(f"{endereco[0]}  conexao falhou: {e}")
    except Exception as e:  # nunca derruba o servidor por causa de um pedido
        try:
            conn.sendall(b"ERROR problema no servidor\r\n")
        except Exception:
            pass
        log(f"{endereco[0]}  ERRO: {e}")
    finally:
        try:
            conn.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        conn.close()


# ---------- principal ----------

def criar_exemplo(pasta_sites):
    if any(pasta_sites.iterdir()):
        return
    site = pasta_sites / "portal.inf"
    site.mkdir()
    for nome, texto in SITE_EXEMPLO.items():
        (site / nome).write_text(texto, encoding="utf-8")
    log("Site de exemplo criado em sites/portal.inf")


def main():
    p = argparse.ArgumentParser(description="Servidor inf:// da Infinitum Network")
    p.add_argument("--port", type=int, default=PORTA_PADRAO)
    p.add_argument("--host", default="0.0.0.0",
                   help="0.0.0.0 = aceita o Wi-Fi; 127.0.0.1 = so este aparelho")
    p.add_argument("--sites", default="sites")
    p.add_argument("--certs", default="certs")
    a = p.parse_args()

    pasta_sites = Path(a.sites).resolve()
    pasta_sites.mkdir(parents=True, exist_ok=True)
    criar_exemplo(pasta_sites)

    cert, chave = garantir_certificado(Path(a.certs))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, chave)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((a.host, a.port))
    sock.listen(16)

    sites = sorted(d.name for d in pasta_sites.iterdir() if d.is_dir())
    log("=" * 52)
    log(" Servidor inf:// da Infinitum Network")
    log(f" Porta: {a.port}")
    log(f" Sites: {', '.join(sites) or '(nenhum)'}")
    log(f" Impressao digital: {impressao_digital(cert)}")
    log(" Ctrl+C para parar")
    log("=" * 52)

    try:
        while True:
            bruto, endereco = sock.accept()
            try:
                conn = ctx.wrap_socket(bruto, server_side=True)
            except (ssl.SSLError, OSError) as e:
                log(f"{endereco[0]}  TLS falhou: {e}")
                bruto.close()
                continue
            threading.Thread(target=atender, args=(conn, endereco, pasta_sites),
                             daemon=True).start()
    except KeyboardInterrupt:
        log("\nServidor parado.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
