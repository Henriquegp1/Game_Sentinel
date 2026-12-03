"""Região relativa ao monitor e troca de tela observada (sem mss real)."""
import json

import pytest
from PIL import Image

import calibracao
import perfis

M = calibracao._MARGEM_BUSCA_PX
PRINCIPAL = {"top": 0, "left": 0, "width": 1920, "height": 1080}
ESQUERDA = {"top": 0, "left": -1920, "width": 1920, "height": 1080}


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setattr(perfis, "_diretorio_perfis", lambda: str(tmp_path / "perfis"))
    estado = {"monitores": [
        {"indice": 1, "rotulo": "1", "monitor": PRINCIPAL},
        {"indice": 2, "rotulo": "2", "monitor": ESQUERDA},
    ]}
    monkeypatch.setattr(calibracao, "listar_monitores", lambda: estado["monitores"])
    monkeypatch.setitem(calibracao._CACHE_MONITORES, "lista", None)
    return estado


def _calibrar_na_esquerda(ambiente):
    monitor = {**ESQUERDA, "indice": 2}
    return calibracao.salvar_calibracao(
        monitor=monitor, recorte_left=300, recorte_top=300,
        recorte_width=60, recorte_height=40,
        imagem_recortada=Image.new("RGB", (60, 40)),
        nome_perfil="Twitch", nome_evento="Principal",
    )


def test_calibracao_guarda_regiao_relativa_e_indice(ambiente):
    absoluta = _calibrar_na_esquerda(ambiente)
    # relativa = recorte - margem; absoluta = monitor.left + relativa
    assert absoluta == {"top": 300 - M, "left": -1920 + 300 - M,
                        "width": 60 + 2 * M, "height": 40 + 2 * M}
    assert calibracao.tela_observada("Twitch", "Principal") == 2


def test_regiao_acompanha_a_posicao_atual_do_monitor(ambiente):
    _calibrar_na_esquerda(ambiente)
    # Monitor da esquerda foi reposicionado: a região segue junto.
    ambiente["monitores"][1]["monitor"] = {**ESQUERDA, "left": -1600}
    regiao = calibracao.carregar_regiao_salva("Twitch", "Principal")
    assert regiao["left"] == -1600 + 300 - M


def test_definir_tela_observada_move_sem_recalibrar(ambiente):
    _calibrar_na_esquerda(ambiente)
    nova = calibracao.definir_tela_observada("Twitch", "Principal", 1)
    assert nova == {"top": 300 - M, "left": 300 - M,
                    "width": 60 + 2 * M, "height": 40 + 2 * M}
    assert calibracao.tela_observada("Twitch", "Principal") == 1
    assert calibracao.carregar_regiao_salva("Twitch", "Principal") == nova


def test_calibracao_antiga_sem_relativa_e_convertida(ambiente, tmp_path):
    caminho = tmp_path / "perfis" / "Twitch" / "config.json"
    caminho.parent.mkdir(parents=True)
    caminho.write_text(json.dumps({
        "evento_ativo": "Principal",
        "eventos": {"Principal": {
            "threshold": 0.8,
            "regiao_captura": {"top": 300 - M, "left": -1920 + 300 - M,
                               "width": 60 + 2 * M, "height": 40 + 2 * M},
        }},
    }), encoding="utf-8")
    nova = calibracao.definir_tela_observada("Twitch", "Principal", 1)
    assert nova["left"] == 300 - M and nova["top"] == 300 - M


def test_tela_inexistente_falha_com_mensagem(ambiente):
    _calibrar_na_esquerda(ambiente)
    with pytest.raises(ValueError, match="não está disponível"):
        calibracao.definir_tela_observada("Twitch", "Principal", 9)


def test_sem_calibracao_nao_define_tela(ambiente):
    with pytest.raises(ValueError, match="Calibre"):
        calibracao.definir_tela_observada("Twitch", "Principal", 1)


def test_rotulo_mostra_principal_e_posicao():
    assert calibracao._rotulo_monitor(1, {"left": 0, "top": 0, "width": 1920, "height": 1080}) \
        == "Monitor 1 · 1920x1080 · principal"
    assert calibracao._rotulo_monitor(2, {"left": -1920, "top": 0, "width": 1920, "height": 1080}) \
        == "Monitor 2 · 1920x1080 · à esquerda da principal"
    assert calibracao._rotulo_monitor(3, {"left": 1920, "top": 0, "width": 1920, "height": 1080}) \
        == "Monitor 3 · 1920x1080 · à direita da principal"


def test_rotulos_sao_unicos_mesmo_com_mesma_resolucao():
    rotulos = {
        calibracao._rotulo_monitor(i, {"left": x, "top": 0, "width": 1920, "height": 1080})
        for i, x in ((1, 0), (2, -1920))
    }
    assert len(rotulos) == 2
