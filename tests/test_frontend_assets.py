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
