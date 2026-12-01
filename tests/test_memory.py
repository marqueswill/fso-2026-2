"""Testes do módulo de gerência de memória (memory.py).

Cobrem a partição de frames, a pré-carga, o LRU de escopo local e os
totais de faltas de página do exemplo da especificação.

A fábrica de Process vem da fixture make_process, definida em tests/conftest.py.
As strings de referência do exemplo ficam locais porque conftest não é
importável como módulo.
"""

import pytest

from pseudo_so.memory import MemoryError, MemoryManager
from process import Process

# Strings de referência do exemplo da especificação.
REFERENCE_P0 = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
REFERENCE_P1 = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 1, 0,
                2, 8, 9, 10, 11, 12, 9, 7, 8, 3, 0, 1, 15]


def _manager(*reference_strings) -> MemoryManager:
    return MemoryManager(list(reference_strings))


# ----------------------------------------------------------------------
# Alocação e pré-carga
# ----------------------------------------------------------------------

def test_allocate_reserves_working_set_and_preloads_first_page(make_process):
    manager = _manager(REFERENCE_P0)
    process = make_process(pid=0, priority=1, max_frames=4)

    assert manager.allocate(process) is True
    assert process.pages_allocated == 1
    assert manager.free_frames(is_real_time=False) == 8


def test_preload_is_not_counted_as_page_fault(make_process):
    manager = _manager([5, 5, 5])
    process = make_process(pid=0, priority=1, max_frames=4)

    manager.allocate(process)

    assert manager.run_references(process) == 0
    assert manager.page_faults(0) == 0


def test_double_allocation_raises(make_process):
    manager = _manager(REFERENCE_P0)
    process = make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    with pytest.raises(MemoryError):
        manager.allocate(process)


# ----------------------------------------------------------------------
# Particionamento de frames
# ----------------------------------------------------------------------

def test_user_process_never_receives_real_time_frames(make_process):
    manager = _manager([1, 2, 3])
    process = make_process(pid=0, priority=1, max_frames=3)

    manager.allocate(process)

    assert manager.free_frames(is_real_time=True) == 8
    assert manager.free_frames(is_real_time=False) == 9


def test_can_allocate_respects_partition_boundaries(make_process):
    manager = _manager([1], [1])

    assert manager.can_allocate(make_process(pid=0, priority=1, max_frames=13)) is False
    assert manager.can_allocate(make_process(pid=1, priority=0, max_frames=9)) is False
    assert manager.can_allocate(make_process(pid=2, priority=1, max_frames=12)) is True


def test_allocate_refused_when_working_set_exceeds_free_frames(make_process):
    manager = _manager([1, 2], [1, 2])
    first = make_process(pid=0, priority=1, max_frames=8)
    second = make_process(pid=1, priority=1, max_frames=8)

    assert manager.allocate(first) is True
    assert manager.allocate(second) is False
    assert manager.free_frames(is_real_time=False) == 4


# ----------------------------------------------------------------------
# LRU de escopo local
# ----------------------------------------------------------------------

def test_hit_does_not_change_fault_counter(make_process):
    manager = _manager([1, 1])
    process = make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    assert manager.reference(process, 1) is False
    assert manager.page_faults(0) == 0


def test_lru_local_evicts_the_least_recently_used_page(make_process):
    manager = _manager([1, 2, 3, 4, 5, 1])
    process = make_process(pid=0, priority=1, max_frames=4)
    manager.allocate(process)

    for page in (2, 3, 4):
        manager.reference(process, page)

    assert manager.reference(process, 5) is True
    assert manager.page_faults(0) == 4

    assert manager.reference(process, 1) is True
    assert manager.page_faults(0) == 5


def test_second_chance_is_not_granted_after_eviction(make_process):
    manager = _manager([1, 2, 1])
    process = make_process(pid=0, priority=1, max_frames=2)
    manager.allocate(process)

    assert manager.reference(process, 2) is True
    assert manager.page_faults(0) == 1

    assert manager.reference(process, 3) is True
    assert manager.reference(process, 1) is True
    assert manager.page_faults(0) == 3


def test_reference_to_unallocated_process_raises(make_process):
    manager = _manager(REFERENCE_P0)
    process = make_process(pid=0, priority=1, max_frames=4)

    with pytest.raises(MemoryError):
        manager.reference(process, 1)


# ----------------------------------------------------------------------
# Liberação e relatório
# ----------------------------------------------------------------------

def test_release_frees_frames_and_preserves_fault_count(make_process):
    manager = _manager(REFERENCE_P0)
    process = make_process(pid=0, priority=1, max_frames=4)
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

def test_page_faults_match_specification_example(make_process):
    # Os dois processos do exemplo são de tempo real e executam em sequência:
    # P0 ocupa 4 dos 8 frames reservados, termina, libera, e só então P1 é
    # admitido com 8 frames.
    manager = _manager(REFERENCE_P0, REFERENCE_P1)
    p0 = make_process(pid=0, priority=0, max_frames=4)
    p1 = make_process(pid=1, priority=0, max_frames=8)

    assert manager.allocate(p0) is True
    manager.run_references(p0)
    assert manager.page_faults(0) == 7
    manager.release(p0)

    assert manager.allocate(p1) is True
    manager.run_references(p1)
    assert manager.page_faults(1) == 15