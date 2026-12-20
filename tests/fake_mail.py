"""Servidores falsos de e-mail e de token, só em 127.0.0.1, para os testes."""

import base64
import datetime
import http.server
import ipaddress
import json
import socketserver
import ssl
import threading
import urllib.parse
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def make_certificate(folder: Path) -> Path:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
        .sign(key, hashes.SHA256())
    )
    path = folder / "fake-server.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + certificate.public_bytes(serialization.Encoding.PEM)
    )
    return path


class _SmtpHandler(socketserver.StreamRequestHandler):
    def _say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")
        self.wfile.flush()

    def _wrap(self) -> None:
        self.connection = self.server.tls.wrap_socket(self.connection, server_side=True)
        self.rfile = self.connection.makefile("rb")
        self.wfile = self.connection.makefile("wb")

    def handle(self):
        try:
            self._serve()
        except (OSError, ssl.SSLError):
            pass

    def _serve(self):
        owner = self.server.owner
        if owner.mode == "ssl":
            self._wrap()
        encrypted = owner.mode == "ssl"
        self._say("220 fake")
        while line := self.rfile.readline():
            text = line.decode().rstrip("\r\n")
            verb = text.split(" ")[0].upper()
            if verb == "EHLO":
                self._say("250-fake")
                if owner.mode == "starttls" and not encrypted:
                    self._say("250-STARTTLS")
                if owner.mechanisms:
                    self._say(f"250-AUTH {owner.mechanisms}")
                self._say("250 OK")
            elif verb == "STARTTLS":
                self._say("220 go")
                self._wrap()
                encrypted = True
            elif verb == "AUTH":
                self._auth(text)
            elif verb == "MAIL":
                self._say(owner.mail_reply)
            elif verb == "RCPT":
                self._say(owner.rcpt_reply)
            elif verb == "DATA":
                self._say("354 go")
                body = []
                while (part := self.rfile.readline()) not in (b".\r\n", b""):
                    body.append(part)
                owner.messages.append(b"".join(body))
                self._say("250 queued")
            elif verb == "QUIT":
                self._say("221 bye")
                return
            else:
                self._say("250 ok")

    def _auth(self, text: str) -> None:
        owner = self.server.owner
        _, mechanism, *rest = text.split(" ")
        if mechanism == "LOGIN":
            user = base64.b64decode(rest[0]).decode() if rest else self._ask("VXNlcm5hbWU6")
            owner.logins.append((user, self._ask("UGFzc3dvcmQ6")))
        else:
            owner.logins.append(base64.b64decode(rest[0]).decode())
        if owner.accept_login:
            self._say("235 ok")
        elif mechanism == "XOAUTH2":
            self._say("334 eyJzdGF0dXMiOiI0MDAifQ==")
            self.rfile.readline()
            self._say("535 SEGREDO-DO-SERVIDOR")
        else:
            self._say("535 SEGREDO-DO-SERVIDOR")

    def _ask(self, prompt: str) -> str:
        self._say(f"334 {prompt}")
        return base64.b64decode(self.rfile.readline().strip()).decode()


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True


class FakeSmtp:
    def __init__(self, certificate: Path | None = None, mode: str = "none", mechanisms: str = "PLAIN LOGIN XOAUTH2"):
        self.mode = mode
        self.mechanisms = mechanisms
        self.accept_login = True
        self.mail_reply = self.rcpt_reply = "250 ok"
        self.messages: list[bytes] = []
        self.logins: list = []
        self._server = _Server(("127.0.0.1", 0), _SmtpHandler)
        self._server.owner = self
        if certificate:
            self._server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self._server.tls.load_cert_chain(certificate)
        self.port = self._server.server_address[1]

    def __enter__(self):
        threading.Thread(target=self._server.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def __exit__(self, *_):
        self._server.shutdown()
        self._server.server_close()


class FakeTokenServer:
    """Endereço de token OAuth (client credentials) com TLS."""

    def __init__(self, certificate: Path, status: int = 200, body: dict | None = None):
        self.requests: list[dict] = []
        owner = self
        reply = json.dumps(body if body is not None else {"access_token": "TOKEN-FALSO"}).encode()

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers["Content-Length"])
                owner.requests.append(dict(urllib.parse.parse_qsl(self.rfile.read(size).decode())))
                self.send_response(status)
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *_):
                pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate)
        self._server.socket = context.wrap_socket(self._server.socket, server_side=True)
        self.url = f"https://127.0.0.1:{self._server.server_address[1]}/token"

    def __enter__(self):
        threading.Thread(target=self._server.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def __exit__(self, *_):
        self._server.shutdown()
        self._server.server_close()
