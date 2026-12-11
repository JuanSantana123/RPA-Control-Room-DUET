"""O Developer Bridge (Studio na IDE) precisa falar com o Lion em HTTPS.

O Python não usa a lista de confiança do Windows: sem a impressão digital
do certificado, o Bridge recusaria o Lion com certificado autoassinado ou
da AC da empresa. O Lion envia a impressão digital no link savannaz:// e o
Bridge aceita somente esse certificado.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

import pytest

from developer_bridge.api_client import SavannazApiClient, SavannazApiError
from developer_bridge.protocol import parse_open_project_uri
from tests.test_tls_pinning import _gerar_certificado, servidor_tls  # noqa: F401


def _uri(**extra: str) -> str:
    params = {
        "server": "https://lion.local:9000",
        "project_id": "7",
        "project_name": "Projeto",
        "code": "c" * 32,
        **extra,
    }
    return f"savannaz://open?{urlencode(params)}"


def test_link_carrega_a_impressao_digital_normalizada():
    fingerprint = "AB:" * 31 + "AB"
    request = parse_open_project_uri(_uri(tls_sha256=fingerprint))
    assert request.tls_sha256 == "ab" * 32


def test_link_de_control_room_anterior_continua_aceito():
    assert parse_open_project_uri(_uri()).tls_sha256 is None


@pytest.mark.parametrize(
    "extra",
    [
        {"tls_sha256": "123"},
        {"tls_sha256": "ab" * 32, "server": "http://lion.local:9000"},
    ],
)
def test_link_com_certificado_invalido_e_recusado(extra):
    with pytest.raises(ValueError):
        parse_open_project_uri(_uri(**extra))


def test_bridge_aceita_somente_o_certificado_do_link(servidor_tls, tmp_path):  # noqa: F811
    url, fingerprint, _ = servidor_tls
    assert SavannazApiClient(url, fingerprint)._request("GET", "/health") == {"status": "success"}

    _, _, impostor = _gerar_certificado(tmp_path, "impostor")
    with pytest.raises(SavannazApiError):
        SavannazApiClient(url, impostor)._request("GET", "/health")

    # Sem a impressão digital, o Python não confia no certificado autoassinado.
    with pytest.raises(SavannazApiError):
        SavannazApiClient(url)._request("GET", "/health")


def test_abertura_da_ide_informa_o_certificado_do_lion():
    root = Path(__file__).resolve().parents[1]
    service = (root / "development/developer_ide_service.py").read_text(encoding="utf-8")
    frontend = (root / "frontend/src/services/developerIdeApi.ts").read_text(encoding="utf-8")
    main = (root / "developer_bridge/main.py").read_text(encoding="utf-8")

    assert '"control_room_tls_sha256": fingerprint_certificado_lion()' in service
    assert '"tls_sha256"' in frontend and "launch.control_room_tls_sha256" in frontend
    assert main.count("request.tls_sha256") == 2
