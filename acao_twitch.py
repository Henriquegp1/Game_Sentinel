# acao_twitch.py
#
# Ação executada quando um evento de perfil é detectado.
#
# Em vez de enviar o alarme ao celular, o evento pode executar uma
# sequência na tela: clicar num ponto fixo, digitar uma mensagem e
# pressionar Enter. A ação é um dado do evento (perfis.py), então usa a
# calibração, o limiar de confiança e a ativação do próprio perfil.
#
# Clique, teclado e leitura do cursor usam a API do Windows via ctypes,
# sem dependências extras. Nenhuma chamada muda o modo DPI do processo:
# cursor, clique e captura do mss usam sempre a mesma escala.

import ctypes
import logging
import os
import time

logger = logging.getLogger("game_sentinel.acao")

ESPERA_APOS_CLIQUE = 0.25
ESPERA_ANTES_ENTER = 0.10
MARGEM_REARME = 0.05


# ----------------------------------------------------------------------
# Dados da ação
# ----------------------------------------------------------------------

def acao_ativa(acao) -> bool:
    """Um evento executa ação só se ela estiver ligada e completa."""
    return (
        isinstance(acao, dict)
        and bool(acao.get("ativa"))
        and acao.get("clique") is not None
        and bool((acao.get("texto") or "").strip())
    )


def montar_passos(clique, texto: str) -> list:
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
# Controle do disparo
# ----------------------------------------------------------------------

class ControleAcao:
    """Decide quando executar a ação de um evento.

    Rearme: depois de um disparo, só executa de novo quando a confiança
    cai abaixo de (limiar - 0,05), ou seja, quando a imagem sai da tela.
    Uma imagem que fica parada não gera envios repetidos. Não há
    intervalo de tempo.
    """

    def __init__(self, acao: dict, threshold: float, executor=None, on_resultado=None):
        self._passos = montar_passos(acao["clique"], acao["texto"])
        self._limite_rearme = float(threshold) - MARGEM_REARME
        self._executor = executor or executar_passos
        self._on_resultado = on_resultado
        self._armado = True

    @property
    def armado(self) -> bool:
        return self._armado

    def ao_detectar(self) -> bool:
        """Chamado quando o evento é detectado. Retorna True se executou."""
        if not self._armado:
            return False
        self._armado = False
        try:
            self._executor(self._passos)
            sucesso = True
        except Exception:
            logger.exception("Falha ao executar a ação do evento")
            sucesso = False
        if self._on_resultado is not None:
            try:
                self._on_resultado(sucesso)
            except Exception:
                logger.exception("Callback da ação falhou")
        return True

    def ao_medir(self, confianca: float) -> None:
        """Alimentado a cada leitura de confiança, para o rearme."""
        if confianca < self._limite_rearme:
            self._armado = True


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
        raise RuntimeError("A ação só funciona no Windows")
    return ctypes.windll.user32


def posicao_cursor() -> tuple:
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
