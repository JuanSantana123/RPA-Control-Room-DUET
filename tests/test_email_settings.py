"""Configurações do e-mail da ferramenta: regras e contrato, com SQLite em memória."""

from datetime import datetime

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from mailer import service
from mailer.transport import MailError
from models import Base, EmailSettings, GlobalVariable, GlobalVariableEvent, LocaleSettings, User, VaultCredential, VaultField
from schemas.email_settings import EmailSettingsRequest, EmailSettingsResponse
from variables import service as variables_service

SECRET = "segredo-falso-digitado"
NOW = datetime(2026, 1, 1)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(service, "criptografar", lambda value, associated_data: f"{associated_data}|{value[::-1]}")
    monkeypatch.setattr(service, "descriptografar", lambda value, associated_data: value.removeprefix(f"{associated_data}|")[::-1])
    monkeypatch.setattr(variables_service, "criptografar", lambda value, associated_data: f"{associated_data}|{value[::-1]}")
    monkeypatch.setattr(variables_service, "descriptografar", lambda value, associated_data: value.removeprefix(f"{associated_data}|")[::-1])
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(
        engine,
        tables=[model.__table__ for model in (
            User, VaultCredential, VaultField, EmailSettings, LocaleSettings, GlobalVariable, GlobalVariableEvent,
        )],
    )
    with sessionmaker(bind=engine)() as session:
        session.add(User(id=1, username="admin", password_hash="x", name="Admin", is_active=1))
        session.add(VaultCredential(id=7, name="Conta de e-mail", scope="automation", created_at=NOW, updated_at=NOW))
        session.add(VaultField(credential_id=7, name="usuario", value="robo@empresa.test", is_secret=False, created_at=NOW, updated_at=NOW))
        session.add(VaultField(credential_id=7, name="senha", value="vault_field:7|" + "do-cofre"[::-1], is_secret=True, created_at=NOW, updated_at=NOW))
        session.commit()
        yield session
    engine.dispose()


def _request(**changes):
    values = {
        "host": "smtp.empresa.test", "port": 587, "security": "starttls",
        "from_name": "SAVANNAZ", "from_address": "robo@empresa.test",
        "auth_mode": "password", "secret_source": "typed", "username": "robo", "secret": SECRET,
        "code_minutes": 10, "code_attempts": 5, "resend_seconds": 60,
    }
    return EmailSettingsRequest(**{**values, **changes})


def _actor(db):
    return db.get(User, 1)


def _save(db, can_use_vault=True, can_use_variables=True, can_reveal_variables=True, **changes):
    return service.save_settings(
        db, _actor(db), _request(**changes), can_use_vault=can_use_vault,
        can_use_variables=can_use_variables, can_reveal_variables=can_reveal_variables,
    )


def _variable(db, name, value, hidden=False):
    scope = variables_service._associated_data(name.lower())
    stored = f"{scope}|{value[::-1]}" if hidden else value
    db.add(GlobalVariable(name=name, name_normalized=name.lower(), value=stored, hidden=hidden, created_at=NOW, updated_at=NOW))
    db.commit()


FROM_VARIABLE = {"secret_source": "variable", "secret": None, "secret_variable": "SMTP_SENHA"}


def test_sem_configuracao_a_tela_recebe_os_padroes(db):
    view = EmailSettingsResponse(**service.settings_view(db, include_credentials=False, include_variables=False))
    assert view.configured is False and view.ready is False
    assert (view.code_minutes, view.code_attempts, view.resend_seconds) == (10, 5, 60)
    assert view.credentials == [] and view.variables == []


def test_segredo_digitado_fica_criptografado_e_nunca_volta(db):
    view = _save(db)
    row = db.query(EmailSettings).one()
    assert SECRET not in (row.secret_encrypted or "")
    assert view["has_secret"] is True
    assert SECRET not in repr(view)
    assert service.mail_server(db).secret == SECRET


def test_salvar_sem_digitar_mantem_o_segredo(db):
    _save(db)
    _save(db, secret=None, from_name="Outro nome")
    assert service.mail_server(db).secret == SECRET


@pytest.mark.parametrize("change", [
    {"host": "smtp.outro.test"}, {"port": 465, "security": "ssl"}, {"username": "outro"},
])
def test_trocar_o_servidor_pede_o_segredo_de_novo(db, change):
    _save(db)
    with pytest.raises(HTTPException) as error:
        _save(db, secret=None, **change)
    assert error.value.status_code == 422
    assert service.mail_server(db).host == "smtp.empresa.test"


def test_usuario_e_senha_podem_vir_da_credencial(db):
    view = _save(
        db, secret_source="credential", secret=None, username=None,
        credential_id=7, credential_username_field="usuario", credential_secret_field="senha",
    )
    server = service.mail_server(db)
    assert (server.username, server.secret) == ("robo@empresa.test", "do-cofre")
    assert db.query(EmailSettings).one().secret_encrypted is None
    assert "do-cofre" not in repr(view)
    assert view["credentials"] == [{"id": 7, "name": "Conta de e-mail", "fields": ["usuario", "senha"]}]


def test_usuario_digitado_com_senha_da_credencial(db):
    _save(db, secret_source="credential", secret=None, credential_id=7, credential_secret_field="senha")
    assert service.mail_server(db).username == "robo"


def test_escolher_credencial_exige_acesso_ao_cofre(db):
    with pytest.raises(HTTPException) as error:
        _save(db, can_use_vault=False, secret_source="credential", secret=None, credential_id=7, credential_secret_field="senha")
    assert error.value.status_code == 403


def test_campo_inexistente_na_credencial_e_recusado(db):
    with pytest.raises(HTTPException) as error:
        _save(db, secret_source="credential", secret=None, credential_id=7, credential_secret_field="nada")
    assert error.value.status_code == 422


def test_credencial_em_uso_e_reconhecida(db):
    assert service.credential_in_use(db, 7) is False
    _save(db, secret_source="credential", secret=None, credential_id=7, credential_secret_field="senha")
    assert service.credential_in_use(db, 7) is True
    _save(db, auth_mode="none", username=None, secret=None)
    assert service.credential_in_use(db, 7) is False


def test_credencial_em_uso_no_envio_nao_e_excluida(db, monkeypatch):
    from vault import credentials_service

    _save(db, secret_source="credential", secret=None, credential_id=7, credential_secret_field="senha")
    monkeypatch.setattr(credentials_service, "SessionLocal", sessionmaker(bind=db.get_bind()))
    answer = credentials_service.excluir_credencial_service(7, _actor(db))
    assert answer["status"] == "error"
    assert "Configurações > E-mail" in answer["message"]
    assert db.query(VaultField).filter(VaultField.credential_id == 7).count() == 2


def test_usuario_e_senha_podem_vir_de_variaveis(db):
    _variable(db, "SMTP_USUARIO", "robo@empresa.test")
    _variable(db, "SMTP_SENHA", "da-variavel", hidden=True)
    _save(db)
    view = _save(db, username=None, username_variable="smtp_usuario", **FROM_VARIABLE)
    server = service.mail_server(db)
    assert (server.username, server.secret) == ("robo@empresa.test", "da-variavel")
    assert db.query(EmailSettings).one().secret_encrypted is None
    assert "da-variavel" not in repr(view)
    assert (view["secret_source"], view["username_variable"], view["secret_variable"]) == ("variable", "SMTP_USUARIO", "SMTP_SENHA")
    assert view["variables"] == [{"name": "SMTP_SENHA", "hidden": True}, {"name": "SMTP_USUARIO", "hidden": False}]
    assert EmailSettingsResponse(**view).secret_source == "variable"


def test_valor_novo_da_variavel_vale_no_proximo_envio(db):
    _variable(db, "SMTP_SENHA", "antiga")
    _save(db, **FROM_VARIABLE)
    assert (service.mail_server(db).username, service.mail_server(db).secret) == ("robo", "antiga")
    db.query(GlobalVariable).update({GlobalVariable.value: "nova"})
    db.commit()
    assert service.mail_server(db).secret == "nova"


@pytest.mark.parametrize("access", [{"can_use_variables": False}, {"can_reveal_variables": False}])
def test_escolher_variavel_exige_acesso_a_ela(db, access):
    _variable(db, "SMTP_SENHA", "da-variavel", hidden=True)
    with pytest.raises(HTTPException) as error:
        _save(db, **access, **FROM_VARIABLE)
    assert error.value.status_code == 403
    assert db.query(EmailSettings).count() == 0


def test_mandar_variavel_escondida_a_outro_servidor_exige_poder_revelar(db):
    _variable(db, "SMTP_SENHA", "da-variavel", hidden=True)
    _save(db, **FROM_VARIABLE)
    _save(db, can_reveal_variables=False, code_minutes=5, **FROM_VARIABLE)
    with pytest.raises(HTTPException) as error:
        _save(db, can_reveal_variables=False, host="smtp.outro.test", **FROM_VARIABLE)
    assert error.value.status_code == 403
    assert db.query(EmailSettings).one().host == "smtp.empresa.test"


def test_variavel_visivel_nao_exige_poder_revelar(db):
    _variable(db, "SMTP_SENHA", "da-variavel")
    assert _save(db, can_reveal_variables=False, **FROM_VARIABLE)["secret_source"] == "variable"


def test_variavel_que_nao_existe_e_recusada(db):
    with pytest.raises(HTTPException) as error:
        _save(db, **FROM_VARIABLE)
    assert error.value.status_code == 422


def test_sem_acesso_as_variaveis_a_lista_vem_vazia(db):
    _variable(db, "SMTP_SENHA", "da-variavel")
    assert service.settings_view(db, include_credentials=True, include_variables=False)["variables"] == []


def test_variavel_em_uso_no_envio_nao_e_excluida(db):
    _variable(db, "SMTP_SENHA", "da-variavel")
    _save(db, **FROM_VARIABLE)
    variable_id = db.query(GlobalVariable.id).scalar()
    with pytest.raises(HTTPException) as error:
        variables_service.delete_variable(db, variable_id, "SMTP_SENHA", 1)
    assert error.value.status_code == 409
    assert "Configurações > E-mail" in error.value.detail
    _save(db)
    assert variables_service.delete_variable(db, variable_id, "SMTP_SENHA", 1) == "SMTP_SENHA"


def test_variavel_que_sumiu_para_o_envio_com_motivo(db):
    _variable(db, "SMTP_SENHA", "da-variavel")
    _save(db, **FROM_VARIABLE)
    db.query(GlobalVariable).delete()
    db.commit()
    with pytest.raises(HTTPException) as error:
        service.mail_server(db)
    assert error.value.status_code == 409


def test_sem_login_apaga_o_segredo_guardado(db):
    _save(db)
    _save(db, auth_mode="none", secret=None, username=None, security="none", port=25)
    row = db.query(EmailSettings).one()
    assert row.secret_encrypted is None and row.username == ""


@pytest.mark.parametrize("changes", [
    {"security": "none"},
    {"port": 0},
    {"host": "smtp.empresa.test\r\nx"},
    {"host": "https://smtp.empresa.test"},
    {"from_address": "sem-arroba"},
    {"from_name": "a\r\nBcc: x@y.z"},
    {"username": ""},
    {"code_minutes": 0},
    {"code_attempts": 100},
    {"desconhecido": 1},
    {"auth_mode": "oauth"},
    {"auth_mode": "oauth", "oauth_token_url": "http://a.test/t", "oauth_client_id": "a", "oauth_scope": "s"},
    {"secret_source": "credential"},
])
def test_configuracao_invalida_e_recusada_no_pedido(changes):
    with pytest.raises(ValidationError):
        _request(**changes)


def test_pronto_so_depois_do_teste_e_mudar_o_envio_pede_novo_teste(db, monkeypatch):
    sent = []
    monkeypatch.setattr(service, "send_mail", lambda server, **message: sent.append((server.host, message["to"])))
    _save(db)
    assert service.is_ready(db) is False
    service.send_test(db, _actor(db), "pessoa@empresa.test")
    assert sent == [("smtp.empresa.test", "pessoa@empresa.test")]
    assert service.is_ready(db) is True
    # Mudar só o tempo do código não mexe no envio.
    assert _save(db, secret=None, code_minutes=15)["ready"] is True
    assert _save(db, secret=None, from_address="novo@empresa.test")["ready"] is False


def test_email_de_teste_sai_no_idioma_de_quem_testa(db, monkeypatch):
    sent = []
    monkeypatch.setattr(service, "send_mail", lambda server, **message: sent.append(message))
    _save(db)
    _actor(db).locale = "en"
    db.commit()
    service.send_test(db, _actor(db), "pessoa@empresa.test")
    assert sent[0]["subject"] == "SAVANNAZ email test"
    assert sent[0]["text"] == "This is a test. SAVANNAZ was able to send email with these settings.\n"


def test_teste_que_falha_mostra_motivo_controlado(db, monkeypatch):
    def fail(*_args, **_kwargs):
        raise MailError("login", 535)

    monkeypatch.setattr(service, "send_mail", fail)
    _save(db)
    with pytest.raises(HTTPException) as error:
        service.send_test(db, _actor(db), "pessoa@empresa.test")
    assert error.value.status_code == 502
    assert "recusou o usuário ou a senha" in error.value.detail
    assert service.is_ready(db) is False


def test_rotas_exigem_a_permissao_propria():
    from api import email_settings as api
    from permissions import PERMISSOES_INICIAIS

    assert {("Settings", "view"), ("Settings", "manage")} <= set(PERMISSOES_INICIAIS)
    rules = {}
    for route in api.router.routes:
        for dependency in route.dependant.dependencies:
            cells = [cell.cell_contents for cell in (dependency.call.__closure__ or ())]
            names = [value for value in cells if isinstance(value, str)]
            if len(names) == 2:
                rules[(route.path, *route.methods)] = set(names)
    assert rules == {
        ("/settings/email", "GET"): {"Settings", "view"},
        ("/settings/email", "PUT"): {"Settings", "manage"},
        ("/settings/email/test", "POST"): {"Settings", "manage"},
        ("/settings/email/status", "GET"): {"Users", "view"},
    }
    assert all(route.response_model for route in api.router.routes)
