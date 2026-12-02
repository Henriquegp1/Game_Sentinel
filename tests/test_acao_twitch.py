"""Testes da ação automática Twitch (lógica pura, sem mouse nem teclado reais)."""
import json

import pytest

import acao_twitch as at


# ----------------------------------------------------------------------
# Geometria
# ----------------------------------------------------------------------

def test_retangulo_aceita_cantos_em_qualquer_ordem():
    direto = at.retangulo_de_cantos((10, 20), (110, 80))
    invertido = at.retangulo_de_cantos((110, 80), (10, 20))
    assert direto == invertido == {"left": 10, "top": 20, "width": 100, "height": 60}


def test_retangulo_nunca_tem_largura_ou_altura_zero():
    r = at.retangulo_de_cantos((5, 5), (5, 5))
    assert r["width"] >= 1 and r["height"] >= 1


def test_regiao_de_busca_adiciona_margem_nos_quatro_lados():
    bau = {"left": 500, "top": 300, "width": 80, "height": 60}
    regiao = at.regiao_de_busca(bau, margem=150)
    assert regiao == {"left": 350, "top": 150, "width": 380, "height": 360}


def test_regiao_de_busca_nao_fica_com_coordenada_negativa():
    bau = {"left": 20, "top": 10, "width": 80, "height": 60}
    regiao = at.regiao_de_busca(bau, margem=150)
    assert regiao["left"] == 0 and regiao["top"] == 0


# ----------------------------------------------------------------------
# Montagem dos passos
# ----------------------------------------------------------------------

def test_passos_seguem_ordem_clicar_digitar_enter():
    passos = at.montar_passos((300, 900), "!abrir")
    tipos = [p[0] for p in passos]
    assert tipos == ["clicar", "esperar", "digitar", "esperar", "enter"]
    assert passos[0] == ("clicar", 300, 900)
    assert passos[2] == ("digitar", "!abrir")


def test_passos_sem_clique_marcado_falham_com_mensagem_clara():
    with pytest.raises(ValueError, match="clique"):
        at.montar_passos(None, "!abrir")


@pytest.mark.parametrize("texto", ["", "   ", None])
def test_passos_com_texto_vazio_falham(texto):
    with pytest.raises(ValueError, match="vazio"):
        at.montar_passos((1, 2), texto)


def test_texto_com_acentos_e_preservado_nos_passos():
    passos = at.montar_passos((1, 2), "Vamos lá, é ótimo!")
    assert passos[2] == ("digitar", "Vamos lá, é ótimo!")


# ----------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------

def test_config_ausente_volta_ao_padrao(tmp_path, monkeypatch):
    monkeypatch.setattr(at, "caminho_config", lambda: str(tmp_path / "nao_existe.json"))
    dados = at.carregar_config()
    assert dados == at.config_padrao()
    assert dados["ativo"] is False
    assert dados["texto"] == "!abrir"


def test_config_corrompida_volta_ao_padrao(tmp_path, monkeypatch):
    caminho = tmp_path / "twitch.json"
    caminho.write_text("{isto não é json", encoding="utf-8")
    monkeypatch.setattr(at, "caminho_config", lambda: str(caminho))
    assert at.carregar_config() == at.config_padrao()


def test_config_ignora_chaves_desconhecidas(tmp_path, monkeypatch):
    caminho = tmp_path / "twitch.json"
    caminho.write_text(json.dumps({"texto": "!abrir", "lixo": 1}), encoding="utf-8")
    monkeypatch.setattr(at, "caminho_config", lambda: str(caminho))
    dados = at.carregar_config()
    assert "lixo" not in dados
    assert dados["texto"] == "!abrir"


def test_salvar_e_carregar_ida_e_volta(tmp_path, monkeypatch):
    caminho = tmp_path / "twitch.json"
    monkeypatch.setattr(at, "caminho_config", lambda: str(caminho))
    original = at.config_padrao()
    original.update({"ativo": True, "clique": [10, 20], "texto": "!abrir"})
    at.salvar_config(original)
    assert at.carregar_config() == original


def test_configuracao_completa_exige_tudo(tmp_path):
    template = tmp_path / "bau.png"
    cfg = at.config_padrao()
    assert at.configuracao_completa(cfg, str(template)) is False

    cfg.update({"regiao": {"left": 0, "top": 0, "width": 1, "height": 1},
                "clique": [5, 5]})
    assert at.configuracao_completa(cfg, str(template)) is False  # sem imagem

    template.write_bytes(b"x")
    assert at.configuracao_completa(cfg, str(template)) is True

    cfg["texto"] = "   "
    assert at.configuracao_completa(cfg, str(template)) is False


# ----------------------------------------------------------------------
# Disparo e rearme (o ponto de maior risco: envios em série)
# ----------------------------------------------------------------------

@pytest.fixture
def vigia_com_registro(monkeypatch):
    """Vigia cujo executor só registra o que seria enviado."""
    enviados = []
    monkeypatch.setattr(at, "executar_passos", lambda passos: enviados.append(passos))
    cfg = at.config_padrao()
    cfg.update({"regiao": {"left": 0, "top": 0, "width": 1, "height": 1},
                "clique": [100, 200], "threshold": 0.80})
    sucessos = []
    vigia = at.VigiaTwitch(cfg, "unused.png", on_disparo=sucessos.append)
    return vigia, enviados, sucessos


def test_primeira_deteccao_dispara_uma_vez(vigia_com_registro):
    vigia, enviados, sucessos = vigia_com_registro
    vigia._ao_detectar()
    assert len(enviados) == 1
    assert sucessos == [True]


def test_imagem_parada_nao_dispara_em_serie(vigia_com_registro):
    """O baú fica na tela: não pode mandar '!abrir' a cada varredura."""
    vigia, enviados, _ = vigia_com_registro
    vigia._ao_detectar()
    for _ in range(50):
        vigia._ao_medir_confianca(0.95)  # continua visível, acima do limite
        vigia._ao_detectar()
    assert len(enviados) == 1


def test_rearma_quando_imagem_sai_da_tela(vigia_com_registro):
    vigia, enviados, _ = vigia_com_registro
    vigia._ao_detectar()
    vigia._ao_medir_confianca(0.10)  # baú saiu
    vigia._ao_detectar()  # nova aparição
    assert len(enviados) == 2


def test_rearme_nao_acontece_com_confianca_quase_no_limite(vigia_com_registro):
    """Entre limite-0.05 e limite a imagem ainda conta como 'presente'."""
    vigia, enviados, _ = vigia_com_registro
    vigia._ao_detectar()
    vigia._ao_medir_confianca(0.77)  # 0.80 - 0.05 = 0.75; 0.77 está acima
    vigia._ao_detectar()
    assert len(enviados) == 1


def test_falha_no_envio_avisa_e_nao_derruba_o_vigia(monkeypatch):
    def quebra(passos):
        raise RuntimeError("sem janela")

    monkeypatch.setattr(at, "executar_passos", quebra)
    cfg = at.config_padrao()
    cfg.update({"clique": [1, 1], "threshold": 0.80})
    sucessos = []
    vigia = at.VigiaTwitch(cfg, "unused.png", on_disparo=sucessos.append)
    vigia._ao_detectar()  # não deve levantar
    assert sucessos == [False]
