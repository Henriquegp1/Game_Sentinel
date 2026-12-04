# rolagem.py
#
# Áreas roláveis nativas (tk.Canvas) para as telas do app.
#
# A CustomTkinter tem uma área rolável própria. Ela redesenha os cards
# arredondados a cada passo, e com a roda do mouse isso aparece como rasgo
# na tela. Aqui a rolagem é do tk.Canvas, com passo moderado, e a roda do
# mouse passa por um único despachante que rola só a área sob o ponteiro.

import tkinter as tk

PASSO_POR_ENTALHE = 2      # unidades de 20 px (yscrollincrement)
PASSO_DE_RODA_WINDOWS = 120

_canvas_por_interior = {}
_instalado = False


def area_rolavel(master, bg, height=None, **pack_kw):
    """Cria uma área rolável e a empacota. Retorna o frame interno,
    onde os widgets devem ser colocados."""
    externo = tk.Frame(master, bg=bg)
    if height is not None:
        externo.configure(height=height)
        externo.pack_propagate(False)

    canvas = tk.Canvas(
        externo, bg=bg, highlightthickness=0, bd=0, yscrollincrement=20,
    )
    barra = tk.Scrollbar(externo, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=barra.set)

    interior = tk.Frame(canvas, bg=bg)
    janela = canvas.create_window((0, 0), window=interior, anchor="nw")

    barra.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    interior.bind(
        "<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    canvas.bind(
        "<Configure>",
        lambda e: canvas.itemconfigure(janela, width=e.width),
    )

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
