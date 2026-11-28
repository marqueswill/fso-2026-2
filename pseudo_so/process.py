from dataclasses import dataclass, field
from enum import Enum

# =================================================================================================
# MÓDULO DE PROCESSOS (process)
# =================================================================================================

REAL_TIME_PRIORITY = 0
LOWEST_USER_PRIORITY = 3

class ProcessState(Enum):
    NEW = "new"  # criado mas não chegou na fila
    BLOCKED = "blocked"  # na fila mas sendo bloqueado
    READY = "ready"  # na fila e pronto pra ser processado
    RUNNING = "running"  # está sendo processado
    FINISHED = "finished"  # encerrou


@dataclass
class Process:
    # dados do processes.txt
    pid: int # igual o número da linha no processes.txt
    start_time: int
    priority: int # 0 a 3
    cpu_time: int
    max_frames: int
    printer: bool
    scanner: bool
    modem: bool 
    sata: bool

    # estado e tempos
    state: ProcessState = field(default=ProcessState.NEW, init=False)
    current_priority: int = field(init=False)
    remaining_time: int = field(init=False)
    wait_time: int = field(default=0, init=False)
    pages_allocated: int = field(default=0, init=False)

    def __post_init__(self):
        self.current_priority = self.priority
        self.remaining_time = self.cpu_time

    @property
    def is_real_time(self) -> bool:
        """_summary_

        Returns:
            bool: _Se o processo é de tempo real_
        """

        return self.priority == REAL_TIME_PRIORITY

    @property
    def executed(self) -> int:
        """_summary_

        Returns:
            int: _O tempo de CPU já executado._
        """

        return self.cpu_time - self.remaining_time

    @property
    def uses_io(self) -> bool:
        """_summary_

        Returns:
            bool: _Se o processo é IO bound_
        """

        return bool(self.printer or self.scanner or self.modem or self.sata)
