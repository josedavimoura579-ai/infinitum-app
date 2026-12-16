"""Infinitum: o navegador da Infinitum Network para Android (v2.1, visual novo).

Feito com Kivy. Usa o mesmo nucleo do navegador de terminal (inf_core.py).
"""

import io
import math
import os
import threading
import time

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Mesh, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import colormap, get_color_from_hex as hexa

import inf_common
from inf_common import PORTA_REGISTRO, ler_config, salvar_config, trocar
from inf_core import FalhaPagina, analisar, baixar, ler_estilo, normalizar

# ---------- tema ----------

FONTES_KIVY = os.path.join(os.path.dirname(__import__("kivy").__file__), "data", "fonts")
MONO = os.path.join(FONTES_KIVY, "RobotoMono-Regular.ttf")
FONTE = {
    "sans": "Roboto",
    "mono": MONO,
    "serif": next((f for f in ("/system/fonts/NotoSerif-Regular.ttf",
                               "/system/fonts/DroidSerif-Regular.ttf") if os.path.exists(f)),
                  "Roboto"),
}

FUNDO = hexa("#0b0e14")
BARRA = hexa("#0f131b")
CARTAO = hexa("#121722")
CAMPO = hexa("#161b25")
LINHA = hexa("#1f2633")
LINHA2 = hexa("#2c3546")
TEXTO = hexa("#e6edf3")
SUAVE = hexa("#9aa4b2")
APAGADO = hexa("#5b6575")
VERDE = hexa("#7ee787")
VERDE_FUNDO = hexa("#12321c")
AZUL = hexa("#58a6ff")
AZUL_FUNDO = hexa("#10263f")
AMBAR = hexa("#f0b35a")
AMBAR_FUNDO = hexa("#33240e")
VERMELHO = hexa("#ff7b72")
VERMELHO_CLARO = hexa("#ff9b9b")
VERMELHO_FUNDO = hexa("#3d1217")
BLOQUEIO = hexa("#1a0b0d")

PADRAO = {"background": "#000000", "text": "#e6edf3", "link": "#58a6ff",
          "heading": "#7ee787", "font": "sans", "size": "16", "width": "80", "align": "left"}
TIPOS_IMAGEM = {"png", "jpg", "gif", "webp"}
INICIO = "inicio"


def cor(valor, padrao):
    valor = (valor or "").strip().lower()
    try:
        if valor.startswith("#"):
            return hexa(valor)
        if valor in colormap:
            return list(colormap[valor])
    except Exception:
        pass
    return hexa(padrao)


def fundo(widget, rgba, raio=0, borda=None, tracejado=False):
    """Pinta um fundo (arredondado) atras do widget e acompanha posicao e tamanho."""
    with widget.canvas.before:
        c = Color(*rgba)
        r = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[raio])
        if borda:
            cb = Color(*borda)
            ln = Line(rounded_rectangle=(*widget.pos, *widget.size, raio), width=dp(1),
                      dash_length=dp(6) if tracejado else 1, dash_offset=dp(4) if tracejado else 0)

    def mover(*_):
        r.pos, r.size = widget.pos, widget.size
        if borda:
            ln.rounded_rectangle = (*widget.pos, *widget.size, raio)
    widget.bind(pos=mover, size=mover)
    return c


def curto(digital):
    return " ".join(digital[i:i + 4] for i in range(0, 16, 4)) + "..." if digital else ""


def dominio_de(url):
    return url[len("inf://"):].split("/", 1)[0].lower() if url.startswith("inf://") else ""


# ---------- icones desenhados (sem fontes de icone) ----------

ESTRELA = [(12, 3.5), (14.6, 8.9), (20.5, 9.7), (16.2, 13.8), (17.2, 19.6), (12, 16.9),
           (6.8, 19.6), (7.8, 13.8), (3.5, 9.7), (9.4, 8.9)]
ESCUDO = [(12, 3), (20, 6), (20, 12), (18.5, 16.5), (12, 21), (5.5, 16.5), (4, 12), (4, 6), (12, 3)]


class Icone(Widget):
    """Icone simples desenhado com linhas, numa grade de 24x24 como os SVG."""

    def __init__(self, nome, rgba=SUAVE, tam=dp(22), espessura=1.6, **kw):
        super().__init__(**kw)
        self.nome, self.rgba, self.tam, self.esp = nome, rgba, tam, espessura
        # redesenha no proximo quadro, quando o layout ja terminou de mexer na posicao
        self._redesenhar = Clock.create_trigger(self.desenhar)
        self.bind(pos=self._redesenhar, size=self._redesenhar, parent=self._redesenhar)

    def mudar(self, nome=None, rgba=None):
        if nome:
            self.nome = nome
        if rgba:
            self.rgba = rgba
        self._redesenhar()

    def desenhar(self, *_):
        self.canvas.after.clear()
        s = self.tam / 24
        x0 = self.center_x - self.tam / 2
        y0 = self.center_y + self.tam / 2

        def p(x, y):
            return [x0 + x * s, y0 - y * s]

        def linha(*pts, fechar=False):
            Line(points=[c for pt in pts for c in p(*pt)], width=dp(self.esp),
                 cap="round", joint="round", close=fechar)

        def circulo(cx, cy, r, ini=0, fim=360):
            x, y = p(cx, cy)
            Line(circle=(x, y, r * s, ini, fim), width=dp(self.esp), cap="round")

        def ponto(cx, cy, r=1.8):
            x, y = p(cx, cy)
            Ellipse(pos=(x - r * s, y - r * s), size=(2 * r * s, 2 * r * s))

        def cheio(pts):
            cx, cy = p(12, 12.3)
            verts = [cx, cy, 0, 0]
            for pt in pts + [pts[0]]:
                verts += p(*pt) + [0, 0]
            Mesh(vertices=verts, indices=list(range(len(pts) + 2)), mode="triangle_fan")

        n = self.nome
        with self.canvas.after:
            Color(*self.rgba)
            if n == "voltar":
                linha((15, 18), (9, 12), (15, 6))
            elif n == "avancar":
                linha((9, 18), (15, 12), (9, 6))
            elif n == "recarregar":
                circulo(12, 12, 8, 60, 400)
                linha((19.5, 3.5), (19.5, 8.5), (14.5, 8.5))
            elif n == "menu":
                ponto(12, 5), ponto(12, 12), ponto(12, 19)
            elif n == "fechar":
                linha((6, 6), (18, 18))
                linha((18, 6), (6, 18))
            elif n == "mais":
                linha((12, 5), (12, 19))
                linha((5, 12), (19, 12))
            elif n == "estrela":
                linha(*ESTRELA, fechar=True)
            elif n == "estrela_cheia":
                cheio(ESTRELA)
            elif n == "lupa":
                circulo(11, 11, 7)
                linha((16.5, 16.5), (20, 20))
            elif n == "escudo_ok":
                linha(*ESCUDO)
                linha((8.5, 12), (11, 14.5), (15.5, 9.5))
            elif n == "escudo_x":
                linha(*ESCUDO)
                linha((9.5, 9.5), (14.5, 14.5))
                linha((14.5, 9.5), (9.5, 14.5))
            elif n == "escudo_alerta":
                linha(*ESCUDO)
                linha((12, 8), (12, 13))
                ponto(12, 16.3, 1.2)
            elif n == "relogio":
                circulo(12, 12, 9)
                linha((12, 7), (12, 12), (15, 14))
            elif n == "codigo":
                linha((8, 7), (3, 12), (8, 17))
                linha((16, 7), (21, 12), (16, 17))
            elif n == "lapis":
                linha((4, 20), (8, 20), (19, 9), (15, 5), (4, 16), (4, 20))
            elif n == "engrenagem":
                circulo(12, 12, 3)
                circulo(12, 12, 7)
                for k in range(8):
                    a = k * math.pi / 4
                    linha((12 + 7 * math.cos(a), 12 + 7 * math.sin(a)),
                          (12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))
            elif n == "infinito":
                pts = []
                for k in range(73):
                    t = 2 * math.pi * k / 72
                    d = 1 + math.sin(t) ** 2
                    pts.append((12 + 10.5 * math.cos(t) / d, 12 + 10.5 * math.sin(t) * math.cos(t) / d))
                linha(*pts)
            elif n == "aviso":
                circulo(12, 12, 9)
                linha((12, 7.5), (12, 13))
                ponto(12, 16.3, 1.2)


class BotaoIcone(ButtonBehavior, Icone):
    def __init__(self, nome, acao, rgba=SUAVE, rotulo="", **kw):
        super().__init__(nome=nome, rgba=rgba, size_hint=(None, None), size=(dp(44), dp(44)), **kw)
        self.rotulo = rotulo  # descricao para leitores de tela (Kivy nao usa, mas documenta)
        self.bind(on_release=lambda *_: acao())


# ---------- blocos basicos ----------

class Texto(Label):
    """Label que quebra linha e cresce para caber o texto."""

    def __init__(self, **kw):
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "top")
        kw.setdefault("markup", False)  # texto de pagina nunca vira comando
        kw.setdefault("color", TEXTO)
        super().__init__(size_hint_y=None, **kw)
        self.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                  texture_size=lambda w, v: setattr(w, "height", v[1]))


class Rotulo(Label):
    """Label de uma linha, do tamanho do texto."""

    def __init__(self, **kw):
        kw.setdefault("color", TEXTO)
        kw.setdefault("markup", False)
        super().__init__(size_hint=(None, None), **kw)
        self.bind(texture_size=lambda w, v: setattr(w, "size", v))


class Esq(Label):
    """Label alinhado a esquerda dentro do espaco que recebe."""

    def __init__(self, **kw):
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "middle")
        kw.setdefault("color", TEXTO)
        kw.setdefault("shorten", True)
        super().__init__(**kw)
        self.bind(size=lambda w, v: setattr(w, "text_size", v))


class Toque(ButtonBehavior, Texto):
    pass


class Pilula(ButtonBehavior, BoxLayout):
    """Botao arredondado com texto (e icone opcional)."""

    def __init__(self, texto, acao, fundo_rgba, texto_rgba, icone=None, borda=None,
                 altura=dp(48), fonte_tam=sp(15), negrito=True, **kw):
        super().__init__(size_hint=(None, None), height=altura, padding=[dp(20), 0],
                         spacing=dp(8), **kw)
        fundo(self, fundo_rgba, altura / 2, borda)
        if icone:
            self.add_widget(Icone(icone, texto_rgba, dp(17), size_hint=(None, 1), width=dp(18)))
        r = Rotulo(text=texto, color=texto_rgba, font_size=fonte_tam, bold=negrito)
        caixa = BoxLayout(size_hint=(None, 1))
        caixa.add_widget(r)
        r.bind(size=lambda w, v: setattr(caixa, "width", v[0]))
        self.add_widget(caixa)
        r.bind(size=lambda *_: setattr(self, "width",
                                       r.width + dp(40) + (dp(26) if icone else 0)))
        r.pos_hint = {"center_y": 0.5}
        self.bind(on_release=lambda *_: acao())


def selo(texto, icone, rgba, fundo_rgba):
    caixa = BoxLayout(size_hint=(None, None), height=dp(30), padding=[dp(10), 0], spacing=dp(6))
    fundo(caixa, fundo_rgba, dp(15))
    caixa.add_widget(Icone(icone, rgba, dp(15), espessura=1.8, size_hint=(None, 1), width=dp(16)))
    r = Rotulo(text=texto, color=rgba, font_size=sp(12.5), bold=True)
    sub = BoxLayout(size_hint=(None, 1))
    r.pos_hint = {"center_y": 0.5}
    sub.add_widget(r)
    caixa.add_widget(sub)
    r.bind(size=lambda w, v: (setattr(sub, "width", v[0]),
                              setattr(caixa, "width", v[0] + dp(42))))
    return caixa


def campo(dica, tam=sp(15), mono=True):
    return TextInput(multiline=False, hint_text=dica, font_size=tam,
                     font_name=MONO if mono else "Roboto",
                     background_normal="", background_active="", background_color=(0, 0, 0, 0),
                     foreground_color=TEXTO, hint_text_color=APAGADO, cursor_color=VERDE,
                     selection_color=(*VERDE[:3], 0.3), write_tab=False)


# ---------- abas ----------

class Aba:
    def __init__(self, url=INICIO):
        self.url = url
        self.voltar, self.avancar = [], []
        self.titulo = "Nova aba"
        self.tipo = "inicio"   # inicio | pagina | erro | interno
        self.dados = None      # o que precisa para desenhar de novo
        self.fonte = ""        # codigo Teia da pagina
        self.digital = None    # impressao digital conferida


# ---------- o navegador ----------

class Navegador(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", **kw)
        self.app = app
        self.abas = [Aba()]
        self.atual = 0
        self.carga = 0
        self.max_largura = dp(640)
        self.menu = None
        self.status_registro = None  # None = testando, True/False

        # barra de cima
        topo = BoxLayout(size_hint_y=None, height=dp(64), padding=[dp(12), dp(10)], spacing=dp(4))
        fundo(topo, BARRA)
        self.b_voltar = BotaoIcone("voltar", self.voltar, APAGADO)
        self.b_avancar = BotaoIcone("avancar", self.avancar, APAGADO)
        topo.add_widget(self.b_voltar)
        topo.add_widget(self.b_avancar)
        topo.add_widget(BotaoIcone("recarregar", self.recarregar))

        self.pilula = BoxLayout(padding=[dp(8), dp(7), dp(8), dp(7)], spacing=dp(8))
        self.cor_borda_pilula = None
        fundo(self.pilula, CAMPO, dp(22), borda=hexa("#262e3d"))
        self.selo = BoxLayout(size_hint=(None, 1), width=dp(30))
        self.pilula.add_widget(self.selo)
        self.endereco = campo("Digite um endereco .inf")
        self.endereco.padding = [dp(4), dp(6), dp(4), dp(4)]
        self.endereco.bind(on_text_validate=lambda w: self.ir(w.text))
        self.pilula.add_widget(self.endereco)
        self.b_estrela = BotaoIcone("estrela", self.alternar_favorito, SUAVE)
        self.b_estrela.size = (dp(30), dp(30))
        self.pilula.add_widget(self.b_estrela)
        topo.add_widget(self.pilula)

        abas = type("BotaoAbas", (ButtonBehavior, Widget), {})(size_hint=(None, None),
                                                               size=(dp(44), dp(44)))
        with abas.canvas:
            Color(*SUAVE)
            self.caixa_abas = Line(rounded_rectangle=(0, 0, dp(22), dp(22), dp(6)), width=dp(1.5))
        self.num_abas = Label(text="1", font_size=sp(12), bold=True, color=TEXTO)
        abas.add_widget(self.num_abas)

        def pos_abas(w, *_):
            self.caixa_abas.rounded_rectangle = (w.center_x - dp(11), w.center_y - dp(11),
                                                 dp(22), dp(22), dp(6))
            self.num_abas.center = w.center
        abas.bind(pos=pos_abas, size=pos_abas)
        abas.bind(on_release=lambda *_: self.abrir_menu())
        topo.add_widget(abas)
        topo.add_widget(BotaoIcone("menu", self.abrir_menu))
        self.add_widget(topo)

        # barra de carregamento
        self.trilho = Widget(size_hint_y=None, height=dp(3))
        with self.trilho.canvas:
            Color(*LINHA)
            self.trilho_fundo = Rectangle()
            self.cor_progresso = Color(*VERDE[:3], 0)
            self.progresso = Rectangle()
        self.trilho.bind(pos=self._trilho, size=self._trilho)
        self.add_widget(self.trilho)

        # area da pagina (e do menu por cima)
        self.area = FloatLayout()
        with self.area.canvas.before:
            self.cor_fundo = Color(*FUNDO)
            ret = Rectangle()
        self.area.bind(pos=lambda w, v: setattr(ret, "pos", v),
                       size=lambda w, v: setattr(ret, "size", v))
        self.rolagem = ScrollView(do_scroll_x=False, bar_width=dp(4), bar_color=(*SUAVE[:3], .5),
                                  size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        self.area.add_widget(self.rolagem)
        self.add_widget(self.area)

        # rodape
        rod = BoxLayout(size_hint_y=None, height=dp(34), padding=[dp(18), 0], spacing=dp(12))
        fundo(rod, BARRA)
        self.rodape_esq = Label(text="", font_size=sp(12.5), color=SUAVE, halign="left",
                                valign="middle", shorten=True, shorten_from="right")
        self.rodape_esq.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.rodape_dir = Label(text="", font_size=sp(12), color=SUAVE, font_name=MONO,
                                size_hint_x=None, width=dp(200), halign="right", valign="middle")
        self.rodape_dir.bind(size=lambda w, v: setattr(w, "text_size", v))
        rod.add_widget(self.rodape_esq)
        rod.add_widget(self.rodape_dir)
        self.add_widget(rod)

        self.testar_registro()

    # --- utilidades ---

    @property
    def aba(self):
        return self.abas[self.atual]

    def _trilho(self, *_):
        self.trilho_fundo.pos, self.trilho_fundo.size = self.trilho.pos, self.trilho.size
        self.progresso.pos = self.trilho.pos
        self.progresso.size = (self.progresso.size[0], self.trilho.height)

    def progresso_ir(self, fracao, dur=0.6):
        Animation.cancel_all(self.cor_progresso)
        self.cor_progresso.a = 1
        alvo = (self.trilho.width * fracao, self.trilho.height)
        Animation(size=alvo, d=dur, t="out_quad").start(self.progresso)

    def progresso_fim(self):
        Animation.cancel_all(self.progresso)
        self.progresso.size = (self.trilho.width, self.trilho.height)
        Animation(a=0, d=0.4).start(self.cor_progresso)
        Clock.schedule_once(lambda dt: setattr(self.progresso, "size", (0, self.trilho.height)), 0.45)

    def testar_registro(self):
        reg = ler_config().get("registro")
        if not reg:
            self.status_registro = False
            return

        def tentar():
            try:
                trocar(reg["host"], reg["porta"], "LOOKUP teste.inf", esperado=reg["digital"],
                       timeout=4)
                ok = True
            except Exception:
                ok = False

            def fim(dt):
                self.status_registro = ok
                if self.aba.tipo == "inicio":
                    self.desenhar()
            Clock.schedule_once(fim)
        threading.Thread(target=tentar, daemon=True).start()

    # --- favoritos e historico ---

    def favoritos(self):
        return ler_config().get("favoritos", [])

    def eh_favorito(self, url):
        return any(f["url"] == url for f in self.favoritos())

    def alternar_favorito(self):
        a = self.aba
        if a.tipo != "pagina":
            return
        cfg = ler_config()
        favs = cfg.get("favoritos", [])
        if any(f["url"] == a.url for f in favs):
            favs = [f for f in favs if f["url"] != a.url]
        else:
            favs.append({"url": a.url, "titulo": a.titulo})
        cfg["favoritos"] = favs
        salvar_config(cfg)
        self.atualizar_barra()

    def guardar_historico(self, url, titulo):
        cfg = ler_config()
        hist = [h for h in cfg.get("historico", []) if h["url"] != url]
        hist.insert(0, {"url": url, "titulo": titulo, "quando": int(time.time())})
        cfg["historico"] = hist[:100]
        salvar_config(cfg)

    # --- navegacao ---

    def ir(self, texto):
        texto = texto.strip()
        if texto:
            self.abrir(normalizar(texto, None))

    def abrir(self, url, novo=True):
        a = self.aba
        if novo and a.url != url:
            a.voltar.append(a.url)
            a.avancar.clear()
        a.url = url
        if url == INICIO:
            a.tipo, a.titulo, a.dados, a.digital = "inicio", "Nova aba", None, None
            self.desenhar()
            return
        if url.startswith("interno:"):
            self.pagina_interna(url)
            return
        self.carregar(url)

    def voltar(self):
        a = self.aba
        if a.voltar:
            a.avancar.append(a.url)
            self.abrir(a.voltar.pop(), novo=False)
            return True
        return False

    def avancar(self):
        a = self.aba
        if a.avancar:
            a.voltar.append(a.url)
            self.abrir(a.avancar.pop(), novo=False)

    def recarregar(self):
        self.abrir(self.aba.url, novo=False)

    def nova_aba(self, url=INICIO):
        self.abas.append(Aba())
        self.atual = len(self.abas) - 1
        self.fechar_menu()
        self.abrir(url, novo=False)

    def trocar_aba(self, i):
        self.atual = i
        self.fechar_menu()
        self.desenhar()

    def fechar_aba(self, i):
        self.abas.pop(i)
        if not self.abas:
            self.abas.append(Aba())
        self.atual = min(self.atual, len(self.abas) - 1)
        self.abrir_menu()
        self.desenhar()

    # --- carregar uma pagina ---

    def carregar(self, url):
        self.carga += 1
        numero, aba = self.carga, self.aba
        self.endereco.text = url
        self.progresso_ir(0.7, 1.2)
        self.rodape_esq.text = f"Carregando {url} ..."
        threading.Thread(target=self._carregar, args=(url, numero, aba), daemon=True).start()

    def _carregar(self, url, numero, aba):
        cache = {}
        try:
            tipo, corpo, final = baixar(url, cache)
            digital = cache.get(dominio_de(final), (None, None, None))[2]
            fonte = ""
            if tipo in TIPOS_IMAGEM:
                meta, blocos, estilo = {"title": final}, [("img_bytes", (corpo, tipo))], {}
            elif tipo not in ("teia", "txt"):
                raise FalhaPagina("Tipo ainda nao suportado",
                                  f"O app ainda nao abre arquivos do tipo {tipo}.")
            else:
                fonte = corpo.decode("utf-8", errors="replace")
                if tipo == "teia":
                    meta, blocos = analisar(fonte)
                else:
                    meta, blocos = {"title": None, "use": [], "style": {}}, [("pre", fonte)]
                estilo = {}
                for arquivo in meta.get("use", []):
                    try:
                        t, c, _ = baixar(normalizar(arquivo, final), cache)
                        if t == "style":
                            ler_estilo(c.decode("utf-8", errors="replace"), estilo)
                    except FalhaPagina:
                        pass
                estilo.update(meta.get("style", {}))
            titulo = meta.get("title") or final
            dados = (final, blocos, estilo, dict(cache))
            Clock.schedule_once(lambda dt: self._pronto(numero, aba, "pagina", final, titulo,
                                                        dados, fonte, digital))
        except FalhaPagina as f:
            falha = f  # o Python apaga `f` no fim do except
            Clock.schedule_once(lambda dt: self._pronto(numero, aba, "erro", url, falha.titulo,
                                                        falha, "", None))

    def _pronto(self, numero, aba, tipo, url, titulo, dados, fonte, digital):
        if numero != self.carga:
            return
        aba.url, aba.tipo, aba.titulo, aba.dados = url, tipo, titulo, dados
        aba.fonte, aba.digital = fonte, digital
        if tipo == "pagina":
            self.guardar_historico(url, titulo)
        self.progresso_fim()
        if aba is self.aba:
            self.desenhar()

    def pagina_interna(self, url):
        a = self.aba
        if url == "interno:favoritos":
            itens = self.favoritos()
            blocos = [("h1", "Favoritos")]
            blocos += [("link", (f["url"], f["titulo"])) for f in itens] or \
                [("p", "Toque na estrela da barra de endereco para guardar um site aqui.")]
            titulo = "Favoritos"
        elif url == "interno:historico":
            itens = ler_config().get("historico", [])
            blocos = [("h1", "Historico")]
            for h in itens:
                quando = time.strftime("%d/%m %H:%M", time.localtime(h.get("quando", 0)))
                blocos.append(("link", (h["url"], f"{h['titulo']}  ({quando})")))
            if not itens:
                blocos.append(("p", "Nenhuma pagina visitada ainda."))
            titulo = "Historico"
        else:  # interno:codigo
            origem = a.voltar[-1] if a.voltar else ""
            fonte = getattr(self, "_fonte_para_ver", "")
            blocos = [("h1", "Codigo Teia"), ("p", origem), ("pre", fonte or "(sem codigo)")]
            titulo = "Codigo Teia"
        estilo = {"background": "#0b0e14", "link": "#58a6ff", "heading": "#7ee787"}
        a.tipo, a.titulo, a.dados, a.digital = "interno", titulo, (url, blocos, estilo, {}), None
        self.desenhar()

    # --- desenho ---

    def atualizar_barra(self):
        a = self.aba
        self.b_voltar.mudar(rgba=TEXTO if a.voltar else APAGADO)
        self.b_avancar.mudar(rgba=TEXTO if a.avancar else APAGADO)
        self.num_abas.text = str(len(self.abas))
        self.endereco.text = "" if a.url == INICIO else a.url
        self.selo.clear_widgets()
        if a.tipo == "pagina" and a.digital:
            s = selo("Verificado", "escudo_ok", VERDE, VERDE_FUNDO)
        elif a.tipo == "erro" and a.dados.perigo:
            s = selo("Bloqueado", "escudo_x", VERMELHO_CLARO, VERMELHO_FUNDO)
        else:
            s = Icone("lupa", SUAVE, dp(18), size_hint=(None, 1), width=dp(24))
        self.selo.add_widget(s)
        s.bind(width=lambda w, v: setattr(self.selo, "width", v))
        self.selo.width = s.width
        fav = a.tipo == "pagina" and self.eh_favorito(a.url)
        self.b_estrela.mudar("estrela_cheia" if fav else "estrela", AMBAR if fav else SUAVE)
        self.b_estrela.opacity = 1 if a.tipo == "pagina" else 0
        self.rodape_esq.text = a.titulo if a.url == INICIO else f"{a.titulo}  ·  {dominio_de(a.url) or a.url}"
        self.rodape_dir.text = curto(a.digital)

    def desenhar(self):
        a = self.aba
        self.atualizar_barra()
        self.rolagem.clear_widgets()
        if a.tipo == "inicio":
            self.cor_fundo.rgba = FUNDO
            conteudo = self.tela_inicio()
        elif a.tipo == "erro":
            conteudo = self.tela_erro(a.dados)
        else:
            conteudo = self.tela_pagina(*a.dados)
        self.rolagem.add_widget(conteudo)
        self.rolagem.scroll_y = 1

    def coluna(self, largura, padding_top=dp(48)):
        col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=0,
                        padding=[0, padding_top, 0, dp(40)])
        col.bind(minimum_height=col.setter("height"))
        larg = lambda: min(largura, self.rolagem.width - dp(32))  # noqa: E731
        return col, larg

    # tela inicial
    def tela_inicio(self):
        col, larg = self.coluna(dp(640), dp(56))
        w = larg()

        def centro(widget, altura=None, espaco=0):
            widget.size_hint_x = None
            widget.width = w
            if altura is not None:
                widget.size_hint_y = None
                widget.height = altura
            widget.pos_hint = {"center_x": 0.5}
            col.add_widget(widget)
            if espaco:
                col.add_widget(Widget(size_hint_y=None, height=espaco))

        marca = BoxLayout(spacing=dp(14))
        marca.add_widget(Widget())
        marca.add_widget(Icone("infinito", VERDE, dp(64), espessura=3.2,
                               size_hint=(None, 1), width=dp(70)))
        nome = Rotulo(text="Infinitum", font_size=sp(44), bold=True)
        cx = BoxLayout(size_hint=(None, 1))
        nome.pos_hint = {"center_y": 0.5}
        cx.add_widget(nome)
        nome.bind(size=lambda w_, v: setattr(cx, "width", v[0]))
        marca.add_widget(cx)
        marca.add_widget(Widget())
        centro(marca, dp(64), dp(6))
        sub = Texto(text="A sua internet, do seu jeito.", font_size=sp(16), color=SUAVE,
                    halign="center")
        centro(sub, None, dp(32))

        busca = BoxLayout(padding=[dp(22), dp(8), dp(8), dp(8)], spacing=dp(8))
        fundo(busca, CAMPO, dp(30), borda=LINHA2)
        pre = Rotulo(text="inf://", font_name=MONO, font_size=sp(16), color=VERDE)
        cp = BoxLayout(size_hint=(None, 1))
        pre.pos_hint = {"center_y": 0.5}
        cp.add_widget(pre)
        pre.bind(size=lambda w_, v: setattr(cp, "width", v[0]))
        busca.add_widget(cp)
        entrada = campo("portal.inf", sp(16))
        entrada.padding = [dp(2), dp(12), dp(2), dp(8)]
        entrada.bind(on_text_validate=lambda w_: self.ir(w_.text))
        busca.add_widget(entrada)
        ir = Pilula("Ir", lambda: self.ir(entrada.text), VERDE, FUNDO, altura=dp(44))
        busca.add_widget(ir)
        centro(busca, dp(60), dp(36))

        centro(Texto(text="ATALHOS", font_size=sp(12.5), bold=True, color=SUAVE), None, dp(12))
        cols = 4 if w > dp(480) else 2
        grade = GridLayout(cols=cols, spacing=dp(14), size_hint_y=None, row_default_height=dp(112),
                           row_force_default=True)
        favs = self.favoritos()[:7] or [{"url": "inf://portal.inf", "titulo": "portal.inf"}]
        cores = [(VERDE, VERDE_FUNDO), (AZUL, AZUL_FUNDO), (AMBAR, AMBAR_FUNDO)]
        for i, f in enumerate(favs):
            frente, atras = cores[i % 3]
            dom = dominio_de(f["url"]) or f["url"]
            grade.add_widget(self.atalho(dom[:1].upper(), dom, frente, atras,
                                         lambda u=f["url"]: self.abrir(u)))
        grade.add_widget(self.atalho_adicionar())
        linhas = math.ceil(grade.children.__len__() / cols)
        centro(grade, linhas * dp(112) + (linhas - 1) * dp(14), dp(26))

        cartao = BoxLayout(padding=[dp(20), dp(14)], spacing=dp(16))
        fundo(cartao, CARTAO, dp(18), borda=LINHA)
        st = self.status_registro
        icone_fundo = BoxLayout(size_hint=(None, None), size=(dp(40), dp(40)),
                                pos_hint={"center_y": 0.5})
        fundo(icone_fundo, VERDE_FUNDO if st else (VERMELHO_FUNDO if st is False else CAMPO), dp(12))
        icone_fundo.add_widget(Icone("escudo_ok" if st else "escudo_alerta",
                                     VERDE if st else (VERMELHO if st is False else SUAVE), dp(22)))
        cartao.add_widget(icone_fundo)
        reg = ler_config().get("registro", {})
        textos = BoxLayout(orientation="vertical", spacing=dp(2))
        t1 = {True: "Registro .inf conectado", False: "Registro .inf fora do ar",
              None: "Testando o registro .inf..."}[st]
        textos.add_widget(Esq(text=t1, bold=True, font_size=sp(15), valign="bottom"))
        detalhe = f"{reg.get('host', '?')}:{reg.get('porta', '?')}  ·  {curto(reg.get('digital'))}" \
            if reg else "Toque em Configuracoes no menu"
        textos.add_widget(Esq(text=detalhe, font_name=MONO, font_size=sp(12.5), color=SUAVE,
                              valign="top"))
        cartao.add_widget(textos)
        estado = selo("Online" if st else ("Offline" if st is False else "..."),
                      "escudo_ok" if st else "aviso",
                      VERDE if st else (VERMELHO_CLARO if st is False else SUAVE),
                      VERDE_FUNDO if st else (VERMELHO_FUNDO if st is False else CAMPO))
        estado.pos_hint = {"center_y": 0.5}
        cartao.add_widget(estado)
        centro(cartao, dp(76))
        return col

    def atalho(self, letra, nome, frente, atras, acao):
        t = type("Atalho", (ButtonBehavior, BoxLayout), {})(orientation="vertical",
                                                           padding=[dp(8), dp(18), dp(8), dp(14)],
                                                           spacing=dp(10))
        fundo(t, CARTAO, dp(18), borda=LINHA)
        av = BoxLayout(size_hint=(None, None), size=(dp(44), dp(44)), pos_hint={"center_x": .5})
        fundo(av, atras, dp(14))
        av.add_widget(Label(text=letra, bold=True, font_size=sp(20), color=frente))
        t.add_widget(av)
        t.add_widget(Label(text=nome, font_name=MONO, font_size=sp(13), color=TEXTO,
                           shorten=True, text_size=(dp(130), None), halign="center"))
        t.bind(on_release=lambda *_: acao())
        return t

    def atalho_adicionar(self):
        t = type("Atalho", (ButtonBehavior, BoxLayout), {})(orientation="vertical",
                                                           padding=[dp(8), dp(22), dp(8), dp(14)],
                                                           spacing=dp(8))
        fundo(t, (0, 0, 0, 0), dp(18), borda=LINHA2, tracejado=True)
        t.add_widget(Icone("mais", SUAVE, dp(26)))
        t.add_widget(Label(text="Adicionar", font_size=sp(13), color=SUAVE))
        t.bind(on_release=lambda *_: self.app.adicionar_atalho())
        return t

    # pagina de um site
    def tela_pagina(self, url, blocos, estilo, cache):
        e = dict(PADRAO)
        e.update({k: v for k, v in estilo.items() if v})
        c_fundo = cor(e["background"], PADRAO["background"])
        c_texto = cor(e["text"], PADRAO["text"])
        c_link = cor(e["link"], PADRAO["link"])
        c_titulo = cor(e["heading"], PADRAO["heading"])
        fonte = FONTE.get(e["font"].lower(), FONTE["sans"])
        try:
            base = max(10, min(40, int(e["size"])))
        except ValueError:
            base = 16
        try:
            colunas = max(20, min(200, int(e["width"])))
        except ValueError:
            colunas = 80
        alinhar = e["align"] if e["align"] in ("left", "center", "right") else "left"
        self.cor_fundo.rgba = c_fundo
        self.max_largura = colunas * sp(base) * 0.6

        col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        col.bind(minimum_height=col.setter("height"))

        def ajustar(*_):
            sobra = max(dp(20), (self.rolagem.width - self.max_largura) / 2)
            col.padding = [sobra, dp(40), sobra, dp(48)]
        self.rolagem.bind(width=ajustar)
        ajustar()

        def texto(t, tam=base, cor_=c_texto, **kw):
            kw.setdefault("halign", alinhar)
            return Texto(text=t, font_size=sp(tam), color=cor_, font_name=fonte, **kw)

        for tipo, dados in blocos:
            if tipo == "h1":
                w = texto(dados, base * 2.1, c_titulo, bold=True, padding=[0, 0, 0, dp(6)])
            elif tipo == "h2":
                w = texto(dados, base * 1.4, c_titulo, bold=True, padding=[0, dp(10), 0, 0])
            elif tipo == "h3":
                w = texto(dados, base * 1.15, c_titulo, bold=True, italic=True)
            elif tipo == "link":
                alvo, rotulo = dados
                w = Toque(text="» " + rotulo, font_size=sp(base), color=c_link, font_name=fonte,
                          underline=True, halign=alinhar, padding=[0, dp(8)])
                w.bind(on_release=lambda _, a=normalizar(alvo, url): self.abrir(a))
            elif tipo == "item":
                w = texto("•  " + dados, padding=[dp(14), 0, 0, 0], line_height=1.3)
            elif tipo == "quote":
                w = texto(dados, italic=True, padding=[dp(18), dp(2), 0, dp(2)])
                with w.canvas.before:
                    Color(*c_titulo[:3], 0.8)
                    barra = Rectangle(pos=w.pos, size=(dp(3), w.height))
                w.bind(pos=lambda w_, v, b=barra: setattr(b, "pos", v),
                       size=lambda w_, v, b=barra: setattr(b, "size", (dp(3), v[1])))
            elif tipo == "aviso":
                w = texto("! " + dados, cor_=AMBAR, bold=True, padding=[dp(16), dp(12)])
                fundo(w, hexa("#2a1f06"), dp(10))
            elif tipo == "hr":
                w = Widget(size_hint_y=None, height=dp(1))
                fundo(w, (*c_texto[:3], 0.25))
            elif tipo == "pre":
                w = Texto(text=dados, font_size=sp(base * 0.88), color=c_texto, font_name=MONO,
                          padding=[dp(14), dp(12)])
                fundo(w, (1, 1, 1, 0.06), dp(10))
            elif tipo == "vazio":
                w = Widget(size_hint_y=None, height=dp(4))
            elif tipo == "midia":
                kind, src, desc = dados
                if kind == "img":
                    w = self.imagem_remota(normalizar(src, url), desc, c_texto, cache)
                else:
                    nome = "audio" if kind == "audio" else "video"
                    w = texto(f"[{nome}] {desc}  (chega numa proxima versao)", italic=True)
            elif tipo == "img_bytes":
                w = self.imagem_local(*dados)
            else:
                w = texto(dados, line_height=1.35)
            col.add_widget(w)
        return col

    # pagina de erro e de bloqueio
    def tela_erro(self, f):
        perigo = f.perigo
        self.cor_fundo.rgba = BLOQUEIO if perigo else FUNDO
        col, larg = self.coluna(dp(600), dp(80))
        w = larg()

        def centro(widget, espaco=0):
            widget.size_hint_x = None
            widget.width = w
            widget.pos_hint = {"center_x": 0.5}
            col.add_widget(widget)
            if espaco:
                col.add_widget(Widget(size_hint_y=None, height=espaco))

        caixa = BoxLayout(size_hint=(None, None), size=(dp(96), dp(96)), pos_hint={"center_x": .5})
        fundo(caixa, VERMELHO_FUNDO if perigo else CARTAO, dp(28))
        caixa.add_widget(Icone("escudo_alerta" if perigo else "aviso",
                               VERMELHO if perigo else SUAVE, dp(52), espessura=1.6))
        col.add_widget(caixa)
        col.add_widget(Widget(size_hint_y=None, height=dp(26)))
        centro(Texto(text=f.titulo, font_size=sp(36), bold=True, halign="center",
                     color=(1, 1, 1, 1)), dp(12))
        centro(Texto(text=f.texto, font_size=sp(17), halign="center", line_height=1.3,
                     color=hexa("#e3c9cb") if perigo else SUAVE), dp(26))
        if perigo and f.esperado:
            caixa_d = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(78),
                                padding=[dp(20), dp(12)])
            fundo(caixa_d, hexa("#10080a"), dp(14), borda=VERMELHO_FUNDO)
            for rot, val, c in (("Esperado ", f.esperado, VERDE), ("Recebido ", f.recebido,
                                                                     VERMELHO_CLARO)):
                caixa_d.add_widget(Label(text=f"[color=b89a9d]{rot}[/color][color={self._hex(c)}]"
                                              f"{curto(val)}[/color]", markup=True, font_name=MONO,
                                         font_size=sp(13), halign="left", valign="middle",
                                         text_size=(w - dp(40), None)))
            centro(caixa_d, dp(28))
        botoes = BoxLayout(size_hint=(None, None), height=dp(48), spacing=dp(12),
                           pos_hint={"center_x": .5})
        b1 = Pilula("Voltar pra um lugar seguro" if perigo else "Voltar ao inicio",
                    lambda: self.abrir(INICIO), (1, 1, 1, 1) if perigo else VERDE,
                    BLOQUEIO if perigo else FUNDO)
        b2 = Pilula("Tentar de novo", self.recarregar, (0, 0, 0, 0),
                    hexa("#e3c9cb") if perigo else TEXTO,
                    borda=hexa("#5c1d24") if perigo else LINHA2, negrito=False)
        botoes.add_widget(b1)
        botoes.add_widget(b2)

        def largura_botoes(*_):
            botoes.width = b1.width + b2.width + dp(12)
        b1.bind(width=largura_botoes)
        b2.bind(width=largura_botoes)
        col.add_widget(botoes)
        return col

    @staticmethod
    def _hex(rgba):
        return "".join(f"{int(c * 255):02x}" for c in rgba[:3])

    # imagens
    def imagem_local(self, corpo, tipo):
        img = Image(size_hint_y=None, height=dp(200), fit_mode="contain")
        self.colocar_textura(img, corpo, tipo)
        return img

    def imagem_remota(self, url, desc, c_texto, cache):
        caixa = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(40))
        aviso = Texto(text=f"[imagem] {desc}", font_size=sp(13), color=(*c_texto[:3], 0.6),
                      italic=True)
        caixa.add_widget(aviso)
        numero = self.carga

        def buscar():
            try:
                tipo, corpo, _ = baixar(url, dict(cache))
            except FalhaPagina as f:
                msg = f"[imagem] {desc}: {f.titulo}"
                Clock.schedule_once(lambda dt: setattr(aviso, "text", msg))
                return
            if tipo not in TIPOS_IMAGEM:
                return

            def pronto(dt):
                if numero != self.carga:
                    return
                img = Image(size_hint_y=None, height=dp(200), fit_mode="contain")
                if self.colocar_textura(img, corpo, tipo):
                    caixa.clear_widgets()
                    caixa.add_widget(img)
                    caixa.add_widget(aviso)
                    aviso.text = desc
                    caixa.height = img.height + dp(28)
            Clock.schedule_once(pronto)

        threading.Thread(target=buscar, daemon=True).start()
        return caixa

    def colocar_textura(self, img, corpo, tipo):
        try:
            textura = CoreImage(io.BytesIO(corpo), ext=tipo).texture
        except Exception:
            return False
        img.texture = textura
        largura = min(self.max_largura, self.rolagem.width - dp(40))
        if textura.width:
            img.height = min(dp(480), largura * textura.height / textura.width)
        return True

    # --- menu lateral ---

    def abrir_menu(self):
        self.fechar_menu()
        self.menu = FloatLayout(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        escuro = type("Escuro", (ButtonBehavior, Widget), {})(size_hint=(1, 1),
                                                             pos_hint={"x": 0, "y": 0})
        fundo(escuro, (0.012, 0.02, 0.035, 0.72))
        escuro.bind(on_release=lambda *_: self.fechar_menu())
        self.menu.add_widget(escuro)

        largura = min(dp(380), Window.width * 0.9)
        painel = BoxLayout(orientation="vertical", size_hint=(None, 1), width=largura,
                           pos_hint={"right": 1, "y": 0}, padding=[dp(18), dp(16)],
                           spacing=dp(14))
        fundo(painel, BARRA)
        with painel.canvas.before:
            Color(*LINHA)
            borda = Rectangle(size=(dp(1), 0))
        painel.bind(pos=lambda w, v: setattr(borda, "pos", v),
                    size=lambda w, v: setattr(borda, "size", (dp(1), v[1])))

        cab = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(10))
        cab.add_widget(Icone("infinito", VERDE, dp(34), espessura=2.4, size_hint=(None, 1),
                             width=dp(38)))
        cab.add_widget(Esq(text="Infinitum", bold=True, font_size=sp(20)))
        cab.add_widget(BotaoIcone("fechar", self.fechar_menu))
        painel.add_widget(cab)

        painel.add_widget(Esq(text=f"ABAS · {len(self.abas)}", bold=True, font_size=sp(12),
                              color=SUAVE, size_hint_y=None, height=dp(16)))
        grade = GridLayout(cols=2, spacing=dp(10), size_hint_y=None, row_default_height=dp(96),
                           row_force_default=True)
        for i, a in enumerate(self.abas):
            grade.add_widget(self.cartao_aba(i, a))
        nova = type("Nova", (ButtonBehavior, BoxLayout), {})(orientation="vertical",
                                                            padding=dp(10), spacing=dp(4))
        fundo(nova, (0, 0, 0, 0), dp(14), borda=LINHA2, tracejado=True)
        nova.add_widget(Icone("mais", SUAVE, dp(22)))
        nova.add_widget(Label(text="Nova aba", font_size=sp(12.5), color=SUAVE))
        nova.bind(on_release=lambda *_: self.nova_aba())
        grade.add_widget(nova)
        linhas = math.ceil(len(grade.children) / 2)
        grade.height = linhas * dp(96) + (linhas - 1) * dp(10)
        rol = ScrollView(size_hint_y=None, height=min(grade.height, dp(202)), do_scroll_x=False)
        rol.add_widget(grade)
        painel.add_widget(rol)

        itens = [
            ("estrela", "Favoritos", lambda: self.ir_interno("interno:favoritos"), False),
            ("relogio", "Historico", lambda: self.ir_interno("interno:historico"), False),
            ("codigo", "Ver codigo Teia", self.ver_codigo, False),
            ("lapis", "Criar meu site", self.app.em_breve, True),
            ("engrenagem", "Configuracoes", self.app.abrir_config, False),
        ]
        nav = BoxLayout(orientation="vertical", size_hint_y=None, height=len(itens) * dp(50),
                        spacing=dp(2))
        for icone, texto, acao, destaque in itens:
            nav.add_widget(self.item_menu(icone, texto, acao, destaque))
        painel.add_widget(nav)
        painel.add_widget(Widget())

        st = self.status_registro
        rod = BoxLayout(size_hint_y=None, height=dp(64), padding=[dp(16), dp(10)], spacing=dp(12))
        fundo(rod, CARTAO, dp(14), borda=LINHA)
        bolinha = Widget(size_hint=(None, None), size=(dp(10), dp(10)), pos_hint={"center_y": .5})
        with bolinha.canvas:
            Color(*(VERDE if st else (VERMELHO if st is False else SUAVE)))
            el = Ellipse(size=(dp(10), dp(10)))
        bolinha.bind(pos=lambda w, v: setattr(el, "pos", v))
        rod.add_widget(bolinha)
        reg = ler_config().get("registro", {})
        tx = BoxLayout(orientation="vertical")
        tx.add_widget(Esq(text={True: "Registro conectado", False: "Registro fora do ar",
                                None: "Testando registro..."}[st], bold=True, font_size=sp(14),
                          valign="bottom"))
        tx.add_widget(Esq(text=f"{reg.get('host', '-')}:{reg.get('porta', '-')}", font_name=MONO,
                          font_size=sp(12), color=SUAVE, valign="top"))
        rod.add_widget(tx)
        painel.add_widget(rod)

        self.menu.add_widget(painel)
        self.area.add_widget(self.menu)
        painel.x = Window.width
        Animation(x=Window.width - largura, d=0.18, t="out_quad").start(painel)

    def cartao_aba(self, i, a):
        atual = i == self.atual
        c = type("CartaoAba", (ButtonBehavior, FloatLayout), {})()
        fundo(c, hexa("#000000") if a.tipo == "pagina" else FUNDO, dp(14),
              borda=VERDE if atual else LINHA2)
        tit = Label(text=a.titulo, bold=True, font_size=sp(12),
                    font_name=MONO if a.tipo == "pagina" else "Roboto",
                    color=hexa("#39d3d3") if a.tipo == "pagina" else TEXTO, halign="left",
                    valign="top", shorten=True, size_hint=(None, None),
                    pos_hint={"x": 0.07, "top": 0.92})
        sub = Label(text=dominio_de(a.url) or "Inicio", font_size=sp(11), color=SUAVE,
                    font_name=MONO, halign="left", valign="bottom", size_hint=(None, None),
                    pos_hint={"x": 0.07, "y": 0.08})
        for lb in (tit, sub):
            c.bind(width=lambda w, v, lb=lb: setattr(lb, "text_size", (v * 0.72, dp(20))))
            c.bind(width=lambda w, v, lb=lb: setattr(lb, "size", (v * 0.72, dp(20))))
            c.add_widget(lb)
        x = BotaoIcone("fechar", lambda: self.fechar_aba(i), SUAVE, pos_hint={"right": 1, "top": 1})
        x.size = (dp(36), dp(36))
        x.tam = dp(16)
        x.mudar()
        c.add_widget(x)
        c.bind(on_release=lambda *_: self.trocar_aba(i))
        return c

    def item_menu(self, icone, texto, acao, destaque):
        b = type("ItemMenu", (ButtonBehavior, BoxLayout), {})(padding=[dp(12), 0], spacing=dp(14))
        if destaque:
            fundo(b, VERDE_FUNDO, dp(12))
        rgba = VERDE if destaque else TEXTO
        b.add_widget(Icone(icone, VERDE if destaque else SUAVE, dp(20), size_hint=(None, 1),
                           width=dp(22)))
        b.add_widget(Esq(text=texto, font_size=sp(15), color=rgba))
        if destaque:
            b.add_widget(selo("EM BREVE", "relogio", FUNDO, VERDE))
        b.bind(on_release=lambda *_: acao())
        return b

    def fechar_menu(self):
        if self.menu is not None:
            self.area.remove_widget(self.menu)
            self.menu = None
            return True
        return False

    def ir_interno(self, url):
        self.fechar_menu()
        self.abrir(url)

    def ver_codigo(self):
        a = self.aba
        self.fechar_menu()
        self._fonte_para_ver = a.fonte if a.tipo == "pagina" else ""
        self.abrir("interno:codigo")


# ---------- janelas ----------

class Janela(Popup):
    def __init__(self, titulo, conteudo, **kw):
        super().__init__(title=titulo, content=conteudo, separator_color=VERDE,
                         title_color=TEXTO, title_size=sp(17), background="",
                         background_color=CARTAO, **kw)


class Configuracao(Janela):
    """Liga o app a um registro .inf e guarda a impressao digital dele."""

    def __init__(self, app, **kw):
        reg = ler_config().get("registro", {})
        caixa = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(14))
        caixa.add_widget(Texto(text="Endereco do registro .inf. No mesmo aparelho do Termux, "
                                    "use 127.0.0.1.", font_size=sp(14), color=SUAVE))
        self.host = campo("127.0.0.1")
        self.host.text = reg.get("host", "127.0.0.1")
        self.porta = campo(str(PORTA_REGISTRO))
        self.porta.text = str(reg.get("porta", PORTA_REGISTRO))
        self.porta.input_filter = "int"
        for c in (self.host, self.porta):
            c.size_hint_y = None
            c.height = dp(46)
            c.padding = [dp(14), dp(12)]
            fundo(c, CAMPO, dp(12), borda=LINHA2)
            caixa.add_widget(c)
        self.info = Texto(text="", font_size=sp(13), font_name=MONO, color=SUAVE)
        linha = BoxLayout(size_hint_y=None, height=dp(48))
        self.botao = Pilula("Conectar", self.conectar, VERDE, FUNDO)
        linha.add_widget(self.botao)
        linha.add_widget(Widget())
        caixa.add_widget(linha)
        caixa.add_widget(self.info)
        caixa.add_widget(Widget())
        super().__init__("Registro .inf", caixa, size_hint=(None, None),
                         size=(min(dp(560), Window.width * 0.92), dp(440)),
                         auto_dismiss=bool(reg), **kw)
        self.app = app
        self.digital = None

    def conectar(self):
        if self.digital:  # segundo toque = confirmar
            cfg = ler_config()
            cfg["registro"] = {"host": self.host.text.strip(), "porta": int(self.porta.text),
                               "digital": self.digital}
            salvar_config(cfg)
            self.dismiss()
            nav = self.app.nav
            nav.status_registro = None
            nav.testar_registro()
            nav.abrir(INICIO, novo=False)
            return
        host, porta = self.host.text.strip(), self.porta.text or str(PORTA_REGISTRO)
        self.info.text = "Conectando..."

        def tentar():
            try:
                _, _, digital = trocar(host, int(porta), "LOOKUP teste.inf")
            except Exception as e:
                msg = f"Nao consegui: {e}"
                Clock.schedule_once(lambda dt: setattr(self.info, "text", msg))
                return

            def ok(dt):
                self.digital = digital
                self.info.text = ("Impressao digital do registro:\n" + digital +
                                  "\n\nConfira se e igual a da tela do registro no Termux.")
                self.botao.children[0].children[0].text = "Confirmar: e igual"
            Clock.schedule_once(ok)

        threading.Thread(target=tentar, daemon=True).start()


class InfinitumApp(App):
    title = "Infinitum"

    def build(self):
        pasta = self.user_data_dir  # config na pasta privada do app
        inf_common.PASTA_CONFIG = type(inf_common.PASTA_CONFIG)(pasta)
        inf_common.ARQUIVO_CONFIG = inf_common.PASTA_CONFIG / "config.json"
        Window.clearcolor = FUNDO
        Window.bind(on_keyboard=self.tecla)
        self.nav = Navegador(self)
        return self.nav

    def on_start(self):
        self.nav.desenhar()
        if not ler_config().get("registro"):
            self.abrir_config()

    def abrir_config(self):
        self.nav.fechar_menu()
        Configuracao(self).open()

    def em_breve(self):
        caixa = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(14))
        caixa.add_widget(Texto(text="O editor de sites em Teia chega numa proxima versao. "
                                    "Por enquanto, crie seu site no Termux, dentro da pasta sites.",
                               font_size=sp(15), color=TEXTO))
        j = Janela("Criar meu site", caixa, size_hint=(None, None),
                   size=(min(dp(480), Window.width * 0.9), dp(200)))
        j.open()

    def adicionar_atalho(self):
        caixa = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(12))
        entrada = campo("meusite.inf")
        entrada.size_hint_y = None
        entrada.height = dp(46)
        entrada.padding = [dp(14), dp(12)]
        fundo(entrada, CAMPO, dp(12), borda=LINHA2)
        caixa.add_widget(entrada)
        j = Janela("Adicionar atalho", caixa, size_hint=(None, None),
                   size=(min(dp(480), Window.width * 0.9), dp(220)))

        def salvar():
            if entrada.text.strip():
                url = normalizar(entrada.text, None)
                cfg = ler_config()
                favs = [f for f in cfg.get("favoritos", []) if f["url"] != url]
                favs.append({"url": url, "titulo": dominio_de(url) or url})
                cfg["favoritos"] = favs
                salvar_config(cfg)
            j.dismiss()
            self.nav.desenhar()
        linha = BoxLayout(size_hint_y=None, height=dp(48))
        linha.add_widget(Pilula("Adicionar", salvar, VERDE, FUNDO))
        linha.add_widget(Widget())
        caixa.add_widget(linha)
        j.open()

    def tecla(self, janela, codigo, *args):
        if codigo == 27:  # botao voltar do Android
            if self.nav.fechar_menu():
                return True
            if self.nav.voltar():
                return True
            return False
        return False


if __name__ == "__main__":
    InfinitumApp().run()
