"""Testes do desenho do mapa de ocupação do disco."""

from logger import LARGURA, EventLogger


def _mapa(blocks):
    logger = EventLogger()
    logger._desenha_mapa(blocks)
    return logger.lines


def test_mapa_pequeno_fica_em_uma_linha():
    linhas = _mapa(["D", "D", "D", "Y", 0, "Z", "Z", "Z", 0, 0])
    assert "| D | D | D | Y | 0 | Z | Z | Z | 0 | 0 |" in linhas
    assert len(linhas) == 4


def test_mapa_grande_quebra_dentro_da_largura():
    blocks = ["A"] * 20 + [0] * 20
    linhas = _mapa(blocks)
    assert all(len(linha) <= LARGURA for linha in linhas)
    assert "39" in linhas[-1]
    # todos os 40 blocos aparecem
    assert sum(linha.count(" A ") + linha.count(" 0 ") for linha in linhas if linha.startswith("|")) == 40


def test_mapa_com_nomes_longos_mantem_colunas_alinhadas():
    linhas = _mapa(["ARQ", 0, "B"])
    conteudo = linhas[1]
    assert conteudo == "| ARQ |  0  |  B  |"
    assert len(linhas[0]) == len(conteudo)


def test_mapa_vazio_nao_desenha_nada():
    assert _mapa([]) == []
