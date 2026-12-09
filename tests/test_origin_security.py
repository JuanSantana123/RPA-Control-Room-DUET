from auth.origin_security import obter_origins_permitidos


def test_installed_app_url_is_allowed_without_explicit_origin_override(monkeypatch):
    monkeypatch.delenv("CONTROL_ROOM_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setenv("APP_URL", "http://localhost:9000/")

    assert obter_origins_permitidos() == ["http://localhost:9000"]
