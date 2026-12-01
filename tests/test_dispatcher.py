"""Testes de integração do despachante com os quatro módulos.

Exercitam o laço completo: chegada por tempo de inicialização, admissão
tudo-ou-nada, escalonamento, execução com referências de página, liberação
de memória e E/S, e o relatório final.

Usa as fixtures make_process e disk_file de tests/conftest.py.
"""

import pytest

import dispatcher as dispatcher_module
from dispatcher import MAX_IDLE_TICKS, Dispatcher
from filesystem import FileSystem
<<<<<<< HEAD
from pseudo_so.memory import MemoryManager
=======
from memory import MemoryManager
>>>>>>> 0fe8d8ab5f76bd967c2287bfd8fc6f25a367530f
from resources import ResourceManager
from scheduler import Scheduler

REFERENCIA_P0 = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
REFERENCIA_P1 = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 1, 0,
                 2, 8, 9, 10, 11, 12, 9, 7, 8, 3, 0, 1, 15]

DISCO_VAZIO = "10\n0\n"
DISCO_EXEMPLO = """10
3
X, 0, 2
Y, 3, 1
Z, 5, 3
0, 0, A, 5
0, 1, X
2, 0, B, 2
0, 0, D, 3
1, 1, E
"""


@pytest.fixture(autouse=True)
def sem_mapa_de_frames(monkeypatch):
    """Silencia o mapa de frames para manter a saída dos testes legível."""
    monkeypatch.setattr(dispatcher_module, "MOSTRAR_FRAMES", False)


def _montar(processes, references, filesystem):
    return Dispatcher(
        processes=processes,
        memory=MemoryManager(references),
        resources=ResourceManager(),
        filesystem=filesystem,
        scheduler=Scheduler(),
    )


# ----------------------------------------------------------------------
# Execução completa
# ----------------------------------------------------------------------

def test_exemplo_da_especificacao_conta_sete_e_quinze_faltas(make_process, disk_file):
    processos = [
        make_process(pid=0, priority=0, cpu_time=3, max_frames=4, start_time=2),
        make_process(pid=1, priority=0, cpu_time=2, max_frames=8, start_time=8),
    ]
    despachante = _montar(
        processos,
        [REFERENCIA_P0, REFERENCIA_P1],
        FileSystem(disk_file(DISCO_VAZIO)),
    )

    despachante.run()

    assert despachante.memory.page_faults(0) == 7
    assert despachante.memory.page_faults(1) == 15


def test_todos_os_processos_terminam(make_process, disk_file):
    processos = [
        make_process(pid=0, priority=0, cpu_time=3, max_frames=4, start_time=2),
        make_process(pid=1, priority=0, cpu_time=2, max_frames=8, start_time=8),
    ]
    despachante = _montar(
        processos,
        [REFERENCIA_P0, REFERENCIA_P1],
        FileSystem(disk_file(DISCO_VAZIO)),
    )

    despachante.run()

    assert all(processo.is_finished for processo in processos)


def test_all_finished_acompanha_o_tempo_de_cpu(make_process, disk_file):
    processo = make_process(pid=0, priority=0, cpu_time=2, max_frames=2)
    despachante = _montar([processo], [[1, 2]], FileSystem(disk_file(DISCO_VAZIO)))

    assert despachante._all_finished() is False

    despachante.run()

    assert despachante._all_finished() is True


# ----------------------------------------------------------------------
# Bloco de despacho
# ----------------------------------------------------------------------

def test_bloco_de_despacho_traz_todos_os_campos(make_process, disk_file, capsys):
    processo = make_process(
        pid=0, priority=0, cpu_time=3, max_frames=4,
        printer=True, scanner=False, modem=True, sata=False,
    )
    despachante = _montar([processo], [[1, 2]], FileSystem(disk_file(DISCO_VAZIO)))

    despachante.run()

    saida = capsys.readouterr().out
    assert "dispatcher =>" in saida
    assert "    PID: 0" in saida
    assert "    frames: 4" in saida
    assert "    priority: 0" in saida
    assert "    time: 3" in saida
    assert "    printers: 1" in saida
    assert "    scanners: 0" in saida
    assert "    modems: 1" in saida
    assert "    drives: 0" in saida


def test_imprime_inicio_e_termino_de_cada_processo(make_process, disk_file, capsys):
    processos = [
        make_process(pid=0, priority=0, cpu_time=2, max_frames=2),
        make_process(pid=1, priority=0, cpu_time=1, max_frames=2, start_time=5),
    ]
    despachante = _montar(
        processos, [[1, 2], [3, 4]], FileSystem(disk_file(DISCO_VAZIO))
    )

    despachante.run()

    saida = capsys.readouterr().out
    assert "P0 STARTED" in saida
    assert "P0 return SIGINT" in saida
    assert "P1 STARTED" in saida
    assert "P1 return SIGINT" in saida


def test_numero_de_instrucoes_segue_o_tempo_de_cpu(make_process, disk_file, capsys):
    processo = make_process(pid=0, priority=0, cpu_time=3, max_frames=2)
    despachante = _montar([processo], [[1, 2, 1]], FileSystem(disk_file(DISCO_VAZIO)))

    despachante.run()

    saida = capsys.readouterr().out
    assert "P0 instruction 1" in saida
    assert "P0 instruction 2" in saida
    assert "P0 instruction 3" in saida
    assert "P0 instruction 4" not in saida


# ----------------------------------------------------------------------
# Chegada e ordenação
# ----------------------------------------------------------------------

def test_processo_espera_o_tempo_de_inicializacao(make_process, disk_file, capsys):
    processo = make_process(pid=0, priority=0, cpu_time=1, max_frames=2, start_time=4)
    despachante = _montar([processo], [[1]], FileSystem(disk_file(DISCO_VAZIO)))

    despachante.run()

    # Até o clock 4 nada é admitido, então o bloco de despacho vem depois.
    assert despachante.clock >= 4
    assert "dispatcher =>" in capsys.readouterr().out


def test_tempo_real_executa_antes_de_usuario(make_process, disk_file, capsys):
    usuario = make_process(pid=0, priority=1, cpu_time=1, max_frames=2)
    tempo_real = make_process(pid=1, priority=0, cpu_time=1, max_frames=2)
    despachante = _montar(
        [usuario, tempo_real],
        [[1, 2], [3, 4]],
        FileSystem(disk_file(DISCO_VAZIO)),
    )

    despachante.run()

    saida = capsys.readouterr().out
    assert saida.index("P1 instruction 1") < saida.index("P0 instruction 1")


def test_processos_de_tempo_real_mantem_a_ordem_de_chegada(make_process, disk_file, capsys):
    primeiro = make_process(pid=0, priority=0, cpu_time=1, max_frames=2)
    segundo = make_process(pid=1, priority=0, cpu_time=1, max_frames=2, start_time=1)
    despachante = _montar(
        [primeiro, segundo], [[1], [2]], FileSystem(disk_file(DISCO_VAZIO))
    )

    despachante.run()

    saida = capsys.readouterr().out
    assert saida.index("P0 instruction 1") < saida.index("P1 instruction 1")


# ----------------------------------------------------------------------
# Liberação de memória e recursos
# ----------------------------------------------------------------------

def test_memoria_liberada_ao_terminar(make_process, disk_file):
    processos = [
        make_process(pid=0, priority=0, cpu_time=2, max_frames=4),
        make_process(pid=1, priority=1, cpu_time=2, max_frames=4),
    ]
    despachante = _montar(
        processos, [[1, 2], [3, 4]], FileSystem(disk_file(DISCO_VAZIO))
    )

    despachante.run()

    assert despachante.memory.free_frames(is_real_time=True) == 8
    assert despachante.memory.free_frames(is_real_time=False) == 12


def test_recursos_liberados_ao_terminar(make_process, disk_file):
    processo = make_process(
        pid=0, priority=1, cpu_time=2, max_frames=2,
        printer=True, scanner=True, modem=True, sata=True,
    )
    despachante = _montar([processo], [[1, 2]], FileSystem(disk_file(DISCO_VAZIO)))

    despachante.run()

    assert despachante.resources.holders == set()
    assert despachante.resources.available == dict(ResourceManager.TOTAL)


def test_usuario_fica_bloqueado_e_e_admitido_apos_a_liberacao(make_process, disk_file):
    # Dois processos de usuário pedindo 8 frames cada: a partição tem 12.
    primeiro = make_process(pid=0, priority=1, cpu_time=1, max_frames=8)
    segundo = make_process(pid=1, priority=1, cpu_time=1, max_frames=8)
    despachante = _montar(
        [primeiro, segundo], [[1, 2], [3, 4]], FileSystem(disk_file(DISCO_VAZIO))
    )

    despachante.run()

    # O segundo só executou porque o primeiro liberou os frames.
    assert primeiro.is_finished is True
    assert segundo.is_finished is True
    assert despachante.memory.page_faults(1) > 0


def test_tempo_real_nao_consome_recursos_de_io(make_process, disk_file):
    processo = make_process(
        pid=0, priority=0, cpu_time=1, max_frames=2,
        printer=True, scanner=True,
    )
    despachante = _montar([processo], [[1]], FileSystem(disk_file(DISCO_VAZIO)))

    despachante.run()

    assert despachante.resources.available == dict(ResourceManager.TOTAL)


# ----------------------------------------------------------------------
# Sistema de arquivos e relatório
# ----------------------------------------------------------------------

def test_sistema_de_arquivos_executa_depois_dos_processos(make_process, disk_file, capsys):
    processos = [
        make_process(pid=0, priority=0, cpu_time=1, max_frames=4),
        make_process(pid=1, priority=0, cpu_time=1, max_frames=8),
    ]
    despachante = _montar(
        processos,
        [REFERENCIA_P0, REFERENCIA_P1],
        FileSystem(disk_file(DISCO_EXEMPLO)),
    )

    despachante.run()

    saida = capsys.readouterr().out
    assert saida.index("P1 return SIGINT") < saida.index("Sistema de arquivos =>")
    assert "Operação 1 =>" in saida
    assert "não pode criar o arquivo A" in saida
    assert "deletou o arquivo X" in saida
    assert "O processo 2 não existe." in saida
    assert "não pode deletar o arquivo E porque ele não existe" in saida
    assert "Mapa de ocupação do disco:" in saida
    assert "D D D Y 0 Z Z Z 0 0" in saida


def test_relatorio_traz_faltas_de_todos_os_processos(make_process, disk_file, capsys):
    processos = [
        make_process(pid=0, priority=0, cpu_time=1, max_frames=4),
        make_process(pid=1, priority=0, cpu_time=1, max_frames=8),
    ]
    despachante = _montar(
        processos,
        [REFERENCIA_P0, REFERENCIA_P1],
        FileSystem(disk_file(DISCO_VAZIO)),
    )

    despachante.run()

    saida = capsys.readouterr().out
    assert "Número de Faltas de Páginas por processo:" in saida
    assert "P0 = 7 faltas de páginas" in saida
    assert "P1 = 15 faltas de páginas" in saida


def test_processo_nao_admitido_aparece_no_relatorio(make_process, disk_file, capsys):
    # 13 frames excedem a partição de usuário: o processo nunca é admitido.
    processo = make_process(pid=0, priority=1, cpu_time=1, max_frames=13)
    despachante = _montar([processo], [[1, 2]], FileSystem(disk_file(DISCO_VAZIO)))

    despachante.run()

    saida = capsys.readouterr().out
    assert "Aviso: nenhum processo conseguiu progredir." in saida
    assert "Processos que não chegaram a executar:" in saida
    assert "P0 — recursos ou memória indisponíveis" in saida


def test_guarda_de_ticks_ociosos_encerra_o_laco(make_process, disk_file, capsys):
    processo = make_process(pid=0, priority=1, cpu_time=1, max_frames=13)
    despachante = _montar([processo], [[1]], FileSystem(disk_file(DISCO_VAZIO)))

    despachante.run()

    # O laço parou no limite, então o clock ficou próximo de MAX_IDLE_TICKS.
    assert despachante.clock <= MAX_IDLE_TICKS + 1
    assert "Aviso" in capsys.readouterr().out