"""Contrato entre as variáveis globais do backend e a tela.

- frontend/src/types/variables.ts tem os mesmos campos dos modelos em
  schemas/variables.py;
- cada endereço de frontend/src/services/variablesApi.ts existe no
  router /variables com o mesmo método;
- a tela é alcançável: rota /variables no App e item "Variáveis" no
  menu, protegido por Variables:view, antes de "Credenciais";
- a versão do Robot no frontend traz os nomes declarados.
"""

import re
import typing
from pathlib import Path

import pytest

from api.variables import router
from schemas import robots as robot_schemas
from schemas import variables as schemas

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend" / "src"
TYPES_FILE = FRONTEND / "types" / "variables.ts"
SERVICE_FILE = FRONTEND / "services" / "variablesApi.ts"
ROBOT_TYPES_FILE = FRONTEND / "types" / "robots.ts"
APP_FILE = FRONTEND / "App.tsx"
SIDEBAR_FILE = FRONTEND / "components" / "navigation" / "navigationModel.ts"

# interface TypeScript -> modelo Pydantic
MODELS = {
    "GlobalVariableUsage": schemas.GlobalVariableUsage,
    "GlobalVariable": schemas.GlobalVariableItem,
    "GlobalVariablesResponse": schemas.GlobalVariablesResponse,
    "GlobalVariableMutationResponse": schemas.GlobalVariableMutationResponse,
    "GlobalVariableDeleteResponse": schemas.GlobalVariableDeleteResponse,
    "GlobalVariableCreateRequest": schemas.GlobalVariableCreateRequest,
    "GlobalVariableUpdateRequest": schemas.GlobalVariableUpdateRequest,
    "GlobalVariableDeleteRequest": schemas.GlobalVariableDeleteRequest,
    "GlobalVariableEvent": schemas.GlobalVariableEventItem,
    "GlobalVariableHistoryResponse": schemas.GlobalVariableHistoryResponse,
    "GlobalVariableRevealResponse": schemas.GlobalVariableRevealResponse,
}

INTERFACE_RE = re.compile(
    r"export interface (\w+)(?:\s+extends\s+(\w+))?\s*\{(.*?)\n\}",
    re.DOTALL,
)
# Só campos do nível superior (4 espaços): objetos aninhados ficam de fora.
FIELD_RE = re.compile(r"^ {4}(\w+)\??\s*:", re.MULTILINE)
CALL_RE = re.compile(r"api\.(get|post|put|delete)<?[^(]*\(\s*`\$\{BASE\}([^`]*)`")


def _interfaces(path: Path) -> dict[str, set[str]]:
    source = path.read_text(encoding="utf-8")
    raw: dict[str, tuple[str | None, set[str]]] = {}
    for name, parent, body in INTERFACE_RE.findall(source):
        raw[name] = (parent or None, set(FIELD_RE.findall(body)))

    def resolve(name: str) -> set[str]:
        parent, fields = raw[name]
        return fields | (resolve(parent) if parent in raw else set())

    return {name: resolve(name) for name in raw}


@pytest.mark.parametrize("interface_name", sorted(MODELS))
def test_frontend_interface_matches_pydantic_model(interface_name):
    interfaces = _interfaces(TYPES_FILE)
    assert interface_name in interfaces, f"interface {interface_name} ausente em types/variables.ts"
    assert interfaces[interface_name] == set(MODELS[interface_name].model_fields)


def test_event_action_literal_matches_backend():
    source = TYPES_FILE.read_text(encoding="utf-8")
    action = re.search(r"export type GlobalVariableAction\s*=\s*([^;]+);", source)
    assert action, "GlobalVariableAction ausente"
    annotation = schemas.GlobalVariableEventItem.model_fields["action"].annotation
    assert set(re.findall(r'"([^"]+)"', action.group(1))) == set(typing.get_args(annotation))


def test_frontend_service_paths_exist_in_backend():
    backend = set()
    for route in router.routes:
        path = re.sub(r"\{[^}]+\}", "{}", route.path)
        for method in route.methods:
            backend.add((method.lower(), path))

    calls = CALL_RE.findall(SERVICE_FILE.read_text(encoding="utf-8"))
    assert len(calls) == 6, "o teste deixou de encontrar as chamadas do serviço"
    for method, suffix in calls:
        path = re.sub(r"\$\{[^}]+\}", "{}", f"/variables{suffix}")
        assert (method, path) in backend, f"{method.upper()} {path} não existe no backend"


def test_robot_version_type_matches_catalog_item():
    interfaces = _interfaces(ROBOT_TYPES_FILE)
    assert interfaces["RobotReleaseVersion"] == set(robot_schemas.RobotVersionCatalogItem.model_fields)


def test_variables_route_is_registered():
    source = APP_FILE.read_text(encoding="utf-8")
    assert re.search(r'path="/variables"\s+element=\{<LazyPage><Variables\s*/></LazyPage>\}', source)


def test_sidebar_lists_variables_before_credentials():
    source = SIDEBAR_FILE.read_text(encoding="utf-8")
    item = re.search(
        r'\{\s*to:\s*"/variables",\s*(?:label:\s*"Variáveis"|get label\(\) \{ return t\("Variáveis"\); \}),\s*permissions:\s*\["Variables:view"\]',
        source,
    )
    credentials = source.find('to: "/vault"')
    assert item, "item Variáveis ausente ou sem Variables:view"
    assert credentials != -1 and item.start() < credentials
