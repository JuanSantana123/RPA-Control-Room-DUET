"""Idioma padrão da empresa e idioma de cada pessoa, com SQLite em memória."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api import locale as locale_api
from auth import permissions
from auth.authentication_service import usuario_atual_service
from auth.dependencies import get_usuario_atual
from core.locale_settings import effective_locale
from models import Base, LocaleSettings, Permission, Role, RolePermission, User, UserRole


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(
        engine,
        tables=[model.__table__ for model in (User, Role, Permission, RolePermission, UserRole, LocaleSettings)],
    )
    with sessionmaker(bind=engine)() as db:
        db.add_all([
            User(id=1, username="admin", password_hash="x", name="Admin", is_active=1),
            User(id=2, username="ana", password_hash="x", name="Ana", is_active=1),
            Role(id=1, name="Gestão"),
            Permission(id=1, resource="Settings", action="view"),
            Permission(id=2, resource="Settings", action="manage"),
            RolePermission(role_id=1, permission_id=1),
            RolePermission(role_id=1, permission_id=2),
            UserRole(user_id=1, role_id=1),
        ])
        db.commit()
        yield db
    engine.dispose()


@pytest.fixture
def client_as(session):
    def build(user_id=None):
        app = FastAPI()
        app.include_router(locale_api.router)
        app.dependency_overrides[locale_api.get_db] = lambda: session
        app.dependency_overrides[permissions.get_db] = lambda: session
        if user_id:
            app.dependency_overrides[get_usuario_atual] = lambda: session.get(User, user_id)
        return TestClient(app)

    return build


def test_sem_escolha_tudo_fica_em_portugues(session, client_as):
    assert client_as().get("/auth/locale").json() == {"default_locale": "pt-BR"}
    assert effective_locale(session, session.get(User, 2)) == "pt-BR"


def test_administrador_troca_o_padrao_e_o_login_ja_usa(session, client_as):
    response = client_as(1).put("/settings/locale", json={"default_locale": "en"})
    assert response.status_code == 200 and response.json() == {"default_locale": "en"}
    assert client_as().get("/auth/locale").json() == {"default_locale": "en"}
    assert session.query(LocaleSettings).one().updated_by == 1
    assert effective_locale(session, session.get(User, 2)) == "en"


def test_so_quem_gerencia_configuracoes_troca_o_padrao(client_as):
    assert client_as(2).put("/settings/locale", json={"default_locale": "en"}).status_code == 403
    assert client_as(2).get("/settings/locale").status_code == 403
    assert client_as().get("/auth/locale").json() == {"default_locale": "pt-BR"}


def test_cada_pessoa_troca_so_o_dela_e_pode_voltar_ao_padrao(session, client_as):
    saved = client_as(2).put("/auth/me/locale", json={"locale": "en"})
    assert saved.status_code == 200 and saved.json() == {"locale": "en", "default_locale": "pt-BR"}
    assert effective_locale(session, session.get(User, 2)) == "en"
    assert effective_locale(session, session.get(User, 1)) == "pt-BR"
    assert client_as(2).put("/auth/me/locale", json={"locale": None}).json()["locale"] is None
    assert effective_locale(session, session.get(User, 2)) == "pt-BR"


@pytest.mark.parametrize("body", [{"locale": "fr"}, {"locale": "en", "user_id": 1}, {}])
def test_idioma_desconhecido_ou_campo_extra_e_recusado(session, client_as, body):
    assert client_as(2).put("/auth/me/locale", json=body).status_code == 422
    assert session.get(User, 1).locale is None


def test_padrao_vazio_e_recusado(client_as):
    assert client_as(1).put("/settings/locale", json={"default_locale": None}).status_code == 422


def test_me_informa_a_escolha_e_o_padrao(session, client_as):
    client_as(1).put("/settings/locale", json={"default_locale": "en"})
    user = usuario_atual_service(usuario=session.get(User, 2), db=session)["user"]
    assert user["locale"] is None and user["default_locale"] == "en"
