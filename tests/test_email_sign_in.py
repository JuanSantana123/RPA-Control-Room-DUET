"""Segundo passo por e-mail: envio, conferência, espera e troca no usuário."""

import json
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

from auth import email_code_service as codes
from auth.preauth_service import ChallengeError, issue_challenge
from auth.secure_access_service import SecureAccessError, change_initial_password, verify_second_factor
from auth.security import gerar_hash_senha
from mailer.transport import MailError
from models import (
    AuthRateLimit, Base, EmailSettings, LocaleSettings, Permission, Role, RolePermission, User, UserAuthChallenge, UserRole, UserSession,
)

PASSWORD = "Temporary-passphrase-42"


@pytest.fixture
def sent(monkeypatch):
    messages = []
    monkeypatch.setattr(codes, "send_mail", lambda server, **message: messages.append(message))
    return messages


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[
        model.__table__ for model in (
            User, UserSession, UserAuthChallenge, AuthRateLimit, EmailSettings, LocaleSettings, Role, Permission, RolePermission, UserRole,
        )
    ])
    with patch.dict(os.environ, {"SAVANNAZ_IDENTITY_KEY": Fernet.generate_key().decode()}):
        with sessionmaker(bind=engine)() as session:
            session.add(User(
                id=1, username="ana", password_hash=gerar_hash_senha(PASSWORD), name="Ana", is_active=1,
                must_change_password=0, mfa_required=1, mfa_enabled=0,
                email="Ana@empresa.test", email_normalized="ana@empresa.test", second_factor="email",
            ))
            session.add(EmailSettings(
                id=1, host="smtp.empresa.test", port=25, security="none", from_address="robo@empresa.test",
                auth_mode="none", tested_at=datetime(2026, 1, 1),
            ))
            session.commit()
            yield session
    engine.dispose()


def _user(db):
    return db.get(User, 1)


def _code(sent):
    return re.search(r"\b\d{6}\b", sent[-1]["text"]).group()


def _wrong(sent):
    return "000000" if _code(sent) != "000000" else "111111"


def _later(db, seconds):
    """Anda o relógio: empurra os horários gravados para trás."""
    for row in db.query(UserAuthChallenge):
        for name in ("email_sent_at", "email_code_expires_at", "expires_at"):
            if getattr(row, name):
                setattr(row, name, getattr(row, name) - timedelta(seconds=seconds))
    db.commit()


def test_envia_o_codigo_e_ele_abre_a_sessao_uma_vez(db, sent):
    token, state = codes.start_email_code(db, _user(db))
    assert state["status"] == state["next_step"] == "email_code_required"
    assert (state["email_sent"], state["email_hint"], state["resend_in"]) == (True, "A***@empresa.test", 60)
    assert state["code_expires_in"] == 600
    assert sent[0]["to"] == "Ana@empresa.test"
    code = _code(sent)
    assert code not in sent[0]["subject"]
    row = db.query(UserAuthChallenge).one()
    assert code not in (row.email_code_hash or "")
    assert code not in repr(state)
    assert codes.verify_email_code(db, token, code)
    with pytest.raises(ChallengeError):
        codes.verify_email_code(db, token, code)


def test_email_do_codigo_sai_no_idioma_da_pessoa(db, sent):
    user = _user(db)
    codes.start_email_code(db, user)
    assert sent[-1]["subject"] == "Código de acesso do SAVANNAZ"
    assert "Ele vale por 10 minutos" in sent[-1]["text"]

    _later(db, 60)
    user.locale = "en"
    db.commit()
    codes.start_email_code(db, user)
    assert sent[-1]["subject"] == "SAVANNAZ access code"
    assert f"Your SAVANNAZ access code is {_code(sent)}." in sent[-1]["text"]
    assert "It is valid for 10 minutes and can only be used once." in sent[-1]["text"]
    assert "código" not in sent[-1]["text"]


def test_codigo_errado_conta_e_esgota(db, sent):
    token, _ = codes.start_email_code(db, _user(db))
    for _ in range(4):
        with pytest.raises(SecureAccessError, match="inválido"):
            codes.verify_email_code(db, token, _wrong(sent))
    with pytest.raises(SecureAccessError, match="Muitas tentativas"):
        codes.verify_email_code(db, token, _wrong(sent))
    with pytest.raises(ChallengeError):
        codes.verify_email_code(db, token, _code(sent))


def test_limite_de_tentativas_vem_da_configuracao(db, sent):
    db.get(EmailSettings, 1).code_attempts = 3
    db.commit()
    token, _ = codes.start_email_code(db, _user(db))
    for _ in range(3):
        with pytest.raises(SecureAccessError):
            codes.verify_email_code(db, token, _wrong(sent))
    with pytest.raises(ChallengeError):
        codes.verify_email_code(db, token, _code(sent))


def test_codigo_vencido_nao_entra_mas_da_para_reenviar(db, sent):
    token, _ = codes.start_email_code(db, _user(db))
    old = _code(sent)
    _later(db, 601)
    with pytest.raises(SecureAccessError):
        codes.verify_email_code(db, token, old)
    state = codes.resend_email_code(db, token)
    assert state["email_sent"] is True and len(sent) == 2
    assert codes.verify_email_code(db, token, _code(sent))


def test_reenvio_espera_e_nao_devolve_tentativas(db, sent):
    token, _ = codes.start_email_code(db, _user(db))
    state = codes.resend_email_code(db, token)
    assert len(sent) == 1 and 0 < state["resend_in"] <= 60
    with pytest.raises(SecureAccessError):
        codes.verify_email_code(db, token, _wrong(sent))
    first = _code(sent)
    _later(db, 61)
    codes.resend_email_code(db, token)
    assert len(sent) == 2
    assert db.query(UserAuthChallenge).one().attempts == 1
    if first != _code(sent):
        with pytest.raises(SecureAccessError):
            codes.verify_email_code(db, token, first)


def test_entrar_de_novo_na_espera_aproveita_o_mesmo_codigo(db, sent):
    first, _ = codes.start_email_code(db, _user(db))
    with pytest.raises(SecureAccessError):
        codes.verify_email_code(db, first, _wrong(sent))
    second, state = codes.start_email_code(db, _user(db))
    assert len(sent) == 1 and state["email_sent"] is True
    assert db.query(UserAuthChallenge).one().attempts == 1
    with pytest.raises(ChallengeError):
        codes.verify_email_code(db, first, _code(sent))
    assert codes.verify_email_code(db, second, _code(sent))


def test_entrar_de_novo_depois_de_esgotar_manda_aguardar(db, sent):
    token, _ = codes.start_email_code(db, _user(db))
    for _ in range(5):
        with pytest.raises(SecureAccessError):
            codes.verify_email_code(db, token, _wrong(sent))
    token, state = codes.start_email_code(db, _user(db))
    assert len(sent) == 1
    assert state["email_sent"] is False and state["resend_in"] > 0
    with pytest.raises(SecureAccessError, match="Peça um código"):
        codes.verify_email_code(db, token, "123456")
    assert db.query(UserAuthChallenge).filter_by(consumed_at=None).one().attempts == 0
    _later(db, 61)
    assert codes.resend_email_code(db, token)["email_sent"] is True


def test_limite_de_dez_envios_por_hora(db, sent):
    for _ in range(12):
        token, state = codes.start_email_code(db, _user(db))
        _later(db, 61)
    assert len(sent) == 10
    # O último código enviado continua valendo; só não sai outro.
    assert state["email_sent"] is True and state["resend_in"] > 60
    assert codes.resend_email_code(db, token)["resend_in"] > 60 and len(sent) == 10


def test_falha_no_envio_deixa_reenviar_sem_mostrar_detalhe(db, monkeypatch):
    def fail(*_args, **_kwargs):
        raise MailError("login", 535)

    monkeypatch.setattr(codes, "send_mail", fail)
    token, state = codes.start_email_code(db, _user(db))
    assert state["email_sent"] is False and state["resend_in"] > 0
    assert "535" not in state["message"] and "senha" not in state["message"]
    assert db.query(UserAuthChallenge).one().email_code_hash is None
    messages = []
    monkeypatch.setattr(codes, "send_mail", lambda server, **message: messages.append(message))
    _later(db, 61)
    assert codes.resend_email_code(db, token)["email_sent"] is True
    assert codes.verify_email_code(db, token, _code(messages))


def test_sem_configuracao_nao_quebra_o_login(db, sent):
    db.delete(db.get(EmailSettings, 1))
    db.commit()
    _, state = codes.start_email_code(db, _user(db))
    assert state["email_sent"] is False and sent == []


def test_codigo_de_recuperacao_antigo_continua_valendo(db, sent):
    from auth.mfa_security import generate_recovery_codes, hash_recovery_code

    plain = generate_recovery_codes()
    user = _user(db)
    user.mfa_enabled = 1
    user.mfa_recovery_codes_hashes = json.dumps([hash_recovery_code(item) for item in plain])
    db.commit()
    token, _ = codes.start_email_code(db, user)
    assert codes.verify_email_code(db, token, plain[0])
    _later(db, 61)
    token, _ = codes.start_email_code(db, user)
    with pytest.raises(SecureAccessError):
        codes.verify_email_code(db, token, plain[0])


def test_etapas_nao_se_misturam(db, sent):
    token, _ = codes.start_email_code(db, _user(db))
    with pytest.raises(ChallengeError):
        verify_second_factor(db, token, _code(sent))
    totp = issue_challenge(db, 1, "mfa_verify")
    with pytest.raises(ChallengeError):
        codes.verify_email_code(db, totp, _code(sent))


def test_troca_da_senha_inicial_segue_para_o_codigo_por_email(db, sent):
    user = _user(db)
    user.must_change_password = 1
    db.commit()
    token = issue_challenge(db, 1, "password_change")
    phase, session_id = change_initial_password(db, token, "Outra-frase-segura-77", "Outra-frase-segura-77")
    assert (phase, session_id) == ("email_code", None)
    state = codes.resend_email_code(db, token)
    assert state["email_sent"] is True
    assert codes.verify_email_code(db, token, _code(sent))


def test_login_com_senha_certa_pede_o_codigo(db, sent):
    from auth import authentication_service as service
    from schemas.auth import UserLogin

    result = service.fazer_login_service(request=UserLogin(username="ana", password=PASSWORD), db=db, ip_origem="127.0.0.1")
    assert result["status"] == "email_code_required"
    assert codes.verify_email_code(db, result["challenge_token"], _code(sent))
    assert "session_id" not in result


# --- Usuários -------------------------------------------------------------


def _admin(db):
    admin = User(id=2, username="admin", password_hash="x", name="Admin", is_active=1, second_factor="totp")
    db.add_all([admin, Permission(id=1, resource="Users", action="edit"), Role(id=1, name="Gestão"),
                RolePermission(role_id=1, permission_id=1), UserRole(user_id=2, role_id=1)])
    db.commit()
    return admin


def _change(db, actor, user_id=1, **values):
    from auth.users_service import alterar_forma_de_acesso_service
    from schemas.auth import UserSignInUpdate

    return alterar_forma_de_acesso_service(user_id, UserSignInUpdate(**values), db, actor)


def test_troca_da_forma_de_acesso_encerra_desafio_aberto(db, sent):
    admin = _admin(db)
    token, _ = codes.start_email_code(db, _user(db))
    answer = _change(db, admin, email="Nova@Empresa.test", second_factor="email")
    assert answer["user"] == {"id": 1, "email": "Nova@Empresa.test", "second_factor": "email"}
    assert _user(db).email_normalized == "nova@empresa.test"
    with pytest.raises(ChallengeError):
        codes.verify_email_code(db, token, _code(sent))


def test_voltar_ao_autenticador_obriga_a_configurar(db):
    user = _user(db)
    user.mfa_required = 0
    db.commit()
    _change(db, _admin(db), email=None, second_factor="totp")
    assert (_user(db).second_factor, _user(db).email, _user(db).mfa_required) == ("totp", None, 1)


def test_codigo_por_email_exige_email_e_envio_testado(db):
    admin = _admin(db)
    with pytest.raises(HTTPException) as error:
        _change(db, admin, email=None, second_factor="email")
    assert error.value.status_code == 422
    db.get(EmailSettings, 1).tested_at = None
    _user(db).second_factor = "totp"
    db.commit()
    with pytest.raises(HTTPException) as error:
        _change(db, admin, email="ana@empresa.test", second_factor="email")
    assert error.value.status_code == 409


def test_email_repetido_e_recusado(db):
    admin = _admin(db)
    with pytest.raises(HTTPException) as error:
        _change(db, admin, user_id=2, email="ANA@empresa.test", second_factor="totp")
    assert error.value.status_code == 409


def test_nao_altera_quem_tem_mais_acesso(db):
    admin = _admin(db)
    db.add_all([Permission(id=2, resource="Roles", action="edit"), Role(id=2, name="Dono"),
                RolePermission(role_id=2, permission_id=2), UserRole(user_id=1, role_id=2)])
    db.commit()
    with pytest.raises(HTTPException) as error:
        _change(db, admin, email="invasor@empresa.test", second_factor="email")
    assert error.value.status_code == 403
    assert _user(db).email == "Ana@empresa.test"


def test_ultimo_administrador_fica_no_autenticador(db, monkeypatch):
    from auth import rbac_safety

    monkeypatch.setattr(rbac_safety, "_obter_permission_ids_criticos", lambda db: {1})
    admin = _admin(db)
    with pytest.raises(HTTPException) as error:
        _change(db, admin, user_id=2, email="admin@empresa.test", second_factor="email")
    assert error.value.status_code == 409
    assert db.get(User, 2).second_factor == "totp"


def test_criar_usuario_com_codigo_por_email(db):
    from auth.users_service import criar_usuario_service, listar_usuarios_service
    from schemas.auth import UserCreate

    new = {"username": "bia", "password": "Frase-temporaria-88", "name": "Bia"}
    answer = criar_usuario_service(UserCreate(**new, email="bia@empresa.test", second_factor="email"), db)
    assert answer["status"] == "success"
    listed = {row["username"]: row for row in listar_usuarios_service(db)}
    assert (listed["bia"]["email"], listed["bia"]["second_factor"]) == ("bia@empresa.test", "email")
    repeated = criar_usuario_service(UserCreate(**{**new, "username": "bia2"}, email="BIA@empresa.test"), db)
    assert repeated["status"] == "error"
    plain = criar_usuario_service(UserCreate(**{**new, "username": "caio"}), db)
    assert plain["status"] == "success"


def test_contrato_do_login_traz_os_campos_do_codigo():
    from api.auth import router
    from schemas.auth import AuthFlowResponse

    assert {"email_hint", "resend_in", "code_expires_in", "email_sent"} <= set(AuthFlowResponse.model_fields)
    paths = {(route.path, method) for route in router.routes for method in getattr(route, "methods", [])}
    assert {("/auth/email-code/verify", "POST"), ("/auth/email-code/resend", "POST"),
            ("/auth/users/{user_id}/sign-in", "PATCH")} <= paths
