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
from process import Process, ProcessState
from resources import ResourceManager
from scheduler import Scheduler
from logger import EventLogger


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
        logger: EventLogger,
    ):
        self.clock = 0
        self.running_process = None  # processo sendo executado em um dado tick
        self.finished_processes = 0
        self.rejected_pids: set[int] = set()

        self.all_processes = processes

        self.pending_arrivals = deque(
            sorted(processes, key=lambda p: p.start_time)
        )  # ordena processos pelo tempo de inicialização

        self.memory = memory
        self.resources = resources
        self.filesystem = filesystem
        self.scheduler = scheduler
        self.logger = logger

    def run(self):
        while not self._all_finished():
            self.logger.set_tick(self.clock)

            self._handle_arrivals()
            self._admit_waiting()

            if self._is_stuck():
                self.logger.simulation_stuck()
                break

            self._schedule()
            self.logger.process_aged(self.scheduler.apply_aging())
            self._execute()

            self.clock += 1

        # executa operações de arquivo apenas para processos válidos (não rejeitados)
        valid_processes = [
            p for p in self.all_processes if p.pid not in self.rejected_pids
        ]
        results = self.filesystem.execute(valid_processes)

        # assumi que ele vai aplicar operações em batch com todos processos já criados
        self.logger.page_faults(self.all_processes, self.memory)
        self.logger.file_operations(results)
        self.logger.disk_map(self.filesystem.disk_blocks)

        self.logger.final_state(
            self.all_processes, self.memory, self.resources, self.scheduler
        )

        self.logger.flush()

    def _all_finished(self):
        """Verifica se todos processos em process.txt foram finalizados."""
        return self.finished_processes == len(self.all_processes)

    def _handle_arrivals(self):
        """Adciona os processos válidos à fila global caso o tick tenha chegado nele."""
        while (
            self.pending_arrivals and self.pending_arrivals[0].start_time <= self.clock
        ):
            p = self.pending_arrivals.popleft()
            self.logger.process_arrived(p)

            # Verifica se o processo é válido e pode entrar na fila global
            rejection_reason = self._rejection_reason(p)
            if rejection_reason is not None:
                self._finish(p, Termination.REJECTED, rejection_reason)
                continue

            self.scheduler.submit(p)

    def _admit_waiting(self):
        """Pede para o schedueler escalonar os processos que chegaram na fila global."""

        created = self.scheduler.admit_possible(self._try_reserve)

        # Quem ficou na fila global sem nem tentar reservar está atrás de um bloqueado
        # da mesma classe (FIFO estrito na admissão).
        for p in self.scheduler.waiting():
            if p.state != ProcessState.BLOCKED:
                self.logger.process_blocked(
                    p, "aguardando processo anterior da mesma classe na fila global"
                )

        for p in created:
            self.logger.process_admitted(
                p,
                frames=self.memory.frames_of(p.pid),
                resources=self.resources.resources_from(p),
                queue=self._queue_name(p),
            )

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
            self.logger.process_blocked(process, self._block_reason(process))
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

        if termination == Termination.REJECTED:
            self.rejected_pids.add(process.pid)
            self.logger.process_rejected(process, reason)

        if termination == Termination.FINISHED:
            # captura o que o processo tinha antes de devolver, para o log
            frames = self.memory.frames_of(process.pid)
            resources = self.resources.resources_from(process)
            faults = self.memory.page_faults(process.pid)
            self.resources.release(process)
            self.memory.release(process)
            self.logger.process_finished(process, frames, resources, faults)

        self.finished_processes += 1

    def _schedule(self):
        """Pede ao schedueler o próximo processo pra rodar naquele tick. Pode ser que venha None (CPU ociosa)."""
        self.running_process = self.scheduler.next_process()

    def _execute(self):
        if self.running_process is None:
            self.logger.cpu_idle()
            return

        running_process = self.running_process
        queue = self._queue_name(running_process)  # fila de onde saiu

        n = running_process.execute_instruction()
        self.logger.instruction(running_process, n, queue)

        if n == 1:
            # mesma semântica de memory.run_references, referência a referência
            results = self.memory.run_references(running_process)

            self.logger.page_references(running_process, results)

        if running_process.is_finished:
            self._finish(running_process, Termination.FINISHED)
        else:
            old_priority = running_process.current_priority
            self.scheduler.return_process(running_process)
            self.logger.process_returned(
                running_process, old_priority, self._queue_name(running_process)
            )

        self.running_process = None

    def _queue_name(self, process: Process) -> str:
        """Nome da fila de prontos correspondente à prioridade atual do processo."""
        if process.is_real_time:
            return "fila de tempo real"
        return f"fila de usuário {process.current_priority}"

    def _block_reason(self, process: Process) -> str:
        """Explica por que o processo não pôde ser admitido agora."""
        reasons = []
        if not self.memory.can_allocate(process):
            free = self.memory.free_frames(process.is_real_time)
            reasons.append(
                f"memória ({free} frames livres, precisa de {process.max_frames})"
            )
        missing = self.resources.missing_for(process)
        if missing:
            reasons.append("E/S ocupada: " + ", ".join(r.value for r in missing))
        return "; ".join(reasons) or "aguardando a vez na fila"

    def _is_stuck(self) -> bool:
        """Lógica para verificar se a simulação travou. Em teoria, isso só deve ocorrer por conta de algum bug."""
        return (
            self.running_process is None  # CPU ociosa
            and not self.scheduler.has_ready  # Não existe processo PRONTO
            and len(self.pending_arrivals) == 0  # Não vai chegar mais processo
            and not self._all_finished()  # Ainda há processo não encerrado
        )
