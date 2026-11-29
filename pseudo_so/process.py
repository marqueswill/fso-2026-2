# =================================================================================================
# MÓDULO DE PROCESSOS (process)
# =================================================================================================
#
# Classes e estruturas de dados relativas ao processo. Basicamente, mantém informações
# específicas do processo.
#
# Quanto menor for o valor da prioridade atribuída a um processo, maior será a sua prioridade no
# escalonamento. Dessa forma, os processos de tempo real, que são os mais prioritários, terão
# prioridade definida como 0 (zero). Processos de usuário têm prioridade de 1 a 3.
# =================================================================================================

from dataclasses import dataclass, field
from enum import Enum

REAL_TIME_PRIORITY = 0
LOWEST_USER_PRIORITY = 3

class ProcessState(Enum):
    NEW = "new"  # criado, aguardando admissão na fila global
    BLOCKED = "blocked"  # na fila mas sendo bloqueado
    READY = "ready"  # na fila e pronto pra ser processado
    RUNNING = "running"  # está sendo processado


@dataclass
class Process:
    # dados do processes.txt
    pid: int  # posição da linha no processes.txt, começando em 0
    start_time: int
    priority: int  # 0 a 3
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
    def is_finished(self) -> bool:
        """Se o processo já consumiu todo o seu tempo de processador."""
        return self.remaining_time == 0

    @property
    def is_real_time(self) -> bool:
        """Se o processo é de tempo real (prioridade 0)."""
        return self.priority == REAL_TIME_PRIORITY

    @property
    def uses_io(self) -> bool:
        """Se o processo requisita algum recurso de E/S."""
        return self.printer or self.scanner or self.modem or self.sata

    @property
    def executed_instructions(self) -> int:
        """Quantidade de instruções (ticks) já executadas."""
        return self.cpu_time - self.remaining_time

    def execute_instruction(self) -> int:
        """Consome um tick e devolve o número da instrução executada.

        Raises:
            RuntimeError: se o processo já terminou.
        """
        if self.is_finished:
            raise RuntimeError(f"P{self.pid} já terminou e não pode executar.")
        self.remaining_time -= 1
        self.wait_time = 0
        return self.executed_instructions
