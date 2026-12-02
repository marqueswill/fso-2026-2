# =================================================================================================
# MÓDULO DE ARQUIVOS (filesystem)
# =================================================================================================
#
# O pseudo-SO deve permitir que cada processo possa criar e deletar arquivos. Na criação de um
# arquivo, os dados devem ficar residentes no disco, mesmo após o encerramento do processo. O
# sistema de arquivos fará a alocação por meio do método de alocação contígua. Contudo, o arquivo
# deve ser tratado como uma unidade de manipulação. Além disso, para que possamos ter a mesma
# tomada de decisão, vamos considerar que o algoritmo a ser usado no armazenamento do disco
# (embora não seja usual ser usado na alocação do disco) seja o first-fit (sempre considerando a
# busca a partir do primeiro bloco do disco).
#
# Além disso, o sistema de arquivos deve garantir que os processos de tempo real possam criar (se
# tiver espaço) e deletar qualquer arquivo (mesmo que não tenha sido criado pelo processo). Por
# outro lado, os processos comuns do usuário, só podem deletar arquivos que tenham sido criados
# por eles, e podem criar quantos arquivos desejarem, no tamanho que for solicitado (se houver
# espaço suficiente).
#
# O sistema de arquivos terá como entrada um arquivo com extensão .txt, que contém a quantidade
# total de blocos no disco, a especificação dos segmentos ocupados por cada arquivo, as operações
# a serem realizadas por cada processo.
#
# Assim, após o pseudo-SO executar todos os processos, ele deve mostrar na tela do computador um
# mapa com a atual ocupação do disco, descrevendo quais arquivos estão em cada bloco, e quais são
# blocos vazios (identificados por 0).
# =================================================================================================

from dataclasses import dataclass, field

@dataclass
class OperationResult:
    success: bool
    message: str
    disk: list = field(default_factory=list)  # estado do disco após a operação

class FileSystem:
    def __init__(self, files_path) -> None:
        structure, data_segments = self.parse_files(files_path)

        self.files = []
        self.file_owners = {}
        self.total_blocks = structure["num_blocks"]
        self.disk_blocks = self.populate_disk_blocks(data_segments)
        self.operations = structure["operations"]

    def execute(self, processes, rejected_pids):
        op_results = []

        for op in self.operations:
            if op["pid"] in rejected_pids:
                # O processo existe, mas foi rejeitado na admissão e nunca executou.
                message = f'FALHA: O processo {op["pid"]} foi rejeitado na admissão e não pode operar sobre arquivos.'
                result = OperationResult(False, message)
            else:
                result = self.execute_operation(op, processes)

            result.disk = list(self.disk_blocks)
            op_results.append(result)

        return op_results

    def execute_operation(self, operation, processes):
        process = None
        op_pid = operation["pid"]
        file_name = operation["name"]
        op_code = operation["op"]

        for proc in processes:
            if proc.pid == op_pid:
                process = proc

        # Se não encontrou o processo retorna False
        if not process:
            message = f'FALHA: O processo {op_pid} não existe, portanto a operação {operation} não pode ser executada.'
            return OperationResult(False, message)
        else:
            priority = process.priority

        # Criar arquivo
        if op_code == 0:
            if file_name in self.files:
                message = f'FALHA: O arquivo {file_name} já existe.'
                return OperationResult(False, message)

            op_result = self.create_file(file_name, operation["size"])

            if op_result == False:
                message = f'FALHA: O processo {op_pid} não conseguiu criar o arquivo {file_name} por falta de espaço!'
                return OperationResult(False, message)
            else:
                self.files.append(file_name)
                self.file_owners[file_name] = process.pid
                blocos = [i for i, b in enumerate(self.disk_blocks) if b == file_name]
                if len(blocos) == 1:
                    blocos_str = f'bloco {blocos[0]}'
                else:
                    iniciais = ", ".join(str(b) for b in blocos[:-1])
                    blocos_str = f'blocos {iniciais} e {blocos[-1]}'
                message = f'SUCESSO: O processo {process.pid} criou o arquivo {file_name} ({blocos_str}).'

                return OperationResult(True, message)

        elif op_code == 1:
            if file_name not in self.files:
                message = f'FALHA: O processo {process.pid} não pode deletar o arquivo {file_name} porque ele não existe.'
                return OperationResult(False, message)

            # Se for processo de tempo real, sem problemas, pode deletar qualquer um.
            if priority == 0:
                self.delete_file(file_name)
                self.files.remove(file_name)
                self.file_owners.pop(file_name, None)
                message = f'SUCESSO: O processo {process.pid} deletou o arquivo {file_name}.'
                return OperationResult(True, message)

            # Se for processo de usuário, temos que verificar se ele é o dono do arquivo.
            else:
                if self.file_owners.get(file_name) == process.pid:
                    self.delete_file(file_name)
                    self.files.remove(file_name)
                    self.file_owners.pop(file_name)
                    message = f'SUCESSO: O processo {process.pid} deletou o arquivo {file_name}.'
                    return OperationResult(True, message)
                else:
                    message = f'FALHA: O processo {process.pid} não tem autorização para deletar o arquivo {file_name}.'
                    return OperationResult(False, message)
        else:
            message = f'FALHA: O opcode {op_code} é inválido.'
            return OperationResult(False, message)

    def create_file(self, name, size):
        # Se couber, cria e retorna True
        res, init_idx = self.first_fit(size)
        if res:
            for i in range(init_idx, size + init_idx):
                self.disk_blocks[i] = name
            return True
        else:
            # Se não couber retorna False
            return False

    def delete_file(self, name):
        i = 0
        n_blocks = self.total_blocks
        found = False

        for i in range(n_blocks):
            if self.disk_blocks[i] == name:
                found = True
                self.disk_blocks[i] = 0
            else:
                # Se tem mais elementos depois de achar, já retorna True
                if found:
                    return True

        # Se mandou apagar sem ter o arquivo, retorna False
        if not found:
            return False 
        if found:
            return True

    def parse_files(self, files_path):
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
                if (num == 1):
                    structures["num_blocks"] = int(line)
                # Segunda linha: quantidade de blocos ocupados
                elif (num == 2):
                    allocated_blocks = int(line)
                # Linhas de alocação de segmentos
                elif (num <= 2 + allocated_blocks):
                    file, start, end = [item.strip() for item in line.split(",")]
                    data_segments[file] = (int(start), int(end))
                # Linhas de operações
                else:
                    operation = [item.strip() for item in line.split(",")]
                    if operation[1] == '0':
                        pid, op, name, size = operation
                        pid = int(pid); op = int(op); size = int(size)
                        structures["operations"].append({"pid": pid, "op": op, "name": name, "size": size})
                    elif operation[1] == '1':
                        pid, op, name = operation
                        pid = int(pid); op = int(op)
                        structures["operations"].append({"pid": pid, "op": op, "name": name})
                    else:
                        # Código de operação inválido: a linha é mantida para que a
                        # execução a reporte como falha, em vez de descartá-la aqui.
                        pid = int(operation[0])
                        op = operation[1]
                        name = operation[2] if len(operation) > 2 else ""
                        structures["operations"].append({"pid": pid, "op": op, "name": name})
        return [structures, data_segments]

    def populate_disk_blocks(self, segments):
        i = 0
        n_blocks = self.total_blocks
        disk_blocks = [0 for x in range(n_blocks)]

        for file_name in segments.keys():
            self.files.append(file_name)
            start = segments[file_name][0]
            size = segments[file_name][1]
            for i in range(size):
                disk_blocks[start + i] = file_name

        return disk_blocks

    def first_fit(self, needed_blocks) -> list:
        # Verifica se o arquivo cabe no disco
        if needed_blocks < 1:
            return [False, None]
        free_segments = 0
        start_seg = 0
        i = 0
        in_sequence = False

        for block in self.disk_blocks:
            if block == 0:
                free_segments += 1

                if not in_sequence:
                    in_sequence = True
                    start_seg = i

                if free_segments >= needed_blocks:
                    return [True, start_seg]
            else:
                in_sequence = False
                free_segments = 0

            i += 1

        return [False, None]
