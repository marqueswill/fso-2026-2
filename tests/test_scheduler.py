import pytest

from process import Process, ProcessState
from scheduler import AGING_LIMIT, ProcessQueue, Scheduler, SchedulerError


def _make_process(pid: int = 0, priority: int = 1, cpu_time: int = 3) -> Process:
    return Process(
        pid=pid,
        start_time=0,
        priority=priority,
        cpu_time=cpu_time,
        max_frames=4,
        printer=False,
        scanner=False,
        modem=False,
        sata=False,
    )


def test_process_queue_fifo():
    queue = ProcessQueue()
    p0 = _make_process(pid=0)
    p1 = _make_process(pid=1)

    assert queue.is_empty
    queue.push(p0)
    queue.push(p1)
    assert len(queue) == 2

    assert queue.pop() == p0
    assert queue.pop() == p1


def test_submit_and_admit():
    scheduler = Scheduler()
    p0 = _make_process(pid=0, priority=1)

    scheduler.submit(p0)
    assert p0.state == ProcessState.READY
    assert scheduler.waiting() == [p0]
    assert not scheduler.has_ready

    scheduler.admit(p0)
    assert scheduler.waiting() == []
    assert scheduler.has_ready
    assert p0.state == ProcessState.READY


def test_admit_possible_blocks_only_same_class():
    scheduler = Scheduler()
    u1 = _make_process(pid=0, priority=1)
    u2 = _make_process(pid=1, priority=1)
    rt = _make_process(pid=2, priority=0)

    for process in (u1, u2, rt):
        scheduler.submit(process)

    admitted = scheduler.admit_possible(lambda p: p is not u1)

    assert admitted == [rt]
    assert rt.state == ProcessState.READY
    assert u1.state == ProcessState.BLOCKED
    assert scheduler.waiting() == [u1, u2]


def test_reject_removes_from_global_queue():
    scheduler = Scheduler()
    p0 = _make_process(pid=0)

    scheduler.submit(p0)
    scheduler.reject(p0)

    assert scheduler.waiting() == []


def test_next_process_priority_order():
    scheduler = Scheduler()
    p3 = _make_process(pid=0, priority=3)
    p1 = _make_process(pid=1, priority=1)
    p2 = _make_process(pid=2, priority=2)
    rt = _make_process(pid=3, priority=0)

    for process in (p3, p1, p2, rt):
        scheduler.submit(process)
        scheduler.admit(process)

    assert scheduler.next_process() == rt
    assert rt.state == ProcessState.RUNNING
    assert scheduler.next_process() == p1
    assert scheduler.next_process() == p2
    assert scheduler.next_process() == p3
    assert scheduler.next_process() is None


def test_return_process_real_time_keeps_front_without_preemption():
    scheduler = Scheduler()
    rt1 = _make_process(pid=0, priority=0, cpu_time=2)
    rt2 = _make_process(pid=1, priority=0, cpu_time=2)

    for process in (rt1, rt2):
        scheduler.submit(process)
        scheduler.admit(process)

    running = scheduler.next_process()
    running.execute_instruction()
    scheduler.return_process(running)

    assert running.state == ProcessState.READY
    assert scheduler.next_process() == rt1


def test_return_process_finished_exits_scheduler():
    scheduler = Scheduler()
    p0 = _make_process(pid=0, priority=1, cpu_time=1)

    scheduler.submit(p0)
    scheduler.admit(p0)

    running = scheduler.next_process()
    running.execute_instruction()
    scheduler.return_process(running)

    assert not scheduler.has_ready


def test_preempt_demotes_user_and_rejects_real_time():
    scheduler = Scheduler()
    user = _make_process(pid=0, priority=2)
    rt = _make_process(pid=1, priority=0)

    scheduler.preempt(user)
    assert user.current_priority == 3
    assert user.state == ProcessState.READY

    scheduler.preempt(user)
    assert user.current_priority == 3

    with pytest.raises(SchedulerError):
        scheduler.preempt(rt)


def test_apply_aging_promotes_after_limit():
    scheduler = Scheduler()
    p0 = _make_process(pid=0, priority=3)

    scheduler.submit(p0)
    scheduler.admit(p0)

    for _ in range(AGING_LIMIT - 1):
        scheduler.apply_aging()
    assert p0.current_priority == 3

    scheduler.apply_aging()
    assert p0.current_priority == 2
    assert p0.wait_time == 0
