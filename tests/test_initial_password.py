"""Senha inicial: gerada pelo Lion, enviada ou mostrada uma vez, 15 minutos."""

import os
import re
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth import authentication_service, email_code_service, initial_password_service, users_service
from auth.preauth_service import ChallengeError
from auth.secure_access_service import SecureAccessError, change_initial_password
from auth.security import validar_politica_senha
from mailer.transport import MailError
from models import (
    AuthRateLimit, Base, EmailSettings, LocaleSettings, Permission, Role, RolePermission, User,
    UserAuthChallenge, UserRole, UserSession,
)
from schemas.auth import InitialPasswordRequest, UserCreate, UserLogin, UserPasswordUpdate, UserSignInUpdate

OWN = "Minha-propria-senha-77"
EXPIRED = "A senha inicial venceu. Peça ao administrador para enviar outra."


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[
        model.__table__ for model in (
            User, UserSession, UserAuthChallenge, AuthRateLimit, EmailSettings, LocaleSettings,
            Role, Permission, RolePermission, UserRole,
        )
    ])
    with patch.dict(os.environ, {"SAVANNAZ_IDENTITY_KEY": Fernet.generate_key().decode()}):
        with sessionmaker(bind=engine)() as session:
            session.add_all([
                User(id=1, username="admin", password_hash="x", name="Admin", is_active=1),
                Permission(id=1, resource="Users", action="edit"), Role(id=1, name="Gestão"),
                RolePermission(role_id=1, permission_id=1), UserRole(user_id=1, role_id=1),
            ])
            session.commit()
            yield session
    engine.dispose()


@pytest.fixture
def mail(db):
    db.add(EmailSettings(id=1, host="smtp.empresa.test", port=25, security="none", from_address="robo@empresa.test",
                         auth_mode="none", tested_at=datetime(2026, 1, 1)))
    db.commit()


@pytest.fixture
def sent(monkeypatch):
    messages = []
    monkeypatch.setattr(email_code_service, "send_mail", lambda server, **message: messages.append(message))
    return messages


def _admin(db):
    return db.get(User, 1)


def _create(db, **values):
    data = {"username": "bia", "name": "Bia", **values}
    return users_service.criar_usuario_service(UserCreate(**data), db, _admin(db))


def _bia(db):
    db.expire_all()
    return db.query(User).filter(User.username == "bia").one()


def _issue(db, delivery="email", actor=None):
    return initial_password_service.reissue_initial_password(
        db, _bia(db).id, InitialPasswordRequest(delivery=delivery), actor or _admin(db))


def _login(db, password):
    return authentication_service.fazer_login_service(UserLogin(username="bia", password=password), db, "10.0.0.9")


def _mailed(message):
    return re.search(r"^(?:Senha inicial|Initial password): (\S+)$", message["text"], re.M).group(1)


def _minutes_later(db, minutes):
    bia = _bia(db)
    bia.initial_password_expires_at -= timedelta(minutes=minutes)
    db.commit()


def test_senha_gerada_sempre_passa_na_politica():
    generated = {initial_password_service.generate_initial_password() for _ in range(500)}
    assert len(generated) == 500
    assert all(validar_politica_senha(password)[0] for password in generated)
    assert not any(set("0O1lI") & set(password) for password in generated)


def test_com_email_pronto_a_senha_vai_para_a_pessoa_e_nao_para_o_administrador(db, mail, sent):
    answer = _create(db, email="Bia@empresa.test")
    assert answer["initial_password"] == {
        "delivery": "email_sent", "email_hint": "B***@empresa.test", "expires_in_minutes": 15}
    assert sent[0]["to"] == "Bia@empresa.test" and "bia" in sent[0]["text"] and "15 minutos" in sent[0]["text"]
    password = _mailed(sent[0])
    assert password not in str(answer)
    assert _login(db, password)["status"] == "password_change_required"


def test_email_segue_o_idioma_da_empresa(db, mail, sent):
    db.add(LocaleSettings(id=1, default_locale="en", updated_at=datetime(2026, 1, 1)))
    db.commit()
    _create(db, email="bia@empresa.test")
    assert "15 minutes" in sent[0]["text"] and _mailed(sent[0])


@pytest.mark.parametrize("email", [None, "bia@empresa.test"])
def test_sem_envio_pronto_mostra_uma_vez(db, sent, email):
    answer = _create(db, email=email)["initial_password"]
    assert answer["delivery"] == "shown" and answer["expires_in_minutes"] == 15 and not sent
    assert _login(db, answer["password"])["status"] == "password_change_required"


def test_falha_no_envio_avisa_e_libera_novo_envio(db, mail, sent, monkeypatch):
    def refuse(server, **message):
        raise MailError("connect", "fora")
    with monkeypatch.context() as broken:
        broken.setattr(email_code_service, "send_mail", refuse)
        answer = _create(db, email="bia@empresa.test")
    assert answer["status"] == "success" and answer["initial_password"]["delivery"] == "email_failed"
    assert _issue(db)["initial_password"]["delivery"] == "email_sent"


def test_vence_em_quinze_minutos_so_para_quem_acerta_a_senha(db, sent):
    password = _create(db)["initial_password"]["password"]
    _minutes_later(db, 14)
    assert _login(db, password)["status"] == "password_change_required"
    _minutes_later(db, 2)
    assert _login(db, password) == {"status": "error", "message": EXPIRED}
    assert _login(db, "Errada-errada-11")["message"] == "Usuário ou senha inválidos."


def test_desafio_aberto_nao_passa_do_prazo(db, sent):
    password = _create(db)["initial_password"]["password"]
    token = _login(db, password)["challenge_token"]
    _minutes_later(db, 16)
    with pytest.raises(SecureAccessError, match="venceu"):
        change_initial_password(db, token, OWN, OWN)


def test_trocar_a_senha_encerra_o_primeiro_acesso(db, sent):
    password = _create(db)["initial_password"]["password"]
    change_initial_password(db, _login(db, password)["challenge_token"], OWN, OWN)
    db.commit()
    assert _bia(db).initial_password_expires_at is None
    with pytest.raises(HTTPException) as error:
        _issue(db, "show")
    assert error.value.status_code == 409


def test_reenviar_troca_a_senha_e_encerra_o_desafio(db, mail, sent):
    _create(db, email="bia@empresa.test")
    old = _mailed(sent[0])
    token = _login(db, old)["challenge_token"]
    with pytest.raises(HTTPException) as early:
        _issue(db)
    assert early.value.status_code == 429
    _minutes_later(db, 2)
    assert _issue(db)["initial_password"]["delivery"] == "email_sent"
    assert _login(db, old)["message"] == "Usuário ou senha inválidos."
    assert _login(db, _mailed(sent[1]))["status"] == "password_change_required"
    with pytest.raises(ChallengeError):
        change_initial_password(db, token, OWN, OWN)


def test_administrador_pode_pedir_para_ver_quando_o_email_nao_chega(db, mail, sent):
    _create(db, email="bia@empresa.test")
    answer = _issue(db, "show")["initial_password"]
    assert answer["delivery"] == "shown"
    assert _login(db, answer["password"])["status"] == "password_change_required"


def test_enviar_sem_email_ou_sem_configuracao_e_recusado(db, sent):
    _create(db)
    with pytest.raises(HTTPException) as error:
        _issue(db)
    assert error.value.status_code == 409 and _bia(db).initial_password_expires_at > datetime.utcnow()


def test_nao_emite_senha_de_quem_tem_mais_permissoes_nem_de_inativo(db, sent):
    _create(db, role_id=1)
    db.add(User(id=50, username="menor", password_hash="x", name="Menor", is_active=1))
    db.commit()
    with pytest.raises(HTTPException) as error:
        _issue(db, "show", actor=db.get(User, 50))
    assert error.value.status_code == 403
    _bia(db).is_active = 0
    db.commit()
    with pytest.raises(HTTPException) as error:
        _issue(db, "show")
    assert error.value.status_code == 409


def test_corrigir_o_email_derruba_a_senha_enviada_ao_endereco_errado(db, mail, sent):
    _create(db, email="errado@empresa.test")
    users_service.alterar_forma_de_acesso_service(
        _bia(db).id, UserSignInUpdate(email="bia@empresa.test", second_factor="totp"), db, _admin(db))
    assert _login(db, _mailed(sent[0]))["message"] == EXPIRED
    _issue(db)
    assert sent[1]["to"] == "bia@empresa.test"


def test_senha_inicial_nao_gera_token_de_api(db, sent):
    answer = _create(db, role_id=1)
    db.add_all([Permission(id=2, resource="API", action="access"), RolePermission(role_id=1, permission_id=2)])
    db.commit()
    login = authentication_service.gerar_token_api_service(
        UserLogin(username="bia", password=answer["initial_password"]["password"]), db, "10.0.0.9")
    assert login["status"] == "error" and "access_token" not in login


def test_senha_informada_por_integracao_tambem_obriga_a_trocar(db, sent):
    answer = _create(db, password="Frase-temporaria-88")
    assert answer["status"] == "success" and answer["initial_password"] is None
    assert _login(db, "Frase-temporaria-88")["status"] == "password_change_required"


def test_troca_pelo_administrador_continua_sem_prazo(db, sent):
    _create(db)
    users_service.alterar_senha_usuario_service(
        _bia(db).id, UserPasswordUpdate(new_password="Outra-temporaria-99"), db, _admin(db))
    assert _bia(db).initial_password_expires_at is None
    assert _login(db, "Outra-temporaria-99")["status"] == "password_change_required"


def test_lista_mostra_quem_ainda_nao_entrou(db, sent):
    _create(db)
    def state():
        db.expire_all()
        return {row["username"]: row["first_access"] for row in users_service.listar_usuarios_service(db)}
    assert state() == {"admin": None, "bia": "pending"}
    _minutes_later(db, 16)
    assert state() == {"admin": None, "bia": "expired"}


def test_senha_nunca_vai_para_os_registros(db, mail, sent, monkeypatch, caplog):
    events = []
    monkeypatch.setattr(initial_password_service, "log_event", lambda *args, **kwargs: events.append((args, kwargs)))
    with caplog.at_level("DEBUG"):
        _create(db, email="bia@empresa.test")
        shown = _issue(db, "show")["initial_password"]["password"]
    assert len(events) == 2
    for secret in (_mailed(sent[0]), shown):
        assert secret not in str(events) and secret not in caplog.text


def test_contrato_das_respostas():
    from pydantic import TypeAdapter, ValidationError
    from api.auth import router
    from schemas.auth import InitialPasswordResult

    routes = {(route.path, method): route for route in router.routes for method in getattr(route, "methods", [])}
    assert routes[("/auth/users", "POST")].response_model is not None
    assert routes[("/auth/users/{user_id}/initial-password", "POST")].response_model is not None
    result = TypeAdapter(InitialPasswordResult)
    with pytest.raises(ValidationError):
        result.validate_python({"delivery": "email_sent", "email_hint": "b***@x", "expires_in_minutes": 15, "password": "x"})
