"""Testes da ação de evento (lógica pura, sem mouse nem teclado reais)."""
import time

import pytest

import acao_twitch as at
import perfis


ACAO_VALIDA = {"ativa": True, "clique": [300, 900], "texto": "!abrir"}


def _disparar(controle):
    """Dispara e espera a sequência terminar (execução agora é em thread)."""
    resultado = controle.ao_detectar()
    controle.aguardar(2)
    return resultado


# ----------------------------------------------------------------------
# Validação e passos
# ----------------------------------------------------------------------

def test_acao_ativa_exige_ligada_clique_e_texto():
    assert at.acao_ativa(ACAO_VALIDA) is True
    assert at.acao_ativa({**ACAO_VALIDA, "ativa": False}) is False
    # Sem clique, a ação continua válida se tiver mensagem (cliques são opcionais)
    assert at.acao_ativa({**ACAO_VALIDA, "clique": None}) is True
    assert at.acao_ativa({"ativa": True, "clique": None, "texto": "", "usar_mensagem": True}) is False
    assert at.acao_ativa({"ativa": True, "cliques": [], "usar_cliques": False, "texto": "x", "usar_mensagem": False}) is False
    # Mensagem vazia com clique marcado: a ação faz só o clique
    assert at.acao_ativa({**ACAO_VALIDA, "texto": "   "}) is True
    assert at.acao_ativa({**ACAO_VALIDA, "texto": "   ", "usar_mensagem": True, "tipo": "periodica"}) is False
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
    assert _disparar(controle) is True
    assert len(execucoes) == 1
    assert resultados == [True]


def test_imagem_parada_nao_executa_em_serie(controle_com_registro):
    controle, execucoes, _ = controle_com_registro
    _disparar(controle)
    for _ in range(50):
        controle.ao_medir(0.95)  # continua visível, acima do limite
        assert _disparar(controle) is False
    assert len(execucoes) == 1


def test_rearma_quando_imagem_sai_da_tela(controle_com_registro):
    controle, execucoes, _ = controle_com_registro
    _disparar(controle)
    controle.ao_medir(0.10)  # saiu
    assert controle.armado is True
    _disparar(controle)  # nova aparição
    assert len(execucoes) == 2


def test_nao_rearma_com_confianca_ainda_proxima_do_limite(controle_com_registro):
    """Limite 0,80: rearme só abaixo de 0,75."""
    controle, execucoes, _ = controle_com_registro
    _disparar(controle)
    controle.ao_medir(0.77)
    _disparar(controle)
    assert len(execucoes) == 1


def test_falha_na_execucao_avisa_e_nao_derruba(monkeypatch):
    def quebra(passos):
        raise RuntimeError("sem janela")

    resultados = []
    controle = at.ControleAcao(
        ACAO_VALIDA, threshold=0.80, executor=quebra, on_resultado=resultados.append,
    )
    assert _disparar(controle) is True  # não levanta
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

    assert perfis.carregar_acao_evento("Twitch", "Principal") == at.normalizar_acao(ACAO_VALIDA)
    assert perfis.carregar_threshold_evento("Twitch", "Principal") == 0.85


def test_acao_nao_apaga_regiao_nem_outros_eventos(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", ACAO_VALIDA)
    perfis.salvar_acao_evento("Twitch", "Outros", {"ativa": False, "clique": None, "texto": "x"})
    assert perfis.carregar_acao_evento("Twitch", "Outros")["texto"] == "x"
    assert perfis.carregar_acao_evento("Twitch", "Principal") == at.normalizar_acao(ACAO_VALIDA)


def test_remover_acao_volta_a_notificar(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", ACAO_VALIDA)
    perfis.salvar_acao_evento("Twitch", "Principal", None)
    assert perfis.carregar_acao_evento("Twitch", "Principal") is None


def test_perfil_twitch_faz_parte_dos_principais():
    assert perfis.NOME_PERFIL_TWITCH in perfis.PERFIS_PRINCIPAIS
    assert perfis.identidade_perfil("Twitch")["cor"] == "#9146FF"


# ----------------------------------------------------------------------
# Modo periódico
# ----------------------------------------------------------------------

def test_envios_periodicos_inclui_inicio_e_fim():
    assert at.envios_periodicos(90, 30) == 4   # 0, 30, 60, 90
    assert at.envios_periodicos(120, 40) == 4  # 0, 40, 80, 120
    assert at.envios_periodicos(0, 30) == 1    # só o do início


def test_acao_unica_executa_sequencia_completa_uma_vez():
    chamadas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "tipo": "unica"}, threshold=0.8,
        executor=lambda passos: chamadas.append(passos),
    )
    assert controle.ao_detectar() is True
    assert len(chamadas) == 1 and chamadas[0][0] == ("clicar", 300, 900)


def test_periodica_clica_e_envia_mensagem_repetida_e_cancelavel():
    chamadas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "tipo": "periodica", "duracao_s": 60, "intervalo_s": 1},
        threshold=0.8,
        executor=lambda passos: chamadas.append(passos),
    )
    assert controle.ao_detectar() is True
    # Enquanto roda, uma nova detecção é ignorada
    assert controle.ocupado is True
    assert controle.ao_detectar() is False
    controle.parar()
    controle._worker.join(timeout=2)
    assert controle.ocupado is False
    # 1º passo: o clique. Depois só mensagens, e no máximo a 1ª delas
    # acontece antes do cancelamento.
    assert chamadas[0][0] == ("clicar", 300, 900)
    mensagens = [c for c in chamadas[1:] if c[0] == ("digitar", "!abrir")]
    assert len(mensagens) == 1


def test_periodica_rearma_so_quando_imagem_sai():
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "tipo": "periodica", "duracao_s": 0, "intervalo_s": 1},
        threshold=0.8, executor=lambda passos: None,
    )
    controle.ao_detectar()
    controle._worker.join(timeout=2)
    assert controle.ao_detectar() is False  # ainda visível
    controle.ao_medir(0.10)
    assert controle.ao_detectar() is True


def test_clique_herdado_do_primeiro_evento(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", {"ativa": True, "clique": [10, 20], "texto": "!abrir"})
    perfis.salvar_acao_evento("Twitch", "Ataque", {"ativa": True, "clique": None, "texto": "!atacar"})
    efetiva = perfis.carregar_acao_efetiva("Twitch", "Ataque")
    assert efetiva["cliques"] == [[10, 20]]
    assert efetiva["texto"] == "!atacar"  # mensagem não é herdada


def test_clique_proprio_nao_e_substituido(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", {"ativa": True, "clique": [10, 20], "texto": "!abrir"})
    perfis.salvar_acao_evento("Twitch", "Ataque", {"ativa": True, "clique": [1, 2], "texto": "!atacar"})
    assert perfis.carregar_acao_efetiva("Twitch", "Ataque")["cliques"] == [[1, 2]]


# ----------------------------------------------------------------------
# Variação: a cada N aparições e intervalo mínimo
# ----------------------------------------------------------------------

def _contar_execucoes(acao_extra, aparicoes):
    chamadas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "tipo": "unica", **acao_extra}, threshold=0.8,
        executor=lambda passos: chamadas.append(passos),
    )
    executou = []
    for _ in range(aparicoes):
        executou.append(_disparar(controle))
        controle.ao_medir(0.10)  # sai da tela, pronto para a próxima aparição
    return executou, len(chamadas)


def test_a_cada_1_executa_em_toda_aparicao():
    executou, total = _contar_execucoes({"a_cada_n": 1}, 4)
    assert executou == [True, True, True, True]
    assert total == 4


def test_a_cada_2_executa_so_na_primeira_e_na_terceira():
    executou, total = _contar_execucoes({"a_cada_n": 2}, 4)
    assert executou == [True, False, True, False]
    assert total == 2


def test_a_cada_3_executa_de_tres_em_tres():
    _, total = _contar_execucoes({"a_cada_n": 3}, 7)
    assert total == 3  # aparições 1, 4 e 7


def test_intervalo_minimo_bloqueia_execucao_rapida(monkeypatch):
    relogio = {"t": 100.0}
    monkeypatch.setattr(at.time, "monotonic", lambda: relogio["t"])
    chamadas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "tipo": "unica", "intervalo_minimo_s": 60}, threshold=0.8,
        executor=lambda passos: chamadas.append(passos),
    )
    assert _disparar(controle) is True
    controle.ao_medir(0.10)
    relogio["t"] += 30  # só 30 s depois
    assert _disparar(controle) is False
    controle.ao_medir(0.10)
    relogio["t"] += 31  # agora já se passaram 61 s
    assert _disparar(controle) is True
    assert len(chamadas) == 2


def test_variacao_padrao_nao_muda_comportamento():
    executou, total = _contar_execucoes({}, 3)
    assert total == 3


# ----------------------------------------------------------------------
# Tempo de espera antes do clique e antes da mensagem
# ----------------------------------------------------------------------

def test_espera_antes_do_clique_atrasa_a_execucao():
    marcas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "atraso_clique_s": 0.3, "atraso_mensagem_s": 0},
        threshold=0.8,
        executor=lambda passos: marcas.append((time.monotonic(), passos[0][0])),
    )
    inicio = time.monotonic()
    controle.ao_detectar()
    controle.aguardar(2)
    assert marcas[0][1] == "clicar"
    assert marcas[0][0] - inicio >= 0.25


def test_espera_antes_da_mensagem_fica_entre_clique_e_mensagem():
    tipos = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "atraso_clique_s": 0, "atraso_mensagem_s": 0.2},
        threshold=0.8,
        executor=lambda passos: tipos.append(passos[0][0]),
    )
    inicio = time.monotonic()
    _disparar(controle)
    assert tipos == ["clicar", "digitar"]


def test_cancelar_durante_a_espera_nao_executa_nada():
    chamadas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "atraso_clique_s": 60},
        threshold=0.8,
        executor=lambda passos: chamadas.append(passos),
    )
    controle.ao_detectar()
    controle.parar()
    controle.aguardar(2)
    assert chamadas == []
    assert controle.ocupado is False


def test_espera_padrao_zero_nao_muda_a_sequencia():
    chamadas = []
    controle = at.ControleAcao(
        ACAO_VALIDA, threshold=0.8,
        executor=lambda passos: chamadas.append(passos),
    )
    _disparar(controle)
    assert chamadas[0][0] == ("clicar", 300, 900)
    assert any(p[0] == "digitar" for p in chamadas[0])


# ----------------------------------------------------------------------
# Lista de cliques, mensagem opcional e renomear evento
# ----------------------------------------------------------------------

def test_normalizar_converte_formato_antigo_em_lista():
    n = at.normalizar_acao({"ativa": True, "clique": [5, 6], "texto": "!x"})
    assert n["cliques"] == [[5, 6]]
    assert "clique" not in n
    assert n["usar_cliques"] is True and n["usar_mensagem"] is True


def test_varios_cliques_viram_sequencia_na_ordem():
    passos = at.passos_cliques([[1, 1], [2, 2], [3, 3]])
    cliques = [p[1:3] for p in passos if p[0] == "clicar"]
    assert cliques == [(1, 1), (2, 2), (3, 3)]


def test_acao_so_com_cliques_executa_sem_mensagem():
    chamadas = []
    controle = at.ControleAcao(
        {"ativa": True, "cliques": [[9, 9]], "usar_cliques": True,
         "texto": "", "usar_mensagem": False},
        threshold=0.8, executor=lambda passos: chamadas.append(passos),
    )
    _disparar(controle)
    assert len(chamadas) == 1
    assert all(p[0] != "digitar" for p in chamadas[0])


def test_acao_so_com_mensagem_executa_sem_cliques():
    chamadas = []
    controle = at.ControleAcao(
        {"ativa": True, "cliques": [[9, 9]], "usar_cliques": False,
         "texto": "!ok", "usar_mensagem": True},
        threshold=0.8, executor=lambda passos: chamadas.append(passos),
    )
    _disparar(controle)
    assert all(p[0] != "clicar" for p in chamadas[0])
    assert any(p[0] == "digitar" for p in chamadas[0])


def test_periodica_sem_mensagem_e_recusada():
    with pytest.raises(ValueError):
        at.ControleAcao(
            {"ativa": True, "cliques": [[1, 1]], "tipo": "periodica",
             "usar_mensagem": False, "texto": "x"},
            threshold=0.8,
        )


def test_renomear_mantem_acao_e_template(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", {"ativa": True, "cliques": [[4, 4]], "texto": "!abrir"})
    caminho = perfis.caminhos_evento_perfil("Twitch", "Principal")["template"]
    import os
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    open(caminho, "wb").write(b"x")

    novo = perfis.renomear_evento_perfil("Twitch", "Principal", "Baú")
    assert novo == "Baú"
    assert perfis.carregar_acao_evento("Twitch", "Baú")["cliques"] == [[4, 4]]
    assert os.path.exists(perfis.caminhos_evento_perfil("Twitch", "Baú")["template"])
    assert not os.path.exists(caminho)


def test_renomear_para_nome_existente_falha(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", {"ativa": True, "cliques": [[1, 1]], "texto": "a"})
    perfis.salvar_acao_evento("Twitch", "Ataque", {"ativa": True, "cliques": [[2, 2]], "texto": "b"})
    with pytest.raises(ValueError, match="Já existe"):
        perfis.renomear_evento_perfil("Twitch", "Ataque", "Principal")


def test_renomear_para_vazio_falha(perfis_isolados):
    perfis.salvar_acao_evento("Twitch", "Principal", {"ativa": True, "cliques": [[1, 1]], "texto": "a"})
    with pytest.raises(ValueError, match="vazio"):
        perfis.renomear_evento_perfil("Twitch", "Principal", "   ")


# ----------------------------------------------------------------------
# Loop: repetir a ação em minutos ou segundos
# ----------------------------------------------------------------------

def test_intervalo_loop_em_minutos_e_segundos():
    assert at.intervalo_loop_segundos({"intervalo_loop": 2, "unidade_loop": "minutos"}) == 120
    assert at.intervalo_loop_segundos({"intervalo_loop": 30, "unidade_loop": "segundos"}) == 30


def test_loop_com_repeticoes_executa_uma_vez_mais_as_repeticoes():
    chamadas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "tipo": "loop", "repeticoes": 2, "intervalo_loop": 1,
         "unidade_loop": "segundos"},
        threshold=0.8, executor=lambda passos: chamadas.append(passos),
    )
    controle._intervalo_loop = 0.01  # acelera o teste
    _disparar(controle)
    # 1 execução inicial + 2 repetições = 3 vezes (cada uma tem clique e mensagem)
    cliques = [c for c in chamadas if c and c[0][0] == "clicar"]
    assert len(cliques) == 3


def test_loop_sem_limite_roda_ate_parar():
    chamadas = []
    controle = at.ControleAcao(
        {**ACAO_VALIDA, "tipo": "loop", "repeticoes": 0, "intervalo_loop": 1,
         "unidade_loop": "segundos"},
        threshold=0.8, executor=lambda passos: chamadas.append(passos),
    )
    controle._intervalo_loop = 0.01
    controle.ao_detectar()
    time.sleep(0.2)
    assert controle.ocupado is True  # continua rodando
    controle.parar()
    controle.aguardar(2)
    assert controle.ocupado is False
    assert len([c for c in chamadas if c and c[0][0] == "clicar"]) >= 3


def test_loop_so_com_cliques_e_valido_sem_mensagem():
    chamadas = []
    controle = at.ControleAcao(
        {"ativa": True, "tipo": "loop", "cliques": [[1, 1]], "usar_cliques": True,
         "usar_mensagem": False, "texto": "", "repeticoes": 1,
         "intervalo_loop": 1, "unidade_loop": "segundos"},
        threshold=0.8, executor=lambda passos: chamadas.append(passos),
    )
    controle._intervalo_loop = 0.01
    _disparar(controle)
    assert all(p[0] != "digitar" for c in chamadas for p in c)
    assert len(chamadas) == 2


def test_usar_imagem_padrao_e_ligado():
    assert at.normalizar_acao({"ativa": True, "cliques": [[1, 1]]})["usar_imagem"] is True
    assert at.normalizar_acao({"ativa": True, "cliques": [[1, 1]], "usar_imagem": False})["usar_imagem"] is False


def test_loop_sem_imagem_ainda_repete_e_respeita_repeticoes():
    chamadas = []
    controle = at.ControleAcao(
        {"ativa": True, "cliques": [[1, 1], [2, 2], [3, 3]], "usar_cliques": True,
         "usar_mensagem": False, "texto": "", "usar_imagem": False, "tipo": "loop",
         "repeticoes": 1, "intervalo_loop": 40, "unidade_loop": "minutos"},
        threshold=0.8, executor=lambda passos: chamadas.append(passos),
    )
    controle._intervalo_loop = 0.01
    controle.ao_detectar()  # é o que o iniciar() faz para eventos sem imagem
    controle.aguardar(2)
    # 1 execução inicial + 1 repetição, cada uma com os 3 cliques
    assert len([c for c in chamadas if c and c[0][0] == "clicar"]) == 2
    assert [p[1:3] for p in chamadas[0] if p[0] == "clicar"] == [(1, 1), (2, 2), (3, 3)]
