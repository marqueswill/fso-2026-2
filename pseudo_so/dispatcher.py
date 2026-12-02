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

from filesystem import FileSystem
from memory import MemoryManager
from process import Process, ProcessState
from resources import ResourceManager
from scheduler import Scheduler
from logger import EventLogger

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
        self.clock = 0  # tempo de simulação, 1 tick = 1 ms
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
        """Executa a simulação do SO."""

        while not self._all_finished():
            self._handle_arrivals()  # coloca processos que "chegaram" na fila global
            self._admit_waiting()  # passa da global para as demais, se possível

            if self._is_stuck():
                self.logger.simulation_stuck()
                break

            self._schedule()  # pega proximo processo.

            self.logger.process_aged(
                self.scheduler.apply_aging(),  # aplica aging nos processos fora da CPU
            )

            self._execute()

            self.clock += 1
            self.logger.set_tick(self.clock)

        # assumi que ele vai aplicar operações em batch com todos processos já criados e executados
        # processos rejeitados recebem uma falha própria, distinta de "não existe"
        results = self.filesystem.execute(self.all_processes, self.rejected_pids)

        self.logger.page_faults(self.all_processes, self.memory)
        self.logger.file_operations(results)
        # self.logger.disk_map(self.filesystem.disk_blocks)
        self.logger.final_state(self.all_processes, self.memory, self.resources, self.scheduler)
        self.logger.flush()

    def _all_finished(self):
        """Verifica se todos processos em process.txt foram finalizados."""
        return self.finished_processes == len(self.all_processes)

    def _handle_arrivals(self):
        """Adciona os processos válidos à fila global caso o tick tenha chegado nele."""
        # O pending arrivals é a lista de processo que ainda vão chegar
        # O dispatcher adiciona eles à fila global conforme o clock avança
        while (
            self.pending_arrivals and self.pending_arrivals[0].start_time <= self.clock
        ):
            p = self.pending_arrivals.popleft()
            self.logger.process_arrived(p)

            # Pede mais frames que o tamanho máximo da partição
            if not self.memory.can_ever_allocate(p):
                self._reject(p, NOT_ENOUGH_MEMORY)
                continue

            if p.is_real_time and p.uses_io:
                self.logger.real_time_io_ignored(p)

            self.scheduler.submit(p)

    def _admit_waiting(self):
        """Pede para o schedueler escalonar os processos que chegaram na fila global."""

        # try_reserve passado para o scheduler decidir quem sai da fila global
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

    def _try_reserve(self, process: Process) -> bool:
        # Alocação de memória e recursos feita em conjunto
        if not (
            self.memory.can_allocate(process) and self.resources.can_allocate(process)
        ):
            self.logger.process_blocked(process, self._block_reason(process))
            return False

        self.memory.allocate(process)
        self.resources.allocate(process)

        return True

    def _reject(self, process: Process, reason: str):
        """Encerra um processo que nunca poderá ser admitido."""
        self.rejected_pids.add(process.pid)
        self.logger.process_rejected(process, reason)
        self.finished_processes += 1

    def _finish(self, process: Process):
        """Encerra um processo que terminou de executar e devolve seus recursos."""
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
        n = (
            running_process.execute_instruction()
        )  #  consume o quantum para executar uma das intruções

        self.logger.instruction(running_process, n, queue)

        if n == 1:
            # estado da memória depende só do próprio processo e dos frames que ele recebeu.
            # logo é possível simular todos os seus pagefaults na primeira instrução já
            results = self.memory.run_references(running_process)
            self.logger.page_references(running_process, results)

        if running_process.is_finished:
            self._finish(running_process)
        else:
            self.scheduler.return_process(
                running_process
            )  # devolve processo pra fila de pronto

            old_priority = running_process.current_priority
            self.logger.process_returned(
                running_process, old_priority, self._queue_name(running_process)
            )

        self.running_process = None  # Libera CPU

    def _is_stuck(self) -> bool:
        """Lógica para verificar se a simulação travou. Em teoria, isso só deve ocorrer por conta de algum bug."""
        return (
            self.running_process is None  # CPU ociosa
            and len(self.pending_arrivals) == 0  # Não vai chegar mais processo
            and not self.scheduler.has_ready  # Não existe processo nas filas de pronto
            and not self._all_finished()  # Ainda existe processo parado na fila global
        )
        # Isso só aconteceria se os recursos não fossem devolvidos ou se o admit_waiting falhasse por algum motivo.

    ### Auxiliares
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
