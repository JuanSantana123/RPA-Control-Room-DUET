"""Envio de uma mensagem por SMTP.

Nada fixo: servidor, porta, proteção e forma de entrar vêm da
configuração. O certificado é sempre conferido e usuário e senha nunca
saem sem proteção. O texto que o servidor devolve não sobe para quem
chama, porque pode trazer dado interno da empresa.
"""

from __future__ import annotations

import base64
import json
import smtplib
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

TIMEOUT_SECONDS = 15
_TOKEN_RESPONSE_LIMIT = 256 * 1024

MESSAGES = {
    "address": "O endereço de e-mail ou o nome do remetente não é válido.",
    "insecure": "Usuário e senha só podem ser enviados com a conexão protegida (STARTTLS ou SSL/TLS).",
    "certificate": "O certificado do servidor de e-mail não é confiável para este computador.",
    "tls": "O servidor de e-mail não aceitou a conexão protegida. Confira a porta e o tipo de segurança.",
    "connection": "Não foi possível conectar ao servidor de e-mail. Confira o endereço, a porta e o firewall.",
    "login": "O servidor de e-mail recusou o usuário ou a senha (ou a permissão do aplicativo).",
    "sender": "O servidor de e-mail não deixa enviar com este remetente.",
    "recipient": "O servidor de e-mail recusou o destinatário.",
    "token": "O endereço de token recusou o aplicativo. Confira o ID, o segredo e o escopo.",
    "refused": "O servidor de e-mail recusou a mensagem.",
}


class MailError(RuntimeError):
    """Falha controlada: ``kind`` diz o motivo, sem texto do servidor."""

    def __init__(self, kind: str, smtp_code: int | None = None):
        super().__init__(MESSAGES[kind])
        self.kind = kind
        self.smtp_code = smtp_code


@dataclass(frozen=True)
class MailServer:
    host: str
    port: int
    security: str  # starttls | ssl | none
    auth_mode: str  # none | password | oauth
    from_name: str
    from_address: str
    username: str = ""
    secret: str = field(default="", repr=False)
    oauth_token_url: str = ""
    oauth_client_id: str = ""
    oauth_scope: str = ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """O segredo do aplicativo não segue para outro endereço."""

    def redirect_request(self, *_args, **_kwargs):
        return None


def _tls_context() -> ssl.SSLContext:
    return ssl.create_default_context()


def _message(server: MailServer, to: str, subject: str, text: str) -> EmailMessage:
    message = EmailMessage()
    try:
        message["From"] = Address(display_name=server.from_name, addr_spec=server.from_address)
        message["To"] = Address(addr_spec=to)
        message["Subject"] = subject
        message["Message-ID"] = make_msgid(domain=server.from_address.rpartition("@")[2])
        message["Date"] = formatdate(localtime=False)
        message["Auto-Submitted"] = "auto-generated"
        message.set_content(text)
    except (MessageError, ValueError, IndexError):
        raise MailError("address") from None
    return message


def _access_token(server: MailServer) -> str:
    if not server.oauth_token_url.lower().startswith("https://"):
        raise MailError("token")
    body = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": server.oauth_client_id,
        "client_secret": server.secret,
        "scope": server.oauth_scope,
    }).encode("ascii")
    opener = urllib.request.build_opener(_NoRedirect(), urllib.request.HTTPSHandler(context=_tls_context()))
    request = urllib.request.Request(
        server.oauth_token_url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            token = json.loads(response.read(_TOKEN_RESPONSE_LIMIT)).get("access_token")
    except urllib.error.HTTPError as error:
        raise MailError("token", error.code) from None
    except (OSError, ValueError, AttributeError):
        raise MailError("token") from None
    if not isinstance(token, str) or not token.isascii() or not token.isprintable() or not token:
        raise MailError("token")
    return token


def _b64(value: str) -> str:
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def _login(client: smtplib.SMTP, server: MailServer, token: str | None) -> None:
    # smtplib.login só aceita ASCII; aqui usuário e senha vão em UTF-8.
    if token is not None:
        code, _ = client.docmd("AUTH", "XOAUTH2 " + _b64(f"user={server.username}\x01auth=Bearer {token}\x01\x01"))
        if code == 334:  # motivo da recusa: responde vazio e lê o código final
            code, _ = client.docmd("")
    elif "PLAIN" in client.esmtp_features.get("auth", "").upper().split():
        code, _ = client.docmd("AUTH", "PLAIN " + _b64(f"\0{server.username}\0{server.secret}"))
    else:
        code, _ = client.docmd("AUTH", "LOGIN " + _b64(server.username))
        if code == 334:
            code, _ = client.docmd(_b64(server.secret))
    if code != 235:
        raise MailError("login", code)


def _connect(server: MailServer) -> smtplib.SMTP:
    # Apresenta-se com o domínio do remetente: não expõe o nome desta
    # máquina nem espera a consulta de nome do Windows.
    hello = server.from_address.rpartition("@")[2]
    if server.security == "ssl":
        client = smtplib.SMTP_SSL(server.host, server.port, hello, timeout=TIMEOUT_SECONDS, context=_tls_context())
    else:
        client = smtplib.SMTP(server.host, server.port, hello, timeout=TIMEOUT_SECONDS)
    try:
        client.ehlo()
        if server.security == "starttls":
            if not client.has_extn("starttls"):
                raise MailError("tls")
            client.starttls(context=_tls_context())
            client.ehlo()
    except BaseException:
        client.close()
        raise
    return client


def send_mail(server: MailServer, *, to: str, subject: str, text: str) -> None:
    """Envia ou levanta ``MailError``. Quem chama não deve ter transação aberta."""

    message = _message(server, to, subject, text)
    if server.auth_mode != "none" and server.security not in ("ssl", "starttls"):
        raise MailError("insecure")
    token = _access_token(server) if server.auth_mode == "oauth" else None
    try:
        client = _connect(server)
        try:
            if server.auth_mode != "none":
                _login(client, server, token)
            client.send_message(message, from_addr=server.from_address, to_addrs=[to])
            try:
                client.quit()
            except (smtplib.SMTPException, OSError):
                pass  # a mensagem já foi aceita
        finally:
            client.close()
    except smtplib.SMTPSenderRefused as error:
        raise MailError("sender", error.smtp_code) from None
    except smtplib.SMTPRecipientsRefused:
        raise MailError("recipient") from None
    except smtplib.SMTPServerDisconnected:
        raise MailError("connection") from None
    except smtplib.SMTPResponseException as error:
        raise MailError("refused", error.smtp_code) from None
    except smtplib.SMTPException:
        raise MailError("refused") from None
    except ssl.SSLCertVerificationError:
        raise MailError("certificate") from None
    except ssl.SSLError:
        raise MailError("tls") from None
    except (OSError, UnicodeError):
        raise MailError("connection") from None
