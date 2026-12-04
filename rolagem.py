# rolagem.py
#
# Áreas roláveis nativas (tk.Canvas) para as telas do app.
#
# A CustomTkinter redesenha os cards arredondados a cada passo da rolagem, e
# isso aparece como rasgo na tela. Aqui a rolagem é do tk.Canvas, com passo
# moderado e um único despachante de roda do mouse. A barra de rolagem é
# desenhada pelo próprio app: fina, cinza, fixa na borda direita da área.

import tkinter as tk

import theme

PASSO_POR_ENTALHE = 2      # unidades de 20 px (yscrollincrement)
PASSO_DE_RODA_WINDOWS = 120
LARGURA_BARRA = 6
MARGEM_BARRA = 3

_canvas_por_interior = {}
_instalado = False


class _BarraRolagem(tk.Canvas):
    """Barra fina e cinza, sobreposta à borda direita da área rolável."""

    def __init__(self, master, bg, canvas_alvo):
        super().__init__(
            master, width=LARGURA_BARRA + 2 * MARGEM_BARRA, bg=bg,
            highlightthickness=0, bd=0,
        )
        self._alvo = canvas_alvo
        self._posicao = (0.0, 1.0)
        self._cor = theme.BORDER_CARD
        self._cor_atual = self._cor
        self._arrastando = False
        self.bind("<Configure>", lambda e: self._desenhar())
        self.bind("<Enter>", lambda e: self._pintar(theme.GRAY_BTN_HOVER))
        self.bind("<Leave>", lambda e: self._pintar(self._cor))
        self.bind("<ButtonPress-1>", self._apertar)
        self.bind("<B1-Motion>", self._arrastar)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_arrastando", False))

    def definir(self, primeiro, ultimo):
        """Chamado pelo canvas (yscrollcommand) quando a posição muda."""
        self._posicao = (float(primeiro), float(ultimo))
        self._desenhar()

    def _pintar(self, cor):
        self._cor_atual = cor
        self._desenhar()

    def _desenhar(self):
        self.delete("all")
        primeiro, ultimo = self._posicao
        if primeiro <= 0.0 and ultimo >= 1.0:
            return  # conteúdo cabe na área: sem barra
        altura = max(1, self.winfo_height())
        largura = max(1, self.winfo_width())
        y0 = primeiro * altura + MARGEM_BARRA
        y1 = ultimo * altura - MARGEM_BARRA
        if y1 - y0 < 28:
            y1 = y0 + 28
        x = largura / 2
        self.create_line(
            x, y0, x, y1, width=LARGURA_BARRA, capstyle="round", fill=self._cor_atual,
        )

    def _apertar(self, event):
        self._arrastando = True
        self._mover(event)

    def _arrastar(self, event):
        if self._arrastando:
            self._mover(event)

    def _mover(self, event):
        altura = max(1, self.winfo_height())
        fracao = min(1.0, max(0.0, event.y / altura))
        tamanho = self._posicao[1] - self._posicao[0]
        destino = min(max(0.0, fracao - tamanho / 2), max(0.0, 1.0 - tamanho))
        self._alvo.yview_moveto(destino)


def area_rolavel(master, bg, height=None, padx=0, **pack_kw):
    """Cria uma área rolável e a empacota. Retorna o frame interno,
    onde os widgets devem ser colocados.

    padx é aplicado ao conteúdo, não à área, para que a barra fique
    encostada na borda da janela.
    """
    externo = tk.Frame(master, bg=bg)
    if height is not None:
        externo.configure(height=height)
        externo.pack_propagate(False)

    canvas = tk.Canvas(
        externo, bg=bg, highlightthickness=0, bd=0, yscrollincrement=20,
    )
    canvas.pack(side="left", fill="both", expand=True)

    interior = tk.Frame(canvas, bg=bg)
    janela = canvas.create_window((padx, 0), window=interior, anchor="nw")

    barra = _BarraRolagem(externo, bg, canvas)
    barra.place(relx=1.0, rely=0.0, relheight=1.0, anchor="ne")
    canvas.configure(yscrollcommand=barra.definir)

    def atualizar(_=None):
        # Altura da região rolável = altura do conteúdo, nunca menor que a janela.
        # Assim o canvas não rola além do conteúdo, e a barra reflete a posição real.
        largura = max(1, canvas.winfo_width())
        altura = max(interior.winfo_reqheight(), canvas.winfo_height(), 1)
        canvas.itemconfigure(janela, width=max(1, largura - 2 * padx))
        canvas.configure(scrollregion=(0, 0, largura, altura))
        primeiro, ultimo = canvas.yview()
        if primeiro < 0.0:
            canvas.yview_moveto(0.0)
        barra.definir(*canvas.yview())

    interior.bind("<Configure>", atualizar)
    canvas.bind("<Configure>", atualizar)

    externo.pack(**pack_kw)
    interior._externo = externo
    _canvas_por_interior[interior] = canvas
    return interior


def instalar(raiz) -> None:
    """Liga a roda do mouse uma única vez para o app inteiro."""
    global _instalado
    if _instalado:
        return
    raiz.bind_all("<MouseWheel>", lambda e: _roda(raiz, e))
    raiz.bind_all("<Button-4>", lambda e: _roda(raiz, e, sentido=-1))
    raiz.bind_all("<Button-5>", lambda e: _roda(raiz, e, sentido=1))
    _instalado = True


def _roda(raiz, event, sentido=None):
    if sentido is None:
        delta = getattr(event, "delta", 0)
        if not delta:
            return None
        sentido = -1 if delta > 0 else 1
    canvas = _canvas_sob_ponteiro(raiz, event)
    if canvas is None:
        return None
    canvas.yview_scroll(sentido * PASSO_POR_ENTALHE, "units")
    return "break"


def _canvas_sob_ponteiro(raiz, event):
    """Sobe a partir do widget sob o ponteiro até achar uma área rolável."""
    try:
        widget = raiz.winfo_containing(event.x_root, event.y_root)
    except (tk.TclError, KeyError):
        return None
    while widget is not None:
        if widget in _canvas_por_interior:
            return _canvas_por_interior[widget]
        widget = getattr(widget, "master", None)
    return None
