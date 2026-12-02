"""Testes de fluxo completo (end-to-end) a partir de main.py.

Exercitam o pseudo-SO completo com cenários baseados na especificação:
- exemplo oficial da especificação (págs. 5-7 do PDF);
- processos de usuário com MLFQ, preempção, aging, disputa de E/S e permissões;
- prioridade absoluta de tempo real (sem preempção), isolamento de partições,
  rejeições e bloqueio de operações de arquivo para processos rejeitados;
- validações de argumentos e erros de entrada na CLI (main.py).
"""

from pathlib import Path

import main

EXAMPLES_DIR = Path(__file__).parent / "examples"


def _run_scenario(folder_name: str, capsys):
    scenario = EXAMPLES_DIR / folder_name
    exit_code = main.main(
        [
            "main.py",
            str(scenario / "processes.txt"),
            str(scenario / "files.txt"),
            str(scenario / "string.txt"),
        ]
    )
    captured = capsys.readouterr()
    return exit_code, captured.out, captured.err


def test_e2e_specification_example(capsys):
    code, out, err = _run_scenario("e2e_spec", capsys)

    assert code == 0
    assert err == ""

    # Execução FIFO de tempo real sem preempção.
    assert "P0 STARTED" in out
    assert "P0 instruction 3/3" in out
    assert "P0 FINISHED" in out
    assert "P1 STARTED" in out
    assert "P1 instruction 2/2" in out
    assert "P1 FINISHED" in out
    assert out.index("P0 FINISHED") < out.index("P1 STARTED")

    # Faltas de página exatas do exemplo da especificação.
    assert "P0 = 7 faltas de páginas" in out
    assert "P1 = 15 faltas de páginas" in out

    # Operações de arquivo e mapa final do disco (com 0 nos blocos vazios).
    assert "Operação 1 => Falha" in out
    assert "Operação 2 => Sucesso" in out
    assert "Operação 3 => Falha" in out
    assert "Operação 4 => Sucesso" in out
    assert "Operação 5 => Falha" in out
    assert "(blocos 0, 1 e 2)" in out
    assert "| D | D | D | Y | 0 | Z | Z | Z | 0 | 0 |" in out

    # Todos os módulos devem terminar limpos.
    assert "Memória: 20/20 frames livres" in out
    assert "E/S: todos os recursos disponíveis" in out
    assert "Filas: vazias" in out


def test_e2e_mlfq_aging_io_and_user_file_permissions(capsys):
    code, out, err = _run_scenario("e2e_mlfq_aging_io", capsys)

    assert code == 0
    assert err == ""

    # Preempção com realimentação entre filas de usuário (1 -> 2 -> 3).
    assert "P0 preemptado (prioridade 1 -> 2)" in out
    assert "P1 preemptado (prioridade 1 -> 2)" in out

    # Aging promove P2 que aguardava na fila 3.
    assert "P2 promovido por aging: prioridade 3 -> 2" in out

    # P4 chega em t=1 e aguarda memória/scanner ocupados por P0 até ser admitido.
    assert "P4 aguardando na fila global" in out
    assert "P4 criado (usuário)" in out
    assert "P4 FINISHED" in out

    # Permissões de arquivo de usuário: só deleta arquivo criado por si mesmo.
    assert "Operação 1 => Sucesso" in out  # P0 cria A (blocos 2, 3 e 4)
    assert "Operação 2 => Falha" in out    # P1 não pode deletar X (inicial)
    assert "Operação 3 => Falha" in out    # P1 não pode deletar A (dono P0)
    assert "Operação 4 => Sucesso" in out  # P0 deleta A
    assert "Operação 5 => Sucesso" in out  # P4 cria B (blocos 2 e 3)
    assert "| X | X | B | B | 0 | 0 | 0 | 0 |" in out

    # Todos os módulos devem terminar limpos.
    assert "Memória: 20/20 frames livres" in out
    assert "E/S: todos os recursos disponíveis" in out
    assert "Filas: vazias" in out


def test_e2e_real_time_priority_partitions_and_rejections(capsys):
    code, out, err = _run_scenario("e2e_rt_and_rejections", capsys)

    assert code == 0
    assert err == ""

    # P0 (usuário, 6 frames) usa partição 8-19; P1 (tempo real, 8 frames) usa 0-7.
    assert "P0 reservou frames 08-13" in out
    assert "P1 reservou frames 00-07" in out

    # P1 (tempo real) roda seus 3 ticks sem sofrer preempção antes de P0 terminar.
    assert out.index("P0 instruction 1/4") < out.index("P1 STARTED")
    assert out.index("P1 FINISHED") < out.index("P0 instruction 2/4")
    assert "P1 preemptado" not in out

    # Rejeições obrigatórias: tempo real com E/S e working set maior que a partição.
    assert "P2 rejeitado (tempo real): Tempo real com IO" in out
    assert "P3 rejeitado (usuário): Sem memória suficiente." in out
    assert "P4 rejeitado (tempo real): Sem memória suficiente." in out

    # P2 foi rejeitado, logo não pode deletar X; P1 (tempo real válido) pode; P0 cria A.
    assert "Operação 1 => Falha" in out
    assert "Operação 2 => Sucesso" in out
    assert "Operação 3 => Sucesso" in out
    assert "| A | A | A | A | 0 | 0 |" in out

    assert "Memória: 20/20 frames livres" in out
    assert "E/S: todos os recursos disponíveis" in out
    assert "Filas: vazias" in out


def test_main_cli_wrong_argument_count(capsys):
    code = main.main(["main.py", "only_one.txt"])
    captured = capsys.readouterr()

    assert code == 1
    assert "uso:" in captured.err


def test_main_cli_missing_file_returns_error(capsys):
    code = main.main(
        [
            "main.py",
            str(EXAMPLES_DIR / "nao_existe.txt"),
            str(EXAMPLES_DIR / "files_initial.txt"),
            str(EXAMPLES_DIR / "reference_strings_valid.txt"),
        ]
    )
    captured = capsys.readouterr()

    assert code == 1
    assert "erro ao ler arquivo de entrada" in captured.err


def test_main_cli_mismatched_reference_strings_count(capsys):
    # e2e_spec/processes.txt tem 2 processos; e2e_mlfq_aging_io/string.txt tem 4 linhas.
    code = main.main(
        [
            "main.py",
            str(EXAMPLES_DIR / "e2e_spec" / "processes.txt"),
            str(EXAMPLES_DIR / "e2e_spec" / "files.txt"),
            str(EXAMPLES_DIR / "e2e_mlfq_aging_io" / "string.txt"),
        ]
    )
    captured = capsys.readouterr()

    assert code == 1
    assert "erro no arquivo de entrada" in captured.err
