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
#
# Decisões de implementação:
#
#   - Processos de tempo real não recebem recursos de E/S: _requirements devolve um dicionário
#     vazio para eles, o que faz can_allocate aceitar e allocate não consumir nada.
#   - A verificação compara a quantidade disponível com a quantidade pedida, e não com zero.
#     Hoje cada processo pede no máximo uma unidade por tipo, mas a comparação por quantidade
#     impede que uma alteração futura em Process quebre a exclusão mútua.
#   - is_real_time depende de priority, que nunca muda. O aging altera apenas current_priority,
#     então o conjunto de recursos devolvido em release é sempre igual ao consumido em allocate.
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


class NoAvailableResources(Exception):
    """Não há recursos disponíveis para o processo."""


# Compatibilidade com o nome anterior, que tinha erro de digitação.
# Pode ser removido quando nenhum módulo importar o nome antigo.
NoAvaliableResources = NoAvailableResources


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
        """
        Reserva para o processo todos os recursos que ele solicitou.

        Args:
            process (Process): processo que está sendo admitido.

        Raises:
            DoubleResourceAllocation: se o processo já detém recursos.
            NoAvailableResources: se algum recurso solicitado está esgotado.
        """
        if process.pid in self.holders:
            raise DoubleResourceAllocation(
                f"P{process.pid} já detém recursos de E/S."
            )

        if not self.can_allocate(process):
            raise NoAvailableResources(
                f"P{process.pid} não conseguiu todos os recursos solicitados."
            )

        for resource, quantity in self._requirements(process).items():
            self.available[resource] -= quantity

        self.holders.add(process.pid)

    def release(self, process: Process) -> None:
        """
        Devolve os recursos que o processo detinha.

        A operação é idempotente: chamar duas vezes não duplica a devolução.

        Args:
            process (Process): processo que terminou ou foi recusado.
        """
        if process.pid not in self.holders:
            return

        for resource, quantity in self._requirements(process).items():
            self.available[resource] += quantity

        self.holders.discard(process.pid)

    def can_allocate(self, process: Process) -> bool:
        """
        Informa se o processo pode receber todos os recursos que pediu.

        Args:
            process (Process): processo candidato.

        Returns:
            bool: True se todos os recursos solicitados estão disponíveis.
        """
        for resource, quantity in self._requirements(process).items():
            if self.available[resource] < quantity:
                return False
        return True

    def _requirements(self, process: Process) -> dict[Resource, int]:
        """
        Quantidade de cada recurso solicitada pelo processo.

        Processos de tempo real não usam E/S, então não solicitam nada. A regra fica aqui,
        e não em allocate, para que release devolva exatamente o que foi consumido.

        Args:
            process (Process): processo consultado.

        Returns:
            dict[Resource, int]: recurso para quantidade pedida.
        """
        if process.is_real_time:
            return {}

        return {
            resource: 1
            for resource in Resource
            if getattr(process, resource.value)
        }