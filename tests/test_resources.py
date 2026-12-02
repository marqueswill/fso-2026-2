"""Testes do módulo de gerência de recursos de E/S (resources.py).

Cobrem disponibilidade inicial, exclusividade de uso (1 scanner, 2 impressoras,
1 modem, 2 SATA), dupla alocação, atomicidade na falha e liberação.
"""

import pytest

from resources import (
    DoubleResourceAllocation,
    NoAvaliableResources,
    Resource,
    ResourceManager,
)


def test_initial_available_resources():
    manager = ResourceManager()

    assert manager.available == {
        Resource.PRINTER: 2,
        Resource.SCANNER: 1,
        Resource.MODEM: 1,
        Resource.SATA: 2,
    }
    assert manager.holders == set()


def test_allocate_and_release_single_process(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, printer=True, scanner=True, modem=True, sata=True)

    assert manager.can_allocate(process) is True
    assert manager.missing_for(process) == []

    manager.allocate(process)
    assert manager.available == {
        Resource.PRINTER: 1,
        Resource.SCANNER: 0,
        Resource.MODEM: 0,
        Resource.SATA: 1,
    }
    assert 0 in manager.holders

    manager.release(process)
    assert manager.available == ResourceManager.TOTAL
    assert manager.holders == set()


def test_exclusive_single_unit_resources(make_process):
    manager = ResourceManager()
    p0 = make_process(pid=0, scanner=True, modem=True)
    p1 = make_process(pid=1, scanner=True, modem=True)

    manager.allocate(p0)

    assert manager.can_allocate(p1) is False
    assert manager.missing_for(p1) == [Resource.SCANNER, Resource.MODEM]

    with pytest.raises(NoAvaliableResources):
        manager.allocate(p1)

    manager.release(p0)
    assert manager.can_allocate(p1) is True


def test_two_unit_resources_allow_two_holders_and_block_third(make_process):
    manager = ResourceManager()
    p0 = make_process(pid=0, printer=True, sata=True)
    p1 = make_process(pid=1, printer=True, sata=True)
    p2 = make_process(pid=2, printer=True, sata=True)

    manager.allocate(p0)
    manager.allocate(p1)

    assert manager.can_allocate(p2) is False
    assert manager.missing_for(p2) == [Resource.PRINTER, Resource.SATA]

    manager.release(p0)
    assert manager.can_allocate(p2) is True
    manager.allocate(p2)
    assert manager.available[Resource.PRINTER] == 0
    assert manager.available[Resource.SATA] == 0


def test_double_allocation_raises_without_modifying_availability(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, printer=True)

    manager.allocate(process)

    with pytest.raises(DoubleResourceAllocation):
        manager.allocate(process)

    assert manager.available[Resource.PRINTER] == 1


def test_release_unallocated_process_is_noop(make_process):
    manager = ResourceManager()
    process = make_process(pid=0, scanner=True)

    manager.release(process)

    assert manager.available == ResourceManager.TOTAL
    assert manager.holders == set()


def test_process_without_io_allocates_and_releases_cleanly(make_process):
    manager = ResourceManager()
    process = make_process(pid=0)

    assert manager.resources_from(process) == []
    assert manager.can_allocate(process) is True

    manager.allocate(process)
    assert manager.available == ResourceManager.TOTAL
    assert 0 in manager.holders

    manager.release(process)
    assert manager.holders == set()


def test_failed_allocation_does_not_partially_reserve(make_process):
    manager = ResourceManager()
    holder = make_process(pid=0, scanner=True)
    requester = make_process(pid=1, printer=True, scanner=True)

    manager.allocate(holder)

    with pytest.raises(NoAvaliableResources):
        manager.allocate(requester)

    # A impressora não deve ter sido decrementada na tentativa que falhou.
    assert manager.available[Resource.PRINTER] == 2
    assert 1 not in manager.holders
