# =================================================================================================
# MÓDULO DE RECURSOS (resources)
# =================================================================================================
#
# O pseudo-SO deve, além de escalonar o processo no compartilhamento da CPU, e gerenciar o espaço
# de memória de acordo com as áreas reservadas, ele deve gerenciar os seguintes recursos:
#
#   • 1 scanner
#   • 2 impressoras
#   • 1 modem
#   • 2 dispositivos SATA
#
# Todos os processos, com exceção daqueles de tempo-real podem obter qualquer um desses
# recursos. O pseudo-SO deve garantir que cada recurso seja alocado para um proceso por vez.
# Portanto, não há preempção na alocação dos dispositivos de E/S. Assim, processos de tempo real
# não precisam de recursos de I/O
# =================================================================================================

from enum import Enum

from process import Process


class Resource(Enum):
    PRINTER = "printer"
    SCANNER = "scanner"
    MODEM = "modem"
    SATA = "sata"


class DoubleResourceAllocation(RuntimeError):
    """Recursos alocados duas vezes para um mesmo processo."""


class NoAvaliableResources(Exception):
    """Não há recursos disponíveis para o processo."""


class ResourceManager:
    TOTAL = {
        Resource.PRINTER: 2,
        Resource.SCANNER: 1,
        Resource.MODEM: 1,
        Resource.SATA: 2,
    }

    def __init__(self) -> None:
        self.available = dict(self.TOTAL)
        self.holders: set[int] = set()  # quais processos estão com recursos

    def allocate(self, process: Process) -> None:
        if process.pid in self.holders:
            raise DoubleResourceAllocation

        if not self.can_allocate(process):
            raise NoAvaliableResources

        for resource in self.resources_from(process):
            self.available[resource] -= 1

        self.holders.add(process.pid)

    def release(self, process: Process) -> None:
        if process.pid not in self.holders:
            return

        for resource in self.resources_from(process):
            self.available[resource] += 1

        self.holders.discard(process.pid)

    def can_allocate(self, process: Process) -> bool:
        """Usado pelo dispatcher antes de fazer alocação de recursos."""
        for resource in self.resources_from(process):
            if self.available[resource] == 0:
                return False

        return True

    def missing_for(self, process: Process) -> list[Resource]:
        """Recursos pedidos pelo processo que estão indisponíveis agora."""
        return [r for r in self.resources_from(process) if self.available[r] == 0]

    def resources_from(self, process: Process) -> list[Resource]:
        """Recursos que o processo efetivamente recebe.

        Processos de tempo real não usam E/S: qualquer pedido deles é ignorado.
        """
        if process.is_real_time:
            return []

        requested_resources = []

        for resource in Resource:
            if getattr(process, resource.value):
                requested_resources.append(resource)

        return requested_resources
