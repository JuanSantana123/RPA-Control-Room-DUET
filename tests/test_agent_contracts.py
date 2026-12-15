import inspect
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI, HTTPException, Response
from pydantic import ValidationError
from sqlalchemy import and_
from sqlalchemy.dialects import postgresql

from agents import repository as agent_repository
from agents import serializers as agent_serializers
from agents import catalog_service as agent_catalog_service
from api import agents as agents_api
from agents.serializers import (
    serializar_agent_consulta,
    serializar_agent_execucao,
    serializar_agent_lista,
)
from agents.installer_service import resolver_control_room_url
from agents.token_security import (
    AGENT_TOKEN_KEY_ENV,
    configuracao_agent_token_disponivel,
    gerar_chave_agent_token,
)
from installer_tooling.windows.cheetah.config import (
    CheetahInstallerConfig,
    is_trusted_private_endpoint,
)
from schemas import agents as agent_schemas
from schemas.agents import (
    AgentAvailabilityUpdateRequest,
    AgentCatalogItem,
    AgentCreateRequest,
    AgentDetailSuccessResponse,
    AgentExecutionItem,
    AgentListResponse,
)


def criar_agent_teste(**overrides):
    dados = {
        "agent_id": "AGENT-TESTE",
        "name": "Device de homologação",
        "environment": "development",
        "host": None,
        "port": 8000,
        "rpa_directory": "C:\\RPA-Agent",
        "status": "online",
        "accepting_work": True,
        "maintenance_reason": None,
        "availability_updated_at": None,
        "workload_role": "rpa",
        "ai_run_mode": "sem_tela",
        "ai_max_concurrent": 4,
        "last_heartbeat": datetime(2026, 9, 26, 10, 30),
        "session_status": "ready",
        "username": "sessao.atual",
        "execution_username": "savannaz_rpa",
        "execution_domain": "RPA",
        "execution_credential_id": None,
        "display_width": 1920,
        "display_height": 1080,
        "display_scale": 100,
        "display_current_width": 1920,
        "display_current_height": 1080,
        "display_supported": [
            {"width": 1920, "height": 1080},
            {"width": 1366, "height": 768},
        ],
    }
    dados.update(overrides)
    return SimpleNamespace(**dados)


class AgentContractTests(unittest.TestCase):
    def test_rota_de_provisionamento_e_estatica_protegida_e_sem_cache(self):
        self.assertTrue(hasattr(agents_api, "list_agent_provisionings"))
        route_paths = [route.path for route in agents_api.router.routes]
        self.assertIn("/agents/provisioning", route_paths)
        self.assertLess(
            route_paths.index("/agents/provisioning"),
            route_paths.index("/agents/{agent_id}"),
        )
        route = next(
            route for route in agents_api.router.routes
            if route.path == "/agents/provisioning"
        )
        permission_call = next(
            dependency.call
            for dependency in route.dependant.dependencies
            if getattr(dependency.call, "__name__", "") == "verificar_permissao"
        )
        with patch(
            "auth.permissions.usuario_tem_permissao",
            return_value=False,
        ) as permission_check, self.assertRaises(HTTPException) as denied:
            permission_call(SimpleNamespace(id=1), object())

        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(permission_check.call_args.kwargs["resource"], "Agents")
        self.assertEqual(permission_check.call_args.kwargs["action"], "create")

        response = Response()
        with patch(
            "api.agents.listar_agents_provisioning_service",
            return_value={"status": "success", "total": 0, "provisionings": []},
        ):
            payload = agents_api.list_agent_provisionings(response, db=object())

        self.assertEqual(payload["total"], 0)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_openapi_mantem_contratos_e_operation_id_proprio(self):
        self.assertTrue(hasattr(agent_schemas, "AgentProvisioningListResponse"))
        app = FastAPI()
        app.include_router(agents_api.router)
        schema = app.openapi()

        provisioning = schema["paths"]["/agents/provisioning"]["get"]
        self.assertIn("operationId", provisioning)
        self.assertIn(
            "AgentProvisioningListResponse",
            str(provisioning["responses"]["200"]),
        )
        routes = {(route.path, next(iter(route.methods))): route for route in agents_api.router.routes}
        self.assertIs(routes[("/agents", "POST")].response_model, agent_schemas.AgentCreateResponse)
        self.assertIs(routes[("/agents/{agent_id}", "GET")].response_model, agent_schemas.AgentDetailResponse)
        self.assertIs(routes[("/agents/{agent_id}", "DELETE")].response_model, agent_schemas.AgentDeleteResponse)

    def test_cancelamento_de_provisionamento_tem_rota_e_permissoes_proprias(self):
        route = next(
            route for route in agents_api.router.routes
            if route.path == "/agents/{agent_id}/provisioning" and "DELETE" in route.methods
        )
        permission_calls = [
            dependency.call
            for dependency in route.dependant.dependencies
            if getattr(dependency.call, "__name__", "") == "verificar_permissao"
        ]
        self.assertEqual(len(permission_calls), 2)

        checked_actions = []
        for permission_call in permission_calls:
            with patch(
                "auth.permissions.usuario_tem_permissao",
                return_value=True,
            ) as permission_check:
                permission_call(SimpleNamespace(id=1), object())
                checked_actions.append(permission_check.call_args.kwargs["action"])

        self.assertCountEqual(checked_actions, ["create", "bootstrap"])

    def test_consulta_individual_de_status_nao_permite_cache(self):
        self.assertIn("response", inspect.signature(agents_api.get_agent).parameters)
        response = Response()
        with patch(
            "api.agents.consultar_agent_service",
            return_value={"status": "error", "message": "não encontrado"},
        ):
            agents_api.get_agent("AGENT-ONE", response=response, db=object())

        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_servico_lista_somente_pendencias_sem_segredos(self):
        self.assertTrue(hasattr(agent_catalog_service, "listar_agents_provisioning_service"))
        pending = criar_agent_teste(
            agent_id="AGENT-PENDING",
            name="",
            status="pending",
            last_heartbeat=None,
        )
        grant = SimpleNamespace(
            created_at=datetime(2026, 10, 21, 9, 0, 0),
            expires_at=datetime(2026, 10, 22, 9, 0, 0),
            consumed_at=None,
            grant_hash="secret-hash",
        )
        with patch(
            "agents.catalog_service.listar_agents_pendentes",
            return_value=[pending],
        ), patch(
            "agents.catalog_service.latest_enrollment_grant",
            return_value=grant,
        ):
            payload = agent_catalog_service.listar_agents_provisioning_service(object())

        response = agent_schemas.AgentProvisioningListResponse.model_validate(payload)
        self.assertEqual(response.total, 1)
        self.assertEqual(response.provisionings[0].agent_id, "AGENT-PENDING")
        self.assertNotIn("secret-hash", str(payload))

    def test_catalogo_e_pendencias_emitem_filtros_de_heartbeat_opostos(self):
        class RecordingQuery:
            def __init__(self):
                self.filters = []
                self.ordering = []

            def filter(self, *criteria):
                self.filters.extend(criteria)
                return self

            def order_by(self, *ordering):
                self.ordering.extend(ordering)
                return self

            def all(self):
                return []

        class RecordingSession:
            def __init__(self):
                self.queries = []

            def query(self, _model):
                query = RecordingQuery()
                self.queries.append(query)
                return query

        self.assertTrue(hasattr(agent_repository, "listar_agents_pendentes"))
        session = RecordingSession()

        agent_repository.listar_agents_ativos(session)
        agent_repository.listar_agents_pendentes(session)
        agent_repository.listar_agents_para_execucao(session)

        compiled = [
            str(and_(*query.filters).compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            ))
            for query in session.queries
        ]
        self.assertIn("agents.last_heartbeat IS NOT NULL", compiled[0])
        self.assertIn("agents.last_heartbeat IS NULL", compiled[1])
        self.assertIn("agents.last_heartbeat IS NOT NULL", compiled[2])
        self.assertTrue(session.queries[1].ordering)

    def test_serializacao_de_pendencia_expoe_estado_sem_segredos(self):
        self.assertTrue(hasattr(agent_serializers, "serializar_agent_provisionamento"))
        self.assertTrue(hasattr(agent_schemas, "AgentProvisioningItem"))
        created_at = datetime(2026, 10, 21, 9, 0, 0)
        expires_at = datetime(2026, 10, 22, 9, 0, 0)
        agent = criar_agent_teste(
            agent_id="AGENT-PENDING",
            name="",
            status="pending",
            last_heartbeat=None,
            agent_token_hash="hash-secret",
            agent_token_encrypted="encrypted-secret",
        )
        grant = SimpleNamespace(
            created_at=created_at,
            expires_at=expires_at,
            consumed_at=None,
            grant_hash="grant-secret",
        )

        payload = agent_serializers.serializar_agent_provisionamento(
            agent,
            grant,
            now=datetime(2026, 10, 21, 10, 0, 0),
        )
        item = agent_schemas.AgentProvisioningItem.model_validate(payload)

        self.assertEqual(item.agent_id, "AGENT-PENDING")
        self.assertEqual(item.status, "waiting")
        self.assertEqual(item.created_at, created_at.isoformat())
        self.assertEqual(item.expires_at, expires_at.isoformat())
        self.assertFalse({"grant_hash", "enrollment_grant", "agent_token_hash"} & payload.keys())

    def test_serializacao_marca_convite_nao_consumido_expirado(self):
        self.assertTrue(hasattr(agent_serializers, "serializar_agent_provisionamento"))
        agent = criar_agent_teste(agent_id="AGENT-EXPIRED", last_heartbeat=None)
        grant = SimpleNamespace(
            created_at=datetime(2026, 10, 20, 8, 0, 0),
            expires_at=datetime(2026, 10, 21, 8, 0, 0),
            consumed_at=None,
        )

        payload = agent_serializers.serializar_agent_provisionamento(
            agent,
            grant,
            now=datetime(2026, 10, 21, 10, 0, 0),
        )

        self.assertEqual(payload["status"], "expired")

    def test_configuracao_cheetah_aceita_origem_lan_sem_dominio(self):
        config = CheetahInstallerConfig(
            control_room_url="http://Hudson:9000",
            enrollment_grant="ceg_contract-grant-with-enough-entropy",
            runner_name="Runner de homologação",
        )

        self.assertEqual(config.control_room_url, "http://Hudson:9000")

    def test_configuracao_cheetah_rejeita_origem_http_ambigua(self):
        invalid_urls = (
            "http://8.8.8.8:9000",
            "http://0.0.0.0:9000",
            "http://192.0.2.10:9000",
            "http://lion.empresa.local:9000",
            "http://Hudson.:9000",
            "http://-hudson:9000",
            "http://Hudson:9000/api",
        )
        for value in invalid_urls:
            with self.subTest(value=value), self.assertRaises(ValueError):
                CheetahInstallerConfig(
                    control_room_url=value,
                    enrollment_grant="ceg_contract-grant-with-enough-entropy",
                    runner_name="Runner de homologação",
                )

    def test_classificacao_privada_python_corresponde_ao_instalador_nativo(self):
        for value in ("127.0.0.1", "10.2.3.4", "172.20.0.1", "192.168.1.8", "169.254.5.6", "fd00::1"):
            with self.subTest(value=value):
                self.assertTrue(is_trusted_private_endpoint(value))
        for value in ("0.0.0.0", "192.0.2.10", "198.51.100.9", "203.0.113.7", "8.8.8.8"):
            with self.subTest(value=value):
                self.assertFalse(is_trusted_private_endpoint(value))

    def test_instalador_prefere_endereco_canonico_configurado(self):
        with patch(
            "agents.installer_service.CONTROL_ROOM_URL",
            "https://lion.empresa.local:9443",
        ):
            self.assertEqual(
                resolver_control_room_url("https://attacker.example/agents/DEVICE/download"),
                "https://lion.empresa.local:9443",
            )

    def test_instalador_aceita_hostname_lan_quando_configuracao_e_loopback(self):
        with patch(
            "agents.installer_service.CONTROL_ROOM_URL",
            "http://127.0.0.1:9000",
        ), patch(
            "agents.installer_service._local_endpoint_hosts",
            return_value=frozenset({"localhost", "hudson", "192.168.1.20"}),
        ):
            self.assertEqual(
                resolver_control_room_url("http://Hudson:9000/agents/DEVICE/download"),
                "http://Hudson:9000",
            )

    def test_instalador_ignora_single_label_que_nao_identifica_esta_maquina(self):
        with patch(
            "agents.installer_service.CONTROL_ROOM_URL",
            "http://127.0.0.1:9000",
        ), patch(
            "agents.installer_service._local_endpoint_hosts",
            return_value=frozenset({"localhost", "hudson", "192.168.1.20"}),
        ):
            self.assertEqual(
                resolver_control_room_url("http://attacker:9000/agents/DEVICE/download"),
                "http://127.0.0.1:9000",
            )
            self.assertEqual(
                resolver_control_room_url("http://Hudson:6553/agents/DEVICE/download"),
                "http://127.0.0.1:9000",
            )

    def test_instalador_ignora_host_publico_quando_configuracao_e_loopback(self):
        with patch(
            "agents.installer_service.CONTROL_ROOM_URL",
            "http://127.0.0.1:9000",
        ):
            self.assertEqual(
                resolver_control_room_url("https://attacker.example/agents/DEVICE/download"),
                "http://127.0.0.1:9000",
            )

    def test_instalador_rejeita_origens_http_ambiguas(self):
        invalid_candidates = (
            "http://8.8.8.8:9000/agents/DEVICE/download",
            "http://lion.empresa.local:9000/agents/DEVICE/download",
            "http://Hudson.:9000/agents/DEVICE/download",
            "http://-hudson:9000/agents/DEVICE/download",
            "http://user:password@Hudson:9000/agents/DEVICE/download",
        )
        with patch(
            "agents.installer_service.CONTROL_ROOM_URL",
            "http://127.0.0.1:9000",
        ):
            for candidate in invalid_candidates:
                with self.subTest(candidate=candidate):
                    self.assertEqual(
                        resolver_control_room_url(candidate),
                        "http://127.0.0.1:9000",
                    )

    def test_instalador_nao_substitui_endereco_publico_por_loopback(self):
        with patch(
            "agents.installer_service.CONTROL_ROOM_URL",
            "https://lion.empresa.local:9443",
        ):
            self.assertEqual(
                resolver_control_room_url("http://127.0.0.1:9000/agents/DEVICE/download"),
                "https://lion.empresa.local:9443",
            )

    def test_criacao_sem_parametros_usa_configuracao_automatica_segura(self):
        request = AgentCreateRequest()

        self.assertEqual(request.environment, "development")
        self.assertEqual(request.port, 8000)
        self.assertEqual(
            request.rpa_directory,
            r"C:\ProgramData\Savannaz\Cheetah\robots",
        )

    def test_prontidao_da_protecao_de_token_exige_chave_fernet_valida(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(configuracao_agent_token_disponivel())

        with patch.dict("os.environ", {AGENT_TOKEN_KEY_ENV: "chave-invalida"}, clear=True):
            self.assertFalse(configuracao_agent_token_disponivel())

        with patch.dict(
            "os.environ",
            {AGENT_TOKEN_KEY_ENV: gerar_chave_agent_token()},
            clear=True,
        ):
            self.assertTrue(configuracao_agent_token_disponivel())

    def test_listagem_inclui_status_e_valida_contrato_publico(self):
        payload = serializar_agent_lista(criar_agent_teste())

        item = AgentCatalogItem.model_validate(payload)
        resposta = AgentListResponse.model_validate({
            "status": "success",
            "total": 1,
            "agents": [payload],
        })

        self.assertEqual(item.status, "online")
        self.assertEqual(resposta.agents[0].session_status, "ready")

    def test_listagem_expoe_somente_referencia_da_credencial_de_execucao(self):
        # A tela de Devices precisa saber qual Credencial de Dispositivo
        # está associada; o catálogo expõe apenas o ID, nunca o segredo.
        sem_credencial = AgentCatalogItem.model_validate(
            serializar_agent_lista(criar_agent_teste())
        )
        self.assertIsNone(sem_credencial.execution_credential_id)

        payload = serializar_agent_lista(
            criar_agent_teste(execution_credential_id=7)
        )
        item = AgentCatalogItem.model_validate(payload)

        self.assertEqual(item.execution_credential_id, 7)
        for chave in payload:
            self.assertNotIn("password", chave)
            self.assertNotIn("secret", chave)

    def test_consulta_entrega_estado_da_sessao_sem_expor_token(self):
        payload = serializar_agent_consulta(criar_agent_teste())
        resposta = AgentDetailSuccessResponse.model_validate({
            "status": "success",
            "agent": payload,
        })

        self.assertEqual(resposta.agent.username, "sessao.atual")
        self.assertNotIn("agent_token", payload)
        self.assertNotIn("agent_token_hash", payload)
        self.assertNotIn("agent_token_encrypted", payload)

    def test_seletor_de_execucao_valida_contrato_minimo(self):
        payload = serializar_agent_execucao(criar_agent_teste())

        item = AgentExecutionItem.model_validate(payload)

        self.assertEqual(item.agent_id, "AGENT-TESTE")
        self.assertEqual(item.environment, "development")

    def test_telemetria_de_display_invalida_e_descartada(self):
        payload = serializar_agent_lista(criar_agent_teste(
            display_supported=[
                {"width": 1920, "height": 1080},
                {"width": 0, "height": 1080},
                {"width": True, "height": 720},
                {"width": "1366", "height": 768},
                "invalido",
            ],
        ))

        self.assertEqual(
            payload["display_supported"],
            [{"width": 1920, "height": 1080}],
        )

    def test_manutencao_exige_motivo_e_normaliza_espacos(self):
        with self.assertRaises(ValidationError):
            AgentAvailabilityUpdateRequest(
                accepting_work=False,
                reason="   ",
            )

        request = AgentAvailabilityUpdateRequest(
            accepting_work=False,
            reason="  Atualização programada do Windows  ",
        )

        self.assertEqual(request.reason, "Atualização programada do Windows")

    def test_liberacao_remove_motivo_anterior(self):
        request = AgentAvailabilityUpdateRequest(
            accepting_work=True,
            reason="Motivo antigo",
        )

        self.assertIsNone(request.reason)

    def test_serializers_expoem_disponibilidade_sem_segredos(self):
        agent = criar_agent_teste(
            accepting_work=False,
            maintenance_reason="Atualização programada",
            availability_updated_at=datetime(2026, 9, 26, 11, 0),
        )

        administrative = serializar_agent_lista(agent)
        execution = serializar_agent_execucao(agent)

        self.assertFalse(administrative["accepting_work"])
        self.assertEqual(execution["maintenance_reason"], "Atualização programada")
        self.assertNotIn("agent_token", administrative)
        self.assertNotIn("agent_token", execution)


if __name__ == "__main__":
    unittest.main()
