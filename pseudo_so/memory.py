# =================================================================================================
# MÓDULO DE MEMÓRIA (memory)
# =================================================================================================
#
# Implementar um módulo de gerência de memória de um Sistema Operacional capaz de simular a
# execução de processos que usam memória virtual por meio da técnica de paginação. O sistema
# deverá receber uma sequência de páginas que serão referenciadas durante a execução do processo
# (string de referência) e uma quantidade fixa de frames disponíveis na memória principal, que
# será o tamanho máximo do conjunto de trabalho do processo (working set). Durante a simulação,
# cada página referenciada, que não estiver carregada nos frames, deverá gerar um page fault, que
# será contabilizado para o respectivo processo. Deve ser utilizado um tamanho fixo de memória
# principal de 20 frames, sendo cada frame de 1k. Dessa quantidade, 8 frames são reservados para
# os processos de tempo real. Assim, esses 8 frames nunca poderão ser alocados para processos de
# usuário. Da mesma maneira, os 12 frames de processos de usuário não podem ser alocados para
# processos de tempo real.
#
# O algoritmo de substituição de páginas deve ser o LRU (Least Recently Used), aplicado no escopo
# local. Além disso, para facilitar a implementação, vamos ignorar o tempo necessário para tratar
# cada falta de página, e o processo que tiver uma falta de página, continuará de posse da CPU
# sem afetar o seu tempo de uso da CPU. É importante considerar que para todos os processos a
# pré-carga é definida em uma página.
# =================================================================================================
#
# Decisões de implementação (registrar no relatório):
#
#   - A pré-carga de uma página não é contabilizada como falta de página. Foi essa a semântica
#     que fez o exemplo da especificação fechar em 7 faltas para o P0 e 15 para o P1.
#   - O contador de faltas vive no gerenciador e sobrevive à liberação dos frames, para que o
#     relatório final possa exibi-lo mesmo depois de o processo terminar.
#   - O particionamento é rígido: um processo de usuário nunca recebe frames 0..7, ainda que
#     estejam livres, e vice-versa.
# =================================================================================================

from dataclasses import dataclass

from process import Process

TOTAL_FRAMES = 20
REAL_TIME_FRAMES = 8
USER_FRAMES = TOTAL_FRAMES - REAL_TIME_FRAMES
PRE_LOAD_PAGES = 1


class MemoryManagerError(Exception):
    """Uso incorreto do gerenciador de memória."""


@dataclass(frozen=True)
class ReferenceResult:
    """O que aconteceu em uma referência de página (hit or miss)."""

    page: int
    fault: bool
    frame: int
    victim: int | None = None  # página substituída pelo LRU, se houve


class Frame:
    """Um quadro de memória física de 1 KB."""

    __slots__ = ("index", "is_real_time", "pid", "page")

    def __init__(self, index: int, is_real_time: bool) -> None:
        """
        Inicializa um frame livre.

        Args:
            index (int): posição do frame na memória física (0 a 19).
            is_real_time (bool): se o frame pertence à partição de tempo real.
        """
        self.index = index
        self.is_real_time = is_real_time
        self.pid: int | None = None
        self.page: int | None = None

    @property
    def is_free(self) -> bool:
        """Se o frame não está reservado por nenhum processo."""
        return self.pid is None

    def assign(self, pid: int, page: int) -> None:
        """Vincula o frame a uma página de um processo."""
        self.pid = pid
        self.page = page

    def clear(self) -> None:
        """Devolve o frame ao estado livre."""
        self.pid = None
        self.page = None


class PageTable:
    """Tabela de páginas de um único processo, com ordem de recência."""

    __slots__ = ("pid", "capacity", "recency", "frames")

    def __init__(self, pid: int, capacity: int) -> None:
        """
        Inicializa a tabela de páginas.

        Args:
            pid (int): processo dono da tabela.
            capacity (int): número máximo de páginas na memória (working set).
        """
        self.pid = pid
        self.capacity = capacity
        self.recency: list[int] = []  # índice 0 = menos recentemente usada
        self.frames: dict[int, Frame] = {}

    @property
    def is_full(self) -> bool:
        """Se a tabela já atingiu a capacidade de páginas em memória."""
        return len(self.recency) >= self.capacity

    @property
    def size(self) -> int:
        """Quantidade de páginas atualmente na memória."""
        return len(self.recency)

    def touch(self, page: int) -> None:
        """Move a página para o topo da recência."""
        if page in self.recency:
            self.recency.remove(page)
        self.recency.append(page)

    def victim(self) -> int:
        """Devolve a página menos recentemente usada do próprio processo."""
        if not self.recency:
            raise MemoryManagerError(f"P{self.pid} não tem páginas para substituir.")
        return self.recency[0]

    def bind(self, page: int, frame: Frame) -> None:
        """Registra a página na tabela e atualiza a recência."""
        self.frames[page] = frame
        self.touch(page)

    def unbind(self, page: int) -> Frame:
        """Remove a página da tabela e devolve o frame que a sustentava."""
        frame = self.frames.pop(page)
        self.recency.remove(page)
        return frame


class MemoryManager:
    """Gerencia a alocação de frames e a simulação de paginação."""

    def __init__(self, reference_strings) -> None:
        """
        Inicializa os 20 frames e as estruturas de simulação.

        Args:
            reference_strings: lista de strings de referência (listas de inteiros),
                indexada pelo PID do processo.
        """
        self._reference_strings = reference_strings or []
        self._frames = [
            Frame(index, index < REAL_TIME_FRAMES) for index in range(TOTAL_FRAMES)
        ]
        self._tables: dict[int, PageTable] = {}
        self._faults: dict[int, int] = {}  # pid -> faltas; sobrevive à liberação

    # ----------------------------------------------------------------------
    # Consulta de disponibilidade
    # ----------------------------------------------------------------------

    def _partition(self, is_real_time: bool) -> list[Frame]:
        """Devolve os frames da partição indicada."""
        return [frame for frame in self._frames if frame.is_real_time == is_real_time]

    def free_frames(self, is_real_time: bool) -> int:
        """
        Conta os frames livres de uma partição.

        Args:
            is_real_time (bool): partição a consultar.

        Returns:
            int: quantidade de frames livres na partição.
        """
        return sum(1 for frame in self._partition(is_real_time) if frame.is_free)

    def can_allocate(self, process: Process) -> bool:
        """
        Verifica se há frames suficientes para o working set do processo.

        A verificação olha apenas a partição do tipo do processo, garantindo o isolamento
        exigido pela especificação.

        Args:
            process (Process): processo que se deseja admitir.

        Returns:
            bool: True se o processo cabe na memória, False caso contrário.
        """
        if process.max_frames < 1:
            return False
        if not self.can_ever_allocate(process):
            return False
        if process.pid in self._tables:
            return False

        return self.free_frames(process.is_real_time) >= process.max_frames

    def can_ever_allocate(self, process: Process) -> bool:
        return process.max_frames <= len(self._partition(process.is_real_time))

    # ----------------------------------------------------------------------
    # Alocação e liberação
    # ----------------------------------------------------------------------

    def allocate(self, process: Process) -> bool:
        """
        Reserva os frames do working set e executa a pré-carga.

        A pré-carga carrega a primeira página da string de referência no primeiro frame
        reservado. Essa carga inicial não conta como falta de página.

        Args:
            process (Process): processo a ser admitido na memória.

        Returns:
            bool: True se a alocação ocorreu, False se não havia espaço.

        Raises:
            MemoryManagerError: se o processo já estiver alocado.
        """
        if process.pid in self._tables:
            raise MemoryManagerError(f"P{process.pid} já está alocado na memória.")
        if not self.can_allocate(process):
            return False

        table = PageTable(process.pid, process.max_frames)
        self._tables[process.pid] = table
        self._faults.setdefault(process.pid, 0)

        reserved = [
            frame for frame in self._partition(process.is_real_time) if frame.is_free
        ]
        for frame in reserved[: process.max_frames]:
            frame.assign(process.pid, -1)  # -1 marca frame reservado, sem página

        self._preload(process, table)
        return True

    def _preload(self, process: Process, table: PageTable) -> None:
        """Carrega a primeira página referenciada sem contabilizar falta."""
        if PRE_LOAD_PAGES < 1:
            return
        references = self.references_of(process.pid)
        if not references:
            return

        first_page = references[0]
        frame = next(
            frame
            for frame in self._partition(process.is_real_time)
            if frame.pid == process.pid and frame.page == -1
        )
        frame.assign(process.pid, first_page)
        table.bind(first_page, frame)

    def release(self, process: Process) -> None:
        """
        Devolve todos os frames do processo à partição de origem.

        O contador de faltas é preservado para o relatório final.

        Args:
            process (Process): processo que terminou ou foi recusado.
        """
        self._tables.pop(process.pid, None)
        for frame in self._frames:
            if frame.pid == process.pid:
                frame.clear()

    # ----------------------------------------------------------------------
    # Simulação da execução
    # ----------------------------------------------------------------------

    def references_of(self, pid: int) -> list[int]:
        """Devolve a string de referência de um processo (vazia se não houver)."""
        if pid >= len(self._reference_strings):
            return []
        return list(self._reference_strings[pid])

    def frames_of(self, pid: int) -> list[Frame]:
        """Retorna os frames reservados por um processo, em ordem de índice."""
        return [frame for frame in self._frames if frame.pid == pid]

    @property
    def frames(self) -> list[Frame]:
        """Todos os frames da memória física, ordenados pelo índice."""
        return list(self._frames)

    def access(self, process: Process, page: int) -> ReferenceResult:
        """
        Processa uma referência de página e retorna um resumo do que aconteceu.

        Args:
            process (Process): processo que está executando.
            page (int): página referenciada.

        Returns:
            ReferenceResult: acerto ou falta, frame usado e página vítima (se houve).

        Raises:
            MemoryManagerError: se o processo não estiver alocado.
        """
        table = self._tables.get(process.pid)
        if table is None:
            raise MemoryManagerError(f"P{process.pid} não está alocado na memória.")

        # Hit -> a página já está na memória.
        if page in table.frames:
            table.touch(page)
            return ReferenceResult(page, False, table.frames[page].index)

        # Miss -> Falta de página.
        self._faults[process.pid] += 1

        reserved = next(
            (
                frame
                for frame in self._partition(process.is_real_time)
                if frame.pid == process.pid and frame.page == -1
            ),
            None,
        )

        victim_page = None

        if reserved is not None and not table.is_full:
            frame = reserved
        else:
            victim_page = table.victim()
            frame = table.unbind(victim_page)
        frame.assign(process.pid, page)

        table.bind(page, frame)

        return ReferenceResult(page, True, frame.index, victim_page)

    def run_references(self, process: Process) -> list[ReferenceResult]:
        """Percorre a string de referência e devolve o resultado de cada acesso."""

        if process.pid not in self._tables:
            return []

        return [self.access(process, page) for page in self.references_of(process.pid)]

    # ----------------------------------------------------------------------
    # Relatórios
    # ----------------------------------------------------------------------

    def page_faults(self, pid: int) -> int:
        """
        Devolve o total de faltas de página de um processo.

        Args:
            pid (int): identificador do processo.

        Returns:
            int: faltas contabilizadas, mesmo após a liberação dos frames.
        """
        return self._faults.get(pid, 0)
