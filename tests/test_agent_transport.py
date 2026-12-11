import unittest
from unittest.mock import patch

import requests
from fastapi.testclient import TestClient

from api.health import router as health_router
from core import agent_transport
from core.agent_transport import AgentTlsNotConfiguredError, agent_get, agent_url


class AgentTransportTests(unittest.TestCase):
    def test_device_without_certificate_never_falls_back_to_http(self):
        with patch.object(agent_transport, "requisicao_fixada") as enviar:
            for fingerprint in (None, "", "nao-e-sha256"):
                with self.assertRaises(AgentTlsNotConfiguredError):
                    agent_get("https://127.0.0.1:8000/health", fingerprint=fingerprint)
        enviar.assert_not_called()
        # Mantém compatibilidade com os handlers existentes de rede.
        self.assertTrue(issubclass(AgentTlsNotConfiguredError, requests.RequestException))

    def test_pinned_request_disables_redirects_and_uses_https_url(self):
        with patch.object(agent_transport, "requisicao_fixada") as enviar:
            agent_get("https://10.0.0.5:8000/health", fingerprint="AB" * 32, timeout=3)
        args, kwargs = enviar.call_args
        self.assertEqual(args[:3], ("GET", "https://10.0.0.5:8000/health", "ab" * 32))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(agent_url("::1", 8000, "/health"), "https://[::1]:8000/health")


class LionCertificateEndpointTests(unittest.TestCase):
    def _client(self):
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(health_router)
        return TestClient(app)

    def test_endpoint_returns_only_public_certificate(self):
        pem = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
        with patch("api.health.certificado_lion_pem", return_value=pem):
            response = self._client().get("/tls/certificate")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, pem)
        self.assertNotIn("PRIVATE", response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_endpoint_is_404_without_certificate(self):
        with patch("api.health.certificado_lion_pem", return_value=None):
            response = self._client().get("/tls/certificate")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.content, b"")
