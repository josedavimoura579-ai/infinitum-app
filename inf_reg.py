#!/usr/bin/env python3
"""Conversa com o registro .inf.

Uso:
  python inf_reg.py setup [host] [porta]          # liga este aparelho a um registro (padrao 127.0.0.1 1415)
  python inf_reg.py lookup nome.inf
  python inf_reg.py register nome.inf [host] [porta]   # padrao: auto 1414
  python inf_reg.py update nome.inf [host] [porta]
  python inf_reg.py release nome.inf

A chave de dono fica guardada em ~/.infinitum/config.json.
"""

import sys

from inf_common import (PORTA_REGISTRO, PORTA_SITE, ErroDigital, ler_config,
                        registro_configurado, salvar_config, trocar)


def pedir(linha):
    reg = registro_configurado()
    try:
        status, _, _ = trocar(reg["host"], reg["porta"], linha, esperado=reg["digital"])
    except ErroDigital:
        sys.exit("PERIGO: o certificado do registro mudou. Pode ser um registro falso. "
                 "Confira com quem cuida do registro antes de rodar setup de novo.")
    except OSError as e:
        sys.exit(f"Nao consegui falar com o registro: {e}")
    return status


def setup(host="127.0.0.1", porta=str(PORTA_REGISTRO)):
    try:
        _, _, digital = trocar(host, int(porta), "LOOKUP teste.inf")
    except OSError as e:
        sys.exit(f"Nao consegui falar com o registro: {e}")
    cfg = ler_config()
    cfg["registro"] = {"host": host, "porta": int(porta), "digital": digital}
    salvar_config(cfg)
    print("Registro configurado.")
    print(f"Impressao digital: {digital}")
    print("Confira se e igual a que aparece na tela do registro.")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    acao, args = sys.argv[1], sys.argv[2:]
    cfg = ler_config()
    chave = cfg.get("chave")

    if acao == "setup":
        setup(*args[:2])
    elif acao == "lookup" and len(args) == 1:
        print(pedir(f"LOOKUP {args[0]}"))
    elif acao in ("register", "update") and 1 <= len(args) <= 3:
        nome = args[0]
        host = args[1] if len(args) > 1 else "auto"
        porta = args[2] if len(args) > 2 else str(PORTA_SITE)
        if acao == "register":
            linha = f"REGISTER {nome} {host} {porta}" + (f" {chave}" if chave else "")
        else:
            if not chave:
                sys.exit("Sem chave de dono neste aparelho.")
            linha = f"UPDATE {nome} {host} {porta} {chave}"
        resposta = pedir(linha)
        if acao == "register" and resposta.startswith("OK "):
            cfg = ler_config()
            cfg["chave"] = resposta.split()[1]
            salvar_config(cfg)
            print(f"OK: {nome} registrado. Chave de dono guardada neste aparelho.")
        else:
            print(resposta)
    elif acao == "release" and len(args) == 1:
        if not chave:
            sys.exit("Sem chave de dono neste aparelho.")
        print(pedir(f"RELEASE {args[0]} {chave}"))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
