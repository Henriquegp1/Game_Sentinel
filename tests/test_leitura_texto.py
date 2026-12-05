"""Testes da leitura de código na tela (OCR injetado, sem tela nem OCR reais).

Regra testada: na dúvida, descarta. Nunca adivinha.
"""
import threading
import time

import pytest

import acao_twitch as at


REGIAO = {"top": 100, "left": 200, "width": 300, "height": 40}
REGIAO_B = {"top": 500, "left": 900, "width": 300, "height": 40}

# Caracteres sem nenhuma troca na lista de atenção (A, J, K, T, X, Y)
ALTA_CONFIANCA = 0.99
ACAO_LEITURA = {
    "ativa": True,
    "cliques": [[300, 900]],
    "texto": "!abrir",
    "ler_texto": True,
    "regiao_texto": REGIAO,
    "posicao_leitura": 2,
    "tempo_limite_leitura_s": 0,
}


def _controle(acao=None, leitor=None, executor=None):
    execucoes, resultados = [], []
    controle = at.ControleAcao(
        acao or ACAO_LEITURA, threshold=0.80,
        executor=executor or (lambda passos: execucoes.append(passos)),
        on_resultado=resultados.append,
        leitor=leitor,
    )
    return controle, execucoes, resultados


def _disparar(controle):
    controle.ao_detectar()
    controle.aguardar(2)


def _mensagens(execucoes):
    return [p[1] for passos in execucoes for p in passos if p[0] == "digitar"]


# ----------------------------------------------------------------------
# Formato: 3 ou 4 caracteres, A-Z e 0-9
# ----------------------------------------------------------------------

def test_le_o_segundo_codigo_do_exemplo():
    itens = [("ABC,", ALTA_CONFIANCA), ("BDE", ALTA_CONFIANCA)]
    assert at.interpretar_leitura(itens, 2) == "BDE"


def test_aceita_codigo_com_numeros_e_quatro_caracteres():
    itens = [("A7K2", ALTA_CONFIANCA)]
    assert at.interpretar_leitura(itens, 1) == "A7K2"


def test_figura_ou_simbolo_nao_entra_na_contagem():
    itens = [("★", 0.99), ("AJK", ALTA_CONFIANCA), ("TXY", ALTA_CONFIANCA)]
    assert at.interpretar_leitura(itens, 2) == "TXY"


def test_texto_de_tamanho_errado_descarta_tudo():
    # 2 caracteres ou 5 caracteres: não é código
    assert at.interpretar_leitura([("AJ", ALTA_CONFIANCA), ("TXY", ALTA_CONFIANCA)], 2) is None
    assert at.interpretar_leitura([("AJKTX", ALTA_CONFIANCA), ("TXY", ALTA_CONFIANCA)], 2) is None


def test_minuscula_descarta_porque_nao_e_codigo():
    assert at.interpretar_leitura([("ajk", ALTA_CONFIANCA)], 1) is None


def test_texto_colado_com_virgula_descarta():
    # OCR juntou dois códigos numa caixa só: não separa, descarta
    assert at.interpretar_leitura([("ABC,BDE", ALTA_CONFIANCA)], 2) is None


def test_palavra_comum_na_regiao_descarta_a_leitura():
    assert at.interpretar_leitura([("AJK", ALTA_CONFIANCA), ("Lv5", ALTA_CONFIANCA)], 1) is None


# ----------------------------------------------------------------------
# Dúvida: confiança baixa descarta, sem adivinhar
# ----------------------------------------------------------------------

def test_confianca_baixa_descarta_a_leitura_inteira():
    # Se o segundo código for duvidoso, nem o primeiro é usado:
    # descartar só o duvidoso faria o segundo virar primeiro.
    itens = [("AJK", ALTA_CONFIANCA), ("TXY", 0.80)]
    assert at.interpretar_leitura(itens, 1) is None
    assert at.interpretar_leitura(itens, 2) is None


def test_caractere_da_lista_de_atencao_exige_confianca_maior():
    # "B0B" tem 0 e B, que o OCR troca com facilidade
    assert at.interpretar_leitura([("B0B", 0.96)], 1) is None
    assert at.interpretar_leitura([("B0B", 0.99)], 1) == "B0B"


def test_codigo_sem_caractere_de_atencao_usa_limiar_normal():
    assert at.interpretar_leitura([("AJK", 0.96)], 1) == "AJK"
    assert at.interpretar_leitura([("AJK", 0.94)], 1) is None


def test_posicao_inexistente_devolve_none():
    assert at.interpretar_leitura([("AJK", ALTA_CONFIANCA)], 2) is None


def test_posicao_zero_e_recusada():
    with pytest.raises(ValueError):
        at.interpretar_leitura([("AJK", ALTA_CONFIANCA)], 0)


def test_lista_de_atencao_cobre_as_trocas_mais_comuns():
    for caractere in "0OD1IL5S8B2Z":
        assert caractere in at.CARACTERES_CONFUSOS


# ----------------------------------------------------------------------
# Ordem de leitura e montagem da mensagem
# ----------------------------------------------------------------------

def test_ordem_de_leitura_junta_linha_e_coluna():
    resultado = [
        ([[200, 10], [260, 10], [260, 30], [200, 30]], "BDE", 0.99),
        ([[10, 12], [60, 12], [60, 32], [10, 32]], "ABC", 0.99),
        ([[10, 60], [60, 60], [60, 80], [10, 80]], "XYZ", 0.99),
    ]
    assert [t for t, _ in at._ordenar_leitura(resultado)] == ["ABC", "BDE", "XYZ"]


def test_montar_mensagem_sem_placeholder_separa_com_espaco():
    assert at.montar_mensagem("!abrir", "BDE") == "!abrir BDE"


def test_montar_mensagem_com_placeholder_usa_o_lugar_dele():
    assert at.montar_mensagem("!abrir {leitura} agora", "BDE") == "!abrir BDE agora"


# ----------------------------------------------------------------------
# Disparo: lê antes de enviar, nunca envia pela metade
# ----------------------------------------------------------------------

def test_envia_com_o_codigo_lido():
    controle, execucoes, resultados = _controle(leitor=lambda *a, **k: "BDE")
    _disparar(controle)
    assert _mensagens(execucoes) == ["!abrir BDE"]
    assert resultados == [True]


def test_le_antes_de_clicar():
    ordem = []

    def leitor(*a, **k):
        ordem.append("ler")
        return "BDE"

    _controle_executor = lambda passos: ordem.append(passos[0][0])
    controle, _, _ = _controle(leitor=leitor, executor=_controle_executor)
    _disparar(controle)
    assert ordem[0] == "ler"


def test_sem_leitura_nao_clica_nem_envia():
    controle, execucoes, resultados = _controle(leitor=lambda *a, **k: None)
    _disparar(controle)
    assert execucoes == []
    assert resultados == [False]


def test_cancelar_durante_a_leitura_nao_envia_e_nao_conta_como_falha():
    def leitor_lento(regiao, posicao, tempo, parar, **_):
        parar.wait(2)
        return None

    controle, execucoes, resultados = _controle(leitor=leitor_lento)
    controle.ao_detectar()
    controle.parar()
    controle.aguardar(2)
    assert execucoes == []
    assert resultados == []


def test_erro_do_leitor_avisa_falha_e_nao_derruba():
    def leitor_quebrado(*a, **k):
        raise RuntimeError("OCR indisponível")

    controle, execucoes, resultados = _controle(leitor=leitor_quebrado)
    _disparar(controle)
    assert execucoes == []
    assert resultados == [False]


def test_leitor_repete_ate_a_leitura_ficar_clara():
    respostas = iter([
        [],
        [("AJ", ALTA_CONFIANCA)],           # ruim: descarta, tenta de novo
        [("AJK", ALTA_CONFIANCA), ("TXY", ALTA_CONFIANCA)],
    ])
    leitura = at.ler_texto_na_tela(
        REGIAO, posicao=2, tempo_limite=5, parar=threading.Event(),
        ocr=lambda _i: next(respostas), capturar=lambda r: "img",
    )
    assert leitura == "TXY"


def test_leitor_desiste_quando_o_tempo_acaba(monkeypatch):
    relogio = iter([0.0, 0.5, 10.0])
    monkeypatch.setattr(at.time, "monotonic", lambda: next(relogio))
    leitura = at.ler_texto_na_tela(
        REGIAO, posicao=2, tempo_limite=3, parar=threading.Event(),
        ocr=lambda _i: [], capturar=lambda r: "img",
    )
    assert leitura is None


# ----------------------------------------------------------------------
# Configuração inválida é recusada cedo
# ----------------------------------------------------------------------

def test_ler_texto_sem_regiao_e_recusado():
    with pytest.raises(ValueError, match="região"):
        at.ControleAcao({**ACAO_LEITURA, "regiao_texto": None}, threshold=0.8)


def test_posicao_zero_na_configuracao_e_recusada():
    with pytest.raises(ValueError):
        at.ControleAcao({**ACAO_LEITURA, "posicao_leitura": 0}, threshold=0.8)


def test_acao_antiga_sem_leitura_continua_igual():
    antiga = {"ativa": True, "cliques": [[300, 900]], "texto": "!abrir"}
    controle, execucoes, _ = _controle(acao=antiga)
    _disparar(controle)
    assert _mensagens(execucoes) == ["!abrir"]


# ----------------------------------------------------------------------
# Conflito entre eventos
# ----------------------------------------------------------------------

def test_regioes_sobrepostas_geram_aviso():
    acoes = {
        "A": {**ACAO_LEITURA, "regiao_texto": REGIAO},
        "B": {**ACAO_LEITURA, "regiao_texto": {**REGIAO, "left": 250}},
    }
    avisos = at.verificar_conflitos(acoes)
    assert len(avisos) == 1
    assert "sobrepostas" in avisos[0]


def test_regioes_separadas_nao_geram_aviso():
    acoes = {
        "A": {**ACAO_LEITURA, "regiao_texto": REGIAO},
        "B": {**ACAO_LEITURA, "regiao_texto": REGIAO_B},
    }
    assert at.verificar_conflitos(acoes) == []


def test_evento_desligado_nao_entra_na_checagem():
    acoes = {
        "A": {**ACAO_LEITURA, "regiao_texto": REGIAO},
        "B": {**ACAO_LEITURA, "regiao_texto": REGIAO, "ativa": False},
    }
    assert at.verificar_conflitos(acoes) == []


def test_dois_eventos_nao_intercalam_cliques_e_teclas():
    """Dois loops ao mesmo tempo: cada lote de envio roda inteiro, sem mistura."""
    registro = []

    def executor(passos):
        registro.append(("ini", passos[0][0]))
        time.sleep(0.02)
        registro.append(("fim", passos[0][0]))

    acao_loop = {
        **ACAO_LEITURA, "tipo": "loop", "intervalo_loop": 1, "unidade_loop": "segundos",
        "repeticoes": 2, "atraso_mensagem_s": 0,
    }
    c1 = at.ControleAcao(acao_loop, threshold=0.8, executor=executor,
                         leitor=lambda *a, **k: "AJK")
    c2 = at.ControleAcao(acao_loop, threshold=0.8, executor=executor,
                         leitor=lambda *a, **k: "TXY")
    c1.ao_detectar()
    c2.ao_detectar()
    c1.aguardar(10)
    c2.aguardar(10)

    # Cada "ini" é seguido do "fim" logo depois, sem outro "ini" no meio
    for i in range(0, len(registro), 2):
        assert registro[i][0] == "ini"
        assert registro[i + 1] == ("fim", registro[i][1])
