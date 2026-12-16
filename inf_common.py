"""Pecas compartilhadas da Infinitum Network: conexao TLS, certificados e configuracao."""

import hashlib
import json
import os
import socket
import ssl
import subprocess
import sys
from pathlib import Path

PORTA_SITE = 1414
PORTA_REGISTRO = 1415
PASTA_CONFIG = Path.home() / ".infinitum"
ARQUIVO_CONFIG = PASTA_CONFIG / "config.json"


class ErroDigital(Exception):
    """O certificado do servidor nao bate com a impressao digital esperada."""


def conectar(host, porta, timeout=10):
    """Abre uma conexao TLS e devolve (conexao, impressao_digital)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # A confianca vem da impressao digital, nao de autoridades certificadoras.
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    bruto = socket.create_connection((host, int(porta)), timeout=timeout)
    try:
        conn = ctx.wrap_socket(bruto)
    except Exception:
        bruto.close()
        raise
    digital = hashlib.sha256(conn.getpeercert(binary_form=True)).hexdigest()
    return conn, digital


def trocar(host, porta, linha, esperado=None, timeout=10, limite=50 * 1024 * 1024):
    """Manda uma linha e devolve (status, corpo_em_bytes, impressao_digital).

    Se `esperado` for dado, confere a impressao digital ANTES de mandar o pedido.
    """
    conn, digital = conectar(host, porta, timeout)
    with conn:
        if esperado and digital != esperado:
            raise ErroDigital(digital)
        conn.sendall(linha.encode("utf-8") + b"\r\n")
        dados = b""
        while True:
            pedaco = conn.recv(65536)
            if not pedaco:
                break
            dados += pedaco
            if len(dados) > limite:
                break
    status, _, corpo = dados.partition(b"\r\n")
    return status.decode("utf-8", errors="replace").strip(), corpo, digital


def garantir_certificado(pasta, nome="infinitum"):
    """Cria um certificado autoassinado na primeira vez (precisa do openssl)."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    cert, chave = pasta / "cert.pem", pasta / "key.pem"
    if cert.exists() and chave.exists():
        return cert, chave
    print("Criando certificado TLS (primeira vez)...", flush=True)
    try:
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
             "-keyout", str(chave), "-out", str(cert),
             "-days", "3650", "-subj", f"/CN={nome}"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        sys.exit("Erro: openssl nao encontrado. No Termux rode: pkg install openssl-tool")
    except subprocess.CalledProcessError:
        sys.exit("Erro: o openssl nao conseguiu criar o certificado.")
    os.chmod(chave, 0o600)
    return cert, chave


def digital_do_arquivo(cert_path):
    der = ssl.PEM_cert_to_DER_cert(Path(cert_path).read_text())
    return hashlib.sha256(der).hexdigest()


def ler_config():
    try:
        return json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def salvar_config(cfg):
    PASTA_CONFIG.mkdir(parents=True, exist_ok=True)
    tmp = ARQUIVO_CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)  # guarda a chave de dono
    tmp.replace(ARQUIVO_CONFIG)


def registro_configurado():
    reg = ler_config().get("registro")
    if not reg:
        sys.exit("Registro nao configurado. Rode antes: python inf_reg.py setup")
    return reg
