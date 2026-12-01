"""Testes do módulo de recursos de E/S (resources.py).

Verificam a alocação exclusiva, a liberação e o esgotamento de cada
dispositivo. O gerenciador trabalha com quantidades fixas: 2 impressoras,
1 scanner, 1 modem e 2 dispositivos SATA.

Usa a fixture make_process, definida em tests/conftest.py.
"""

import pytest

from process import Process
from resources import (
    DoubleResourceAllocation,
    NoAvailableResources,
    Resource,
    ResourceManager,
)


# ----------------------------------------------------------------------
# Alocação
# ----------------------------------------------------------------------

def test_allocate_decrements_requested_resources(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, printer=True, scanner=True)

    manager.allocate(process)

    assert manager.available[Resource.PRINTER] == 1
    assert manager.available[Resource.SCANNER] == 0
    assert manager.available[Resource.MODEM] == 1
    assert manager.available[Resource.SATA] == 2
    assert 0 in manager.holders


def test_process_without_requests_allocates_nothing(make_process):
    manager = ResourceManager()
    process = make_process(pid=0)

    assert manager.can_allocate(process) is True
    manager.allocate(process)

    assert manager.available == dict(ResourceManager.TOTAL)
    assert 0 in manager.holders


def test_two_printers_serve_two_processes(make_process):
    manager = ResourceManager()
    first = make_process(pid=0, printer=True)
    second = make_process(pid=1, printer=True)

    manager.allocate(first)
    manager.allocate(second)

    assert manager.available[Resource.PRINTER] == 0


def test_third_printer_request_is_refused(make_process):
    manager = ResourceManager()
    for pid in range(2):
        manager.allocate(make_process(pid=pid, printer=True))

    third = make_process(pid=2, printer=True)

    assert manager.can_allocate(third) is False
    with pytest.raises(NoAvailableResources):
        manager.allocate(third)


def test_scanner_is_exclusive(make_process):
    manager = ResourceManager()
    manager.allocate(make_process(pid=0, scanner=True))

    second = make_process(pid=1, scanner=True)

    assert manager.can_allocate(second) is False
    with pytest.raises(NoAvailableResources):
        manager.allocate(second)


def test_modem_is_exclusive(make_process):
    manager = ResourceManager()
    manager.allocate(make_process(pid=0, modem=True))

    assert manager.can_allocate(make_process(pid=1, modem=True)) is False


def test_sata_supports_two_processes(make_process):
    manager = ResourceManager()
    manager.allocate(make_process(pid=0, sata=True))
    manager.allocate(make_process(pid=1, sata=True))

    assert manager.available[Resource.SATA] == 0
    assert manager.can_allocate(make_process(pid=2, sata=True)) is False


def test_double_allocation_raises(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, printer=True)
    manager.allocate(process)

    with pytest.raises(DoubleResourceAllocation):
        manager.allocate(process)


# ----------------------------------------------------------------------
# Liberação
# ----------------------------------------------------------------------

def test_release_restores_resources(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, printer=True, scanner=True,
                           modem=True, sata=True)

    manager.allocate(process)
    manager.release(process)

    assert manager.available == dict(ResourceManager.TOTAL)
    assert 0 not in manager.holders


def test_release_frees_slot_for_another_process(make_process):
    manager = ResourceManager()
    first = make_process(pid=0, scanner=True)
    manager.allocate(first)

    second = make_process(pid=1, scanner=True)
    assert manager.can_allocate(second) is False

    manager.release(first)

    assert manager.can_allocate(second) is True
    manager.allocate(second)
    assert manager.available[Resource.SCANNER] == 0


def test_release_of_unallocated_process_is_noop(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, printer=True)

    manager.release(process)

    assert manager.available == dict(ResourceManager.TOTAL)
    assert manager.holders == set()


def test_release_is_idempotent(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, printer=True)
    manager.allocate(process)

    manager.release(process)
    manager.release(process)

    assert manager.available[Resource.PRINTER] == 2


def test_release_after_aging_returns_the_same_resources(make_process):
    """O aging altera current_priority, mas não priority.

    Como is_real_time depende de priority, o conjunto de recursos devolvido
    em release é sempre igual ao consumido em allocate.
    """
    manager = ResourceManager()
    process = make_process(pid=0, printer=True, priority=2)

    manager.allocate(process)
    process.current_priority = 1  # o que o aging faz

    manager.release(process)

    assert manager.available == dict(ResourceManager.TOTAL)


# ----------------------------------------------------------------------
# Regra de tempo real
# ----------------------------------------------------------------------

def test_real_time_process_does_not_receive_io(make_process):
    """Processos de tempo real não usam E/S, conforme a especificação."""
    manager = ResourceManager()
    real_time = make_process(pid=0, printer=True, scanner=True, priority=0)

    assert manager.can_allocate(real_time) is True
    manager.allocate(real_time)

    assert manager.available == dict(ResourceManager.TOTAL)
    assert 0 in manager.holders