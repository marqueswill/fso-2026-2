# =================================================================================================
# PSEUDO-SO (main)
# =================================================================================================
#
# -------------------------------------------------------------------------------------------------
# Visão geral
# -------------------------------------------------------------------------------------------------
#
# Implementação de um pseudo-SO multiprogramado, composto por um Gerenciador de Processos, por um
# Gerenciador de Memória, por um Gerenciador de E/S e por um Gerenciador de Arquivos. O
# gerenciador de processos deve ser capaz de agrupar os processos em quatro níveis de
# prioridades. O gerenciador de memória deve garantir que um processo não acesse as regiões de
# memória de um outro processo. O gerenciador de E/S deve ser responsável por administrar a
# alocação e a liberação de todos os recursos disponíveis, garantindo uso exclusivo deles. E o
# gerenciador de arquivos deve permitir que os processos possam criar e deletar arquivos, de
# acordo com o modelo de alocação determinado. Os detalhes para a implementação desse pseudo-SO
# são descritos nas próximas seções.
#
# -------------------------------------------------------------------------------------------------
# Módulos
# -------------------------------------------------------------------------------------------------
#
# Conforme descrito anteriormente, espera-se que o programa seja dividido em, pelo menos, cinco
# grandes módulos: processo, memória, filas, recursos e arquivos. Esses modelos devem ser:
#
#   • Módulo de Processos – classes e estruturas de dados relativas ao processo. Basicamente,
#     mantém informações específicas do processo.
#   • Módulo de Filas – mantém as interfaces e funções que operam sobre os processos;
#   • Módulo de Memória – provê uma interface de abstração de memória RAM;
#   • Módulo de Recurso – trata a alocação e liberação dos recursos de E/S para os processos;
#   • Módulo de Arquivos – trata as operações create e delete sobre os arquivos.
#
# É importante ressaltar também que outros módulos podem ser utilizados, caso sejam necessários
#

import os
import sys

from dispatcher import Dispatcher
from filesystem import FileSystem
from input_parser import (
    InputError,
    parse_processes,
    parse_reference_strings,
    parse_files,
)
from memory import MemoryManager
from resources import ResourceManager
from scheduler import Scheduler
from logger import EventLogger


# faz o parser das informações e passa para o dispatcher para instanciá-lo
def main(argv):
    if len(argv) != 4:
        program = os.path.basename(argv[0])
        print(
            f"uso: python3 {program} processes.txt files.txt string.txt",
            file=sys.stderr,
        )
        return 1

    processes_path, files_path, strings_path = argv[1:]
    try:
        processes = parse_processes(processes_path)
        reference_strings = parse_reference_strings(strings_path)

        if len(reference_strings) != len(processes):
            raise InputError(
                f"{strings_path}: esperadas {len(processes)} strings de referência "
                f"(uma por processo), encontradas {len(reference_strings)}."
            )

        structure, data_segments = parse_files(files_path)
    except OSError as e:
        print(f"erro ao ler arquivo de entrada: {e}", file=sys.stderr)
        return 1
    except InputError as e:
        print(f"erro no arquivo de entrada: {e}", file=sys.stderr)
        return 1

    dispatcher = Dispatcher(
        processes=processes,
        memory=MemoryManager(reference_strings),
        resources=ResourceManager(),
        filesystem=FileSystem(structure, data_segments),
        scheduler=Scheduler(),
        logger=EventLogger(),
    )

    dispatcher.run()

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
