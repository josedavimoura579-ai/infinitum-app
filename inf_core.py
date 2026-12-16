"""Nucleo da Infinitum: enderecos, rede e leitor da linguagem Teia.
Usado pelo navegador de terminal (inf_browser.py) e pelo app (main.py)."""

import re

from inf_common import ErroDigital, ler_config, trocar

INICIO = "inf://portal.inf"

class FalhaPagina(Exception):
    def __init__(self, titulo, texto, perigo=False, esperado=None, recebido=None, dominio=None):
        super().__init__(titulo)
        self.titulo, self.texto, self.perigo = titulo, texto, perigo
        self.esperado, self.recebido, self.dominio = esperado, recebido, dominio


# ---------- enderecos ----------

def dominio_de(url):
    return url[len("inf://"):].split("/", 1)[0].split(":", 1)[0].lower()


def normalizar(alvo, base=None):
    """Transforma um link da pagina (ou o que foi digitado) num endereco inf:// completo."""
    alvo = alvo.strip()
    if alvo.startswith("inf://"):
        return alvo
    if alvo.split("/", 1)[0].lower().endswith(".inf") or base is None:
        return "inf://" + alvo
    dominio = dominio_de(base)
    if alvo.startswith("/"):
        return f"inf://{dominio}{alvo}"
    resto = base[len("inf://"):]
    caminho = resto.split("/", 1)[1] if "/" in resto else ""
    pasta = caminho.rsplit("/", 1)[0] + "/" if "/" in caminho else ""
    return f"inf://{dominio}/{pasta}{alvo}"


# ---------- rede ----------

def achar_site(dominio):
    reg = ler_config().get("registro")
    if not reg:
        raise FalhaPagina("Registro nao configurado",
                          "Rode uma vez: python inf_reg.py setup")
    try:
        status, _, _ = trocar(reg["host"], reg["porta"], f"LOOKUP {dominio}",
                              esperado=reg["digital"])
    except ErroDigital as e:
        raise FalhaPagina("Registro falso bloqueado",
                          "O certificado do registro mudou. Alguem pode estar fingindo ser o "
                          "registro da Infinitum. Nada foi aberto.", perigo=True,
                          esperado=reg["digital"], recebido=e.args[0], dominio="registro")
    except OSError as e:
        raise FalhaPagina("Registro fora do ar", f"Nao consegui falar com o registro ({e}).")
    partes = status.split()
    if partes[:1] == ["NOTFOUND"]:
        raise FalhaPagina("Site nao existe", f"{dominio} nao esta registrado na Infinitum.")
    if partes[:1] != ["OK"] or len(partes) != 4:
        raise FalhaPagina("Resposta estranha do registro", status)
    return partes[1], int(partes[2]), partes[3]


def baixar(url, cache):
    """Devolve (tipo, corpo, url_final). Segue ate 5 MOVED."""
    for _ in range(5):
        dominio = dominio_de(url)
        if dominio not in cache:
            cache[dominio] = achar_site(dominio)
        host, porta, digital = cache[dominio]
        try:
            status, corpo, _ = trocar(host, porta, url, esperado=digital)
        except ErroDigital as e:
            raise FalhaPagina("Site falso bloqueado",
                              f"O certificado de {dominio} nao bate com o registro. Alguem pode "
                              "estar fingindo ser esse site. A pagina nao foi aberta.", perigo=True,
                              esperado=digital, recebido=e.args[0], dominio=dominio)
        except OSError as e:
            raise FalhaPagina("Site fora do ar", f"Nao consegui abrir {dominio} ({e}).")
        if status == "OK" or status.startswith("OK "):
            return (status[3:].strip() or "txt"), corpo, url
        if status.startswith("MOVED "):
            url = normalizar(status[6:], url)
            continue
        if status == "NOTFOUND":
            raise FalhaPagina("Pagina nao encontrada", f"{url} nao existe.")
        raise FalhaPagina("Erro no site", status or "resposta vazia")
    raise FalhaPagina("Redirecionamentos demais", url)


# ---------- linguagem Teia ----------

def ler_estilo(texto, destino):
    for linha in texto.splitlines():
        chave, sep, valor = linha.partition(":")
        if sep and chave.strip() and not linha.strip().startswith("//"):
            destino[chave.strip().lower()] = valor.strip()


def analisar(texto):
    """Teia -> (meta, blocos). Uma coisa por linha."""
    meta = {"title": None, "use": [], "style": {}}
    blocos, pre, em_estilo, estilo_txt = [], None, False, []
    for linha in texto.splitlines():
        s = linha.strip()
        if pre is not None:
            if s.startswith("```"):
                blocos.append(("pre", "\n".join(pre)))
                pre = None
            else:
                pre.append(linha.rstrip())
            continue
        if em_estilo:
            if s == "@end":
                em_estilo = False
                ler_estilo("\n".join(estilo_txt), meta["style"])
                estilo_txt = []
            else:
                estilo_txt.append(linha)
            continue
        if s.startswith("```"):
            pre = []
        elif s.startswith("@title "):
            meta["title"] = s[7:].strip()
        elif s.startswith("@use "):
            meta["use"].append(s[5:].strip())
        elif s == "@style":
            em_estilo = True
        elif s.startswith("//"):
            continue
        elif s.startswith("### "):
            blocos.append(("h3", s[4:]))
        elif s.startswith("## "):
            blocos.append(("h2", s[3:]))
        elif s.startswith("# "):
            blocos.append(("h1", s[2:]))
        elif s.startswith("=>"):
            alvo, _, rotulo = s[2:].strip().partition(" ")
            if alvo:
                blocos.append(("link", (alvo, rotulo.strip() or alvo)))
        elif s.startswith("* "):
            blocos.append(("item", s[2:]))
        elif s.startswith(">"):
            blocos.append(("quote", s[1:].strip()))
        elif s.startswith("!"):
            blocos.append(("aviso", s[1:].strip()))
        elif s == "---":
            blocos.append(("hr", None))
        elif re.match(r"^(img|audio|video):", s, re.I):
            tipo, _, resto = s.partition(":")
            src, _, desc = resto.strip().partition(" ")
            if src:
                blocos.append(("midia", (tipo.lower(), src, desc.strip() or src)))
        elif s == "":
            if blocos and blocos[-1][0] != "vazio":
                blocos.append(("vazio", None))
        else:
            blocos.append(("p", linha.rstrip()))
    if pre is not None:
        blocos.append(("pre", "\n".join(pre)))
    return meta, blocos
