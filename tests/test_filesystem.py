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

# Arquivo de disco do exemplo da especificação (seção 2.1.3), com as operações no fim.
# A última linha é "1, 1, E" — código 1, deletar —, que é a leitura que reproduz a saída do PDF
# ("O processo 1 não pode deletar o arquivo E porque ele não existe").
DISCO_EXEMPLO = """10
3
X, 0, 2
Y, 3, 1
Z, 5, 3
0, 0, A, 5
0, 1, X
2, 0, B, 2
0, 0, D, 3
1, 1, E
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

    primeira = sistema.operations[0]
    assert primeira.pid == 0
    assert primeira.code == 0
    assert primeira.name == "A"
    assert primeira.blocks == 5

    ultima = sistema.operations[-1]
    assert ultima.pid == 1
    assert ultima.code == 1
    assert ultima.name == "E"
    assert ultima.blocks == 0


def test_operacao_de_remocao_sem_campo_de_blocos(disk_file):
    """A linha de remoção não traz o quarto campo; o parser não pode exigir."""
    from filesystem import FileSystem

    sistema = FileSystem(disk_file("10\n0\n0, 1, X\n"))

    assert sistema.operations[0].blocks == 0
    assert sistema.operations[0].name == "X"


# ----------------------------------------------------------------------
# Criação de arquivos: alocação contígua com first-fit
# ----------------------------------------------------------------------

def test_cria_arquivo_em_bloco_livre(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 0, A, 3\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Operação 1 => Sucesso" in saida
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
    assert "Operação 1 => Falha" in saida
    assert "F" not in sistema.files


def test_criacao_falha_quando_pede_mais_blocos_que_o_disco(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "5\n0\n0, 0, A, 6\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Operação 1 => Falha" in saida
    assert "falta de espaço" in saida


def test_criacao_falha_com_nome_repetido(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n1\nA, 0, 2\n0, 0, A, 2\n"
    sistema = FileSystem(disk_file(entrada))
    sistema.execute([make_process(pid=0, priority=1)])

    saida = capsys.readouterr().out
    assert "Operação 1 => Falha" in saida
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
    assert saida.count("=> Sucesso") == 2
    assert "A" not in sistema.files
    assert _mapa(saida) == ["0"] * 10


def test_usuario_nao_deleta_arquivo_de_outro(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 0, A, 2\n1, 1, A\n"
    sistema = FileSystem(disk_file(entrada))
    processos = [make_process(pid=0, priority=1), make_process(pid=1, priority=1)]
    sistema.execute(processos)

    saida = capsys.readouterr().out
    assert "Operação 2 => Falha" in saida
    assert "não pertence ao processo 1" in saida
    assert "A" in sistema.files


def test_tempo_real_deleta_arquivo_de_outro(disk_file, make_process, capsys):
    from filesystem import FileSystem

    entrada = "10\n0\n0, 0, A, 2\n1, 1, A\n"
    sistema = FileSystem(disk_file(entrada))
    processos = [make_process(pid=0, priority=1), make_process(pid=1, priority=0)]
    sistema.execute(processos)

    saida = capsys.readouterr().out
    assert "A" not in sistema.files
    assert "Operação 2 => Sucesso" in saida
    assert "deletou o arquivo A" in saida


def test_tempo_real_deleta_arquivo_herdado_do_disco(disk_file, make_process):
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
    assert "Operação 1 => Falha" in saida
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
    assert "Operação 1 => Falha" in saida
    assert "O processo 2 não existe." in saida


# ----------------------------------------------------------------------
# Saída completa do exemplo da especificação
# ----------------------------------------------------------------------

def test_saida_do_exemplo_da_especificacao(disk_file, make_process, capsys):
    """Reproduz o bloco de saída da seção 2.1.3.

    A operação 5 é "1, 1, E" — deletar —, e falha porque E nunca foi criado
    nesta execução. É essa a leitura que fecha com o texto do PDF e com o mapa
    final "D D D Y 0 Z Z Z 0 0".

    Observação registrada no relatório: o PDF mostra, no exemplo de entrada, a
    linha "1, 0, E, 2" (criar), mas a saída esperada descreve uma remoção. O
    grupo adotou "1, 1, E" para que entrada e saída fiquem coerentes.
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
    assert "Operação 1 => Falha" in saida
    assert "O processo 0 não pode criar o arquivo A (falta de espaço)." in saida
    assert "Operação 2 => Sucesso" in saida
    assert "O processo 0 deletou o arquivo X." in saida
    assert "Operação 3 => Falha" in saida
    assert "O processo 2 não existe." in saida
    assert "Operação 4 => Sucesso" in saida
    assert "O processo 0 criou o arquivo D (blocos 0, 1 e 2)." in saida
    assert "Operação 5 => Falha" in saida
    assert "O processo 1 não pode deletar o arquivo E porque ele não existe." in saida
    assert _mapa(saida) == ["D", "D", "D", "Y", "0", "Z", "Z", "Z", "0", "0"]