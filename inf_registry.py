#!/usr/bin/env python3
"""Registro de dominios .inf da Infinitum Network (v1).

Protocolo (TLS, porta 1415, uma linha por pedido, status em palavras):
  LOOKUP nome.inf                      -> OK <host> <porta> <impressao_digital> | NOTFOUND
  REGISTER nome.inf <host> <porta> [chave]
                                       -> OK <chave_de_dono> | ERROR <motivo>
  UPDATE nome.inf <host> <porta> <chave>   -> OK | ERROR <motivo>
  RELEASE nome.inf <chave>             -> OK | ERROR <motivo>
  <host> pode ser "auto": usa o endereco de quem fez o pedido.

Regras:
  - gratis; no maximo 3 dominios por chave de dono (e por endereco, fora do proprio aparelho)
  - nomes proibidos: veja PROIBIDOS
  - ao registrar, o registro visita o site e guarda a impressao digital do certificado
  - o registro testa cada site uma vez por dia; 90 dias seguidos fora do ar = dominio livre

Uso:
  python inf_registry.py                              # liga o registro
  python inf_registry.py add registro.inf 127.0.0.1 1414
        # admin: registra direto, ate nomes proibidos (precisa do site no ar)
"""

import argparse
import hashlib
import ipaddress
import json
import re
import secrets
import socket
import ssl
import threading
import time
from pathlib import Path

from inf_common import (PORTA_REGISTRO, ErroDigital, digital_do_arquivo,
                        garantir_certificado, trocar)

PROIBIDOS = {"registro", "infinitum", "inf", "admin", "root", "localhost",
             "ajuda", "navegador", "singularity", "ia"}
LIMITE_POR_DONO = 3
DIAS_PARA_EXPIRAR = 90
NOME_VALIDO = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.inf$")
MAX_PEDIDO = 1024
DIA = 24 * 3600


def log(msg):
    print(time.strftime("%H:%M:%S "), msg, sep="", flush=True)


def hash_chave(chave):
    return hashlib.sha256(chave.encode()).hexdigest()


class Banco:
    """Lista nome.inf -> endereco, guardada em JSON."""

    def __init__(self, caminho):
        self.caminho = Path(caminho)
        self.trava = threading.Lock()
        try:
            self.dados = json.loads(self.caminho.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.dados = {"dominios": {}}
        self.dados.setdefault("donos", [])

    def salvar(self):
        tmp = self.caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.dados, indent=2), encoding="utf-8")
        tmp.replace(self.caminho)

    @property
    def dominios(self):
        return self.dados["dominios"]

    def contar(self, campo, valor):
        return sum(1 for d in self.dominios.values() if d.get(campo) == valor)


# ---------- checagens ----------

def nome_ok(nome):
    if not NOME_VALIDO.match(nome):
        return "nome invalido (use letras, numeros e hifen, terminando em .inf)"
    return None


def porta_ok(porta):
    return porta.isdigit() and 1 <= int(porta) <= 65535


def visitar(nome, host, porta, esperado=None):
    """Pede inf://nome/ ao servidor. Devolve (impressao_digital, None) ou (None, motivo)."""
    try:
        status, _, digital = trocar(host, int(porta), f"inf://{nome}/",
                                    esperado=esperado, timeout=10, limite=4096)
    except ErroDigital:
        return None, "certificado do site mudou"
    except (OSError, ssl.SSLError):
        return None, "servidor nao respondeu"
    if not status.startswith("OK"):
        return None, f"o servidor nao tem o site {nome}"
    return digital, None


def eh_local(ip):
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


# ---------- comandos ----------

def cmd_lookup(banco, partes, ip):
    if len(partes) != 2:
        return "ERROR uso: LOOKUP nome.inf"
    nome = partes[1].lower()
    with banco.trava:
        d = banco.dominios.get(nome)
        if not d:
            return "NOTFOUND"
        return f"OK {d['host']} {d['porta']} {d['digital']}"


def cmd_register(banco, partes, ip):
    if len(partes) not in (4, 5):
        return "ERROR uso: REGISTER nome.inf host porta [chave]"
    nome, host, porta = partes[1].lower(), partes[2], partes[3]
    chave = partes[4] if len(partes) == 5 else None
    if host == "auto":
        host = ip
    erro = nome_ok(nome)
    if erro:
        return f"ERROR {erro}"
    if nome[:-4] in PROIBIDOS:
        return "ERROR nome proibido"
    if not porta_ok(porta):
        return "ERROR porta invalida"

    with banco.trava:
        if nome in banco.dominios:
            return "ERROR nome em uso"
        if chave is not None and hash_chave(chave) not in banco.dados["donos"]:
            return "ERROR chave invalida"
        if chave and banco.contar("dono", hash_chave(chave)) >= LIMITE_POR_DONO:
            return f"ERROR limite de {LIMITE_POR_DONO} dominios"
        if not eh_local(ip) and banco.contar("ip", ip) >= LIMITE_POR_DONO:
            return f"ERROR limite de {LIMITE_POR_DONO} dominios"

    digital, motivo = visitar(nome, host, porta)  # fora da trava: pode demorar
    if motivo:
        return f"ERROR {motivo}"

    with banco.trava:
        if nome in banco.dominios:  # alguem pegou enquanto visitavamos
            return "ERROR nome em uso"
        if chave is None:
            chave = secrets.token_urlsafe(24)
            banco.dados["donos"].append(hash_chave(chave))
        agora = int(time.time())
        banco.dominios[nome] = {"host": host, "porta": int(porta), "digital": digital,
                                "dono": hash_chave(chave), "ip": ip,
                                "criado": agora, "ultimo_ok": agora}
        banco.salvar()
    log(f"registrado {nome} -> {host}:{porta}")
    return f"OK {chave}"


def checar_dono(banco, nome, chave):
    d = banco.dominios.get(nome)
    if not d:
        return "ERROR dominio nao registrado"
    if not secrets.compare_digest(d["dono"], hash_chave(chave)):
        return "ERROR chave invalida"
    return None


def cmd_update(banco, partes, ip):
    if len(partes) != 5:
        return "ERROR uso: UPDATE nome.inf host porta chave"
    nome, host, porta, chave = partes[1].lower(), partes[2], partes[3], partes[4]
    if host == "auto":
        host = ip
    if not porta_ok(porta):
        return "ERROR porta invalida"
    with banco.trava:
        erro = checar_dono(banco, nome, chave)
        if erro:
            return erro
    digital, motivo = visitar(nome, host, porta)
    if motivo:
        return f"ERROR {motivo}"
    with banco.trava:
        erro = checar_dono(banco, nome, chave)
        if erro:
            return erro
        banco.dominios[nome].update(host=host, porta=int(porta), digital=digital,
                                    ultimo_ok=int(time.time()))
        banco.salvar()
    log(f"atualizado {nome} -> {host}:{porta}")
    return "OK"


def cmd_release(banco, partes, ip):
    if len(partes) != 3:
        return "ERROR uso: RELEASE nome.inf chave"
    nome, chave = partes[1].lower(), partes[2]
    with banco.trava:
        erro = checar_dono(banco, nome, chave)
        if erro:
            return erro
        del banco.dominios[nome]
        banco.salvar()
    log(f"liberado {nome}")
    return "OK"


COMANDOS = {"LOOKUP": cmd_lookup, "REGISTER": cmd_register,
            "UPDATE": cmd_update, "RELEASE": cmd_release}


def ler_linha(conn):
    dados = b""
    while not dados.endswith(b"\n"):
        pedaco = conn.recv(256)
        if not pedaco:
            break
        dados += pedaco
        if len(dados) > MAX_PEDIDO:
            return None
    return dados.decode("utf-8", errors="replace").strip()


def atender(conn, endereco, banco):
    ip = endereco[0]
    try:
        conn.settimeout(10)
        linha = ler_linha(conn)
        partes = (linha or "").split()
        funcao = COMANDOS.get(partes[0].upper()) if partes else None
        resposta = funcao(banco, partes, ip) if funcao else "ERROR comando desconhecido"
        conn.sendall(resposta.encode() + b"\r\n")
        mostrado = partes[0].upper() + " " + partes[1] if len(partes) > 1 else linha
        log(f"{ip}  {mostrado}  ->  {resposta.split()[0]}")
    except Exception as e:
        log(f"{ip}  falhou: {e}")
    finally:
        try:
            conn.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        conn.close()


# ---------- teste diario ----------

def testar_todos(banco):
    with banco.trava:
        lista = list(banco.dominios.items())
    agora = int(time.time())
    for nome, d in lista:
        digital, motivo = visitar(nome, d["host"], d["porta"], esperado=d["digital"])
        with banco.trava:
            atual = banco.dominios.get(nome)
            if atual is None:
                continue
            if motivo is None:
                atual["ultimo_ok"] = agora
            elif agora - atual["ultimo_ok"] > DIAS_PARA_EXPIRAR * DIA:
                del banco.dominios[nome]
                log(f"expirou {nome} ({DIAS_PARA_EXPIRAR} dias fora do ar)")
            banco.salvar()


def checador(banco, intervalo):
    time.sleep(60)
    while True:
        try:
            testar_todos(banco)
        except Exception as e:
            log(f"teste diario falhou: {e}")
        time.sleep(intervalo)


# ---------- principal ----------

def admin_add(banco, nome, host, porta):
    nome = nome.lower()
    erro = nome_ok(nome)
    if erro:
        raise SystemExit(f"Erro: {erro}")
    digital, motivo = visitar(nome, host, porta)
    if motivo:
        raise SystemExit(f"Erro: {motivo}")
    chave = secrets.token_urlsafe(24)
    banco.dados["donos"].append(hash_chave(chave))
    agora = int(time.time())
    banco.dominios[nome] = {"host": host, "porta": int(porta), "digital": digital,
                            "dono": hash_chave(chave), "ip": "admin",
                            "criado": agora, "ultimo_ok": agora}
    banco.salvar()
    print(f"{nome} registrado -> {host}:{porta}")
    print(f"Chave de dono (guarde): {chave}")


def main():
    p = argparse.ArgumentParser(description="Registro .inf da Infinitum Network")
    p.add_argument("acao", nargs="?", default="serve", choices=["serve", "add"])
    p.add_argument("args", nargs="*", help="para add: nome.inf host porta")
    p.add_argument("--port", type=int, default=PORTA_REGISTRO)
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--db", default="registro.json")
    p.add_argument("--certs", default="certs-registro")
    p.add_argument("--check-hours", type=float, default=24.0)
    a = p.parse_args()

    banco = Banco(a.db)

    if a.acao == "add":
        if len(a.args) != 3 or not porta_ok(a.args[2]):
            raise SystemExit("Uso: python inf_registry.py add nome.inf host porta")
        admin_add(banco, *a.args)
        return

    cert, chave = garantir_certificado(a.certs, "registro.infinitum")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, chave)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((a.host, a.port))
    sock.listen(32)

    threading.Thread(target=checador, args=(banco, a.check_hours * 3600),
                     daemon=True).start()

    print("=" * 52)
    print(" Registro .inf da Infinitum Network")
    print(f" Porta: {a.port}")
    print(f" Dominios registrados: {len(banco.dominios)}")
    print(f" Impressao digital: {digital_do_arquivo(cert)}")
    print(" Ctrl+C para parar")
    print("=" * 52, flush=True)

    try:
        while True:
            bruto, endereco = sock.accept()
            try:
                conn = ctx.wrap_socket(bruto, server_side=True)
            except (ssl.SSLError, OSError):
                bruto.close()
                continue
            threading.Thread(target=atender, args=(conn, endereco, banco),
                             daemon=True).start()
    except KeyboardInterrupt:
        print("\nRegistro parado.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
