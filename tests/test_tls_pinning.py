"""Prova real (TLS em loopback) do canal fixado Lion <-> Cheetah."""

from __future__ import annotations

import datetime
import hashlib
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from core.tls_pinning import (
    TlsPinningError,
    fingerprint_do_certificado_pem,
    normalizar_fingerprint,
    requisicao_fixada,
)


def _gerar_certificado(tmp_path, nome):
    chave = ec.generate_private_key(ec.SECP256R1())
    sujeito = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nome)])
    agora = datetime.datetime.now(datetime.timezone.utc)
    certificado = (
        x509.CertificateBuilder()
        .subject_name(sujeito)
        .issuer_name(sujeito)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora - datetime.timedelta(minutes=5))
        .not_valid_after(agora + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("outro-nome.invalid")]), critical=False)
        .sign(chave, hashes.SHA256())
    )
    cert_pem = certificado.public_bytes(serialization.Encoding.PEM)
    key_pem = chave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    cert_file = tmp_path / f"{nome}.crt"
    key_file = tmp_path / f"{nome}.key"
    cert_file.write_bytes(cert_pem)
    key_file.write_bytes(key_pem)
    fingerprint = hashlib.sha256(certificado.public_bytes(serialization.Encoding.DER)).hexdigest()
    return cert_file, key_file, fingerprint


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        corpo = b'{"status":"success"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):
        return


@pytest.fixture
def servidor_tls(tmp_path):
    cert_file, key_file, fingerprint = _gerar_certificado(tmp_path, "servidor")
    servidor = HTTPServer(("127.0.0.1", 0), _Handler)
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain(cert_file, key_file)
    servidor.socket = contexto.wrap_socket(servidor.socket, server_side=True)
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"https://127.0.0.1:{servidor.server_address[1]}", fingerprint, cert_file
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_certificado_fixado_correto_e_aceito_mesmo_com_hostname_diferente(servidor_tls):
    url, fingerprint, _ = servidor_tls
    resposta = requisicao_fixada("GET", f"{url}/health", fingerprint, timeout=5)
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "success"}


def test_certificado_com_outra_impressao_digital_e_recusado(servidor_tls, tmp_path):
    url, _, _ = servidor_tls
    _, _, outro = _gerar_certificado(tmp_path, "impostor")
    with pytest.raises(requests.exceptions.SSLError):
        requisicao_fixada("GET", f"{url}/health", outro, timeout=5)


def test_http_sem_criptografia_e_recusado():
    with pytest.raises(TlsPinningError):
        requisicao_fixada("GET", "http://127.0.0.1:9/health", "a" * 64, timeout=1)


def test_impressao_digital_e_normalizada_e_validada(servidor_tls):
    _, fingerprint, cert_file = servidor_tls
    assert fingerprint_do_certificado_pem(cert_file.read_text()) == fingerprint
    com_separadores = ":".join(fingerprint[i:i + 2] for i in range(0, 64, 2)).upper()
    assert normalizar_fingerprint(com_separadores) == fingerprint
    with pytest.raises(TlsPinningError):
        normalizar_fingerprint("abc")
    with pytest.raises(TlsPinningError):
        normalizar_fingerprint(None)


def test_corpo_lido_aos_poucos_chega_inteiro_depois_que_a_sessao_fecha(tmp_path):
    """requisicao_fixada fecha a sessão antes de quem chamou ler o corpo."""

    corpo = b"0123456789abcdef" * 40_000

    class _HandlerGrande(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *args):
            return

    cert, chave, fingerprint = _gerar_certificado(tmp_path, "grande")
    servidor = HTTPServer(("127.0.0.1", 0), _HandlerGrande)
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain(cert, chave)
    servidor.socket = contexto.wrap_socket(servidor.socket, server_side=True)
    tarefa = threading.Thread(target=servidor.serve_forever, daemon=True)
    tarefa.start()
    try:
        resposta = requisicao_fixada(
            "GET", f"https://127.0.0.1:{servidor.server_port}/", fingerprint, timeout=5, stream=True,
        )
        with resposta:
            assert b"".join(resposta.iter_content(64 * 1024)) == corpo
    finally:
        servidor.shutdown()
        servidor.server_close()
        tarefa.join(timeout=5)
