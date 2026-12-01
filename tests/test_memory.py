"""Testes do módulo de gerência de memória (memory.py).

Cobrem a partição de frames, a pré-carga, o LRU de escopo local e os
totais de faltas de página do exemplo da especificação.

Usa as fixtures make_process, make_memory, reference_p0 e reference_p1,
definidas em tests/conftest.py.
"""

import pytest

from memory import MemoryError

# ----------------------------------------------------------------------
# Alocação e pré-carga
# ----------------------------------------------------------------------


def test_allocate_reserves_working_set_and_preloads_first_page(
    make_memory, make_process, reference_p0
):
    manager = make_memory(reference_p0)
    process = make_process(pid=0, priority=1, max_frames=4)

    assert manager.allocate(process) is True
    assert process.pages_allocated == 1
    assert manager.free_frames(is_real_time=False) == 8


def test_preload_is_not_counted_as_page_fault(make_memory, make_process):
    manager = make_memory([5, 5, 5])
    process = make_process(pid=0, priority=1, max_frames=4)

    manager.allocate(process)

    # A primeira página vem da pré-carga; as demais acertam a mesma página.
    assert manager.run_references(process) == 0
    assert manager.page_faults(0) == 0


def test_double_allocation_raises(make_memory, make_process, reference_p0):
    manager = make_memory(reference_p0)
    process = make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    with pytest.raises(MemoryError):
        manager.allocate(process)


# ----------------------------------------------------------------------
# Particionamento de frames
# ----------------------------------------------------------------------


def test_user_process_never_receives_real_time_frames(make_memory, make_process):
    manager = make_memory([1, 2, 3])
    process = make_process(pid=0, priority=1, max_frames=3)

    manager.allocate(process)

    assert manager.free_frames(is_real_time=True) == 8
    assert manager.free_frames(is_real_time=False) == 9


def test_can_allocate_respects_partition_boundaries(make_memory, make_process):
    manager = make_memory([1], [1], [1])

    # 13 frames excedem a partição de usuário, mesmo com a memória livre.
    assert manager.can_allocate(make_process(pid=0, priority=1, max_frames=13)) is False
    # 9 frames excedem a partição de tempo real.
    assert manager.can_allocate(make_process(pid=1, priority=0, max_frames=9)) is False
    # 12 frames cabem exatamente na partição de usuário.
    assert manager.can_allocate(make_process(pid=2, priority=1, max_frames=12)) is True


def test_can_ever_allocate_ignores_current_occupation(make_memory, make_process):
    manager = make_memory([1], [1])
    first = make_process(pid=0, priority=1, max_frames=10)
    second = make_process(pid=1, priority=1, max_frames=5)

    manager.allocate(first)

    # Não cabe agora (só restam 2 frames de usuário), mas caberia com a partição vazia.
    assert manager.can_allocate(second) is False
    assert manager.can_ever_allocate(second) is True


def test_can_ever_allocate_rejects_working_set_larger_than_partition(
    make_memory, make_process
):
    manager = make_memory()

    assert (
        manager.can_ever_allocate(make_process(pid=0, priority=1, max_frames=13))
        is False
    )
    assert (
        manager.can_ever_allocate(make_process(pid=1, priority=0, max_frames=9))
        is False
    )
    assert (
        manager.can_ever_allocate(make_process(pid=2, priority=0, max_frames=8)) is True
    )


def test_allocate_refused_when_working_set_exceeds_free_frames(
    make_memory, make_process
):
    manager = make_memory([1, 2], [1, 2])
    first = make_process(pid=0, priority=1, max_frames=8)
    second = make_process(pid=1, priority=1, max_frames=8)

    assert manager.allocate(first) is True
    assert manager.allocate(second) is False
    assert manager.free_frames(is_real_time=False) == 4


# ----------------------------------------------------------------------
# LRU de escopo local
# ----------------------------------------------------------------------


def test_hit_does_not_change_fault_counter(make_memory, make_process):
    manager = make_memory([1, 1])
    process = make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    assert manager.reference(process, 1) is False
    assert manager.page_faults(0) == 0


def test_lru_local_evicts_the_least_recently_used_page(make_memory, make_process):
    manager = make_memory([1, 2, 3, 4, 5, 1])
    process = make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    # Preenche os 4 frames: pré-carga da página 1, depois 2, 3 e 4.
    for page in (2, 3, 4):
        manager.reference(process, page)

    # A página 1 é a menos recentemente usada e deve sair.
    assert manager.reference(process, 5) is True
    assert manager.page_faults(0) == 4

    # Como a página 1 saiu, referenciá-la de novo gera falta.
    assert manager.reference(process, 1) is True
    assert manager.page_faults(0) == 5


def test_preloaded_page_is_evicted_when_not_used_again(make_memory, make_process):
    manager = make_memory([1, 2, 1])
    process = make_process(pid=0, priority=1, max_frames=2)
    manager.allocate(process)

    # Pré-carga da página 1 ocupa um frame; a página 2 ocupa o segundo.
    assert manager.reference(process, 2) is True
    assert manager.page_faults(0) == 1

    # A página 1 não foi tocada depois da carga, então é a vítima.
    assert manager.reference(process, 3) is True
    assert manager.reference(process, 1) is True
    assert manager.page_faults(0) == 3


def test_local_replacement_does_not_evict_other_process_pages(
    make_memory, make_process
):
    manager = make_memory([1], [9])
    first = make_process(pid=0, priority=1, max_frames=1)
    second = make_process(pid=1, priority=1, max_frames=1)
    manager.allocate(first)
    manager.allocate(second)

    # P0 troca de página várias vezes; a página 9 de P1 continua carregada.
    for page in (2, 3, 4):
        manager.reference(first, page)

    assert manager.reference(second, 9) is False
    assert manager.page_faults(1) == 0


def test_reference_to_unallocated_process_raises(
    make_memory, make_process, reference_p0
):
    manager = make_memory(reference_p0)
    process = make_process(pid=0, priority=1, max_frames=4)

    with pytest.raises(MemoryError):
        manager.reference(process, 1)


# ----------------------------------------------------------------------
# Liberação e relatório
# ----------------------------------------------------------------------


def test_release_frees_frames_and_preserves_fault_count(
    make_memory, make_process, reference_p0
):
    manager = make_memory(reference_p0)
    process = make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)
    manager.run_references(process)

    faults_before = manager.page_faults(0)
    manager.release(process)

    assert manager.free_frames(is_real_time=False) == 12
    assert process.pages_allocated == 0
    assert manager.page_faults(0) == faults_before


def test_print_report_lists_every_process(make_memory, make_process, capsys):
    manager = make_memory([1, 2, 3], [1])
    allocated = make_process(pid=0, priority=1, max_frames=1)
    never_allocated = make_process(pid=1, priority=1, max_frames=1)
    manager.allocate(allocated)
    manager.run_references(allocated)

    manager.print_report([allocated, never_allocated])

    output = capsys.readouterr().out
    assert "Número de Faltas de Páginas por processo:" in output
    assert "P0 = 2 faltas de páginas" in output
    assert "P1 = 0 faltas de páginas" in output


# ----------------------------------------------------------------------
# Validação contra o exemplo da especificação
# ----------------------------------------------------------------------


def test_page_faults_match_specification_example(
    make_memory, make_process, reference_p0, reference_p1
):
    # Os processos do exemplo são ambos de tempo real e executam em sequência:
    # P0 ocupa 4 dos 8 frames reservados, termina, libera, e só então P1 é
    # admitido com 8 frames. Sem o release, a partição de 8 frames seria
    # insuficiente para os dois ao mesmo tempo.
    manager = make_memory(reference_p0, reference_p1)
    p0 = make_process(pid=0, priority=0, max_frames=4)
    p1 = make_process(pid=1, priority=0, max_frames=8)

    assert manager.allocate(p0) is True
    manager.run_references(p0)
    assert manager.page_faults(0) == 7
    manager.release(p0)

    assert manager.allocate(p1) is True
    manager.run_references(p1)
    assert manager.page_faults(1) == 15
