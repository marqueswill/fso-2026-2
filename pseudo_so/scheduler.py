# =================================================================================================
# MÓDULO DE FILAS (queues)
# =================================================================================================
#
# O programa deve ter duas filas de prioridades distintas: a fila de processos de tempo real e a
# fila de processos de usuários.
#
# Processos de tempo real entram para a fila de maior prioridade, sendo gerenciados pela política
# de escalonamento FIFO (First In First Out), sem preempção. Os processos devem receber um ID.
# Esse ID deve sempre iniciar em 0 (zero) e ir até a quantidade de processos – 1.
#
# Processos de usuário devem utilizar múltiplas filas de prioridades com realimentação. Para isso,
# devem ser mantidas três filas com prioridades distintas (prioridades 1 a 3).
#
# Para evitar starvation, o sistema operacional deve modificar a prioridade dos processos
# executados mais frequentemente e/ou utilizar uma técnica de envelhecimento (aging). Quanto menor
# for o valor da prioridade atribuída a um processo, maior será a sua prioridade no escalonamento.
# Dessa forma, os processos de tempo real, que são os mais prioritários, terão prioridade definida
# como 0 (zero).
#
# Além disso, é importante destacar que processos de usuário podem ser preemptados e o quantum
# deve ser definido de 1 milissegundo.
#
# As filas devem suportar no máximo 1000 processos. Portanto, recomenda-se utilizar uma fila
# “global”, que permita avaliar os recursos disponíveis antes da execução e que facilite
# classificar o tipo de processo.
# =================================================================================================

from collections import deque
from collections.abc import Callable, Iterator

from process import (
    LOWEST_USER_PRIORITY,
    Process,
    ProcessState,
)

MAX_PROCESSES = 1000
HIGHEST_USER_PRIORITY = 1
QUANTUM = 1
AGING_LIMIT = 5


class SchedulerError(Exception):
    """Uso incorreto do escalonador ou das filas."""


class ProcessQueue:
    """Fila FIFO de processos com capacidade máxima."""

    def __init__(self, capacity: int = MAX_PROCESSES) -> None:
        """
        Inicializa a fila de processos.

        Args:
            capacity (int): quantidade máxima de processos suportados pela fila.
        """
        self._items: deque[Process] = deque()
        self._capacity = capacity

    def push(self, process: Process) -> None:
        """Adiciona um processo ao fim da fila.

        Args:
            process (Process): processo a ser inserido.

        Raises:
            SchedulerError: se a fila já atingiu a capacidade máxima.
        """
        self._verify_space()
        self._items.append(process)

    def push_front(self, process: Process) -> None:
        """Adiciona um processo no início da fila.

        Args:
            process (Process): processo a ser inserido na frente.

        Raises:
            SchedulerError: se a fila já atingiu a capacidade máxima.
        """
        self._verify_space()
        self._items.appendleft(process)

    def pop(self) -> Process | None:
        """Retira e devolve o primeiro processo da fila.

        Returns:
            Process | None: primeiro processo da fila, ou None se estiver vazia.
        """
        return self._items.popleft() if self._items else None

    def remove(self, process: Process) -> None:
        """Retira um processo específico do meio da fila.

        Args:
            process (Process): processo a ser removido.

        Raises:
            ValueError: se o processo não estiver na fila.
        """
        self._items.remove(process)

    @property
    def is_empty(self) -> bool:
        """Indica se a fila não tem processos."""
        return len(self._items) == 0

    def __len__(self) -> int:
        """Devolve a quantidade de processos atualmente na fila."""
        return len(self._items)

    def __iter__(self) -> Iterator[Process]:
        """Itera sobre uma cópia para permitir remoções durante o laço."""
        return iter(list(self._items))

    def _verify_space(self) -> None:
        """Garante que a fila ainda possui espaço disponível."""
        if len(self._items) >= self._capacity:
            raise SchedulerError(
                f"Fila cheia: o máximo é {self._capacity} processos."
            )


class Scheduler:
    """Contém a fila global e as filas de prontos.

    Fluxo de um processo:
        submit         -> fila global (READY, aguardando avaliação de recursos)
        admit_possible -> sem recursos fica BLOCKED; com recursos vai para READY
        admit          -> fila de prontos da sua prioridade (READY)
        next_process   -> CPU (RUNNING)
        return_process -> volta para uma fila de prontos ou sai, se terminou
    """

    NUM_USER_QUEUES = 3

    def __init__(self) -> None:
        """Inicializa a fila global, a fila de tempo real e as filas de usuário."""
        self.global_queue = ProcessQueue()
        self.real_time_queue = ProcessQueue()
        self.user_queues = [ProcessQueue() for _ in range(self.NUM_USER_QUEUES)]

    # ----------------------------------------------------------------------
    # Entrada no sistema
    # ----------------------------------------------------------------------

    def submit(self, process: Process) -> None:
        """Coloca na fila global um processo que acabou de chegar.

        Args:
            process (Process): processo recém-chegado ao sistema.

        Raises:
            SchedulerError: se a fila global estiver cheia.
        """
        process.state = ProcessState.READY
        self.global_queue.push(process)

    def admit(self, process: Process) -> None:
        """Transfere um processo da fila global para a fila de prontos.

        Args:
            process (Process): processo que terá o estado alterado para READY.

        Raises:
            ValueError: se o processo não estiver na fila global.
            SchedulerError: se a fila de destino estiver cheia.
        """
        self.global_queue.remove(process)
        self._add_ready(process)

    def admit_possible(
        self, try_reserve: Callable[[Process], bool]
    ) -> list[Process]:
        """Admite, em ordem de chegada, os processos que couberem.

        A ordem é FIFO estrita dentro de cada classe (tempo real e usuário):
        se um processo não consegue seus recursos, ninguém da mesma classe
        chegado depois o ultrapassa. Isso evita starvation na admissão.
        Um usuário bloqueado não segura um tempo real, e vice-versa.

        Args:
            try_reserve (Callable[[Process], bool]): função do despachante que
                tenta reservar memória e E/S. Devolve True se reservou tudo e
                False se não reservou nada.

        Returns:
            list[Process]: processos admitidos neste tick, em ordem de chegada.
        """
        admitted = []
        blocked_classes: set[bool] = set()
        for process in self.global_queue:
            process_class = process.is_real_time
            if process_class in blocked_classes:
                continue
            if try_reserve(process):
                self.admit(process)
                admitted.append(process)
            else:
                process.state = ProcessState.BLOCKED
                blocked_classes.add(process_class)
        return admitted

    def waiting(self) -> list[Process]:
        """Devolve os processos que esperam na fila global.

        Returns:
            list[Process]: lista dos processos aguardando admissão.
        """
        return list(self.global_queue)

    def reject(self, process: Process) -> None:
        """Retira da fila global um processo que nunca poderá ser admitido.

        Args:
            process (Process): processo a ser descartado da fila global.

        Raises:
            ValueError: se o processo não estiver na fila global.
        """
        self.global_queue.remove(process)

    # ----------------------------------------------------------------------
    # Escalonamento
    # ----------------------------------------------------------------------

    def next_process(self) -> Process | None:
        """Retira o processo de maior prioridade: tempo real, depois 1, 2, 3.

        Returns:
            Process | None: próximo processo a executar (em estado RUNNING), ou
                None se não houver processos prontos.
        """
        for queue in (self.real_time_queue, *self.user_queues):
            process = queue.pop()
            if process is not None:
                process.state = ProcessState.RUNNING
                return process
        return None

    def return_process(self, process: Process) -> None:
        """Recebe de volta o processo que acabou de rodar um quantum.

        Terminado sai do escalonador. Tempo real volta para a frente da sua
        fila (sem preempção). Usuário é preemptado.

        Args:
            process (Process): processo que acabou de executar um tick na CPU.
        """
        if process.is_finished:
            return
        if process.is_real_time:
            process.state = ProcessState.READY
            self.real_time_queue.push_front(process)
        else:
            self.preempt(process)

    def preempt(self, process: Process) -> None:
        """Retira um processo de usuário da CPU e o rebaixa.

        Args:
            process (Process): processo de usuário a ser preemptado.

        Raises:
            SchedulerError: se o processo for de tempo real.
        """
        if process.is_real_time:
            raise SchedulerError(
                f"P{process.pid} é de tempo real e não sofre preempção."
            )
        
        if process.current_priority < LOWEST_USER_PRIORITY:
            process.current_priority += 1
        self._add_ready(process)

    def apply_aging(self) -> list[tuple[Process, int, int]]:
        """Acumula a espera e promove quem esperou AGING_LIMIT ticks.

        Chamado uma vez por tick. Percorre da fila mais prioritária para a
        menos prioritária: assim, um processo promovido vai para uma fila
        já percorrida e não sobe dois níveis no mesmo tick.

        Returns:
            list[tuple[Process, int, int]]: processos promovidos neste tick,
                com a prioridade antiga e a nova.
        """
        promoted = []
        for priority in range(
            HIGHEST_USER_PRIORITY + 1, LOWEST_USER_PRIORITY + 1
        ):
            queue = self._user_queue(priority)
            for process in queue:
                process.wait_time += 1
                if process.wait_time >= AGING_LIMIT:
                    self._promote(process, queue)
                    promoted.append((process, priority, process.current_priority))
        return promoted

    @property
    def has_ready(self) -> bool:
        """Indica se há processo em alguma fila de prontos."""
        return any(
            not queue.is_empty
            for queue in (self.real_time_queue, *self.user_queues)
        )

    # ----------------------------------------------------------------------
    # Auxiliares
    # ----------------------------------------------------------------------

    def _add_ready(self, process: Process) -> None:
        """Define o processo como READY e o insere na fila de prontos adequada."""
        process.state = ProcessState.READY
        self._ready_queue(process).push(process)

    def _promote(self, process: Process, current_queue: ProcessQueue) -> None:
        """Move um processo de usuário para a fila imediatamente mais prioritária."""
        current_queue.remove(process)
        process.current_priority -= 1
        process.wait_time = 0
        self._ready_queue(process).push(process)

    def _ready_queue(self, process: Process) -> ProcessQueue:
        """Devolve a fila de prontos correspondente à prioridade atual do processo."""
        if process.is_real_time:
            return self.real_time_queue
        return self._user_queue(process.current_priority)

    def _user_queue(self, priority: int) -> ProcessQueue:
        """Devolve a fila de usuário correspondente à prioridade informada."""
        return self.user_queues[priority - HIGHEST_USER_PRIORITY]
