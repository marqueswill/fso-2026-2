from enum import Enum

from process import Process


class EventLogger:
    """Monta as mensagens de cada evento e imprime todas no fim da simulação."""

    def __init__(self) -> None:
        self.clock = 0
        self.lines: list[str] = []

    def set_tick(self, clock: int) -> None:
        """Atualiza o tick usado no prefixo das mensagens."""
        self.clock = clock

    def flush(self) -> None:
        """Imprime todas as linhas guardadas, na ordem em que foram registradas."""
        for line in self.lines:
            print(line)
        self.lines.clear()

    def process_admitted(self, process: Process) -> None:
        """Bloco de identificação exibido quando o processo é admitido."""
        self._log("dispatcher =>", with_tick=True)
        self._log(f"    PID: {process.pid}")
        self._log(f"    frames: {process.max_frames}")
        self._log(f"    priority: {process.priority}")
        self._log(f"    time: {process.cpu_time}")
        self._log(f"    printers: {int(process.printer)}")
        self._log(f"    scanners: {int(process.scanner)}")
        self._log(f"    modems: {int(process.modem)}")
        self._log(f"    drives: {int(process.sata)}")
        self._log()

    def instruction(self, process: Process, instruction: int) -> None:
        """Execução de uma instrução; a primeira também anuncia o início do processo."""
        if instruction == 1:
            self._log(f"process {process.pid} =>", with_tick=True)
            self._log(f"P{process.pid} STARTED", with_tick=True)
        self._log(f"P{process.pid} instruction {instruction}", with_tick=True)

    def process_finished(self, process: Process) -> None:
        """Término normal do processo."""
        self._log(f"P{process.pid} return SIGINT", with_tick=True)
        self._log()

    def process_rejected(self, process: Process, reason: Enum) -> None:
        """Processo descartado na chegada, com o motivo."""
        self._log(f"P{process.pid} rejeitado: {reason.value}", with_tick=True)
        self._log()

    def cpu_idle(self) -> None:
        """Nenhum processo executou neste tick."""
        self._log("CPU ociosa", with_tick=True)

    def simulation_stuck(self) -> None:
        """Nenhum processo pode mais progredir."""
        self._log(
            "nenhum processo pode progredir; encerrando a simulação.", with_tick=True
        )

    def file_operations(self, results: list) -> None:
        """Resultado de cada operação de arquivo (itens com .success e .message)."""
        self._log("Sistema de arquivos =>")
        for number, result in enumerate(results, start=1):
            status = "Sucesso" if result.success else "Falha"
            self._log(f"Operação {number} => {status}")
            self._log(result.message)
            self._log()

    def disk_map(self, blocks: list[str | None]) -> None:
        """Mapa de ocupação do disco; blocos livres (None) aparecem como 0."""
        self._log("Mapa de ocupação do disco:")
        self._log(" ".join(block or "0" for block in blocks))
        self._log()

    def page_faults(self, processes: list[Process], memory) -> None:
        """Total de faltas de página de cada processo (memory precisa ter page_faults(pid))."""
        self._log("Número de Faltas de Páginas por processo:")
        for process in processes:
            self._log(
                f"P{process.pid} = {memory.page_faults(process.pid)} faltas de páginas"
            )

    def _log(self, message: str = "", with_tick: bool = False) -> None:
        """Guarda uma linha, opcionalmente prefixada com o tick atual."""
        if with_tick:
            message = f"[t={self.clock:02d}] {message}"
        self.lines.append(message)
