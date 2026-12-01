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
# =================================================================================================
#
# Decisões de implementação:
#
#   - O disco é representado por uma lista de ocupantes: None indica bloco livre. O mapa impresso
#     troca None por "0", conforme a especificação.
#   - A alocação é contígua e first-fit: a busca percorre o disco do bloco 0 em diante contando a
#     sequência livre corrente. Um arquivo nunca é dividido em blocos espalhados.
#   - Arquivos carregados do arquivo de entrada têm creator = None, porque não foram criados por
#     nenhum processo desta execução. Só processos de tempo real podem removê-los.
#   - Processo inexistente gera mensagem na saída, nunca exceção: a operação é apenas descartada.
#   - Arquivos persistem após o término do processo: nada é removido no encerramento.
# =================================================================================================

from dataclasses import dataclass

CREATE = 0
DELETE = 1


class FileSystemError(Exception):
    """Arquivo de disco malformado."""


@dataclass
class FileEntry:
    """Um arquivo residente no disco."""

    name: str
    start: int
    blocks: int
    creator: int | None = None

    @property
    def end(self) -> int:
        """Índice do último bloco ocupado pelo arquivo."""
        return self.start + self.blocks - 1


@dataclass
class Operation:
    """Uma operação de arquivo lida do arquivo de entrada."""

    pid: int
    code: int
    name: str
    blocks: int = 0


class FileSystem:
    """Gerencia o disco simulado com alocação contígua e estratégia first-fit."""

    def __init__(self, files_path: str) -> None:
        """
        Lê o arquivo de disco e monta o estado inicial.

        Args:
            files_path (str): caminho do arquivo com blocos, arquivos e operações.

        Raises:
            FileSystemError: se o arquivo estiver malformado ou inconsistente.
        """
        self.total_blocks = 0
        self.blocks: list[str | None] = []
        self.files: dict[str, FileEntry] = {}
        self.operations: list[Operation] = []
        self._load(files_path)

    # ----------------------------------------------------------------------
    # Carga do arquivo de entrada
    # ----------------------------------------------------------------------

    def _load(self, path: str) -> None:
        """Interpreta as três seções do arquivo de disco."""
        with open(path, encoding="utf-8") as file:
            lines = [line.strip() for line in file if line.strip()]

        if len(lines) < 2:
            raise FileSystemError(
                f"{path}: são necessárias ao menos duas linhas (blocos e segmentos)."
            )

        self.total_blocks = self._positive(lines[0], path, "quantidade de blocos")
        self.blocks = [None] * self.total_blocks

        ocupados = self._non_negative(lines[1], path, "quantidade de segmentos")
        limite = 2 + ocupados
        if len(lines) < limite:
            raise FileSystemError(
                f"{path}: esperados {ocupados} segmentos ocupados, encontrados "
                f"{len(lines) - 2}."
            )

        for line in lines[2:limite]:
            name, start, size = self._split(line, 3, path)
            self._place(name, start, size, creator=None)

        for line in lines[limite:]:
            campos = self._split(line, None, path)
            if len(campos) < 3:
                raise FileSystemError(
                    f"{path}: operação inválida (esperado pid, código e arquivo): {line}"
                )
            self.operations.append(Operation(
                pid=campos[0],
                code=campos[1],
                name=self._name(line.split(",")[2], path),
                blocks=campos[3] if len(campos) > 3 else 0,
            ))

    @staticmethod
    def _positive(text: str, path: str, campo: str) -> int:
        """Converte um campo que deve ser inteiro maior que zero."""
        try:
            valor = int(text)
        except ValueError:
            raise FileSystemError(f"{path}: {campo} deve ser inteiro: {text}") from None
        if valor < 1:
            raise FileSystemError(f"{path}: {campo} deve ser maior que zero: {valor}")
        return valor

    @staticmethod
    def _non_negative(text: str, path: str, campo: str) -> int:
        """Converte um campo que deve ser inteiro maior ou igual a zero."""
        try:
            valor = int(text)
        except ValueError:
            raise FileSystemError(f"{path}: {campo} deve ser inteiro: {text}") from None
        if valor < 0:
            raise FileSystemError(f"{path}: {campo} não pode ser negativo: {valor}")
        return valor

    @classmethod
    def _split(cls, line: str, esperados: int | None, path: str) -> list[int]:
        """Separa uma linha por vírgula e converte os campos numéricos."""
        partes = [parte.strip() for parte in line.split(",")]
        if esperados is not None and len(partes) != esperados:
            raise FileSystemError(
                f"{path}: esperados {esperados} campos, encontrados {len(partes)}: {line}"
            )
        try:
            return [int(parte) for parte in partes if parte != ""]
        except ValueError:
            raise FileSystemError(f"{path}: campos devem ser inteiros: {line}") from None

    @staticmethod
    def _name(text: str, path: str) -> str:
        """Valida o nome de um arquivo."""
        nome = text.strip()
        if not nome:
            raise FileSystemError(f"{path}: nome de arquivo vazio.")
        return nome

    # ----------------------------------------------------------------------
    # Execução das operações
    # ----------------------------------------------------------------------

    def execute(self, processes) -> None:
        """
        Aplica todas as operações do arquivo e imprime o relatório do sistema de arquivos.

        Args:
            processes (list[Process]): processos da execução, indexados pelo PID.
        """
        print("Sistema de arquivos =>")

        for numero, operation in enumerate(self.operations, start=1):
            print(f"Operação {numero} =>")

            if operation.pid >= len(processes) or operation.pid < 0:
                print("Falha")
                print(f"O processo {operation.pid} não existe.\n")
                continue

            process = processes[operation.pid]

            if operation.code == CREATE:
                self._report_create(
                    operation, self.create(operation.pid, operation.name, operation.blocks)
                )
            elif operation.code == DELETE:
                self._report_delete(
                    operation,
                    self.delete(operation.pid, operation.name, process.is_real_time),
                )
            else:
                print("Falha")
                print(f"Código de operação inválido: {operation.code}.\n")

        self.print_map()

    def create(self, pid: int, name: str, size: int) -> tuple[bool, str]:
        """
        Cria um arquivo com alocação contígua.

        Args:
            pid (int): processo solicitante.
            name (str): nome do arquivo.
            size (int): quantidade de blocos pedida.

        Returns:
            tuple[bool, str]: sucesso e detalhe (faixa de blocos ou motivo da falha).
        """
        if name in self.files:
            return False, f"o arquivo {name} já existe"
        if size < 1:
            return False, "quantidade de blocos inválida"

        start = self._first_fit(size)
        if start is None:
            return False, "falta de espaço"

        self._place(name, start, size, creator=pid)
        return True, self._block_range(start, size)

    def delete(self, pid: int, name: str, is_real_time: bool) -> tuple[bool, str]:
        """
        Remove um arquivo do disco, respeitando as regras de permissão.

        Args:
            pid (int): processo solicitante.
            name (str): nome do arquivo.
            is_real_time (bool): se o solicitante é de tempo real.

        Returns:
            tuple[bool, str]: sucesso e detalhe (motivo da falha, quando houver).
        """
        entry = self.files.get(name)
        if entry is None:
            return False, "não existe"
        if not is_real_time and entry.creator != pid:
            return False, f"não pertence ao processo {pid}"

        self._remove(entry)
        return True, ""

    # ----------------------------------------------------------------------
    # Alocação
    # ----------------------------------------------------------------------

    def _first_fit(self, size: int) -> int | None:
        """
        Localiza a primeira faixa contígua de blocos livres, a partir do bloco 0.

        Args:
            size (int): quantidade de blocos necessária.

        Returns:
            int | None: índice do primeiro bloco da faixa, ou None se não houver.
        """
        livres = 0
        for indice, ocupante in enumerate(self.blocks):
            if ocupante is None:
                livres += 1
                if livres == size:
                    return indice - size + 1
            else:
                livres = 0
        return None

    def _place(self, name: str, start: int, size: int, creator: int | None) -> None:
        """Grava o arquivo nos blocos indicados."""
        if start < 0 or size < 1 or start + size > self.total_blocks:
            raise FileSystemError(
                f"arquivo {name}: faixa {start}..{start + size - 1} fora do disco "
                f"de {self.total_blocks} blocos."
            )
        for posicao in range(start, start + size):
            if self.blocks[posicao] is not None:
                raise FileSystemError(
                    f"arquivo {name}: bloco {posicao} já ocupado por "
                    f"{self.blocks[posicao]}."
                )
            self.blocks[posicao] = name
        self.files[name] = FileEntry(name, start, size, creator)

    def _remove(self, entry: FileEntry) -> None:
        """Libera todos os blocos ocupados pelo arquivo."""
        for posicao in range(entry.start, entry.end + 1):
            self.blocks[posicao] = None
        del self.files[entry.name]

    @staticmethod
    def _block_range(start: int, size: int) -> str:
        """Formata a faixa de blocos no padrão 'blocos 0, 1 e 2'."""
        numeros = [str(start + deslocamento) for deslocamento in range(size)]
        if len(numeros) == 1:
            return f"bloco {numeros[0]}"
        return "blocos " + ", ".join(numeros[:-1]) + f" e {numeros[-1]}"

    # ----------------------------------------------------------------------
    # Relatório
    # ----------------------------------------------------------------------

    def _report_create(self, operation: Operation, result: tuple[bool, str]) -> None:
        """Imprime o resultado de uma operação de criação."""
        success, detail = result
        print("Sucesso" if success else "Falha")
        if success:
            print(f"O processo {operation.pid} criou o arquivo {operation.name} ({detail}).\n")
        else:
            print(f"O processo {operation.pid} não pode criar o arquivo "
                  f"{operation.name} ({detail}).\n")

    def _report_delete(self, operation: Operation, result: tuple[bool, str]) -> None:
        """Imprime o resultado de uma operação de remoção."""
        success, detail = result
        print("Sucesso" if success else "Falha")
        if success:
            print(f"O processo {operation.pid} deletou o arquivo {operation.name}.\n")
        elif detail == "não existe":
            print(f"O processo {operation.pid} não pode deletar o arquivo "
                  f"{operation.name} porque ele não existe.\n")
        else:
            print(f"O processo {operation.pid} não pode deletar o arquivo "
                  f"{operation.name} porque {detail}.\n")

    def map_line(self) -> str:
        """Devolve o mapa de ocupação em uma linha, com 0 nos blocos livres."""
        return " ".join(ocupante if ocupante else "0" for ocupante in self.blocks)

    def print_map(self) -> None:
        """Imprime o mapa de ocupação do disco."""
        print("Mapa de ocupação do disco:")
        print(self.map_line())