class EventLogger:
    """Acumula as linhas de saída do pseudo-SO e imprime todas no fim."""

    def __init__(self) -> None:
        self.clock = 0
        self.lines: list[str] = []

    def set_tick(self, clock: int) -> None:
        """Atualiza o tick usado no prefixo das mensagens."""
        self.clock = clock

    def log(self, message: str = "", with_tick: bool = False) -> None:
        """Guarda uma linha, opcionalmente prefixada com o tick atual."""
        if with_tick:
            message = f"[t={self.clock:02d}] {message}"
        self.lines.append(message)

    def flush(self) -> None:
        """Imprime todas as linhas guardadas, na ordem em que foram registradas."""
        for line in self.lines:
            print(line)
        self.lines.clear()
