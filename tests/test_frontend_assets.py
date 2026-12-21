from pathlib import Path

from core.frontend_assets import resolve_frontend_dist


def test_frontend_dist_can_be_selected_explicitly(tmp_path: Path, monkeypatch):
    dist = tmp_path / "web"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<main>SAVANNAZ</main>", encoding="utf-8")
    monkeypatch.setenv("SAVANNAZ_FRONTEND_DIST", str(dist))

    assert resolve_frontend_dist() == dist.resolve()


def test_frontend_dist_rejects_incomplete_directory(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SAVANNAZ_FRONTEND_DIST", str(tmp_path))
    assert resolve_frontend_dist() is None


def test_spa_is_registered_after_api_routes():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert source.rindex("mount_packaged_frontend(app)") > source.rindex("app.include_router(")


def test_browser_reload_on_route_shared_with_api_serves_the_page(tmp_path: Path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from core.frontend_assets import mount_packaged_frontend

    dist = tmp_path / "web"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<main>SAVANNAZ</main>", encoding="utf-8")
    monkeypatch.setenv("SAVANNAZ_FRONTEND_DIST", str(dist))

    app = FastAPI()

    @app.get("/robots")
    def listar_robots():
        return {"status": "success", "robots": []}

    @app.get("/robots/{robot_id}/download")
    def baixar(robot_id: int):
        return {"status": "success"}

    mount_packaged_frontend(app)
    client = TestClient(app)
    navegador = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}

    for rota in ("/robots", "/executions", "/automations/catalog/robots", "/development/7/studio"):
        resposta = client.get(rota, headers=navegador)
        assert "SAVANNAZ" in resposta.text, rota

    api = client.get("/robots", headers={"Accept": "application/json, text/plain, */*"})
    assert api.json() == {"status": "success", "robots": []}
    assert client.get("/robots", headers={"Accept": "*/*"}).json()["status"] == "success"
    assert client.get("/robots/3/download", headers=navegador).json()["status"] == "success"


def test_baboon_page_does_not_shadow_its_admin_api(tmp_path: Path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from core.frontend_assets import mount_packaged_frontend

    dist = tmp_path / "web"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<main>SAVANNAZ</main>", encoding="utf-8")
    monkeypatch.setenv("SAVANNAZ_FRONTEND_DIST", str(dist))

    app = FastAPI()

    @app.get("/baboon/mcp/tokens")
    def listar_tokens():
        return []

    @app.get("/baboon/assistants/available")
    def listar_assistentes():
        return []

    mount_packaged_frontend(app)
    client = TestClient(app)
    navegador = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}

    for rota in ("/baboon", "/baboon/mcp", "/baboon/assistentes", "/agentes"):
        assert "SAVANNAZ" in client.get(rota, headers=navegador).text, rota
    assert client.get("/baboon/mcp/tokens", headers=navegador).json() == []
    assert client.get("/baboon/assistants/available", headers=navegador).json() == []


def test_agentes_page_is_a_spa_route_even_if_an_api_shares_the_path():
    """/agentes é a tela dos Agentes; /baboon/assistentes continua aceito."""
    from core.frontend_assets import SPA_NAVIGATION_PATHS

    for rota in ("/agentes", "/agentes/", "/baboon/assistentes"):
        assert SPA_NAVIGATION_PATHS.match(rota), rota
    for rota in ("/agentes/x", "/baboon/assistants/available"):
        assert not SPA_NAVIGATION_PATHS.match(rota), rota


def test_agent_pages_open_on_reload_in_the_packaged_frontend(tmp_path: Path, monkeypatch):
    """Cada página dos Agentes abre direto pelo endereço (recarregar ou link salvo)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from core.frontend_assets import mount_packaged_frontend

    dist = tmp_path / "web"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<main>SAVANNAZ</main>", encoding="utf-8")
    monkeypatch.setenv("SAVANNAZ_FRONTEND_DIST", str(dist))

    app = FastAPI()
    mount_packaged_frontend(app)
    client = TestClient(app)
    navegador = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}

    for rota in (
        "/agentes",
        "/agentes/conversas",
        "/agentes/conhecimento?aba=vetores",
        "/agentes/ferramentas?aba=contas",
        "/agentes/provedores",
        "/agentes/execucoes",
        "/agentes/auditoria",
        "/agentes/uso?aba=precos",
        "/agentes/configuracoes",
        "/agentes/mcp-retorno",
    ):
        resposta = client.get(rota, headers=navegador)
        assert resposta.status_code == 200, rota
        assert "SAVANNAZ" in resposta.text, rota


def test_devices_page_is_separate_from_the_agents_api(tmp_path: Path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from core.frontend_assets import SPA_NAVIGATION_PATHS, mount_packaged_frontend

    dist = tmp_path / "web"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<main>SAVANNAZ</main>", encoding="utf-8")
    monkeypatch.setenv("SAVANNAZ_FRONTEND_DIST", str(dist))

    app = FastAPI()

    @app.get("/agents")
    def listar_agents():
        return {"status": "success", "agents": []}

    mount_packaged_frontend(app)
    client = TestClient(app)
    navegador = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}

    assert SPA_NAVIGATION_PATHS.match("/devices")
    # O endereço antigo continua abrindo a tela, que leva a /devices.
    for rota in ("/devices", "/agents"):
        assert "SAVANNAZ" in client.get(rota, headers=navegador).text, rota
    # A API não mudou de endereço.
    assert client.get("/agents", headers={"Accept": "application/json"}).json()["status"] == "success"


def test_devices_route_keeps_the_old_address_as_redirect():
    root = Path(__file__).resolve().parents[1] / "frontend" / "src"
    app = (root / "App.tsx").read_text(encoding="utf-8")
    assert '<Route path="/devices" element={<LazyPage><Agents /></LazyPage>} />' in app
    assert '<Route path="/agents" element={<RedirectKeepingQuery to="/devices" />} />' in app
    sidebar = (root / "components" / "navigation" / "navigationModel.ts").read_text(encoding="utf-8")
    assert 'to: "/devices"' in sidebar
    assert 'to: "/agents"' not in sidebar


def test_settings_page_opens_on_reload_without_shadowing_its_api():
    from core.frontend_assets import SPA_NAVIGATION_PATHS

    assert SPA_NAVIGATION_PATHS.match("/settings")
    assert not SPA_NAVIGATION_PATHS.match("/settings/email")
