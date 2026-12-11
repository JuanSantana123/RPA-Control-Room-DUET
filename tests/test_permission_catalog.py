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
