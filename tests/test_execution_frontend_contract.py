"""Os tipos da tela de Execuções precisam acompanhar as respostas da API."""

import re
import typing
from pathlib import Path

import pytest

from schemas import executions as schemas

FONTE = (Path(__file__).resolve().parents[1] / "frontend/src/types/executions.ts").read_text(encoding="utf-8")


def _corpo(nome: str) -> str:
    achado = re.search(rf"export interface {nome}\s*\{{(.*?)\n\}}", FONTE, re.DOTALL)
    assert achado, f"interface {nome} ausente em types/executions.ts"
    return achado.group(1)


def _literais(anotacao) -> set[str]:
    valores = set()
    for item in typing.get_args(anotacao):
        valores |= {item} if isinstance(item, str) else _literais(item)
    return valores


@pytest.mark.parametrize("nome", ["ExecutionQueueWait", "ExecutionReleaseResponse"])
def test_campos_da_tela_iguais_aos_da_api(nome):
    campos = set(re.findall(r"^\s*(\w+)\??\s*:", _corpo(nome), re.MULTILINE))
    assert campos == set(getattr(schemas, nome).model_fields)


@pytest.mark.parametrize("nome, campo", [
    ("ExecutionQueueWait", "reason"),
    ("ExecutionReleaseResponse", "status"),
    ("ExecutionReleaseResponse", "release_status"),
])
def test_valores_possiveis_iguais_aos_da_api(nome, campo):
    texto = re.search(rf"\b{campo}:\s*([^;]+);", _corpo(nome)).group(1)
    esperado = _literais(getattr(schemas, nome).model_fields[campo].annotation)
    assert esperado and set(re.findall(r'"([^"]+)"', texto)) == esperado
