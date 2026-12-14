"""Contrato entre os modelos Pydantic do Baboon e frontend/src/types/baboon.ts.

Se um campo mudar de nome ou sumir no backend, a interface TypeScript
precisa mudar junto. Este teste compara os nomes dos campos, inclusive
os herdados por `extends`, e os valores literais de escopo e risco.
"""

import re
import typing
from pathlib import Path

import pytest

from schemas import baboon as schemas

TYPES_FILE = Path(__file__).resolve().parents[1] / "frontend" / "src" / "types" / "baboon.ts"

MODELS = [
    "McpTokenCreate",
    "McpTokenSummary",
    "McpTokenAdminSummary",
    "McpTokenCreated",
    "McpToolState",
    "McpToolUpdate",
    "McpRoleOption",
    "McpGeneralSettings",
    "McpGeneralSettingsUpdate",
    "McpAuditEventItem",
    "McpAuditPage",
]

INTERFACE_RE = re.compile(
    r"export interface (\w+)(?:\s+extends\s+(\w+))?\s*\{(.*?)\n\}",
    re.DOTALL,
)
FIELD_RE = re.compile(r"^\s*(\w+)\??\s*:", re.MULTILINE)


def _interfaces() -> dict[str, set[str]]:
    source = TYPES_FILE.read_text(encoding="utf-8")
    raw: dict[str, tuple[str | None, set[str]]] = {}
    for name, parent, body in INTERFACE_RE.findall(source):
        raw[name] = (parent or None, set(FIELD_RE.findall(body)))

    def resolve(name: str) -> set[str]:
        parent, fields = raw[name]
        return fields | (resolve(parent) if parent else set())

    return {name: resolve(name) for name in raw}


def _literal_values(source: str, type_name: str) -> set[str]:
    match = re.search(rf"export type {type_name}\s*=\s*([^;]+);", source)
    assert match, f"{type_name} não encontrado em types/baboon.ts"
    return set(re.findall(r'"([^"]+)"', match.group(1)))


@pytest.mark.parametrize("model_name", MODELS)
def test_frontend_interface_matches_pydantic_model(model_name):
    interfaces = _interfaces()
    assert model_name in interfaces, f"interface {model_name} ausente em types/baboon.ts"
    model = getattr(schemas, model_name)
    assert interfaces[model_name] == set(model.model_fields)


def test_frontend_scope_and_risk_literals_match_backend():
    source = TYPES_FILE.read_text(encoding="utf-8")
    scope = schemas.McpTokenSummary.model_fields["scope"].annotation
    risk = schemas.McpToolState.model_fields["risk"].annotation
    assert _literal_values(source, "McpScope") == set(typing.get_args(scope))
    assert _literal_values(source, "McpRisk") == set(typing.get_args(risk))
