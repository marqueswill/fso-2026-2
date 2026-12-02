"""Testes do módulo do sistema de arquivos (filesystem.py).

Cobrem carga inicial do disco, alocação contígua first-fit, criação/deleção,
regras de permissão (tempo real vs. usuário), processos rejeitados e o exemplo
da especificação.
"""

from pathlib import Path

from filesystem import FileSystem
from input_parser import parse_files

EXAMPLES_DIR = Path(__file__).parent / "examples"


def _load(name):
    return FileSystem(*parse_files(f"{EXAMPLES_DIR}/{name}"))


def test_initial_disk_population():
    fs = _load("files_initial.txt")

    assert fs.total_blocks == 10
    assert fs.files == ["X", "Y", "Z"]
    assert fs.disk_blocks == ["X", "X", 0, "Y", 0, "Z", "Z", "Z", 0, 0]


def test_parse_files_ignores_blank_lines():
    fs = _load("files_with_blank_lines.txt")

    assert fs.total_blocks == 6
    assert fs.disk_blocks == ["X", "X", 0, 0, 0, 0]
    assert fs.operations == [{"pid": 0, "op": 0, "name": "A", "size": 2}]


def test_first_fit_chooses_first_contiguous_hole():
    # Blocos livres: [0, 1] (tam 2) e [3, 4, 5] (tam 3).
    fs = _load("files_first_fit.txt")

    assert fs.first_fit(2) == [True, 0]
    assert fs.first_fit(3) == [True, 3]
    assert fs.first_fit(4) == [False, None]


def test_first_fit_rejects_non_positive_size():
    fs = _load("files_empty.txt")

    assert fs.first_fit(0) == [False, None]
    assert fs.first_fit(-2) == [False, None]


def test_create_file_formats_single_and_multiple_blocks(make_process):
    fs = _load("files_create_blocks.txt")
    p0 = make_process(pid=0, priority=1)

    results = fs.execute([p0], set())

    assert results[0].success is True
    assert "(bloco 0)" in results[0].message
    assert results[1].success is True
    assert "(blocos 1, 2 e 3)" in results[1].message
    assert fs.disk_blocks == ["A", "B", "B", "B", 0, 0]


def test_create_file_summarizes_long_block_range(make_process):
    fs = _load("files_create_long.txt")
    p0 = make_process(pid=0, priority=1)

    results = fs.execute([p0], set())

    assert results[0].success is True
    assert "(blocos 0 a 48)" in results[0].message


def test_create_file_fails_when_duplicate_or_fragmented(make_process):
    # 4 blocos livres no total, mas separados em dois buracos de 2.
    fs = _load("files_duplicate_and_fragmented.txt")
    p0 = make_process(pid=0, priority=1)

    results = fs.execute([p0], set())

    assert results[0].success is False
    assert results[1].success is False
    assert fs.disk_blocks == [0, 0, "X", 0, 0]


def test_real_time_can_delete_initial_and_user_files(make_process):
    fs = _load("files_real_time_delete.txt")
    rt = make_process(pid=0, priority=0)
    user = make_process(pid=1, priority=1)

    results = fs.execute([rt, user], set())

    assert [r.success for r in results] == [True, True, True]
    assert fs.disk_blocks == [0, 0, 0, 0, 0, 0]
    assert fs.files == []


def test_user_can_delete_only_own_files(make_process):
    fs = _load("files_user_permissions.txt")
    u1 = make_process(pid=1, priority=1)
    u2 = make_process(pid=2, priority=2)

    results = fs.execute([u1, u2], set())

    assert results[0].success is True  # u1 cria A
    assert results[1].success is False  # u2 não pode deletar arquivo inicial X
    assert results[2].success is False  # u2 não pode deletar A (dono é u1)
    assert results[3].success is True  # u1 deleta seu próprio arquivo A
    assert fs.disk_blocks == ["X", "X", 0, 0, 0, 0]


def test_user_delete_nonexistent_file_reports_not_found(make_process):
    fs = _load("files_delete_nonexistent.txt")
    user = make_process(pid=1, priority=1)

    results = fs.execute([user], set())

    assert results[0].success is False
    assert "não existe" in results[0].message


def test_operation_by_nonexistent_process_fails(make_process):
    fs = _load("files_nonexistent_process.txt")
    p0 = make_process(pid=0, priority=0)

    results = fs.execute([p0], set())

    assert results[0].success is False
    assert fs.disk_blocks == [0, 0, 0, 0]


def test_rejected_process_cannot_operate_on_files(make_process):
    fs = _load("files_create_blocks.txt")
    p0 = make_process(pid=0, priority=0)

    results = fs.execute([p0], rejected_pids={0})

    assert [r.success for r in results] == [False, False]
    assert "rejeitado" in results[0].message
    assert fs.disk_blocks == [0, 0, 0, 0, 0, 0]


def test_specification_example_end_to_end(make_process):
    fs = _load("files_spec_example.txt")
    p0 = make_process(pid=0, priority=0)
    p1 = make_process(pid=1, priority=0)

    results = fs.execute([p0, p1], set())

    assert [r.success for r in results] == [False, True, False, True, False]
    assert fs.disk_blocks == ["D", "D", "D", "Y", 0, "Z", "Z", "Z", 0, 0]
    assert results[1].disk == [0, 0, 0, "Y", 0, "Z", "Z", "Z", 0, 0]
    assert results[3].disk == ["D", "D", "D", "Y", 0, "Z", "Z", "Z", 0, 0]
