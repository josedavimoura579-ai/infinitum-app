#!/usr/bin/env python3
"""Navegador da Infinitum Network (v1), para o terminal.

Instalar (uma vez):  pip install textual
Usar:                python inf_browser.py [inf://endereco]

Toque nos links para abrir. Teclas: Ctrl+L endereco, Ctrl+R recarregar,
Alt+Esquerda voltar, Tab passa pelos links, Enter abre, Ctrl+Q sai.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.color import Color
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Input, Static


from inf_core import (INICIO, FalhaPagina, analisar, baixar, dominio_de,
                      ler_estilo, normalizar)

PADRAO = {  # visual de quem nao define estilo
    "background": "#0d1117",
    "text": "#e6edf3",
    "link": "#58a6ff",
    "heading": "#7ee787",
    "width": "80",
    "align": "left",
}

TIPOS_TEXTO = {"teia", "txt"}
TIPOS_MIDIA = {"png", "jpg", "gif", "webp", "ogg", "mp3", "mp4", "webm"}


# ---------- midia ----------

def pasta_midia():
    downloads = Path.home() / "storage" / "downloads"
    pasta = downloads / "infinitum" if downloads.is_dir() else Path.home() / ".infinitum" / "midia"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def salvar_e_abrir(url, corpo):
    nome = re.sub(r"[^A-Za-z0-9._-]", "_", url.rstrip("/").rsplit("/", 1)[-1]) or "arquivo"
    caminho = pasta_midia() / f"{dominio_de(url)}_{nome}"
    caminho.write_bytes(corpo)
    if shutil.which("termux-open"):
        subprocess.Popen(["termux-open", str(caminho)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Abrindo {caminho.name}"
    return f"Salvo em {caminho}"


# ---------- tela ----------

class Clicavel(Static, can_focus=True):
    """Link ou midia: toque, clique ou Enter."""

    BINDINGS = [Binding("enter", "abrir", "Abrir", show=False)]

    def __init__(self, texto, destino, midia=False, **kw):
        super().__init__(texto, **kw)
        self.destino, self.midia = destino, midia

    def on_click(self, evento):
        self.action_abrir()

    def action_abrir(self):
        if self.midia:
            self.app.abrir_midia(self.destino)
        else:
            self.app.navegar(self.destino)


class Navegador(App):
    TITLE = "Infinitum"
    CSS = """
    Screen { layout: vertical; }
    #topo { height: 3; background: #161b22; }
    #topo Button { min-width: 5; width: 5; height: 3; border: none; background: #21262d; }
    #endereco { width: 1fr; }
    #rolagem { height: 1fr; }
    #conteudo { height: auto; padding: 1 2; }
    #barra { height: 1; background: #161b22; color: #8b949e; padding: 0 1; }
    .h1 { text-style: bold; margin: 1 0 1 0; }
    .h2 { text-style: bold; margin: 1 0 0 0; }
    .h3 { text-style: bold italic; }
    .link { text-style: underline; }
    .link:hover, .link:focus, .midia:hover, .midia:focus { text-style: bold underline reverse; }
    .midia { text-style: italic; }
    .quote { padding: 0 0 0 2; text-style: italic; border-left: thick $panel; }
    .aviso { background: #9e6a03 30%; padding: 0 1; text-style: bold; }
    .pre { background: #ffffff 6%; padding: 0 1; }
    .hr { height: 1; }
    """
    BINDINGS = [
        Binding("ctrl+l", "endereco", "Endereco"),
        Binding("ctrl+r", "recarregar", "Recarregar"),
        Binding("alt+left", "voltar", "Voltar"),
    ]

    def __init__(self, inicio=INICIO):
        super().__init__()
        self.inicio = inicio
        self.url_atual = None
        self.historico = []

    def compose(self) -> ComposeResult:
        with Horizontal(id="topo"):
            yield Button("<", id="voltar")
            yield Button("R", id="recarregar")
            yield Input(placeholder="inf://", id="endereco")
        with VerticalScroll(id="rolagem"):
            yield Vertical(id="conteudo")
        yield Static("", id="barra")

    def on_mount(self):
        self.navegar(self.inicio, base=None)

    # --- acoes ---

    def on_button_pressed(self, evento):
        if evento.button.id == "voltar":
            self.action_voltar()
        elif evento.button.id == "recarregar":
            self.action_recarregar()

    def on_input_submitted(self, evento):
        if evento.value.strip():
            self.navegar(evento.value, base=None)

    def action_endereco(self):
        self.query_one("#endereco", Input).focus()

    def action_recarregar(self):
        if self.url_atual:
            self.carregar(self.url_atual, False)

    def action_voltar(self):
        if self.historico:
            self.carregar(self.historico.pop(), False)

    def navegar(self, alvo, base="atual"):
        url = normalizar(alvo, self.url_atual if base == "atual" else base)
        self.carregar(url, True)

    def abrir_midia(self, url):
        self.baixar_midia(url)

    def barra(self, texto):
        self.query_one("#barra", Static).update(Text(texto))

    # --- trabalho em segundo plano (a rede nao trava a tela) ---

    @work(thread=True, exclusive=True, group="pagina")
    def carregar(self, url, novo):
        self.call_from_thread(self.barra, f"Carregando {url} ...")
        cache = {}
        try:
            tipo, corpo, final = baixar(url, cache)
            if tipo not in TIPOS_TEXTO:
                msg = salvar_e_abrir(final, corpo)
                self.call_from_thread(self.barra, msg)
                return
            texto = corpo.decode("utf-8", errors="replace")
            if tipo == "teia":
                meta, blocos = analisar(texto)
            else:
                meta, blocos = {"title": None, "use": [], "style": {}}, [("pre", texto)]
            estilo = {}
            for arquivo in meta["use"]:
                try:
                    t, c, _ = baixar(normalizar(arquivo, final), cache)
                    if t == "style":
                        ler_estilo(c.decode("utf-8", errors="replace"), estilo)
                except FalhaPagina:
                    pass  # estilo quebrado nao impede a pagina
            estilo.update(meta["style"])  # o bloco da pagina vence
            self.call_from_thread(self.mostrar, final, meta["title"], blocos, estilo, novo)
        except FalhaPagina as f:
            estilo = {"background": "#3d0a0a", "heading": "#ff7b72"} if f.perigo else {}
            blocos = [("h1", f.titulo), ("p", f.texto)]
            if f.perigo:
                blocos.append(("aviso", "Por seguranca, esta pagina foi bloqueada."))
            self.call_from_thread(self.mostrar, url, f.titulo, blocos, estilo, novo)

    @work(thread=True, group="midia")
    def baixar_midia(self, url):
        self.call_from_thread(self.barra, f"Baixando {url} ...")
        try:
            _, corpo, final = baixar(url, {})
            self.call_from_thread(self.barra, salvar_e_abrir(final, corpo))
        except FalhaPagina as f:
            self.call_from_thread(self.barra, f"{f.titulo}: {f.texto}")
        except OSError as e:
            self.call_from_thread(self.barra, f"Nao consegui salvar: {e}")

    # --- desenhar a pagina ---

    def mostrar(self, url, titulo, blocos, estilo, novo):
        if novo and self.url_atual and self.url_atual != url:
            self.historico.append(self.url_atual)
        self.url_atual = url
        self.query_one("#endereco", Input).value = url
        self.title = titulo or url
        self.barra(f"{titulo}  |  {url}" if titulo else url)

        e = dict(PADRAO)
        e.update({k: v for k, v in estilo.items() if v})

        def cor(chave):
            try:
                return Color.parse(e[chave])
            except Exception:
                return Color.parse(PADRAO[chave])

        fundo, texto, link, titulo_cor = cor("background"), cor("text"), cor("link"), cor("heading")
        alinhar = e["align"] if e["align"] in ("left", "center", "right") else "left"
        try:
            largura = max(20, min(200, int(e["width"])))
        except ValueError:
            largura = int(PADRAO["width"])

        rolagem = self.query_one("#rolagem", VerticalScroll)
        rolagem.styles.background = fundo
        rolagem.styles.align_horizontal = "center"
        conteudo = self.query_one("#conteudo", Vertical)
        conteudo.styles.max_width = largura
        conteudo.remove_children()

        novos = []
        for tipo, dados in blocos:
            if tipo in ("h1", "h2", "h3"):
                w = Static(Text(dados), classes=tipo)
                w.styles.color = titulo_cor
            elif tipo == "link":
                alvo, rotulo = dados
                w = Clicavel(Text("-> " + rotulo), normalizar(alvo, url), classes="link")
                w.styles.color = link
            elif tipo == "midia":
                kind, src, desc = dados
                nome = {"img": "imagem", "audio": "audio", "video": "video"}[kind]
                w = Clicavel(Text(f"[{nome}] {desc}"), normalizar(src, url),
                             midia=True, classes="midia")
                w.styles.color = link
            elif tipo == "item":
                w = Static(Text("  • " + dados), classes="item")
            elif tipo == "quote":
                w = Static(Text(dados), classes="quote")
            elif tipo == "aviso":
                w = Static(Text("! " + dados), classes="aviso")
            elif tipo == "hr":
                w = Static(Text("─" * largura), classes="hr")
                w.styles.color = texto.with_alpha(0.4)
            elif tipo == "pre":
                w = Static(Text(dados), classes="pre")
            elif tipo == "vazio":
                w = Static(" ", classes="vazio")
            else:
                w = Static(Text(dados), classes="p")
            if tipo not in ("h1", "h2", "h3", "link", "midia", "hr"):
                w.styles.color = texto
            if tipo not in ("pre", "hr"):
                w.styles.text_align = alinhar
            novos.append(w)
        conteudo.mount_all(novos)
        rolagem.scroll_home(animate=False)


if __name__ == "__main__":
    Navegador(sys.argv[1] if len(sys.argv) > 1 else INICIO).run()
