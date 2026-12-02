"""Testes da ação de evento (lógica pura, sem mouse nem teclado reais)."""
import pytest

import acao_twitch as at
import perfis


ACAO_VALIDA = {"ativa": True, "clique": [300, 900], "texto": "!abrir"}


# ----------------------------------------------------------------------
# Validação e passos
# ----------------------------------------------------------------------

def test_acao_ativa_exige_ligada_clique_e_texto():
    assert at.acao_ativa(ACAO_VALIDA) is True
    assert at.acao_ativa({**ACAO_VALIDA, "ativa": False}) is False
    assert at.acao_ativa({**ACAO_VALIDA, "clique": None}) is False
    assert at.acao_ativa({**ACAO_VALIDA, "texto": "   "}) is False
    assert at.acao_ativa(None) is False


def test_passos_seguem_ordem_clicar_digitar_enter():
    passos = at.montar_passos([300, 900], "!abrir")
    assert [p[0] for p in passos] == ["clicar", "esperar", "digitar", "esperar", "enter"]
    assert passos[0] == ("clicar", 300, 900)
    assert passos[2] == ("digitar", "!abrir")


def test_passos_sem_clique_falham_com_mensagem_clara():
    with pytest.raises(ValueError, match="clique"):
        at.montar_passos(None, "!abrir")


@pytest.mark.parametrize("texto", ["", "   ", None])
def test_passos_com_texto_vazio_falham(texto):
    with pytest.raises(ValueError, match="vazio"):
        at.montar_passos((1, 2), texto)


def test_texto_com_acentos_e_preservado():
    assert at.montar_passos((1, 2), "Vamos lá, é ótimo!")[2] == ("digitar", "Vamos lá, é ótimo!")


# ----------------------------------------------------------------------
# Disparo e rearme (ponto de maior risco: envios em série)
# ----------------------------------------------------------------------

@pytest.fixture
def controle_com_registro():
    execucoes = []
    resultados = []
    controle = at.ControleAcao(
        ACAO_VALIDA, threshold=0.80,
        executor=lambda passos: execucoes.append(passos),
        on_resultado=resultados.append,
    )
    return controle, execucoes, resultados


def test_primeira_deteccao_executa_uma_vez(controle_com_registro):
    controle, execucoes, resultados = controle_com_registro
    assert controle.ao_detectar() is True
    assert len(execucoes) == 1
    assert resultados == [True]


def test_imagem_parada_nao_executa_em_serie(controle_com_registro):
    controle, execucoes, _ = controle_com_registro
    controle.ao_detectar()
    for _ in range(50):
        controle.ao_medir(0.95)  # continua visível, acima do limite
        assert controle.ao_detectar() is False
    assert len(execucoes) == 1


def test_rearma_quando_imagem_sai_da_tela(controle_com_registro):
    controle, execucoes, _ = controle_com_registro
    controle.ao_detectar()
    controle.ao_medir(0.10)  # saiu
    assert controle.armado is True
    controle.ao_detectar()  # nova aparição
    assert len(execucoes) == 2


def test_nao_rearma_com_confianca_ainda_proxima_do_limite(controle_com_registro):
    """Limite 0,80: rearme só abaixo de 0,75."""
    controle, execucoes, _ = controle_com_registro
    controle.ao_detectar()
    controle.ao_medir(0.77)
    controle.ao_detectar()
    assert len(execucoes) == 1


def test_falha_na_execucao_avisa_e_nao_derruba(monkeypatch):
    def quebra(passos):
        raise RuntimeError("sem janela")

    resultados = []
    controle = at.ControleAcao(
        ACAO_VALIDA, threshold=0.80, executor=quebra, on_resultado=resultados.append,
    )
    assert controle.ao_detectar() is True  # não levanta
    assert resultados == [False]


# ----------------------------------------------------------------------
# Ação gravada por evento no perfil
# ----------------------------------------------------------------------

@pytest.fixture
def perfis_isolados(tmp_path, monkeypatch):
    monkeypatch.setattr(perfis, "_diretorio_perfis", lambda: str(tmp_path / "perfis"))
    return tmp_path


def test_acao_fica_no_evento_e_nao_some_com_o_threshold(perfis_isolados):
    perfis.salvar_threshold_evento("Twitch", "Principal", 0.85)
    perfis.salvar_acao_evento("Twitch", "Principal", ACAO_VALIDA)

    assert perfis.carregar_acao_evento("Twitch", "Principal") == ACAO_VALIDA
    assert perfis.carregar_threshold_evento("Twitch", "Principal") == 0.85


def test_acao_nao_apaga_regiao_nem_outros_eventos(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", ACAO_VALIDA)
    perfis.salvar_acao_evento("Twitch", "Outros", {"ativa": False, "clique": None, "texto": "x"})
    assert perfis.carregar_acao_evento("Twitch", "Outros")["texto"] == "x"
    assert perfis.carregar_acao_evento("Twitch", "Principal") == ACAO_VALIDA


def test_remover_acao_volta_a_notificar(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", ACAO_VALIDA)
    perfis.salvar_acao_evento("Twitch", "Principal", None)
    assert perfis.carregar_acao_evento("Twitch", "Principal") is None


def test_perfil_twitch_faz_parte_dos_principais():
    assert perfis.NOME_PERFIL_TWITCH in perfis.PERFIS_PRINCIPAIS
    assert perfis.identidade_perfil("Twitch")["cor"] == "#9146FF"
