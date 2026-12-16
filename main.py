"""Infinitum: o navegador da Infinitum Network para Android (v2).

Feito com Kivy. Usa o mesmo nucleo do navegador de terminal (inf_core.py).
"""

import io
import os
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import colormap, get_color_from_hex

import inf_common
from inf_common import PORTA_REGISTRO, ler_config, salvar_config, trocar
from inf_core import INICIO, FalhaPagina, analisar, baixar, ler_estilo, normalizar

FONTES_KIVY = os.path.join(os.path.dirname(__import__("kivy").__file__), "data", "fonts")
FONTE = {
    "sans": "Roboto",
    "mono": os.path.join(FONTES_KIVY, "RobotoMono-Regular.ttf"),
    "serif": next((f for f in ("/system/fonts/NotoSerif-Regular.ttf",
                               "/system/fonts/DroidSerif-Regular.ttf") if os.path.exists(f)),
                  "Roboto"),
}
ICONES = os.path.join(FONTES_KIVY, "DejaVuSans.ttf")  # tem as setas e o simbolo de engrenagem

PADRAO = {"background": "#0d1117", "text": "#e6edf3", "link": "#58a6ff",
          "heading": "#7ee787", "font": "sans", "size": "16", "width": "80", "align": "left"}
TIPOS_IMAGEM = {"png", "jpg", "gif", "webp"}

BARRA = get_color_from_hex("#161b22")
CINZA = get_color_from_hex("#8b949e")


def cor(valor, padrao):
    valor = (valor or "").strip().lower()
    try:
        if valor.startswith("#"):
            return get_color_from_hex(valor)
        if valor in colormap:
            return list(colormap[valor])
    except Exception:
        pass
    return get_color_from_hex(padrao)


def com_fundo(widget, rgba):
    with widget.canvas.before:
        Color(*rgba)
        r = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda w, v: setattr(r, "pos", v), size=lambda w, v: setattr(r, "size", v))


class Texto(Label):
    """Label que quebra linha e cresce para caber o texto."""

    def __init__(self, **kw):
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "top")
        kw.setdefault("markup", False)  # texto da pagina nunca vira comando
        super().__init__(size_hint_y=None, **kw)
        self.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                  texture_size=lambda w, v: setattr(w, "height", v[1]))


class Toque(ButtonBehavior, Texto):
    pass


class Navegador(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", **kw)
        self.app = app
        self.url_atual = None
        self.historico = []
        self.carga = 0  # descarta respostas de paginas antigas

        topo = BoxLayout(size_hint_y=None, height=dp(52), padding=dp(4), spacing=dp(4))
        com_fundo(topo, BARRA)
        for texto, acao in (("←", self.voltar), ("↻", self.recarregar)):
            b = Button(text=texto, font_name=ICONES, font_size=sp(22),
                       size_hint_x=None, width=dp(48))
            b.bind(on_release=lambda *_, f=acao: f())
            topo.add_widget(b)
        self.endereco = TextInput(multiline=False, hint_text="inf://", font_size=sp(16),
                                  padding=[dp(10), dp(12)])
        self.endereco.bind(on_text_validate=lambda w: self.navegar(w.text, base=None))
        topo.add_widget(self.endereco)
        b = Button(text="⚙", font_name=ICONES, font_size=sp(22),
                   size_hint_x=None, width=dp(48))
        b.bind(on_release=lambda *_: self.app.abrir_config())
        topo.add_widget(b)
        self.add_widget(topo)

        self.rolagem = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.coluna = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.coluna.bind(minimum_height=self.coluna.setter("height"))
        self.rolagem.add_widget(self.coluna)
        self.rolagem.bind(width=lambda *_: self.ajustar_largura())
        area = BoxLayout()  # o fundo da pagina fica aqui, atras da rolagem
        with area.canvas.before:
            self.cor_fundo = Color(*get_color_from_hex(PADRAO["background"]))
            fundo = Rectangle(pos=area.pos, size=area.size)
        area.bind(pos=lambda w, v: setattr(fundo, "pos", v),
                  size=lambda w, v: setattr(fundo, "size", v))
        area.add_widget(self.rolagem)
        self.add_widget(area)
        self.max_largura = dp(600)

        self.barra = Texto(text="", font_size=sp(12), color=CINZA,
                           padding=[dp(8), dp(4)], shorten=True)
        self.barra.text_size = (None, None)
        self.barra.height = dp(24)
        com_fundo(self.barra, BARRA)
        self.add_widget(self.barra)

    # --- navegacao ---

    def navegar(self, alvo, base="atual"):
        if not alvo.strip():
            return
        url = normalizar(alvo, self.url_atual if base == "atual" else base)
        self.carregar(url, True)

    def voltar(self):
        if self.historico:
            self.carregar(self.historico.pop(), False)
            return True
        return False

    def recarregar(self):
        if self.url_atual:
            self.carregar(self.url_atual, False)

    def status(self, texto):
        self.barra.text = texto

    def carregar(self, url, novo):
        self.carga += 1
        numero = self.carga
        self.status(f"Carregando {url} ...")
        threading.Thread(target=self._carregar, args=(url, novo, numero), daemon=True).start()

    def _carregar(self, url, novo, numero):
        cache = {}
        try:
            tipo, corpo, final = baixar(url, cache)
            if tipo in TIPOS_IMAGEM:
                blocos, meta = [("img_bytes", (corpo, tipo))], {"title": final}
                estilo = {}
            elif tipo not in ("teia", "txt"):
                raise FalhaPagina("Tipo ainda nao suportado",
                                  f"O app ainda nao abre arquivos do tipo {tipo}.")
            else:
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
                        pass
                estilo.update(meta["style"])
            Clock.schedule_once(lambda dt: self.mostrar(numero, final, meta.get("title"),
                                                        blocos, estilo, novo, cache))
        except FalhaPagina as f:
            estilo = {"background": "#3d0a0a", "heading": "#ff7b72"} if f.perigo else {}
            blocos = [("h1", f.titulo), ("p", f.texto)]
            if f.perigo:
                blocos.append(("aviso", "Por seguranca, esta pagina foi bloqueada."))
            titulo = f.titulo  # o Python apaga `f` no fim do except
            Clock.schedule_once(lambda dt: self.mostrar(numero, url, titulo, blocos,
                                                        estilo, novo, {}))

    # --- desenho ---

    def ajustar_largura(self):
        sobra = max(dp(16), (self.rolagem.width - self.max_largura) / 2)
        self.coluna.padding = [sobra, dp(16), sobra, dp(32)]

    def mostrar(self, numero, url, titulo, blocos, estilo, novo, cache):
        if numero != self.carga:
            return
        if novo and self.url_atual and self.url_atual != url:
            self.historico.append(self.url_atual)
        self.url_atual = url
        self.endereco.text = url
        self.status(f"{titulo}  |  {url}" if titulo else url)

        e = dict(PADRAO)
        e.update({k: v for k, v in estilo.items() if v})
        fundo = cor(e["background"], PADRAO["background"])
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

        Window.clearcolor = fundo
        self.cor_fundo.rgba = fundo
        self.max_largura = colunas * sp(base) * 0.6
        self.ajustar_largura()
        self.coluna.clear_widgets()

        def texto(t, tam=base, cor_=c_texto, **kw):
            kw.setdefault("halign", alinhar)
            return Texto(text=t, font_size=sp(tam), color=cor_, font_name=fonte, **kw)

        for tipo, dados in blocos:
            if tipo == "h1":
                w = texto(dados, base * 1.6, c_titulo, bold=True, padding=[0, dp(8), 0, 0])
            elif tipo == "h2":
                w = texto(dados, base * 1.3, c_titulo, bold=True, padding=[0, dp(6), 0, 0])
            elif tipo == "h3":
                w = texto(dados, base * 1.1, c_titulo, bold=True, italic=True)
            elif tipo == "link":
                alvo, rotulo = dados
                w = Toque(text="» " + rotulo, font_size=sp(base), color=c_link,
                          font_name=fonte, underline=True, halign=alinhar,
                          padding=[0, dp(6)])
                w.bind(on_release=lambda _, a=normalizar(alvo, url): self.navegar(a, base=None))
            elif tipo == "item":
                w = texto("• " + dados, padding=[dp(12), 0, 0, 0])
            elif tipo == "quote":
                w = texto(dados, italic=True, padding=[dp(14), 0, 0, 0])
                with w.canvas.before:
                    Color(*c_titulo[:3], 0.7)
                    barra = Rectangle(pos=w.pos, size=(dp(3), w.height))
                w.bind(pos=lambda w_, v, b=barra: setattr(b, "pos", v),
                       size=lambda w_, v, b=barra: setattr(b, "size", (dp(3), v[1])))
            elif tipo == "aviso":
                w = texto("! " + dados, bold=True, padding=[dp(10), dp(8)])
                com_fundo(w, get_color_from_hex("#9e6a0366"))
            elif tipo == "hr":
                w = Widget(size_hint_y=None, height=dp(1))
                com_fundo(w, (*c_texto[:3], 0.3))
            elif tipo == "pre":
                w = Texto(text=dados, font_size=sp(base * 0.9), color=c_texto,
                          font_name=FONTE["mono"], padding=[dp(10), dp(8)])
                com_fundo(w, (1, 1, 1, 0.06))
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
                w = texto(dados)
            self.coluna.add_widget(w)
        self.rolagem.scroll_y = 1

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
                    caixa.bind(minimum_height=caixa.setter("height"))
                    caixa.height = img.height + aviso.height
            Clock.schedule_once(pronto)

        threading.Thread(target=buscar, daemon=True).start()
        return caixa

    def colocar_textura(self, img, corpo, tipo):
        try:
            textura = CoreImage(io.BytesIO(corpo), ext=tipo).texture
        except Exception:
            return False
        img.texture = textura
        largura = min(self.max_largura, self.rolagem.width - dp(32))
        if textura.width:
            img.height = min(dp(480), largura * textura.height / textura.width)
        return True


class Configuracao(Popup):
    """Liga o app a um registro .inf e guarda a impressao digital dele."""

    def __init__(self, app, **kw):
        reg = ler_config().get("registro", {})
        caixa = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        caixa.add_widget(Texto(text="Endereco do registro .inf. No mesmo aparelho do Termux, "
                                    "use 127.0.0.1.", font_size=sp(14)))
        self.host = TextInput(text=reg.get("host", "127.0.0.1"), multiline=False,
                              size_hint_y=None, height=dp(44))
        self.porta = TextInput(text=str(reg.get("porta", PORTA_REGISTRO)), multiline=False,
                               input_filter="int", size_hint_y=None, height=dp(44))
        self.info = Texto(text="", font_size=sp(13))
        self.botao = Button(text="Conectar", size_hint_y=None, height=dp(48))
        self.botao.bind(on_release=lambda *_: self.conectar())
        for w in (self.host, self.porta, self.botao, self.info):
            caixa.add_widget(w)
        caixa.add_widget(Widget())
        super().__init__(title="Registro .inf", content=caixa, size_hint=(0.92, None), height=dp(420),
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
            self.app.nav.navegar(INICIO, base=None)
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
                self.botao.text = "Confirmar: e igual"
            Clock.schedule_once(ok)

        threading.Thread(target=tentar, daemon=True).start()


class InfinitumApp(App):
    title = "Infinitum"

    def build(self):
        # config guardada na pasta privada do app
        pasta = self.user_data_dir
        inf_common.PASTA_CONFIG = type(inf_common.PASTA_CONFIG)(pasta)
        inf_common.ARQUIVO_CONFIG = inf_common.PASTA_CONFIG / "config.json"
        Window.clearcolor = get_color_from_hex(PADRAO["background"])
        Window.bind(on_keyboard=self.tecla)
        self.nav = Navegador(self)
        return self.nav

    def on_start(self):
        if ler_config().get("registro"):
            self.nav.navegar(INICIO, base=None)
        else:
            self.nav.status("Configure o registro .inf para comecar.")
            self.abrir_config()

    def abrir_config(self):
        Configuracao(self).open()

    def tecla(self, janela, codigo, *args):
        if codigo == 27:  # botao voltar do Android
            return self.nav.voltar()
        return False


if __name__ == "__main__":
    InfinitumApp().run()
