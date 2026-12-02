# -------------------------------------------------------------------------------------------------
# Arquivos de entrada
# -------------------------------------------------------------------------------------------------
#
# O programa deve ler três arquivos. O primeiro é um arquivo contendo as informações dos
# processos a serem criados e gerenciados pelo pseudo-SO. O segundo arquivo traz a descrição das
# operações a serem realizadas pelo sistema de arquivos. E o terceiro arquivo contém as strings
# de referência das páginas usadas na execução de cada processo.
#
# --- 1º arquivo (processos) ---
#
# No primeiro arquivo, cuja extensão deve ser .txt, cada linha contém as informações de um único
# processo. Portanto, um arquivo com 2 linhas deve disparar 2 processos, outro arquivo com 5
# linhas fará com que o programa dispare 5 processos, e assim por diante. Cada processo,
# portanto, cada linha, deve conter os seguintes dados:
#
#   <tempo de inicialização>, <prioridade>, <tempo de processador>,
#   <tamanho máximo do conjunto de trabalho>, <requisição da impressora>,
#   <requisição do scanner>, <requisição do modem>, <requisição do disco SATA>
#
# --- 2º arquivo (sistema de arquivos) ---
#
# No segundo arquivo, cuja extensão também deve ser .txt, haverá a quantidade total de blocos no
# disco, a quantidade de blocos ocupados, a identificação de quais arquivos já estão gravados no
# disco, a localização dos blocos usados por cada arquivo, a identificação de qual processo
# efetuará cada operação, a identificação das operações, sendo código 0 para criar um arquivo, e
# código 1 para deletar um arquivo. Além disso, para as operações de criação deve constar o nome
# do arquivo a ser criado, e a quantidade de blocos ocupada pelo arquivo. Por outro lado, na
# operação de deletar um arquivo, deve constar apenas o nome do arquivo a ser deletado. Dessa
# forma, a organização interna do arquivo de entrada com as operações de arquivo deve ser:
#
#   - Linha 1: Quantidade de blocos do disco;
#   - Linha 2: Quantidade de segmentos ocupados no disco (n);
#   - A partir da Linha 3 até Linha n + 2: arquivo (a ser identificado por uma letra), número do
#     primeiro bloco gravado, quantidade de blocos ocupados por este arquivo;
#   - A partir da linha n + 3: cada linha representa uma operação a ser efetivada pelo sistema de
#     arquivos do pseudo-SO. Para isso, essas linhas vão conter:
#
#       <ID_Processo>, <Código_Operação>, <Nome_arquivo>, <se_operacaoCriar_numero_blocos>.
#
#     Para padronizar, o <ID_Processo> deve sempre iniciar em 0 (zero), ou seja, os processos vão
#     ser numerados de <0> até <Quantidade de Processos – 1>.
#
# --- 3º arquivo (strings de referência) ---
#
# O terceiro arquivo de entrada, também com extensão .txt, deve ter em cada linha a string de
# referência que será usada na execução de cada processo. Todas as páginas e frames têm o mesmo
# tamanho, que foi especificado em 1k
# =================================================================================================


from process import LOWEST_USER_PRIORITY, REAL_TIME_PRIORITY, Process
from scheduler import MAX_PROCESSES

FIELDS_PER_PROCESS = 8


class InputError(Exception):
    """Erro de formato ou de valor em um arquivo de entrada."""


def parse_processes(path: str) -> list[Process]:
    """Lê o processes.txt e cria um Process por linha.

    Args:
        path (str): caminho do arquivo de processos.

    Returns:
        list[Process]: processos na ordem do arquivo (PID = posição).

    Raises:
        InputError: se alguma linha for inválida ou houver mais de MAX_PROCESSES processos.
    """
    lines = _read_non_empty_lines(path)

    if len(lines) > MAX_PROCESSES:
        raise InputError(f"{path}: {len(lines)} processos; o máximo é {MAX_PROCESSES}.")

    return [
        _create_process(pid, text, f"{path}, linha {line_number}")
        for pid, (line_number, text) in enumerate(lines)
    ]


def parse_reference_strings(path: str) -> list[list[int]]:
    """Lê o string.txt; cada linha vira a lista de páginas referenciadas por um processo.

    As páginas podem estar separadas por vírgula e/ou espaço.

    Args:
        path (str): caminho do arquivo de strings de referência.

    Returns:
        list[list[int]]: uma string de referência por processo, na ordem do arquivo.

    Raises:
        InputError: se alguma página não for um inteiro >= 0.
    """
    reference_strings = []
    for line_number, text in _read_non_empty_lines(path):
        origin = f"{path}, linha {line_number}"
        try:
            pages = [int(page) for page in text.replace(",", " ").split()]
        except ValueError:
            raise InputError(
                f"{origin}: todas as páginas devem ser inteiras."
            ) from None
        if any(page < 0 for page in pages):
            raise InputError(f"{origin}: página inválida.")
        reference_strings.append(pages)
    return reference_strings


def _read_non_empty_lines(path: str) -> list[tuple[int, str]]:
    """Devolve (número da linha, texto) de cada linha não vazia do arquivo."""
    with open(path, encoding="utf-8") as file:
        return [
            (number, text.strip())
            for number, text in enumerate(file, start=1)
            if text.strip()
        ]


def _create_process(pid: int, line: str, origin: str) -> Process:
    """Valida os campos de uma linha do processes.txt e cria o Process."""
    start_time, priority, cpu_time, max_frames, printer, scanner, modem, sata = (
        _parse_fields(line, origin)
    )

    if not REAL_TIME_PRIORITY <= priority <= LOWEST_USER_PRIORITY:
        raise InputError(
            f"{origin}: prioridade deve estar entre "
            f"{REAL_TIME_PRIORITY} e {LOWEST_USER_PRIORITY}."
        )
    if cpu_time < 1:
        raise InputError(f"{origin}: tempo de processador deve ser >= 1.")
    if max_frames < 1:
        raise InputError(f"{origin}: conjunto de trabalho deve ser >= 1.")
    if printer > 2:
        raise InputError(f"{origin}: requisição de impressora inválida ({printer}).")
    if scanner > 1:
        raise InputError(f"{origin}: requisição de scanner inválida ({scanner}).")
    if modem > 1:
        raise InputError(f"{origin}: requisição de modem inválida ({modem}).")
    if sata > 2:
        raise InputError(f"{origin}: requisição de disco SATA inválida ({sata}).")

    return Process(
        pid=pid,
        start_time=start_time,
        priority=priority,
        cpu_time=cpu_time,
        max_frames=max_frames,
        printer=bool(printer),
        scanner=bool(scanner),
        modem=bool(modem),
        sata=bool(sata),
    )


def _parse_fields(line: str, origin: str) -> list[int]:
    """Separa a linha por vírgulas e converte os campos em inteiros >= 0."""
    fields = line.split(",")
    if len(fields) != FIELDS_PER_PROCESS:
        raise InputError(
            f"{origin}: esperados {FIELDS_PER_PROCESS} campos, "
            f"encontrados {len(fields)}."
        )
    try:
        values = [int(field) for field in fields]
    except ValueError:
        raise InputError(f"{origin}: todos os campos devem ser inteiros.") from None
    if any(value < 0 for value in values):
        raise InputError(f"{origin}: valores não podem ser negativos.")
    return values


def parse_files(files_path):
    structures = {"num_blocks": 0, "operations": []}
    allocated_blocks = 0
    data_segments = {}

    # Abre o arquivo
    with open(files_path, mode="r", encoding="utf-8") as file:
        num = 0
        for line in file:
            line = line.strip()

            if not line:
                continue
            # Contar apenas linhas não vazias
            num += 1

            # Primeira linha: quantidade de blocos total
            if num == 1:
                structures["num_blocks"] = int(line)
            # Segunda linha: quantidade de blocos ocupados
            elif num == 2:
                allocated_blocks = int(line)
            # Linhas de alocação de segmentos
            elif num <= 2 + allocated_blocks:
                file, start, end = [item.strip() for item in line.split(",")]
                data_segments[file] = (int(start), int(end))
            # Linhas de operações
            else:
                operation = [item.strip() for item in line.split(",")]
                if operation[1] == "0":
                    pid, op, name, size = operation
                    pid = int(pid)
                    op = int(op)
                    size = int(size)
                    structures["operations"].append(
                        {"pid": pid, "op": op, "name": name, "size": size}
                    )
                elif operation[1] == "1":
                    pid, op, name = operation
                    pid = int(pid)
                    op = int(op)
                    structures["operations"].append(
                        {"pid": pid, "op": op, "name": name}
                    )
                else:
                    # Código de operação inválido: a linha é mantida para que a
                    # execução a reporte como falha, em vez de descartá-la aqui.
                    pid = int(operation[0])
                    op = operation[1]
                    name = operation[2] if len(operation) > 2 else ""
                    structures["operations"].append(
                        {"pid": pid, "op": op, "name": name}
                    )
    return [structures, data_segments]
