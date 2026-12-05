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
import re
import threading
import time

logger = logging.getLogger("game_sentinel.acao")

ESPERA_APOS_CLIQUE = 0.25
ESPERA_ANTES_ENTER = 0.10
MARGEM_REARME = 0.05

# Leitura de código na tela (OCR).
TEMPO_LIMITE_LEITURA_PADRAO = 3.0
INTERVALO_LEITURA = 0.3

# Trava do envio: clique e digitação de um lote acontecem sem que outro
# evento intercale teclas ou cliques na mesma janela.
_TRAVA_ENTRADA = threading.Lock()


# ----------------------------------------------------------------------
# Dados da ação
# ----------------------------------------------------------------------

def normalizar_acao(acao):
    """Acerta a forma da ação. Aceita o formato antigo (um clique só)."""
    if acao is None:
        return None
    n = dict(acao)
    cliques = n.get("cliques")
    if cliques is None:
        antigo = n.get("clique")
        cliques = [antigo] if antigo is not None else []
    n["cliques"] = [[int(x), int(y)] for x, y in cliques]
    n.pop("clique", None)
    # Lista vazia com cliques ligados significa "usar os do primeiro evento".
    n.setdefault("usar_cliques", True)
    n.setdefault("usar_mensagem", True)
    n.setdefault("texto", "")
    n.setdefault("intervalo_loop", 1)
    n.setdefault("unidade_loop", "minutos")
    n.setdefault("repeticoes", 1)
    # Sem imagem, o evento começa sozinho quando a captura é iniciada.
    n.setdefault("usar_imagem", True)
    # Leitura de texto: a mensagem recebe o trecho lido da região marcada.
    n.setdefault("ler_texto", False)
    n.setdefault("regiao_texto", None)
    n.setdefault("posicao_leitura", 1)
    n.setdefault("tempo_limite_leitura_s", TEMPO_LIMITE_LEITURA_PADRAO)
    return n


def intervalo_loop_segundos(acao) -> int:
    """Intervalo do loop em segundos, a partir do valor e da unidade escolhidos."""
    n = normalizar_acao(acao)
    valor = max(1, int(n["intervalo_loop"]))
    return valor * 60 if n["unidade_loop"] == "minutos" else valor


def acao_ativa(acao) -> bool:
    """Um evento executa ação se estiver ligado e tiver algo a fazer.

    Periódica precisa de mensagem, porque é ela que se repete.
    """
    n = normalizar_acao(acao) if isinstance(acao, dict) else None
    if not n or not n.get("ativa"):
        return False
    tem_cliques = bool(n["usar_cliques"] and n["cliques"])
    tem_mensagem = bool(n["usar_mensagem"] and (n["texto"] or "").strip())
    if tipo_da_acao(n) == "periodica" and not tem_mensagem:
        return False  # periódica se repete na mensagem; loop pode repetir só cliques
    return tem_cliques or tem_mensagem


def montar_passos(clique, texto: str) -> list:
    """Sequência com um clique e uma mensagem (compatível com a versão anterior)."""
    return passos_clique(clique) + passos_mensagem(texto)


def passos_cliques(cliques) -> list:
    """Clica em cada ponto da lista, na ordem."""
    passos = []
    for x, y in cliques:
        passos.append(("clicar", int(x), int(y)))
        passos.append(("esperar", ESPERA_APOS_CLIQUE))
    return passos


def passos_clique(clique) -> list:
    """Só o clique no campo de mensagem."""
    if clique is None:
        raise ValueError("Ponto de clique não marcado")
    x, y = clique
    return [("clicar", int(x), int(y)), ("esperar", ESPERA_APOS_CLIQUE)]


def passos_mensagem(texto: str) -> list:
    """Digita a mensagem e pressiona Enter."""
    if not (texto or "").strip():
        raise ValueError("Texto da mensagem está vazio")
    return [("digitar", texto), ("esperar", ESPERA_ANTES_ENTER), ("enter",)]


def montar_mensagem(texto: str, leitura: str) -> str:
    """Põe o trecho lido na mensagem.

    Com {leitura} no texto, o trecho entra no lugar dele. Sem isso, o trecho
    vai depois do texto, separado por espaço: "!abrir" + "BDE" -> "!abrir BDE".
    """
    if "{leitura}" in texto:
        return texto.replace("{leitura}", leitura)
    return f"{texto.rstrip()} {leitura}"


# ----------------------------------------------------------------------
# Leitura de código na tela
#
# Regra: na dúvida, descarta. O código tem 3 ou 4 caracteres, só letras
# maiúsculas (A-Z) e números (0-9). Figuras e símbolos são ignorados. Qualquer
# outro texto que não seja código válido, ou que o OCR leia com pouca
# confiança, invalida a leitura inteira. Descartar só um trecho seria pior:
# os outros mudariam de posição e o código errado seria enviado.
# ----------------------------------------------------------------------

CODIGO_REGEX = re.compile(r"[A-Z0-9]{3,4}")
PONTUACAO_BORDA = " .,;:!?'\"()[]{}-_"
LIMIAR_CONFIANCA_LEITURA = 0.95
LIMIAR_CONFIANCA_CONFUSAO = 0.98

# Lista de atenção: caracteres que o OCR costuma trocar entre si em fontes de
# jogo. Código com qualquer um deles precisa de confiança maior
# (LIMIAR_CONFIANCA_CONFUSAO). Ao lado, as trocas mais prováveis.
CARACTERES_CONFUSOS = {
    "0": "O, D, Q",
    "O": "0, D, Q, C",
    "D": "0, O",
    "Q": "0, O",
    "1": "I, L, 7",
    "I": "1, L",
    "L": "1, I",
    "2": "Z",
    "Z": "2",
    "5": "S",
    "S": "5",
    "6": "G",
    "G": "6, C",
    "8": "B",
    "B": "8, R",
    "C": "G, O",
    "U": "V",
    "V": "U, Y",
    "M": "N, W",
    "N": "M, H",
    "H": "N",
    "E": "F",
    "F": "E",
    "R": "P, B",
    "P": "R",
    "W": "M, V",
}


def tem_caractere_confuso(codigo: str) -> bool:
    return any(c in CARACTERES_CONFUSOS for c in codigo)


def interpretar_leitura(itens, posicao: int):
    """Escolhe o código pedido entre os lidos, ou devolve None se houver dúvida.

    itens: lista de (texto, confiança), na ordem de leitura.
    Textos sem letra nem número (figuras, traços, ícones) são ignorados.
    Qualquer outro texto que não seja código válido, ou com confiança abaixo
    do limiar, invalida a leitura inteira.
    """
    if posicao == 0:
        raise ValueError("posicao_leitura não pode ser 0")
    codigos = []
    for texto, confianca in itens:
        limpo = (texto or "").strip(PONTUACAO_BORDA)
        if not any(c.isalnum() for c in limpo):
            continue  # figura ou símbolo
        if not CODIGO_REGEX.fullmatch(limpo):
            return None  # texto com cara de código que não é código válido
        minimo = (LIMIAR_CONFIANCA_CONFUSAO if tem_caractere_confuso(limpo)
                  else LIMIAR_CONFIANCA_LEITURA)
        if float(confianca) < minimo:
            return None  # dúvida: não adivinha
        codigos.append(limpo)
    indice = posicao - 1 if posicao > 0 else posicao
    try:
        return codigos[indice]
    except IndexError:
        return None



def ler_texto_na_tela(regiao, posicao, tempo_limite, parar,
                      ocr=None, capturar=None):
    """Lê a região até a leitura ser clara, ou até o tempo acabar.

    Tenta de novo a cada INTERVALO_LEITURA. Devolve None se o tempo acabar ou
    se a ação for cancelada.
    """
    ocr = ocr or _ocr_padrao
    capturar = capturar or _capturar_regiao
    prazo = time.monotonic() + max(0.0, float(tempo_limite))
    while True:
        leitura = interpretar_leitura(ocr(capturar(regiao)), posicao)
        if leitura:
            return leitura
        if time.monotonic() >= prazo or parar.wait(INTERVALO_LEITURA):
            return None


_ocr_engine = None
_TRAVA_OCR = threading.Lock()


def _ocr_padrao(imagem) -> list:
    """OCR com RapidOCR. Devolve (texto, confiança) na ordem de leitura."""
    global _ocr_engine
    with _TRAVA_OCR:
        if _ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
        resultado, _ = _ocr_engine(imagem)
    if not resultado:
        return []
    return _ordenar_leitura(resultado)


def _ordenar_leitura(resultado) -> list:
    """Põe os textos em ordem de leitura: linha de cima para baixo, esquerda para direita.

    Textos cujo centro vertical cai dentro de metade da altura de uma linha
    entram nessa linha.
    """
    itens = []
    for caixa, texto, confianca in resultado:
        ys = [p[1] for p in caixa]
        xs = [p[0] for p in caixa]
        itens.append((sum(ys) / len(ys), min(xs), max(ys) - min(ys), texto, float(confianca)))
    linhas = []
    for y, x, altura, texto, confianca in sorted(itens):
        if linhas and abs(y - linhas[-1]["y"]) < linhas[-1]["altura"] / 2:
            linhas[-1]["itens"].append((x, texto, confianca))
        else:
            linhas.append({"y": y, "altura": altura or 1, "itens": [(x, texto, confianca)]})
    return [(t, c) for linha in linhas for _, t, c in sorted(linha["itens"])]


def regioes_se_sobrepoem(a: dict, b: dict) -> bool:
    return (
        a["left"] < b["left"] + b["width"] and b["left"] < a["left"] + a["width"]
        and a["top"] < b["top"] + b["height"] and b["top"] < a["top"] + a["height"]
    )


def verificar_conflitos(acoes: dict) -> list:
    """Avisos de conflito entre eventos que leem a tela. Lista vazia = sem conflito.

    acoes: nome do evento -> ação. Só eventos ativos com leitura de texto entram.
    Regiões sobrepostas leriam o mesmo código e o enviariam duas vezes.
    """
    lidas = []
    for nome, acao in acoes.items():
        if not acao_ativa(acao):
            continue
        n = normalizar_acao(acao)
        if n["ler_texto"] and n["regiao_texto"]:
            lidas.append((nome, n["regiao_texto"]))
    avisos = []
    for i, (nome_a, regiao_a) in enumerate(lidas):
        for nome_b, regiao_b in lidas[i + 1:]:
            if regioes_se_sobrepoem(regiao_a, regiao_b):
                avisos.append(
                    f"Os eventos '{nome_a}' e '{nome_b}' leem regiões sobrepostas: "
                    "o mesmo código seria enviado duas vezes."
                )
    return avisos


def _capturar_regiao(regiao):
    """Captura só a região marcada, com a mesma escala usada pelo clique."""
    import mss
    import numpy as np
    with mss.mss() as sct:
        captura = sct.grab({k: int(regiao[k]) for k in ("top", "left", "width", "height")})
    return np.array(captura)[:, :, :3]


def tipo_da_acao(acao: dict) -> str:
    return acao.get("tipo", "unica")


def envios_periodicos(duracao_s: int, intervalo_s: int) -> int:
    """Quantas mensagens: uma no início e uma a cada intervalo até a duração.

    Ex.: duração 90 e intervalo 30 dá envios em 0, 30, 60 e 90 segundos.
    """
    intervalo_s = max(1, int(intervalo_s))
    return max(0, int(duracao_s)) // intervalo_s + 1


# ----------------------------------------------------------------------
# Controle do disparo
# ----------------------------------------------------------------------

class ControleAcao:
    """Decide quando executar a ação de um evento.

    A sequência roda numa thread própria, para que as esperas não travem a
    captura. Ordem: espera antes do clique, clique, espera antes da mensagem,
    e então a mensagem (uma vez, ou repetida no modo periódico).

    Tipo "unica": envia a mensagem uma vez.
    Tipo "periodica": envia a mensagem a cada intervalo, durante a duração.

    Rearme: depois de um disparo, só dispara de novo quando a confiança
    cai abaixo de (limiar - 0,05), ou seja, quando a imagem sai da tela.
    Enquanto a sequência roda, novas detecções são ignoradas.
    """

    def __init__(self, acao: dict, threshold: float, executor=None, on_resultado=None,
                 leitor=None):
        n = normalizar_acao(acao)
        self._tipo = tipo_da_acao(n)
        self._cliques = n["cliques"] if n["usar_cliques"] else []
        self._texto = n["texto"] if n["usar_mensagem"] else None
        self._duracao = int(n.get("duracao_s", 90))
        self._intervalo = int(n.get("intervalo_s", 30))
        self._espera_clique = max(0.0, float(n.get("atraso_clique_s", 0)))
        self._espera_mensagem = max(0.0, float(n.get("atraso_mensagem_s", 0)))
        self._intervalo_loop = float(intervalo_loop_segundos(n))
        self._repeticoes = max(0, int(n.get("repeticoes", 1)))
        # Valida já na criação, para o erro aparecer antes de iniciar.
        if not self._cliques and self._texto is None:
            raise ValueError("A ação não tem cliques nem mensagem")
        if self._texto is not None:
            passos_mensagem(self._texto)
        if self._tipo == "periodica" and self._texto is None:
            raise ValueError("Ação periódica precisa de mensagem")
        # Leitura de texto: a mensagem guarda o modelo; o trecho entra na hora do disparo.
        self._texto_base = self._texto
        self._ler_texto = bool(n["ler_texto"])
        self._regiao_texto = n["regiao_texto"]
        self._posicao_leitura = int(n["posicao_leitura"])
        self._tempo_leitura = float(n["tempo_limite_leitura_s"])
        self._leitor = leitor or ler_texto_na_tela
        if self._ler_texto:
            if self._texto_base is None:
                raise ValueError("Ler texto precisa de uma mensagem")
            if not self._regiao_texto:
                raise ValueError("Ler texto precisa de uma região marcada na tela")
            if self._posicao_leitura == 0:
                raise ValueError("posicao_leitura não pode ser 0")
        self._limite_rearme = float(threshold) - MARGEM_REARME
        self._executor = executor or executar_passos
        self._on_resultado = on_resultado
        self._armado = True
        self._parar = threading.Event()
        self._worker = None
        # Variação: só executa a cada N aparições, e respeita um intervalo
        # mínimo em segundos entre execuções.
        self._a_cada = max(1, int(acao.get("a_cada_n", 1)))
        self._intervalo_min = max(0, int(acao.get("intervalo_minimo_s", 0)))
        self._aparicoes = 0
        self._ultima_execucao = None

    @property
    def armado(self) -> bool:
        return self._armado

    @property
    def ocupado(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def ao_detectar(self) -> bool:
        """Chamado quando a imagem aparece. Retorna True se começou."""
        if not self._armado or self.ocupado:
            return False
        self._armado = False

        # Cada aparição conta, mesmo as que não executam.
        self._aparicoes += 1
        if (self._aparicoes - 1) % self._a_cada != 0:
            return False
        agora = time.monotonic()
        if (
            self._ultima_execucao is not None
            and agora - self._ultima_execucao < self._intervalo_min
        ):
            return False
        self._ultima_execucao = agora

        self._parar.clear()
        self._worker = threading.Thread(target=self._sequencia, daemon=True)
        self._worker.start()
        return True

    def aguardar(self, timeout=None) -> None:
        """Espera a sequência atual terminar (útil em testes)."""
        if self._worker is not None:
            self._worker.join(timeout)

    def _executar_uma_vez(self, primeira: bool = True) -> bool:
        """Uma execução, sob a trava de envio (outro evento não intercala)."""
        with _TRAVA_ENTRADA:
            return self._executar_uma_vez_sem_trava(primeira)

    def _executar_uma_vez_sem_trava(self, primeira: bool = True) -> bool:
        """Cliques e mensagem. As esperas valem só na primeira.

        Retorna False se foi cancelada durante a espera.
        """
        espera = self._espera_mensagem if primeira else 0.0
        if self._texto is None or not espera:
            passos = passos_cliques(self._cliques) if self._cliques else []
            if self._texto is not None:
                passos += passos_mensagem(self._texto)
            self._executor(passos)
            return True
        self._executor(passos_cliques(self._cliques))
        if self._parar.wait(espera):
            return False
        self._executor(passos_mensagem(self._texto))
        return True

    def _executar_loop(self) -> bool:
        """Executa a ação e repete a cada intervalo.

        repeticoes = repetições além da primeira. 0 = sem limite, até parar.
        """
        total = None if self._repeticoes == 0 else 1 + self._repeticoes
        i = 0
        while total is None or i < total:
            if i > 0 and self._parar.wait(self._intervalo_loop):
                return False
            self._executar_uma_vez(primeira=(i == 0))
            i += 1
        return True

    def _sequencia(self):
        sucesso = False
        try:
            if self._espera_clique and self._parar.wait(self._espera_clique):
                return  # cancelado durante a espera
            if self._ler_texto and not self._preparar_leitura():
                return  # sem leitura: não clica nem envia nada
            if self._tipo == "loop":
                if not self._executar_loop():
                    return
            elif self._tipo == "unica" or self._texto is None:
                if not self._executar_uma_vez(primeira=True):
                    return
            else:
                total = envios_periodicos(self._duracao, self._intervalo)
                for k in range(total):
                    if self._parar.is_set():
                        break
                    with _TRAVA_ENTRADA:
                        if k == 0:
                            self._executor(passos_cliques(self._cliques))
                            if self._espera_mensagem and self._parar.wait(self._espera_mensagem):
                                return
                        self._executor(passos_mensagem(self._texto))
                    if k < total - 1:
                        self._parar.wait(self._intervalo)
            sucesso = True
        except Exception:
            logger.exception("Falha ao executar a ação do evento")
        self._avisar(sucesso)

    def _preparar_leitura(self) -> bool:
        """Lê o trecho e monta a mensagem. Sem trecho, a ação não envia nada.

        Lê antes de clicar, para que uma leitura falha não deixe o clique
        feito e a mensagem pela metade.
        """
        leitura = self._leitor(
            self._regiao_texto, self._posicao_leitura, self._tempo_leitura, self._parar,
        )
        if leitura is None:
            if not self._parar.is_set():
                logger.warning("Leitura de texto não encontrou trecho; mensagem não enviada")
                self._avisar(False)
            return False
        self._texto = montar_mensagem(self._texto_base, leitura)
        return True

    def _avisar(self, sucesso: bool):
        if self._on_resultado is not None:
            try:
                self._on_resultado(sucesso)
            except Exception:
                logger.exception("Callback da ação falhou")

    def ao_medir(self, confianca: float) -> None:
        """Alimentado a cada leitura de confiança, para o rearme."""
        if confianca < self._limite_rearme:
            self._armado = True

    def parar(self) -> None:
        """Cancela a sequência em andamento, inclusive as esperas."""
        self._parar.set()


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
