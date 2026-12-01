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
#   - A string de referência é consumida de duas formas alternativas: run_references() processa
#     tudo de uma vez e reference_slice() processa por partes. As duas compartilham o contador
#     consumidas, então não podem ser usadas no mesmo processo, sob risco de dupla contagem.
# =================================================================================================

from process import Process

TOTAL_FRAMES = 20
REAL_TIME_FRAMES = 8
USER_FRAMES = TOTAL_FRAMES - REAL_TIME_FRAMES
PRE_LOAD_PAGES = 1
RESERVED_PAGE = -1  # marca frame reservado pelo processo, ainda sem página carregada


class MemoryError(Exception):
    """Uso incorreto do gerenciador de memória."""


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

    @property
    def is_reserved(self) -> bool:
        """Se o frame está reservado por um processo, mas ainda sem página carregada."""
        return self.pid is not None and self.page == RESERVED_PAGE

    def assign(self, pid: int, page: int) -> None:
        """Vincula o frame a uma página de um processo."""
        self.pid = pid
        self.page = page

    def clear(self) -> None:
        """Devolve o frame ao estado livre."""
        self.pid = None
        self.page = None

    def __str__(self) -> str:
        if self.is_free:
            return f"[{self.index:02d}] livre"
        if self.is_reserved:
            return f"[{self.index:02d}] P{self.pid}:reservado"
        return f"[{self.index:02d}] P{self.pid}:pag{self.page}"


class PageTable:
    """Tabela de páginas de um único processo, com ordem de recência."""

    __slots__ = ("pid", "capacity", "recency", "frames", "faults", "consumidas")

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
        self.faults = 0
        self.consumidas = 0  # referências da string já processadas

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
            raise MemoryError(f"P{self.pid} não tem páginas para substituir.")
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
            reference_strings: lista de strings de referência, indexada pelo PID do processo.
                Cada item pode ser uma lista de inteiros ou uma string separada por vírgulas.
        """
        self._reference_strings = reference_strings or []
        self._frames = [
            Frame(index, index < REAL_TIME_FRAMES) for index in range(TOTAL_FRAMES)
        ]
        self._tables: dict[int, PageTable] = {}
        self._faults: dict[int, int] = {}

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
        if process.max_frames > len(self._partition(process.is_real_time)):
            return False
        if process.pid in self._tables:
            return False
        return self.free_frames(process.is_real_time) >= process.max_frames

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
            MemoryError: se o processo já estiver alocado.
        """
        if process.pid in self._tables:
            raise MemoryError(f"P{process.pid} já está alocado na memória.")
        if not self.can_allocate(process):
            return False

        table = PageTable(process.pid, process.max_frames)
        self._tables[process.pid] = table
        self._faults.setdefault(process.pid, 0)

        reservados = [
            frame for frame in self._partition(process.is_real_time) if frame.is_free
        ]
        for frame in reservados[: process.max_frames]:
            frame.assign(process.pid, RESERVED_PAGE)

        process.pages_allocated = 0
        self._preload(process, table)
        process.pages_allocated = table.size
        return True

    def _preload(self, process: Process, table: PageTable) -> None:
        """Carrega a primeira página referenciada sem contabilizar falta."""
        if PRE_LOAD_PAGES < 1:
            return

        referencias = self._references_of(process.pid)
        if not referencias:
            return

        primeira = referencias[0]
        frame = self._reserved_frame(process)
        if frame is None:
            return

        frame.assign(process.pid, primeira)
        table.bind(primeira, frame)

    def _reserved_frame(self, process: Process) -> Frame | None:
        """Devolve o primeiro frame reservado ao processo que ainda está sem página."""
        return next(
            (
                frame
                for frame in self._partition(process.is_real_time)
                if frame.pid == process.pid and frame.page == RESERVED_PAGE
            ),
            None,
        )

    def release(self, process: Process) -> None:
        """
        Devolve todos os frames do processo à partição de origem.

        O contador de faltas é preservado para o relatório final.

        Args:
            process (Process): processo que terminou ou foi recusado.
        """
        table = self._tables.pop(process.pid, None)
        if table is not None:
            self._faults[process.pid] = table.faults
        for frame in self._frames:
            if frame.pid == process.pid:
                frame.clear()
        process.pages_allocated = 0

    # ----------------------------------------------------------------------
    # Simulação da execução
    # ----------------------------------------------------------------------

    def _references_of(self, pid: int) -> list[int]:
        """Devolve a string de referência de um processo já normalizada em inteiros."""
        if pid >= len(self._reference_strings):
            return []
        raw = self._reference_strings[pid]
        if isinstance(raw, str):
            return [int(valor) for valor in raw.replace(",", " ").split()]
        return [int(valor) for valor in raw]

    def reference(self, process: Process, page: int) -> bool:
        """
        Processa uma referência de página.

        Args:
            process (Process): processo que está executando.
            page (int): página referenciada.

        Returns:
            bool: True se houve falta de página, False se foi um acerto.

        Raises:
            MemoryError: se o processo não estiver alocado.
        """
        table = self._tables.get(process.pid)
        if table is None:
            raise MemoryError(f"P{process.pid} não está alocado na memória.")

        # Acerto: a página já está na memória.
        if page in table.frames:
            table.touch(page)
            return False

        # Falta de página.
        table.faults += 1
        self._faults[process.pid] = table.faults

        reservado = self._reserved_frame(process)
        if reservado is not None and not table.is_full:
            reservado.assign(process.pid, page)
            table.bind(page, reservado)
        else:
            vitima = table.victim()
            frame = table.unbind(vitima)
            frame.assign(process.pid, page)
            table.bind(page, frame)

        process.pages_allocated = table.size
        return True

    def run_references(self, process: Process) -> int:
        """
        Percorre a string de referência completa do processo.

        Alternativa a reference_slice(): use uma ou outra para o mesmo processo.

        Args:
            process (Process): processo que está executando.

        Returns:
            int: total de faltas de página do processo até aqui.
        """
        table = self._tables.get(process.pid)
        if table is None:
            return self.page_faults(process.pid)

        referencias = self._references_of(process.pid)
        for pagina in referencias[table.consumidas:]:
            self.reference(process, pagina)
        table.consumidas = len(referencias)
        return table.faults

    def pending_references(self, process: Process) -> int:
        """
        Quantas referências da string ainda não foram processadas.

        Args:
            process (Process): processo consultado.

        Returns:
            int: referências pendentes; zero se o processo não está alocado.
        """
        table = self._tables.get(process.pid)
        if table is None:
            return 0
        return len(self._references_of(process.pid)) - table.consumidas

    def reference_slice(self, process: Process, quantidade: int) -> int:
        """
        Processa um trecho da string de referência.

        A ordem das referências é preservada, então o total de faltas não muda em relação
        a processar a string inteira de uma vez.

        Args:
            process (Process): processo que está executando.
            quantidade (int): quantas referências consumir neste passo.

        Returns:
            int: quantidade efetivamente consumida.
        """
        table = self._tables.get(process.pid)
        if table is None:
            return 0

        referencias = self._references_of(process.pid)
        inicio = table.consumidas
        fim = min(inicio + max(0, quantidade), len(referencias))

        for pagina in referencias[inicio:fim]:
            self.reference(process, pagina)

        table.consumidas = fim
        return fim - inicio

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
        table = self._tables.get(pid)
        if table is not None:
            return table.faults
        return self._faults.get(pid, 0)

    def frames_overview(self) -> str:
        """
        Linha compacta com a ocupação real das duas partições.

        Returns:
            str: duas linhas, uma por partição, com os frames ocupados e o total livre.
        """
        linhas = []
        for tempo_real, rotulo, total in (
            (True, "RT ", REAL_TIME_FRAMES),
            (False, "USR", USER_FRAMES),
        ):
            frames = self._partition(tempo_real)
            ocupados = []
            for frame in frames:
                if frame.is_free:
                    continue
                pagina = "reserv" if frame.page == -1 else f"p{frame.page}"
                ocupados.append(f"{frame.index:02d}→P{frame.pid}:{pagina}")
            livres = sum(1 for frame in frames if frame.is_free)
            detalhe = " ".join(ocupados) if ocupados else "nenhum frame ocupado"
            linhas.append(f"  {rotulo} livres {livres}/{total} | {detalhe}")
        return "\n".join(linhas)
        """Linha compacta com a ocupação real das duas partições."""
        linhas = []
        for tempo_real, rotulo, total in (
            (True, "RT ", REAL_TIME_FRAMES),
            (False, "USR", USER_FRAMES),
        ):
            frames = self._partition(tempo_real)
            ocupados = [
                f"{frame.index:02d}→P{frame.pid}:"
                f"{'reserv' if frame.is_reserved else f'p{frame.page}'}"
                for frame in frames
                if not frame.is_free
            ]
            livres = sum(1 for frame in frames if frame.is_free)
            detalhe = " ".join(ocupados) if ocupados else "nenhum frame ocupado"
            linhas.append(f"  {rotulo} livres {livres}/{total} | {detalhe}")
        return "\n".join(linhas)

    def frames_report(self) -> str:
        """Desenha a ocupação dos 20 frames, um por linha, para inspeção detalhada."""
        linhas = ["Memória física (0-7 tempo real | 8-19 usuário):"]
        for frame in self._frames:
            prefixo = "RT " if frame.is_real_time else "USR"
            linhas.append(f"  {prefixo} {frame}")
        return "\n".join(linhas)