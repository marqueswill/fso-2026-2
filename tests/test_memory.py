"""Testes do módulo de gerência de memória (memory.py).

Cobrem a partição de frames, a pré-carga, o LRU de escopo local e os
totais de faltas de página do exemplo da especificação.
"""

import pytest

from memory import MemoryError, MemoryManager
from process import Process

def _manager(*reference_strings) -> MemoryManager:
    return MemoryManager(list(reference_strings))


# ----------------------------------------------------------------------
# Alocação e pré-carga
# ----------------------------------------------------------------------

def test_allocate_reserves_working_set_and_preloads_first_page():
    manager = _manager(REFERENCE_P0)
    process = _make_process(pid=0, priority=1, max_frames=4)

    assert manager.allocate(process) is True
    assert process.pages_allocated == 1
    assert manager.free_frames(is_real_time=False) == 8


def test_preload_is_not_counted_as_page_fault():
    manager = _manager([5, 5, 5])
    process = _make_process(pid=0, priority=1, max_frames=4)

    manager.allocate(process)

    # A primeira página vem da pré-carga; as demais acertam a mesma página.
    assert manager.run_references(process) == 0
    assert manager.page_faults(0) == 0


def test_double_allocation_raises():
    manager = _manager(REFERENCE_P0)
    process = _make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    with pytest.raises(MemoryError):
        manager.allocate(process)


# ----------------------------------------------------------------------
# Particionamento de frames
# ----------------------------------------------------------------------

def test_user_process_never_receives_real_time_frames():
    manager = _manager([1, 2, 3])
    process = _make_process(pid=0, priority=1, max_frames=3)

    manager.allocate(process)

    assert manager.free_frames(is_real_time=True) == 8
    assert manager.free_frames(is_real_time=False) == 9


def test_can_allocate_respects_partition_boundaries():
    manager = _manager([1], [1])

    # 13 frames excedem a partição de usuário, mesmo com a memória livre.
    assert manager.can_allocate(_make_process(pid=0, priority=1, max_frames=13)) is False
    # 9 frames excedem a partição de tempo real.
    assert manager.can_allocate(_make_process(pid=1, priority=0, max_frames=9)) is False
    # 12 frames cabem exatamente na partição de usuário.
    assert manager.can_allocate(_make_process(pid=2, priority=1, max_frames=12)) is True


def test_allocate_refused_when_working_set_exceeds_free_frames():
    manager = _manager([1, 2], [1, 2])
    first = _make_process(pid=0, priority=1, max_frames=8)
    second = _make_process(pid=1, priority=1, max_frames=8)

    assert manager.allocate(first) is True
    assert manager.allocate(second) is False
    assert manager.free_frames(is_real_time=False) == 4


# ----------------------------------------------------------------------
# LRU de escopo local
# ----------------------------------------------------------------------

def test_hit_does_not_change_fault_counter():
    manager = _manager([1, 1])
    process = _make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    assert manager.reference(process, 1) is False
    assert manager.page_faults(0) == 0


def test_lru_local_evicts_the_least_recently_used_page():
    manager = _manager([1, 2, 3, 4, 5, 1])
    process = _make_process(pid=0, priority=1, max_frames=4)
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


def test_second_chance_is_not_granted_after_eviction():
    manager = _manager([1, 2, 1])
    process = _make_process(pid=0, priority=1, max_frames=2)
    manager.allocate(process)

    # Pré-carga da página 1 ocupa um frame; a página 2 ocupa o segundo.
    assert manager.reference(process, 2) is True
    assert manager.page_faults(0) == 1

    # A página 1 não foi tocada depois da carga, então é a vítima.
    assert manager.reference(process, 3) is True
    assert manager.reference(process, 1) is True
    assert manager.page_faults(0) == 3


def test_reference_to_unallocated_process_raises():
    manager = _manager(REFERENCE_P0)
    process = _make_process(pid=0, priority=1, max_frames=4)

    with pytest.raises(MemoryError):
        manager.reference(process, 1)


# ----------------------------------------------------------------------
# Liberação e relatório
# ----------------------------------------------------------------------

def test_release_frees_frames_and_preserves_fault_count():
    manager = _manager(REFERENCE_P0)
    process = _make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)
    manager.run_references(process)

    faults_before = manager.page_faults(0)
    manager.release(process)

    assert manager.free_frames(is_real_time=False) == 12
    assert process.pages_allocated == 0
    assert manager.page_faults(0) == faults_before


# ----------------------------------------------------------------------
# Validação contra o exemplo da especificação
# ----------------------------------------------------------------------

def test_page_faults_match_specification_example():
    # Os processos do exemplo são ambos de tempo real e executam em sequência:
    # P0 ocupa 4 dos 8 frames reservados, termina, libera, e só então P1 é
    # admitido com 8 frames. Sem o release, a partição de 8 frames seria
    # insuficiente para os dois ao mesmo tempo.
    manager = _manager(REFERENCE_P0, REFERENCE_P1)
    p0 = _make_process(pid=0, priority=0, max_frames=4)
    p1 = _make_process(pid=1, priority=0, max_frames=8)

    assert manager.allocate(p0) is True
    manager.run_references(p0)
    assert manager.page_faults(0) == 7
    manager.release(p0)

    assert manager.allocate(p1) is True
    manager.run_references(p1)
    assert manager.page_faults(1) == 15