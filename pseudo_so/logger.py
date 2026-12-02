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

        self.historico = {}  # pid -> o que aconteceu com o processo (pro resumo final)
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
        # a linha só sai na admissão ou na rejeição; aqui só guarda o tick
        self._hist(process)["chegada"] = self.clock

    def process_rejected(self, process, reason):
        self._hist(process)["rejeitado"] = reason
        self._evento("chegada", f"P{process.pid} rejeitado ({tipo(process)}): {reason}")

    def real_time_io_ignored(self, process):
        pedidos = [
            nome
            for nome in ("printer", "scanner", "modem", "sata")
            if getattr(process, nome)
        ]
        self._evento(
            "E/S",
            f"P{process.pid} (tempo real) pediu {', '.join(pedidos)}; "
            "requisição ignorada, tempo real não usa E/S",
        )

    def process_blocked(self, process, reason):
        # só registra quando o motivo muda, senão repete a cada tick
        if self.motivo_bloqueio.get(process.pid) == reason:
            return
        self.motivo_bloqueio[process.pid] = reason
        self._evento("filas", f"P{process.pid} aguardando na fila global: {reason}")

    def process_admitted(self, process, frames, resources, queue):
        self._hist(process)["admissao"] = self.clock
        self._hist(process)["frames_iniciais"] = {
            f.index: (f.page if f.page is not None and f.page >= 0 else None)
            for f in frames
        }
        self.motivo_bloqueio.pop(process.pid, None)

        # mostra o que foi de fato alocado (tempo real nunca recebe E/S)
        alocados = {r.value for r in resources}
        self._evento(
            "dispatcher",
            f"P{process.pid} criado ({tipo(process)}) => priority {process.priority} | "
            f"frames {process.max_frames} | time {process.cpu_time} | "
            f"printers {int('printer' in alocados)} | scanners {int('scanner' in alocados)} | "
            f"modems {int('modem' in alocados)} | drives {int('sata' in alocados)}",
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
        hist = self._hist(process)
        if hist["inicio"] is None:
            hist["inicio"] = self.clock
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
        self._hist(process)["referencias"].extend(results)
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
        self._hist(process)["preempcoes"] += 1
        if process.current_priority != old_priority:
            mudanca = f"prioridade {old_priority} -> {process.current_priority}"
        else:
            mudanca = f"prioridade {old_priority}, já é a mais baixa"
        self._evento(
            "filas", f"P{process.pid} preemptado ({mudanca}); foi para a {queue}"
        )

    def process_aged(self, promoted_processes):
        for process, antiga, nova in promoted_processes:
            self._hist(process)["promocoes"] += 1
            self._evento(
                "filas",
                f"P{process.pid} promovido por aging: prioridade {antiga} -> {nova}",
            )

    def process_finished(self, process, frames, resources, faults):
        self._hist(process)["fim"] = self.clock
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

    def final_state(self, processes, memory, resources, scheduler):
        self._estado_modulos(memory, resources, scheduler)

    def _resumo_processos(self, processes, memory):
        self._secao("Estado final dos processos")
        cabecalho = (
            f"{'PID':>3}  {'tipo':<10} {'prio':>6}  {'chegada':>7} {'admissão':>8} "
            f"{'início':>6} {'fim':>4} {'espera':>6} {'preempções':>10} {'promoções':>9} "
            f"{'faltas':>6}  situação"
        )
        self._log(cabecalho)
        self._log("-" * len(cabecalho))

        def t(valor):
            return "-" if valor is None else f"{valor:02d}"

        for p in processes:
            h = self._hist(p)
            if h["rejeitado"]:
                situacao = f"rejeitado ({h['rejeitado']})"
            elif h["fim"] is not None:
                situacao = "terminou"
            elif h["admissao"] is None:
                situacao = "nunca admitido"
            else:
                situacao = f"incompleto ({p.remaining_time} ticks restantes)"

            # espera = tempo no sistema que não foi gasto na CPU
            espera = "-"
            if h["fim"] is not None and h["chegada"] is not None:
                espera = str(h["fim"] + 1 - h["chegada"] - p.cpu_time)

            self._log(
                f"{p.pid:>3}  {tipo(p):<10} {f'{p.priority}->{p.current_priority}':>6}  "
                f"{t(h['chegada']):>7} {t(h['admissao']):>8} {t(h['inicio']):>6} "
                f"{t(h['fim']):>4} {espera:>6} {h['preempcoes']:>10} {h['promocoes']:>9} "
                f"{memory.page_faults(p.pid):>6}  {situacao}"
            )
        self._log()

    def _tabelas_lru(self, processes):
        # uma coluna por referência, uma linha por frame do processo; '*' marca falta
        com_refs = [p for p in processes if self._hist(p)["referencias"]]
        if not com_refs:
            return
        self._secao("Substituição de páginas (LRU local)")

        for p in com_refs:
            h = self._hist(p)
            refs = h["referencias"]
            frames = dict(h["frames_iniciais"])
            colunas = []
            for r in refs:
                frames[r.frame] = r.page
                colunas.append(dict(frames))

            w = max(2, max(len(str(r.page)) for r in refs))

            def cel(v):
                return f"{'.' if v is None else v:>{w}}"

            faltas = sum(1 for r in refs if r.fault)
            self._log(
                f"P{p.pid} ({plural(len(frames), 'frame', 'frames')}, "
                f"{plural(faltas, 'falta', 'faltas')})"
            )
            self._log("ref      " + " ".join(cel(r.page) for r in refs))
            for i in sorted(frames):
                self._log(f"fr {i:02d}    " + " ".join(cel(c.get(i)) for c in colunas))
            self._log(
                "falta    "
                + " ".join(cel("*" if r.fault else " ") for r in refs).rstrip()
            )
            self._log()

    def _estado_modulos(self, memory, resources, scheduler):
        # uma linha por módulo se estiver tudo limpo; detalhe só do que ficou preso
        self._secao("Estado final dos módulos")

        ocupados = [f for f in memory.frames if not f.is_free]
        if ocupados:
            self._log("Memória: frames ainda ocupados")
            for f in ocupados:
                self._log(f"  frame {f.index:02d}: P{f.pid}")
        else:
            self._log(
                f"Memória: {len(memory.frames)}/{len(memory.frames)} frames livres"
            )

        em_uso = {
            r: total - resources.available[r] for r, total in resources.TOTAL.items()
        }
        if any(em_uso.values()) or resources.holders:
            donos = ", ".join(f"P{pid}" for pid in sorted(resources.holders))
            self._log(f"E/S: recursos ainda alocados (com {donos})")
            for r, n in em_uso.items():
                if n:
                    self._log(f"  {r.value}: {n}/{resources.TOTAL[r]} em uso")
        else:
            self._log("E/S: todos os recursos disponíveis")

        filas = [
            ("global", scheduler.global_queue),
            ("tempo real", scheduler.real_time_queue),
        ]
        filas += [
            (f"usuário {i}", q) for i, q in enumerate(scheduler.user_queues, start=1)
        ]
        sobrando = [(nome, q) for nome, q in filas if len(q)]
        if sobrando:
            self._log("Filas: ainda há processos")
            for nome, q in sobrando:
                self._log(f"  {nome}: " + " ".join(f"P{p.pid}" for p in q))
        else:
            self._log("Filas: vazias")
        self._log()

    def file_operations(self, results):
        self._secao("Sistema de arquivos")
        for numero, result in enumerate(results, start=1):  
            status = "Sucesso" if result.success else "Falha"
            self._log(f"Operação {numero} => {status}")
            self._log(f"  {result.message}")
            # if result.disk:
            #     self._desenha_mapa(result.disk, recuo="  ")
            self._log()

    def disk_map(self, blocks):
        self._secao("Mapa de ocupação do disco")
        self._desenha_mapa(blocks)
        self._log()

    def _desenha_mapa(self, blocks, recuo=""):
        # quebra o mapa em várias linhas para não passar de LARGURA colunas;
        # a célula cresce para caber o maior nome de arquivo ou índice de bloco
        if not blocks:
            return
        w = max(1, max(len(str(b)) for b in blocks), len(str(len(blocks) - 1)))
        w += 1 - w % 2  # largura ímpar centraliza nomes de 1 caractere
        passo = w + 3
        por_linha = max(1, (LARGURA - len(recuo) - 1) // passo)

        for inicio in range(0, len(blocks), por_linha):
            if inicio:
                self._log()
            fatia = blocks[inicio : inicio + por_linha]
            borda = "+" + ("-" * (w + 2) + "+") * len(fatia)
            self._log(recuo + borda)
            self._log(recuo + "|" + "".join(f" {str(b):^{w}} |" for b in fatia))
            self._log(recuo + borda)
            indices = "".join(
                f"{inicio + j:^{passo}}" for j in range(len(fatia))
            ).rstrip()
            self._log(recuo + " " + indices)

    def page_faults(self, processes, memory):
        self._resumo_processos(processes, memory)
        self._secao("Número de Faltas de Páginas por processo")

        for process in processes:
            n = memory.page_faults(process.pid)
            texto = "falta de página" if n == 1 else "faltas de páginas"
            self._log(f"P{process.pid} = {n} {texto}")
        self._log()

        self._tabelas_lru(processes)

    # ---------- auxiliares ----------

    def _hist(self, process):
        if process.pid not in self.historico:
            self.historico[process.pid] = {
                "chegada": None,
                "admissao": None,
                "inicio": None,
                "fim": None,
                "rejeitado": None,
                "preempcoes": 0,
                "promocoes": 0,
                "frames_iniciais": {},  # frame -> página na admissão (None = vazio)
                "referencias": [],  # ReferenceResult de cada acesso, em ordem
            }
        return self.historico[process.pid]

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
