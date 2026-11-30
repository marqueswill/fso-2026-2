from pathlib import Path
import pytest

from input_parser import InputError, parse_processes, parse_reference_strings
from process import Process

EXAMPLES_DIR = Path(__file__).parent / "examples"

def test_read_input_file_valid():
    input_file_path = f"{EXAMPLES_DIR}/process_example1.txt"
    assert parse_processes(input_file_path) == [
        Process(
            pid=0,
            start_time=2,
            priority=0,
            cpu_time=3,
            max_frames=4,
            printer=False,
            scanner=False,
            modem=False,
            sata=True,
        )
    ]


def test_read_input_file_empty():
    input_file_path = f"{EXAMPLES_DIR}/process_example2.txt"
    assert parse_processes(input_file_path) == []


def test_parse_processes_ignores_blank_lines():
    input_file_path = f"{EXAMPLES_DIR}/processes_with_blank_lines.txt"

    assert parse_processes(input_file_path) == [
        Process(pid=0, start_time=2, priority=0, cpu_time=3, max_frames=4,
                printer=False, scanner=False, modem=False, sata=True),
        Process(pid=1, start_time=5, priority=2, cpu_time=10, max_frames=8,
                printer=True, scanner=True, modem=False, sata=False),
    ]


@pytest.mark.parametrize(
    "filename",
    [
        "processes_invalid_fields.txt",
        "processes_invalid_priority.txt",
        "processes_invalid_cpu_time.txt",
        "processes_invalid_max_frames.txt",
        "processes_invalid_negative.txt",
        "processes_invalid_non_int.txt",
    ],
)
def test_parse_processes_invalid_lines(filename):
    input_file_path = f"{EXAMPLES_DIR}/{filename}"

    with pytest.raises(InputError):
        parse_processes(input_file_path)


def test_parse_reference_strings_valid():
    input_file_path = f"{EXAMPLES_DIR}/reference_strings_valid.txt"

    assert parse_reference_strings(input_file_path) == [[0, 1, 2, 3], [4, 5, 6]]


@pytest.mark.parametrize(
    "filename",
    [
        "reference_strings_invalid_negative.txt",
        "reference_strings_invalid_non_int.txt",
    ],
)
def test_parse_reference_strings_invalid(filename):
    input_file_path = f"{EXAMPLES_DIR}/{filename}"

    with pytest.raises(InputError):
        parse_reference_strings(input_file_path)
