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


class Dispatcher:
    def __init__(self, processes, memory, resources, filesystem, scheduler):
        self.clock = 0
        self.running = None  # retorna processo sendo executado

        self.processes = processes
        self.memory = memory
        self.resources = resources
        self.filesystem = filesystem
        self.scheduler = scheduler

    def run(self):
        # Pro
        while not self._all_finished():
            self._handle_arrivals()
            self._admit_waiting()
            self._schedule()
            self.scheduler.apply_aging()
            self._execute()

            self.clock += 1

        self.filesystem.execute(self.processes) # assumi que ele vai aplicar operações em batch com todos processos já criados
        self._print_report()

    def _all_finished(self):
        return True

    def _handle_arrivals(self):
        pass

    def _admit_waiting(self):
        pass
        # Alocação de recursos feita em conjunto
        # if self.memory.can_allocate(process) and self.resources.can_allocate(process):
        #     self.memory.allocate(process)
        #     self.resources.allocate(process)

    def _schedule(self):
        pass
    
    def _execute(self):
        pass

    def _print_creation(self, process):
        pass
    
    def _print_report(self):
        pass
