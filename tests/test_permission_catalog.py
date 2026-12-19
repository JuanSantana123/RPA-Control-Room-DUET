import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
IGNORED_PARTS = {".venv", ".artifacts", "node_modules", "tests", "workspaces", ".venv-security"}
REQUIRE = re.compile(r'require_permission(?:_bearer)?\(\s*"([^"]+)"\s*,\s*"([^"]+)"')


def test_every_required_permission_exists_in_the_startup_catalog():
    from permissions import PERMISSOES_INICIAIS

    catalog = {(resource, action) for resource, action in PERMISSOES_INICIAIS}
    missing = set()
    for path in ROOT.rglob("*.py"):
        if any(part in IGNORED_PARTS for part in path.relative_to(ROOT).parts):
            continue
        for resource, action in REQUIRE.findall(path.read_text(encoding="utf-8", errors="ignore")):
            if (resource, action) not in catalog:
                missing.add(f"{resource}:{action} ({path.relative_to(ROOT).as_posix()})")

    # Uma permissão fora do catálogo nunca chega à Role Administrador
    # e deixa a rota inacessível em instalações novas.
    assert sorted(missing) == []


def test_global_variables_permissions_exist_without_a_use_action():
    from permissions import PERMISSOES_INICIAIS

    variables = {action for resource, action in PERMISSOES_INICIAIS if resource == "Variables"}
    # Qualquer Robot recebe as variáveis que lê; não existe "usar".
    # "reveal" mostra o valor de uma variável escondida.
    assert variables == {"view", "create", "edit", "delete", "reveal"}


def test_assistants_act_permission_exists():
    from permissions import PERMISSOES_INICIAIS

    assistants = {action for resource, action in PERMISSOES_INICIAIS if resource == "Assistants"}
    # "act" liga "Pode agir" num assistente (o provedor pode agir em sistemas).
    assert assistants == {"use", "create", "manage", "audit", "act"}


def test_ai_tools_and_connections_permissions():
    from permissions import PERMISSOES_INICIAIS

    def actions(name):
        return {action for resource, action in PERMISSOES_INICIAIS if resource == name}

    assert actions("AITools") == {"view", "create", "manage"}
    # Provedor e banco de vetores não guardam quem criou: não existe "create".
    assert actions("AIConnections") == {"view", "manage"}


def test_global_variable_models_match_the_design():
    from models import Execution, GlobalVariable, GlobalVariableEvent, RobotVersion

    variable = GlobalVariable.__table__
    assert variable.name == "global_variables"
    assert variable.c.name_normalized.unique
    assert variable.c.name.type.length == 64
    assert variable.c.comment.type.length == 500
    assert not variable.c.value.nullable

    event = GlobalVariableEvent.__table__
    assert event.name == "global_variable_events"
    # O histórico sobrevive à exclusão da variável.
    assert not event.c.variable_name.foreign_keys

    assert not RobotVersion.__table__.c.declared_variables.nullable
    assert Execution.__table__.c.declared_variables.nullable
