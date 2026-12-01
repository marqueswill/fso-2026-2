# =================================================================================================
# DESPACHANTE (dispatcher)
# =================================================================================================
#
# O processo principal é o “despachante”. Esse é o primeiro processo criado na execução do problema
# e deve ser o responsável pela criação de qualquer processo.
#
# Na criação de cada processo, o
# despachante deve exibir uma mensagem de identificação contendo as seguintes informações:
#
#   • PID (int);
#   • Prioridade do processo (int);
#   • Quantidade de páginas alocadas na memória principal;
#   • Utilização de impressora (bool);
#   • Utilização de scanner (bool);
#   • Utilização de drivers (bool).
#
# O processo deve exibir alguma mensagem que indique sua execução. Contudo, isso não é
# obrigatório.
# =================================================================================================

from collections import deque
from enum import Enum

from filesystem import FileSystem
from memory import MemoryManager
from process import Process
from resources import ResourceManager
from scheduler import Scheduler


class Termination(Enum):
    FINISHED = "terminou"
    REJECTED = "rejeitado"


class RejectionReason(Enum):
    REAL_TIME_WITH_IO = "Tempo real com IO"
    NOT_ENOUGH_MEMORY = "Sem memória suficiente."


class Dispatcher:
    def __init__(
        self,
        processes: list[Process],
        memory: MemoryManager,
        resources: ResourceManager,
        filesystem: FileSystem,
        scheduler: Scheduler,
    ):
        self.clock = 0
        self.running_process = None  # processo sendo executado em um dado tick
        self.finished_processes = 0

        self.all_processes = processes

        self.pending_arrivals = deque(
            sorted(processes, key=lambda p: p.start_time)
        )  # ordena processos pelo tempo de inicialização

        self.memory = memory
        self.resources = resources
        self.filesystem = filesystem
        self.scheduler = scheduler
        self.filesystem_results = []

    def run(self):
        while not self._all_finished():
            self._handle_arrivals()
            self._admit_waiting()

            if self._is_stuck():
                self._print_stuck()
                break

            self._schedule()
            self.scheduler.apply_aging()
            self._execute()

            self.clock += 1

        # assumi que ele vai aplicar operações em batch com todos processos já criados
        self.filesystem_results = self.filesystem.execute(self.all_processes)
        self._print_report()

    def _all_finished(self):
        """Verifica se todos processos em process.txt foram finalizados."""
        return self.finished_processes == len(self.all_processes)

    def _handle_arrivals(self):
        """Adciona os processos válidos à fila global caso o tick tenha chegado nele."""
        while (
            self.pending_arrivals and self.pending_arrivals[0].start_time <= self.clock
        ):
            p = self.pending_arrivals.popleft()

            # Verifica se o processo é válido e pode entrar na fila global
            rejection_reason = self._rejection_reason(p)
            if rejection_reason is not None:
                self._finish(p, Termination.REJECTED, rejection_reason)
                continue

            self.scheduler.submit(p)

    def _admit_waiting(self):
        """Pede para o schedueler escalonar os processos que chegaram na fila global."""

        created = self.scheduler.admit_possible(self._try_reserve)
        for p in created:
            self._print_creation(p)

    def _rejection_reason(self, process: Process) -> RejectionReason | None:
        if process.is_real_time and process.uses_io:
            return RejectionReason.REAL_TIME_WITH_IO

        if not self.memory.can_ever_allocate(process):
            return RejectionReason.NOT_ENOUGH_MEMORY

        return None

    def _try_reserve(self, process: Process) -> bool:
        # Alocação de recursos deve ser feita em conjunto
        if not (
            self.memory.can_allocate(process) and self.resources.can_allocate(process)
        ):
            return False

        self.memory.allocate(process)
        self.resources.allocate(process)

        return True

    def _finish(
        self,
        process: Process,
        termination: Termination,
        reason: RejectionReason | None = None,
    ):

        # if termination == Termination.REJECTED:
        #     self.scheduler.reject(process)

        if termination == Termination.FINISHED:
            self.resources.release(process)
            self.memory.release(process)

        self._print_termination(process, termination, reason)
        self.finished_processes += 1

    def _schedule(self):
        """Pede ao schedueler o próximo processo pra rodar naquele tick. Pode ser que venha None (CPU ociosa)."""
        self.running_process = self.scheduler.next_process()

    def _execute(self):
        if self.running_process is None:
            print("CPU ociosa.")
            return

        running_process = self.running_process

        n = running_process.execute_instruction()

        if n == 1:
            self.memory.run_references(running_process)

        self._print_execution(running_process, n)

        if running_process.is_finished:
            self._finish(running_process, Termination.FINISHED)
        else:
            self.scheduler.return_process(running_process)

        self.running_process = None

    def _is_stuck(self) -> bool:
        """Lógica para verificar se a simulação travou. Em teoria, isso só deve ocorrer por conta de algum bug."""
        return (
            self.running_process is None  # CPU ociosa
            and not self.scheduler.has_ready  # Não existe processo PRONTO
            and len(self.pending_arrivals) == 0  # Não vai chegar mais processo
            and not self._all_finished()  # Ainda há processo não encerrado
        )

    def _print_creation(self, process: Process) -> None:
        """Mensagem de identificação, impressa quando o
        processo é admitido/criado."""
        print("dispatcher =>")
        print(f"    PID: {process.pid}")
        print(f"    frames: {process.max_frames}")
        print(f"    priority: {process.priority}")
        print(f"    time: {process.cpu_time}")
        print(f"    pages: {process.pages_allocated}")
        print(f"    printers: {process.printer}")
        print(f"    scanners: {process.scanner}")
        print(f"    modem: {process.modem}")
        print(f"    sata: {process.sata}")
        print()

    def _print_execution(self, process: Process, instruction: int) -> None:
        """Mensagem de execução de uma instrução."""
        if instruction == 1:
            print(f"process {process.pid} =>")
            print(f"P{process.pid} STARTED")
        print(f"P{process.pid} instruction {instruction}")

    def _print_termination(
        self,
        process: Process,
        termination: Termination,
        reason: RejectionReason | None = None,
    ) -> None:
        """Mensagem de término normal ou de rejeição (com o motivo)."""
        if termination == Termination.FINISHED:
            print(f"P{process.pid} return SIGINT")
            print()
        else:
            print(
                f"[t={self.clock}] P{process.pid} {termination.value}: {reason.value}"
            )
            print()

    def _print_stuck(self) -> None:
        """Aviso de que nenhum processo pode mais progredir."""
        print(
            f"[t={self.clock}] nenhum processo pode progredir; encerrando a simulação."
        )

    def _print_report(self) -> None:
        """Relatórios finais dos outros módulos."""
        self.filesystem.print_report(self.filesystem_results)
        self.memory.print_report(self.all_processes)
