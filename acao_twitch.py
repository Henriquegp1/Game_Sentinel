# acao_twitch.py
#
# Ação automática na tela, independente de jogos e de perfis.
#
# Fluxo: um vigia observa uma área da tela. Quando a imagem marcada
# (ex.: um baú) aparece, o app clica num ponto fixo, digita um texto e
# pressiona Enter. O disparo só se rearma depois que a imagem sai da
# tela, então uma imagem que fica parada não gera envios em série.
#
# As partes puras (config, geometria, montagem dos passos) rodam em
# qualquer sistema e são testadas. Clique, teclado e leitura do cursor
# usam a API do Windows via ctypes, sem dependências extras.

import ctypes
import json
import logging
import os
import time

import config

logger = logging.getLogger("game_sentinel.twitch")

NOME_CONFIG = "twitch_acao.json"
NOME_TEMPLATE = "twitch_bau.png"
MARGEM_BUSCA_PX = 150
INTERVALO_VARREDURA = 0.3
COOLDOWN_APOS_DISPARO = 3.0
THRESHOLD_PADRAO = 0.80
TEXTO_PADRAO = "!abrir"
ESPERA_APOS_CLIQUE = 0.25
ESPERA_ANTES_ENTER = 0.10


# ----------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------

def caminho_config() -> str:
    return os.path.join(config.diretorio_dados(), NOME_CONFIG)


def caminho_template() -> str:
    return os.path.join(config.diretorio_dados(), NOME_TEMPLATE)


def config_padrao() -> dict:
    return {
        "ativo": False,
        "regiao": None,
        "clique": None,
        "texto": TEXTO_PADRAO,
        "threshold": THRESHOLD_PADRAO,
    }


def carregar_config() -> dict:
    """Lê a configuração salva. Arquivo ausente ou inválido vira o padrão."""
    dados = config_padrao()
    try:
        with open(caminho_config(), encoding="utf-8") as arquivo:
            lidos = json.load(arquivo)
        if isinstance(lidos, dict):
            dados.update({k: v for k, v in lidos.items() if k in dados})
    except (OSError, ValueError):
        pass
    return dados


def salvar_config(dados: dict) -> None:
    config.salvar_json_atomico(caminho_config(), dados)


def configuracao_completa(dados: dict, template: str | None = None) -> bool:
    """Pronta para ligar: área, ponto de clique, texto e imagem do baú."""
    caminho = template if template is not None else caminho_template()
    return (
        dados.get("regiao") is not None
        and dados.get("clique") is not None
        and bool((dados.get("texto") or "").strip())
        and os.path.exists(caminho)
    )


# ----------------------------------------------------------------------
# Geometria
# ----------------------------------------------------------------------

def retangulo_de_cantos(p1: tuple, p2: tuple) -> dict:
    """Converte dois cantos (em qualquer ordem) num retângulo mss."""
    (x1, y1), (x2, y2) = p1, p2
    return {
        "left": int(min(x1, x2)),
        "top": int(min(y1, y2)),
        "width": int(max(1, abs(x2 - x1))),
        "height": int(max(1, abs(y2 - y1))),
    }


def regiao_de_busca(bau: dict, margem: int = MARGEM_BUSCA_PX) -> dict:
    """Área onde o vigia procura a imagem: o próprio baú com uma margem.

    A margem permite que o baú esteja um pouco deslocado do lugar
    marcado. Sem ela, o template não teria onde deslizar.
    """
    return {
        "left": max(0, bau["left"] - margem),
        "top": max(0, bau["top"] - margem),
        "width": bau["width"] + 2 * margem,
        "height": bau["height"] + 2 * margem,
    }


# ----------------------------------------------------------------------
# Montagem dos passos (puro, testável)
# ----------------------------------------------------------------------

def montar_passos(clique: tuple | None, texto: str) -> list:
    """Sequência: clicar no campo, esperar, digitar, esperar, Enter."""
    if clique is None:
        raise ValueError("Ponto de clique não marcado")
    if not (texto or "").strip():
        raise ValueError("Texto da mensagem está vazio")
    x, y = clique
    return [
        ("clicar", int(x), int(y)),
        ("esperar", ESPERA_APOS_CLIQUE),
        ("digitar", texto),
        ("esperar", ESPERA_ANTES_ENTER),
        ("enter",),
    ]


# ----------------------------------------------------------------------
# Windows: cursor, clique, teclado (ctypes, sem dependências)
#
# Tipos de largura fixa (int32/uint32/uint16) em vez de long/ulong, porque
# no Windows long tem 4 bytes e em Linux de 64 bits tem 8. O layout da
# struct INPUT precisa bater com a Win32: 40 bytes em x64.
# ----------------------------------------------------------------------

class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUT_UNION)]


_INPUT_MOUSE = 0
_INPUT_KEYBOARD = 1
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004
_VK_RETURN = 0x0D


def _user32():
    if os.name != "nt":
        raise RuntimeError("A ação automática só funciona no Windows")
    return ctypes.windll.user32


def ativar_dpi_awareness() -> None:
    """Coordenadas do mss e do mouse só batem se o processo for DPI-aware.

    Sem isso, em telas com escala de 125% ou 150% o clique cai deslocado.
    """
    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


def posicao_cursor() -> tuple:
    ativar_dpi_awareness()
    ponto = _POINT()
    _user32().GetCursorPos(ctypes.byref(ponto))
    return (ponto.x, ponto.y)


def _enviar(entradas: list) -> None:
    arranjo = (_INPUT * len(entradas))(*entradas)
    _user32().SendInput(len(entradas), arranjo, ctypes.sizeof(_INPUT))


def _entrada_mouse(flags: int) -> _INPUT:
    entrada = _INPUT()
    entrada.type = _INPUT_MOUSE
    entrada.u.mi = _MOUSEINPUT(0, 0, 0, flags, 0, 0)
    return entrada


def _entrada_tecla(vk: int = 0, scan: int = 0, flags: int = 0) -> _INPUT:
    entrada = _INPUT()
    entrada.type = _INPUT_KEYBOARD
    entrada.u.ki = _KEYBDINPUT(vk, scan, flags, 0, 0)
    return entrada


def clicar(x: int, y: int) -> None:
    ativar_dpi_awareness()
    _user32().SetCursorPos(int(x), int(y))
    _enviar([
        _entrada_mouse(_MOUSEEVENTF_LEFTDOWN),
        _entrada_mouse(_MOUSEEVENTF_LEFTUP),
    ])


def digitar(texto: str) -> None:
    """Digita caractere a caractere via Unicode, funciona com acentos."""
    dados = texto.encode("utf-16-le")
    entradas = []
    for i in range(0, len(dados), 2):
        unidade = int.from_bytes(dados[i:i + 2], "little")
        entradas.append(_entrada_tecla(scan=unidade, flags=_KEYEVENTF_UNICODE))
        entradas.append(_entrada_tecla(
            scan=unidade, flags=_KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP,
        ))
    if entradas:
        _enviar(entradas)


def apertar_enter() -> None:
    _enviar([
        _entrada_tecla(vk=_VK_RETURN),
        _entrada_tecla(vk=_VK_RETURN, flags=_KEYEVENTF_KEYUP),
    ])


def executar_passos(passos: list) -> None:
    for passo in passos:
        tipo = passo[0]
        if tipo == "clicar":
            clicar(passo[1], passo[2])
        elif tipo == "esperar":
            time.sleep(passo[1])
        elif tipo == "digitar":
            digitar(passo[1])
        elif tipo == "enter":
            apertar_enter()
        else:
            raise ValueError(f"Passo desconhecido: {tipo}")


def salvar_template_bau(bau: dict, caminho: str) -> None:
    """Captura o recorte do baú e grava como template PNG."""
    import cv2
    import mss
    import numpy as np

    ativar_dpi_awareness()
    with mss.MSS() as sct:
        frame = np.array(sct.grab(bau))
    bgr = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    if not cv2.imwrite(caminho, bgr):
        raise OSError(f"Não foi possível gravar a imagem em {caminho}")


# ----------------------------------------------------------------------
# Vigia
# ----------------------------------------------------------------------

class VigiaTwitch:
    """Observa a área do baú e executa a ação ao aparecer.

    Rearme: depois de um disparo, só dispara de novo quando a confiança
    cai abaixo do limite (o baú saiu da tela). Não há intervalo de tempo.
    """

    def __init__(self, cfg: dict, caminho_imagem: str, on_disparo=None):
        self._cfg = dict(cfg)
        self._caminho_imagem = caminho_imagem
        self._on_disparo = on_disparo
        self._monitor = None
        self._armado = True

    def iniciar(self) -> None:
        from monitor import MonitorPartida

        self._monitor = MonitorPartida(
            regiao=self._cfg["regiao"],
            template_path=self._caminho_imagem,
            threshold=float(self._cfg["threshold"]),
            intervalo=INTERVALO_VARREDURA,
            cooldown=COOLDOWN_APOS_DISPARO,
            on_match=self._ao_detectar,
            on_near_match=self._ao_medir_confianca,
        )
        self._monitor.start()

    def parar(self) -> None:
        if self._monitor is not None:
            self._monitor.parar()
            self._monitor = None

    @property
    def ativo(self) -> bool:
        return self._monitor is not None

    def _ao_medir_confianca(self, confianca: float) -> None:
        if confianca < self._cfg["threshold"] - 0.05:
            self._armado = True

    def _ao_detectar(self) -> None:
        if not self._armado:
            return
        self._armado = False
        try:
            passos = montar_passos(self._cfg["clique"], self._cfg["texto"])
            logger.info("Ação Twitch: imagem detectada, executando")
            executar_passos(passos)
            self._avisar(True)
        except Exception:
            logger.exception("Falha ao executar a ação Twitch")
            self._avisar(False)

    def _avisar(self, sucesso: bool) -> None:
        if self._on_disparo is not None:
            try:
                self._on_disparo(sucesso)
            except Exception:
                logger.exception("Callback da ação Twitch falhou")
