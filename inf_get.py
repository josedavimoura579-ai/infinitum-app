#!/usr/bin/env python3
"""Pede uma pagina inf:// e mostra a resposta crua. Ferramenta de teste ate o navegador ficar pronto.

Uso:
  python inf_get.py inf://portal.inf                 # acha o site pelo registro .inf
  python inf_get.py inf://portal.inf --server 127.0.0.1   # vai direto, sem registro
"""

import argparse
import sys

from inf_common import (PORTA_SITE, ErroDigital, registro_configurado, trocar)


def achar_site(dominio):
    reg = registro_configurado()
    try:
        status, _, _ = trocar(reg["host"], reg["porta"], f"LOOKUP {dominio}",
                              esperado=reg["digital"])
    except ErroDigital:
        sys.exit("PERIGO: o certificado do registro mudou. Pode ser um registro falso.")
    partes = status.split()
    if partes[:1] != ["OK"] or len(partes) != 4:
        sys.exit(f"[registro] {status}")
    return partes[1], int(partes[2]), partes[3]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("url")
    p.add_argument("--server", help="endereco do servidor, sem usar o registro")
    p.add_argument("--port", type=int, default=PORTA_SITE)
    a = p.parse_args()

    url = a.url
    for _ in range(5):  # segue ate 5 MOVED
        dominio = url.removeprefix("inf://").split("/", 1)[0].split(":", 1)[0].lower()
        if a.server:
            host, porta, esperado = a.server, a.port, None
        else:
            host, porta, esperado = achar_site(dominio)
        try:
            status, corpo, digital = trocar(host, porta, url, esperado=esperado)
        except ErroDigital:
            sys.exit(f"PERIGO: o certificado de {dominio} nao bate com o registro. "
                     "Pode ser um site falso. Pagina bloqueada.")
        except OSError as e:
            sys.exit(f"Nao consegui abrir {dominio}: {e}")
        print(f"[{dominio} -> {host}:{porta}, impressao digital {digital[:16]}...]")
        print(f"[status] {status}")
        if status.startswith("MOVED "):
            url = status.split(" ", 1)[1]
            continue
        if corpo:
            print(corpo.decode("utf-8", errors="replace"))
        return
    sys.exit("Redirecionamentos demais.")


if __name__ == "__main__":
    main()
