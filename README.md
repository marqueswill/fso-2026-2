# FSO — Grupo 04

Repositório dos trabalhos da disciplina **Fundamentos de Sistemas Operacionais** (Universidade de Brasília), Profa. Aletéia Patrícia Favacho de Araújo.

## Integrantes

| Nome | Matrícula | Papel no trabalho |
|------|-----------|-------------------|
| Gustavo De Oliveira Macedo | 211028515  | Gerenciador de Arquivos |
| Kauan Henrique Da Silva Rodrigues | 221017050 | Gerenciador de Processos, Escalonador |
| Paulo Octavio Lopes Schottz | 180049445 | Gerenciador de Memória, , Despachante |
| Willyan Marques de Melo | 221020940 | Gerenciador de E/S, Despachante |

## Requisitos
Sistema linux
Python >= 3.10, sem dependências externas

## Como usar?

```
python3 pseudo_so/main.py <filepath>.txt <filepath>.txt <filepath>.txt
```

Exemplo:

```
python3 pseudo_so/main.py inputs/processes.txt inputs/files.txt inputs/string.txt
```

## Desenvolvimento

Crie um venv:

```
python3 -m venv .venv
```

Ative o venv
```
source .venv/bin/activate
```

Instale as dependências (apenas para desenvolvimento)

```
pip install -r requirements.txt
```
