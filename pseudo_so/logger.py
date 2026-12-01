from process import Process

LARGURA = 72


def plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def intervalos(indices):
    """[0, 1, 2, 3, 8] -> '00-03, 08'"""
    grupos = []
    for i in sorted(indices):
        if grupos and i == grupos[-1][1] + 1:
            grupos[-1][1] = i
        else:
            grupos.append([i, i])
    return ", ".join(f"{a:02d}" if a == b else f"{a:02d}-{b:02d}" for a, b in grupos)


def tipo(process):
    return "tempo real" if process.is_real_time else "usuário"


class EventLogger:
    def __init__(self):
        self.clock = 0
        self.lines = []

        self.eventos = []  # eventos do tick atual
        self.ocioso = False  # CPU ociosa no tick atual
        self.inicio_ocioso = None  # início do intervalo ocioso em aberto
        self.fim_ocioso = None

        self.iniciou = set()  # PIDs que já executaram alguma instrução
        self.na_cpu = None  # PID que executou no tick anterior
        self.motivo_bloqueio = {}  # pid -> último motivo registrado

    def set_tick(self, clock):
        self._fecha_tick()
        self.clock = clock

    def flush(self):
        self._fecha_tick()
        self._fecha_ocioso()
        for line in self.lines:
            print(line)
        self.lines.clear()

    # ---------- chegada e admissão ----------

    def process_arrived(self, process):
        pass  # a linha só sai na admissão ou na rejeição

    def process_rejected(self, process, reason):
        self._evento(
            "chegada", f"P{process.pid} rejeitado ({tipo(process)}): {reason.value}"
        )

    def process_blocked(self, process, reason):
        # só registra quando o motivo muda, senão repete a cada tick
        if self.motivo_bloqueio.get(process.pid) == reason:
            return
        self.motivo_bloqueio[process.pid] = reason
        self._evento("filas", f"P{process.pid} aguardando na fila global: {reason}")

    def process_admitted(self, process, frames, resources, queue):
        self.motivo_bloqueio.pop(process.pid, None)

        self._evento(
            "dispatcher",
            f"P{process.pid} criado ({tipo(process)}) => priority {process.priority} | "
            f"frames {process.max_frames} | time {process.cpu_time} | "
            f"printers {int(process.printer)} | scanners {int(process.scanner)} | "
            f"modems {int(process.modem)} | drives {int(process.sata)}",
        )

        msg = f"P{process.pid} reservou frames {intervalos([f.index for f in frames])}"
        carregados = [f for f in frames if f.page is not None and f.page >= 0]
        if carregados:
            msg += f"; pré-carga da pág {carregados[0].page} no frame {carregados[0].index:02d}"
        self._evento("memória", msg)

        if resources:
            self._evento(
                "E/S", f"P{process.pid} alocou " + ", ".join(r.value for r in resources)
            )

        if not process.is_real_time:
            self._evento("filas", f"P{process.pid} entrou na {queue}")

    # ---------- execução ----------

    def instruction(self, process, instruction, queue):
        if process.pid not in self.iniciou:
            self.iniciou.add(process.pid)
            self._evento("CPU", f"P{process.pid} STARTED")
        elif self.na_cpu != process.pid:
            self._evento("CPU", f"P{process.pid} volta à CPU (vindo da {queue})")
        self.na_cpu = process.pid
        self._evento(
            "CPU", f"P{process.pid} instruction {instruction}/{process.cpu_time}"
        )

    def page_references(self, process, results):
        if not results:
            return
        faltas = sum(1 for r in results if r.fault)
        acertos = len(results) - faltas
        self._evento(
            "memória",
            f"P{process.pid} executou {plural(len(results), 'referência', 'referências')}: "
            f"{plural(faltas, 'falta', 'faltas')}, {plural(acertos, 'acerto', 'acertos')}",
        )

    def process_returned(self, process, old_priority, queue):
        if process.is_real_time:
            return  # tempo real não sofre preempção
        if process.current_priority != old_priority:
            mudanca = f"prioridade {old_priority} -> {process.current_priority}"
        else:
            mudanca = f"prioridade {old_priority}, já é a mais baixa"
        self._evento(
            "filas", f"P{process.pid} preemptado ({mudanca}); foi para a {queue}"
        )

    def process_aged(self, promoted_processes):
        for process, antiga, nova in promoted_processes:
            self._evento(
                "filas",
                f"P{process.pid} promovido por aging: prioridade {antiga} -> {nova}",
            )

    def process_finished(self, process, frames, resources, faults):
        self._evento("CPU", f"P{process.pid} FINISHED")
        self._evento(
            "memória",
            f"P{process.pid} liberou frames {intervalos([f.index for f in frames])} "
            f"({plural(faults, 'falta', 'faltas')} de página no total)",
        )
        if resources:
            self._evento(
                "E/S",
                f"P{process.pid} liberou " + ", ".join(r.value for r in resources),
            )

    def cpu_idle(self):
        self.ocioso = True
        self.na_cpu = None

    def simulation_stuck(self):
        self._evento("CPU", "nenhum processo pode progredir; encerrando a simulação.")

    # ---------- relatórios finais ----------

    def file_operations(self, results):
        self._secao("Sistema de arquivos")
        for numero, result in enumerate(results, start=1):
            status = "Sucesso" if result.success else "Falha"
            self._log(f"Operação {numero} => {status}")
            self._log(f"  {result.message}")
            self._log()

    def disk_map(self, blocks):
        self._secao("Mapa de ocupação do disco")
        borda = "+" + "---+" * len(blocks)
        self._log(borda)
        self._log("|" + "".join(f" {b or ' '} |" for b in blocks))
        self._log(borda)
        self._log(" " + "".join(f"{i:^4}" for i in range(len(blocks))).rstrip())
        self._log()

    def page_faults(self, processes, memory):
        self._secao("Número de Faltas de Páginas por processo")
        for process in processes:
            n = memory.page_faults(process.pid)
            texto = "falta de página" if n == 1 else "faltas de páginas"
            self._log(f"P{process.pid} = {n} {texto}")
        self._log()

    # ---------- auxiliares ----------

    def _evento(self, modulo, msg):
        self.eventos.append(f"  {modulo:<10} {msg}")

    def _fecha_tick(self):
        eventos, ocioso = self.eventos, self.ocioso
        self.eventos, self.ocioso = [], False

        # tick só com CPU ociosa: acumula num intervalo em vez de imprimir
        if not eventos:
            if ocioso:
                if self.inicio_ocioso is None:
                    self.inicio_ocioso = self.clock
                self.fim_ocioso = self.clock
            return

        self._fecha_ocioso()
        self._log(f"-- t={self.clock:02d} ".ljust(LARGURA, "-"))
        self.lines.extend(eventos)
        if ocioso:
            self._log(f"  {'CPU':<10} ociosa")
        self._log()

    def _fecha_ocioso(self):
        if self.inicio_ocioso is None:
            return
        a, b = self.inicio_ocioso, self.fim_ocioso
        self.inicio_ocioso = self.fim_ocioso = None
        if a == b:
            self._log(f"-- t={a:02d}: CPU ociosa")
        else:
            self._log(f"-- t={a:02d}..{b:02d}: CPU ociosa ({b - a + 1} ticks)")
        self._log()

    def _secao(self, titulo):
        self._fecha_tick()
        self._fecha_ocioso()
        self._log(f"== {titulo} ".ljust(LARGURA, "="))
        self._log()

    def _log(self, msg=""):
        self.lines.append(msg)
