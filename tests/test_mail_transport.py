"""Envio de e-mail: servidor SMTP falso, sem rede externa."""

import email
import email.policy
import ssl

import pytest

from mailer import transport
from mailer.transport import MailError, MailServer, send_mail
from tests.fake_mail import FakeSmtp, FakeTokenServer, make_certificate

SECRET = "senha-falsa-de-teste"


@pytest.fixture(scope="module")
def certificate(tmp_path_factory):
    return make_certificate(tmp_path_factory.mktemp("cert"))


@pytest.fixture
def trusted(certificate, monkeypatch):
    monkeypatch.setattr(transport, "_tls_context", lambda: ssl.create_default_context(cafile=str(certificate)))


def _server(port, **changes):
    values = {
        "host": "127.0.0.1", "port": port, "security": "none", "auth_mode": "none",
        "from_name": "Automação", "from_address": "robo@empresa.test",
    }
    return MailServer(**{**values, **changes})


def _send(server):
    send_mail(server, to="pessoa@empresa.test", subject="Código de acesso", text="Seu código é 123456")


def test_envia_sem_login_por_um_relay():
    with FakeSmtp() as smtp:
        _send(_server(smtp.port))
        message = email.message_from_bytes(smtp.messages[0], policy=email.policy.default)
    assert message["Subject"] == "Código de acesso"
    assert message["To"] == "pessoa@empresa.test"
    assert message["From"] == "Automação <robo@empresa.test>"
    assert message["Message-ID"] and message["Date"]
    assert "123456" in message.get_content()
    assert smtp.logins == []


@pytest.mark.parametrize("mode", ["starttls", "ssl"])
def test_entra_com_usuario_e_senha_so_com_conexao_protegida(certificate, trusted, mode):
    with FakeSmtp(certificate, mode) as smtp:
        _send(_server(smtp.port, security=mode, auth_mode="password", username="robo", secret=SECRET))
    assert smtp.logins == [f"\0robo\0{SECRET}"]
    assert len(smtp.messages) == 1


def test_senha_com_acento_funciona(certificate, trusted):
    with FakeSmtp(certificate, "ssl", mechanisms="LOGIN") as smtp:
        _send(_server(smtp.port, security="ssl", auth_mode="password", username="robo", secret="ação"))
    assert smtp.logins == [("robo", "ação")]


def test_nunca_manda_senha_sem_protecao():
    with FakeSmtp() as smtp:
        with pytest.raises(MailError) as error:
            _send(_server(smtp.port, auth_mode="password", username="robo", secret=SECRET))
    assert error.value.kind == "insecure"
    assert smtp.logins == []


def test_certificado_desconhecido_e_recusado(certificate):
    with FakeSmtp(certificate, "starttls") as smtp:
        with pytest.raises(MailError) as error:
            _send(_server(smtp.port, security="starttls"))
    assert error.value.kind == "certificate"
    assert smtp.messages == []


def test_servidor_sem_starttls_e_recusado():
    with FakeSmtp() as smtp:
        with pytest.raises(MailError) as error:
            _send(_server(smtp.port, security="starttls"))
    assert error.value.kind == "tls"
    assert smtp.messages == []


def test_login_recusado_nao_mostra_o_texto_do_servidor(certificate, trusted):
    with FakeSmtp(certificate, "ssl") as smtp:
        smtp.accept_login = False
        with pytest.raises(MailError) as error:
            _send(_server(smtp.port, security="ssl", auth_mode="password", username="robo", secret=SECRET))
    assert error.value.kind == "login"
    assert "SEGREDO" not in str(error.value) and SECRET not in repr(error.value)


@pytest.mark.parametrize(("field", "kind"), [("mail_reply", "sender"), ("rcpt_reply", "recipient")])
def test_remetente_e_destinatario_recusados_tem_motivo_proprio(field, kind):
    with FakeSmtp() as smtp:
        setattr(smtp, field, "550 SEGREDO-DO-SERVIDOR")
        with pytest.raises(MailError) as error:
            _send(_server(smtp.port))
    assert error.value.kind == kind
    assert "SEGREDO" not in str(error.value)


def test_servidor_fora_do_ar():
    with FakeSmtp() as smtp:
        port = smtp.port
    with pytest.raises(MailError) as error:
        _send(_server(port))
    assert error.value.kind == "connection"


def test_quebra_de_linha_no_cabecalho_e_recusada():
    with FakeSmtp() as smtp:
        with pytest.raises(MailError) as error:
            send_mail(_server(smtp.port), to="a@b.test\r\nBcc: x@y.test", subject="x", text="y")
    assert error.value.kind == "address"
    assert smtp.messages == []


def test_oauth_pede_o_token_e_entra_com_xoauth2(certificate, trusted):
    with FakeTokenServer(certificate) as tokens, FakeSmtp(certificate, "starttls") as smtp:
        _send(_server(
            smtp.port, security="starttls", auth_mode="oauth", username="robo@empresa.test", secret=SECRET,
            oauth_token_url=tokens.url, oauth_client_id="app-falso", oauth_scope="https://exemplo.test/.default",
        ))
    assert tokens.requests == [{
        "grant_type": "client_credentials", "client_id": "app-falso",
        "client_secret": SECRET, "scope": "https://exemplo.test/.default",
    }]
    assert smtp.logins == ["user=robo@empresa.test\x01auth=Bearer TOKEN-FALSO\x01\x01"]
    assert len(smtp.messages) == 1


def test_oauth_recusado_no_servidor_de_email(certificate, trusted):
    with FakeTokenServer(certificate) as tokens, FakeSmtp(certificate, "ssl") as smtp:
        smtp.accept_login = False
        with pytest.raises(MailError) as error:
            _send(_server(
                smtp.port, security="ssl", auth_mode="oauth", username="robo@empresa.test", secret=SECRET,
                oauth_token_url=tokens.url, oauth_client_id="app", oauth_scope="s",
            ))
    assert error.value.kind == "login"


@pytest.mark.parametrize(("status", "body"), [(401, {"error_description": "SEGREDO"}), (200, {"nada": 1})])
def test_oauth_sem_token_vira_erro_controlado(certificate, trusted, status, body):
    with FakeTokenServer(certificate, status, body) as tokens, FakeSmtp(certificate, "ssl") as smtp:
        with pytest.raises(MailError) as error:
            _send(_server(
                smtp.port, security="ssl", auth_mode="oauth", username="r@e.test", secret=SECRET,
                oauth_token_url=tokens.url, oauth_client_id="app", oauth_scope="s",
            ))
    assert error.value.kind == "token"
    assert "SEGREDO" not in str(error.value)


def test_a_senha_nao_aparece_no_repr():
    assert SECRET not in repr(_server(25, secret=SECRET))
