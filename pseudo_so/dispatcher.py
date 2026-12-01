# =================================================================================================
# DESPACHANTE (dispatcher)
# =================================================================================================
#
# O processo principal é o "despachante". Esse é o primeiro processo criado na execução do problema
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
#
# Decisões de implementação:
#
#   - A descarga das strings de referência acontece uma única vez, na primeira vez que o processo
#     recebe a CPU. É essa leitura que reproduz os totais do exemplo da especificação.
#   - A admissão é tudo-ou-nada: memória e E/S são reservadas juntas ou não são reservadas.
#   - A linha "frames:" do despacho segue o formato do exemplo da especificação e mostra o
#     conjunto de trabalho reservado. A ocupação efetiva começa em 1 página, por causa da
#     pré-carga.
#   - Há um limite de ticks ociosos para interromper a execução caso nenhum processo consiga
#     ser admitido (situação de espera permanente).
# =================================================================================================

from process import Process, ProcessState

MAX_IDLE_TICKS = 1000
MOSTRAR_FRAMES = True

class Dispatcher:
    """Lê os processos, admite, escala, executa e emite o relatório final."""

    def __init__(self, processes, memory, resources, filesystem, scheduler) -> None:
        """
        Inicializa o despachante.

        Args:
            processes (list[Process]): processos lidos do processes.txt.
            memory (MemoryManager): gerenciador de memória.
            resources (ResourceManager): gerenciador de E/S.
            filesystem (FileSystem): gerenciador de arquivos.
            scheduler (Scheduler): escalonador de processos.
        """
        self.clock = 0
        self.running = None  # processo em execução na CPU, ou None

        self.processes = processes
        self.memory = memory
        self.resources = resources
        self.filesystem = filesystem
        self.scheduler = scheduler

        # Controle interno de ciclo de vida dos processos.
        self.arrived: set[int] = set()      # já entraram na fila global
        self.started: set[int] = set()      # já imprimiram STARTED
        self.simulated: set[int] = set()    # já descarregaram a string de referência

    # ----------------------------------------------------------------------
    # Laço principal
    # ----------------------------------------------------------------------

    def run(self) -> None:
        """Executa o pseudo-SO até todos os processos terminarem."""
        idle_ticks = 0

        while not self._all_finished():
            progressed = self._tick()
            idle_ticks = 0 if progressed else idle_ticks + 1
            self.clock += 1

            if idle_ticks >= MAX_IDLE_TICKS:
                print("Aviso: nenhum processo conseguiu progredir. "
                      "Execução interrompida para evitar espera permanente.")
                break

        self.filesystem.execute(self.processes)
        self._print_report()

    def _tick(self) -> bool:
        """
        Executa um ciclo do sistema.

        Returns:
            bool: True se houve algum progresso neste ciclo.
        """
        progressed = self._handle_arrivals()
        progressed = self._admit_waiting() or progressed
        self._schedule()
        self.scheduler.apply_aging()
        progressed = self._execute() or progressed
        return progressed

    # ----------------------------------------------------------------------
    # Etapas do ciclo
    # ----------------------------------------------------------------------

    def _all_finished(self) -> bool:
        """Indica se todos os processos já consumiram todo o tempo de CPU."""
        return all(process.is_finished for process in self.processes)

    def _handle_arrivals(self) -> bool:
        """
        Submete à fila global os processos cujo tempo de inicialização chegou.

        Returns:
            bool: True se pelo menos um processo chegou neste ciclo.
        """
        arrived_now = False
        for process in self.processes:
            if process.pid in self.arrived:
                continue
            if process.start_time > self.clock:
                continue
            self.scheduler.submit(process)
            self.arrived.add(process.pid)
            arrived_now = True
        return arrived_now

    def _admit_waiting(self) -> bool:
        """
        Tenta admitir na memória e nos recursos os processos da fila global.

        Returns:
            bool: True se pelo menos um processo foi admitido neste ciclo.
        """
        admitted = self.scheduler.admit_possible(self._try_reserve)
        return len(admitted) > 0
    
    def _try_reserve(self, process: Process) -> bool:
        """
        Reserva memória e recursos de E/S em conjunto, no modelo tudo-ou-nada.

        Args:
            process (Process): processo candidato à admissão.

        Returns:
            bool: True se memória e recursos foram reservados.
        """
        if not self.memory.can_allocate(process):
            return False
        if not self.resources.can_allocate(process):
            return False

        self.memory.allocate(process)
        self.resources.allocate(process)
        self._print_creation(process)
        self._print_frames(f"admissão de P{process.pid}")
        return True
   
    def _schedule(self) -> None:
        """Coloca um processo na CPU, caso a CPU esteja livre."""
        if self.running is None:
            self.running = self.scheduler.next_process()

    def _execute(self) -> bool:
        """
        Executa uma instrução do processo que está na CPU.

        As referências de página são distribuídas ao longo do tempo de CPU, para que o mapa
        de frames reflita a ocupação real a cada instrução.

        Returns:
            bool: True se uma instrução foi executada neste ciclo.
        """
        if self.running is None:
            return False

        process = self.running

        if process.pid not in self.started:
            print(f"process {process.pid} =>")
            print(f"P{process.pid} STARTED")
            self.started.add(process.pid)

        instruction = process.execute_instruction()
        print(f"P{process.pid} instruction {instruction}")

        # Divide as referências restantes pelo número de ticks que ainda faltam, incluindo
        # este. A ordem da string é preservada, então o total de faltas não se altera.
        pendentes = self.memory.pending_references(process)
        fatia = -(-pendentes // max(1, process.remaining_time + 1))
        self.memory.reference_slice(process, fatia)
        self._print_frames(f"P{process.pid} · instrução {instruction}")

        if process.is_finished:
            print(f"P{process.pid} return SIGINT")
            self.memory.release(process)
            self.resources.release(process)
            self.scheduler.return_process(process)
            self.running = None

        return True
    # ----------------------------------------------------------------------
    # Impressão
    # ----------------------------------------------------------------------

    def _print_creation(self, process: Process) -> None:
        """
        Imprime o bloco de identificação do processo recém-admitido.

        Args:
            process (Process): processo admitido.
        """
        print("dispatcher =>")
        print(f"    PID: {process.pid}")
        print(f"    frames: {process.max_frames}")
        print(f"    priority: {process.priority}")
        print(f"    time: {process.cpu_time}")
        print(f"    printers: {int(process.printer)}")
        print(f"    scanners: {int(process.scanner)}")
        print(f"    modems: {int(process.modem)}")
        print(f"    drives: {int(process.sata)}")
        
    def _print_frames(self, momento: str) -> None:
        """
        Imprime a ocupação real dos frames em uma linha compacta por partição.

        Args:
            momento (str): rótulo que indica quando a leitura foi feita.
        """
        if not MOSTRAR_FRAMES:
            return
        print(f"[frames · {momento}]")
        print(self.memory.frames_overview())

    def _print_report(self) -> None:
        """Imprime o estado final dos frames e as faltas de página por processo."""
        print("Estado final da memória física:")
        print(self.memory.frames_overview())

        print("Número de Faltas de Páginas por processo:")
        for process in self.processes:
            faults = self.memory.page_faults(process.pid)
            print(f"P{process.pid} = {faults} faltas de páginas")

        not_admitted = [p for p in self.processes if p.pid not in self.started]
        if not_admitted:
            print("Processos que não chegaram a executar:")
            for process in not_admitted:
                print(f"P{process.pid} — recursos ou memória indisponíveis")