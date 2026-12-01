"""Testes do módulo de arquivos (filesystem.py).

Cobrem a leitura do arquivo de disco, a alocação contígua first-fit, as
permissões de remoção e o mapa de ocupação.

Contrato da implementação:

    FileSystem(files_path)          # lê o disco no construtor
    FileSystem.execute(processes)   # aplica as operações e imprime o relatório

Estado interno:
    total_blocks: int               # quantidade total de blocos do disco
    blocks: list[str | None]        # ocupante de cada bloco, None quando livre
    files: dict[str, FileEntry]     # FileEntry tem .name, .start, .blocks, .creator

Regras da especificação:
    - Alocação contígua, estratégia first-fit a partir do bloco 0.
    - Código 0 cria arquivo e informa a quantidade de blocos.
    - Código 1 deleta arquivo.
    - Tempo real cria (se houver espaço) e deleta qualquer arquivo.
    - Usuário só deleta arquivo que ele próprio criou.
    - Processo inexistente gera mensagem, não exceção.
    - Ao final, imprimir o mapa de ocupação com 0 nos blocos livres.
"""

# Arquivo de disco do exemplo da especificação, com as operações no fim.
DISCO_EXEMPLO = """10
3
X, 0, 2
Y, 3, 1
Z, 5, 3
0, 0, A, 5
0, 1, X
2, 0, B, 2
0, 0, D, 3
1, 0, E, 2
"""


def _mapa(output: str) -> list[str]:
    """Extrai os símbolos do mapa de ocupação do disco impresso na saída."""
    marcador = "Mapa de ocupação do disco:"
    restante = output.split(marcador, 1)[1]
    primeira_linha = next(linha for linha in restante.splitlines() if linha.strip())
    return primeira_linha.split()


# ----------------------------------------------------------------------
# Leitura do arquivo de disco
# ----------------------------------------------------------------------

def test_le_quantidade_total_de_blocos(disk_file):
    from filesystem import FileSystem

    sistema = FileSystem(disk_file(DISCO_EXEMPLO))

    assert sistema.total_blocks == 10


def test_carrega_arquivos_ja_gravados(disk_file):
    from filesystem import FileSystem

    sistema = FileSystem(disk_file(DISCO_EXEMPLO))

    assert set(sistema.files) == {"X", "Y", "Z"}
    assert sistema.blocks[0] == "X"
    assert sistema.blocks[1] == "X"
    assert sistema.blocks[3] == "Y"
    assert sistema.blocks[5] == "Z"


def test_blocos_livres_comecam_como_none(disk_file):
    from filesystem import FileSystem

    sistema = FileSystem(disk_file(DISCO_EXEMPLO))

    # Blocos livres na carga inicial: 2, 4, 8 e 9.
    assert sistema.blocks[2] is None
    assert sistema.blocks[4] is None
    assert sistema.blocks[8] is None
    assert sistema.blocks[9] is None


def test_arquivos_carregados_nao_tem_criador(disk_file):
    """Arquivos vindos do arquivo de entrada não foram criados por nenhum processo."""
    from filesystem import FileSystem

    sistema = FileSystem(disk_file(DISCO_EXEMPLO))

    assert sistema.files["X"].creator is None
    assert sistema.files["Y"].creator is None
    assert sistema.files["Z"].creator is None


def test_le_as_operacoes_do_arquivo(disk_file):
    from filesystem import FileSystem

    sistema = FileSystem(disk_file(DISCO_EXEMPLO))

    assert len(sistema.operations) == 5
    assert sistema.operations[0].pid == 0
    assert sistema.operations[0].code == 0
    assert sistema.operations[0].name == "A"
    assert sistema.operations[0].blocks == 5


# ----------------------------------------------------------------------
# Criação de arquivos: alocação contígua com first-fit
# ----------------------------------------------------------------------

def test_cria_arquivo_em_bloco_livre(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 0, A, 3\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Operação 1 =>" in saida
    assert "Sucesso" in saida
    assert _mapa(saida) == ["A", "A", "A", "0", "0", "0", "0", "0", "0", "0"]


def test_first_fit_escolhe_o_primeiro_buraco_suficiente(disk_file, make_process):
    from filesystem import FileSystem

    # Blocos 0 e 1 ocupados; o primeiro buraco contíguo de 2 blocos é 2..3.
    entrada = "10\n1\nA, 0, 2\n0, 0, B, 2\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    assert sistema.files["B"].start == 2
    assert sistema.files["B"].blocks == 2
    assert sistema.files["B"].creator == 0


def test_first_fit_nao_quebra_arquivo_em_blocos_espalhados(disk_file, make_process, capsys):
    from filesystem import FileSystem

    # Livres: 1, 3, 5, 7, 9 — nenhuma faixa contígua de 2 blocos.
    entrada = "10\n5\nA, 0, 1\nB, 2, 1\nC, 4, 1\nD, 6, 1\nE, 8, 1\n0, 0, F, 2\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Falha" in saida
    assert "F" not in sistema.files


def test_criacao_falha_quando_pede_mais_blocos_que_o_disco(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "5\n0\n0, 0, A, 6\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Falha" in saida
    assert "falta de espaço" in saida


def test_criacao_falha_com_nome_repetido(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n1\nA, 0, 2\n0, 0, A, 2\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Falha" in saida
    assert "já existe" in saida


# ----------------------------------------------------------------------
# Remoção e regras de permissão
# ----------------------------------------------------------------------

def test_usuario_deleta_arquivo_que_criou(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 0, A, 2\n0, 1, A\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert saida.count("Sucesso") == 2
    assert "A" not in sistema.files
    assert _mapa(saida) == ["0"] * 10


def test_usuario_nao_deleta_arquivo_de_outro(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 0, A, 2\n1, 1, A\n"
    sistema = FileSystem(disk_file(entrada))
    processos = [make_process(pid=0, priority=1), make_process(pid=1, priority=1)]
    sistema.execute(processos)

    saida = capsys.readouterr().out
    assert "Falha" in saida
    assert "A" in sistema.files


def test_tempo_real_deleta_arquivo_de_outro(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 0, A, 2\n1, 1, A\n"
    sistema = FileSystem(disk_file(entrada))
    processos = [make_process(pid=0, priority=1), make_process(pid=1, priority=0)]
    sistema.execute(processos)

    saida = capsys.readouterr().out
    assert "A" not in sistema.files
    assert "deletou" in saida


def test_tempo_real_deleta_arquivo_herdado_do_disco(disk_file, make_process, capsys):
    """Arquivos carregados do disco não têm criador, então só tempo real remove."""
    from filesystem import FileSystem

    entrada = "10\n1\nX, 0, 2\n1, 1, X\n"
    sistema = FileSystem(disk_file(entrada))
    processos = [make_process(pid=0, priority=1), make_process(pid=1, priority=0)]
    sistema.execute(processos)

    assert "X" not in sistema.files


def test_deletar_arquivo_inexistente_falha(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 1, Q\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Falha" in saida
    assert "não existe" in saida


# ----------------------------------------------------------------------
# Processo inexistente
# ----------------------------------------------------------------------

def test_processo_inexistente_gera_mensagem_e_nao_excecao(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n2, 0, B, 2\n"
    sistema = FileSystem(disk_file(entrada))

    # Apenas dois processos (P0 e P1) existem; a operação é do P2.
    sistema.execute([make_process(pid=0), make_process(pid=1)])

    saida = capsys.readouterr().out
    assert "Falha" in saida
    assert "O processo 2 não existe." in saida


# ----------------------------------------------------------------------
# Saída completa do exemplo da especificação
# ----------------------------------------------------------------------

def test_saida_do_exemplo_da_especificacao(disk_file, make_process, capsys):
    """Valida o bloco de saída do exemplo da seção 2.1.3.

    Divergência registrada: a operação 5 do arquivo é "1, 0, E, 2" — código 0, ou seja,
    criar. Mas o texto da saída esperada no PDF fala em "deletar o arquivo E". Seguimos
    a regra normativa da seção 1.4 (0 = criar, 1 = deletar), então a operação 5 cria E
    nos blocos 8 e 9, e o mapa termina com E E em vez de 0 0.

    Para reproduzir o PDF ao pé da letra, troque a linha 5 do arquivo por "1, 1, E" e o
    mapa final volta a ser 0 0 nos dois últimos blocos.
    """
    from filesystem import FileSystem

    sistema = FileSystem(disk_file(DISCO_EXEMPLO))
    processos = [
        make_process(pid=0, priority=0, max_frames=4),
        make_process(pid=1, priority=0, max_frames=8),
    ]

    sistema.execute(processos)

    saida = capsys.readouterr().out

    assert "Sistema de arquivos =>" in saida
    assert "Operação 1 =>" in saida
    assert "não pode criar o arquivo A" in saida
    assert "deletou o arquivo X" in saida
    assert "O processo 2 não existe." in saida
    assert "criou o arquivo D (blocos 0, 1 e 2)" in saida
    assert "criou o arquivo E (blocos 8 e 9)" in saida
    assert _mapa(saida) == ["D", "D", "D", "Y", "0", "Z", "Z", "Z", "E", "E"]