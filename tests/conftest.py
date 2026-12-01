"""Fixtures compartilhadas pelos testes do pseudo-SO.

O arquivo fica em tests/ e é carregado automaticamente pelo pytest, porque o
pytest.ini aponta testpaths = tests. As fixtures abaixo substituem as funções
_make_process que estavam duplicadas em cada arquivo de teste.
"""

import pytest

from process import Process

# Strings de referência do exemplo da especificação.
REFERENCE_P0 = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
REFERENCE_P1 = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 1, 0,
                2, 8, 9, 10, 11, 12, 9, 7, 8, 3, 0, 1, 15]


@pytest.fixture
def make_process():
    """Devolve uma fábrica de Process com valores padrão neutros."""

    def _factory(
        pid: int = 0,
        priority: int = 1,
        cpu_time: int = 3,
        max_frames: int = 4,
        start_time: int = 0,
        printer: bool = False,
        scanner: bool = False,
        modem: bool = False,
        sata: bool = False,
    ) -> Process:
        return Process(
            pid=pid,
            start_time=start_time,
            priority=priority,
            cpu_time=cpu_time,
            max_frames=max_frames,
            printer=printer,
            scanner=scanner,
            modem=modem,
            sata=sata,
        )

    return _factory


@pytest.fixture
def reference_p0() -> list[int]:
    """String de referência do primeiro processo do exemplo da especificação."""
    return list(REFERENCE_P0)


@pytest.fixture
def reference_p1() -> list[int]:
    """String de referência do segundo processo do exemplo da especificação."""
    return list(REFERENCE_P1)


@pytest.fixture
def make_memory():
    """Devolve uma fábrica de MemoryManager já com as strings informadas."""

    def _factory(*reference_strings):
        from pseudo_so.memory import MemoryManager

        return MemoryManager(list(reference_strings))

    return _factory


@pytest.fixture
def disk_file(tmp_path):
    """Escreve um arquivo de disco em diretório temporário e devolve o caminho."""

    def _write(contents: str) -> str:
        path = tmp_path / "files.txt"
        path.write_text(contents, encoding="utf-8")
        return str(path)

    return _write