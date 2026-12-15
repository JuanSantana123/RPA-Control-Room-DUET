"""IA do Device: modo das fontes e "Perguntas ao mesmo tempo".

Cobre o pedido da tela, a rota (RBAC e contrato), os campos públicos,
o tipo TypeScript e, em PostgreSQL descartável, o serviço, as travas
do banco e o limite devolvido ao Cheetah no heartbeat.
"""

import os
import re
import typing
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import TypeAdapter, ValidationError

from agents.workload import (
    AI_RUN_MODES,
    DEFAULT_AI_MAX_CONCURRENT,
    DEFAULT_AI_RUN_MODE,
    MAX_AI_MAX_CONCURRENT,
    MIN_AI_MAX_CONCURRENT,
)
from api import agents as agents_api
from schemas import agents as agent_schemas
from schemas.agents import AgentAiSettingsUpdateRequest


RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"

if RUN_DATABASE_TESTS:
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    import models  # noqa: F401
    from agent_heartbeat.service import processar_agent_heartbeat_service
    from agents.catalog_service import alterar_ia_agent_service
    from database import SessionLocal, criar_banco, engine
    from models import Agent
    from schemas.agent_heartbeat import AgentHeartbeatRequest


class AiSettingsRulesTests(unittest.TestCase):
    def test_constantes(self):
        self.assertEqual(AI_RUN_MODES, ("sem_tela", "sessao_aberta"))
        self.assertEqual(DEFAULT_AI_RUN_MODE, "sem_tela")
        self.assertEqual(DEFAULT_AI_MAX_CONCURRENT, 4)
        self.assertEqual((MIN_AI_MAX_CONCURRENT, MAX_AI_MAX_CONCURRENT), (1, 32))

    def test_pedido_aceita_modos_e_limites_validos(self):
        for modo in AI_RUN_MODES:
            for limite in (1, 4, 32):
                pedido = AgentAiSettingsUpdateRequest(ai_run_mode=modo, ai_max_concurrent=limite)
                self.assertEqual((pedido.ai_run_mode, pedido.ai_max_concurrent), (modo, limite))

    def test_pedido_rejeita_modo_desconhecido(self):
        for invalido in ("gpu", "SEM_TELA", "", None):
            with self.assertRaises(ValidationError):
                AgentAiSettingsUpdateRequest(ai_run_mode=invalido, ai_max_concurrent=4)

    def test_pedido_rejeita_limite_fora_da_faixa_ou_sem_tipo_exato(self):
        for invalido in (0, 33, -1, "4", 4.0, True, None):
            with self.assertRaises(ValidationError, msg=repr(invalido)):
                AgentAiSettingsUpdateRequest(ai_run_mode="sem_tela", ai_max_concurrent=invalido)
        with self.assertRaises(ValidationError):
            AgentAiSettingsUpdateRequest(ai_run_mode="sem_tela")
        with self.assertRaises(ValidationError):
            AgentAiSettingsUpdateRequest(ai_max_concurrent=4)

    def test_contratos_publicos_expoem_os_campos(self):
        for modelo in (agent_schemas.AgentCatalogItem, agent_schemas.AgentExecutionItem):
            self.assertIn("ai_run_mode", modelo.model_fields)
            self.assertIn("ai_max_concurrent", modelo.model_fields)
            self.assertEqual(
                set(typing.get_args(modelo.model_fields["ai_run_mode"].annotation)),
                set(AI_RUN_MODES),
            )

    def test_rota_exige_agents_edit_e_usa_contrato_de_mutacao(self):
        route = next(
            route for route in agents_api.router.routes
            if route.path == "/agents/{agent_id}/ai-settings" and "PATCH" in route.methods
        )
        self.assertIs(route.response_model, agent_schemas.AgentMutationResponse)

        permission_calls = [
            dependency.call
            for dependency in route.dependant.dependencies
            if getattr(dependency.call, "__name__", "") == "verificar_permissao"
        ]
        self.assertEqual(len(permission_calls), 1)
        with patch("auth.permissions.usuario_tem_permissao", return_value=True) as check:
            permission_calls[0](SimpleNamespace(id=1), object())
        self.assertEqual(check.call_args.kwargs["resource"], "Agents")
        self.assertEqual(check.call_args.kwargs["action"], "edit")


class AiSettingsFrontendContractTests(unittest.TestCase):
    """A tela de Devices usa os mesmos valores e campos do backend."""

    def setUp(self):
        self.source = (
            Path(__file__).resolve().parents[1] / "frontend" / "src" / "types" / "agents.ts"
        ).read_text(encoding="utf-8")

    def test_tipo_do_modo_acompanha_o_backend(self):
        tipo = re.search(r"export type AgentAiRunMode =(.*?);", self.source, re.DOTALL)
        self.assertIsNotNone(tipo)
        self.assertEqual(set(re.findall(r'"(\w+)"', tipo.group(1))), set(AI_RUN_MODES))

    def test_limites_da_tela_acompanham_o_backend(self):
        for nome, valor in (
            ("MIN", MIN_AI_MAX_CONCURRENT),
            ("MAX", MAX_AI_MAX_CONCURRENT),
            ("DEFAULT", DEFAULT_AI_MAX_CONCURRENT),
        ):
            self.assertRegex(
                self.source,
                rf"export const AGENT_AI_MAX_CONCURRENT_{nome} = {valor};",
            )

    def test_interface_agent_tem_os_campos(self):
        interface = re.search(r"export interface Agent \{(.*?)\n\}", self.source, re.DOTALL)
        self.assertIsNotNone(interface)
        self.assertRegex(interface.group(1), r"\n\s*ai_run_mode\??\s*:\s*AgentAiRunMode;")
        self.assertRegex(interface.group(1), r"\n\s*ai_max_concurrent\??\s*:\s*number;")


@unittest.skipUnless(
    RUN_DATABASE_TESTS,
    "Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)
class AiSettingsDatabaseTests(unittest.TestCase):
    def setUp(self):
        if "savannaz_test" not in os.environ["DATABASE_URL"]:
            self.fail("Os testes de banco exigem um banco descartável chamado savannaz_test.")
        self._reset_database()
        criar_banco()

    def tearDown(self):
        engine.dispose()
        self._reset_database()

    def _reset_database(self):
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))

    def _criar_agent(self, agent_id, **campos):
        dados = dict(
            agent_id=agent_id,
            agent_token_hash=f"hash-{agent_id}",
            agent_token_encrypted=f"enc-{agent_id}",
            name=agent_id,
            host="10.0.0.1",
            port=8000,
            rpa_directory="C:\\RPA",
            status="online",
            accepting_work=True,
            is_active=1,
        )
        dados.update(campos)
        with Session(engine) as session:
            session.add(Agent(**dados))
            session.commit()

    def _ler(self, agent_id):
        with Session(engine) as session:
            agent = session.get(Agent, agent_id)
            return agent.ai_run_mode, agent.ai_max_concurrent

    def _mudar(self, agent_id, modo, limite):
        db = SessionLocal()
        try:
            return alterar_ia_agent_service(agent_id, modo, limite, db)
        finally:
            db.close()

    def test_device_novo_nasce_sem_tela_e_quatro(self):
        self._criar_agent("DEV-1")
        self.assertEqual(self._ler("DEV-1"), ("sem_tela", 4))

    def test_banco_rejeita_valores_fora_do_contrato(self):
        self._criar_agent("DEV-1")
        for sql in (
            "UPDATE agents SET ai_run_mode = 'gpu' WHERE agent_id = 'DEV-1'",
            "UPDATE agents SET ai_max_concurrent = 0 WHERE agent_id = 'DEV-1'",
            "UPDATE agents SET ai_max_concurrent = 33 WHERE agent_id = 'DEV-1'",
        ):
            with self.assertRaises(IntegrityError, msg=sql):
                with engine.begin() as connection:
                    connection.execute(text(sql))
        self.assertEqual(self._ler("DEV-1"), ("sem_tela", 4))

    def test_salva_e_devolve_o_device_atualizado(self):
        self._criar_agent("DEV-1", workload_role="ai")
        resultado = self._mudar("DEV-1", "sessao_aberta", 12)

        self.assertEqual(resultado["status"], "success")
        self.assertEqual(
            resultado["message"],
            "IA do Device: modo sessão aberta, 12 pergunta(s) ao mesmo tempo.",
        )
        self.assertEqual(resultado["agent"]["ai_run_mode"], "sessao_aberta")
        self.assertEqual(resultado["agent"]["ai_max_concurrent"], 12)
        TypeAdapter(agent_schemas.AgentMutationResponse).validate_python(resultado)
        self.assertEqual(self._ler("DEV-1"), ("sessao_aberta", 12))

    def test_pode_configurar_antes_de_virar_ia(self):
        self._criar_agent("DEV-1", workload_role="rpa")
        self.assertEqual(self._mudar("DEV-1", "sem_tela", 2)["status"], "success")
        self.assertEqual(self._ler("DEV-1"), ("sem_tela", 2))

    def test_mesmos_valores_nao_alteram_nada(self):
        self._criar_agent("DEV-1")
        resultado = self._mudar("DEV-1", "sem_tela", 4)
        self.assertEqual(resultado["status"], "success")
        self.assertEqual(
            resultado["message"],
            "As configurações de IA do Device já estavam definidas.",
        )

    def test_device_inexistente_ou_excluido(self):
        self._criar_agent("EXCLUIDO", is_active=0)
        for agent_id in ("NAO-EXISTE", "EXCLUIDO"):
            resultado = self._mudar(agent_id, "sem_tela", 8)
            self.assertEqual(resultado["status"], "error")
            self.assertEqual(resultado["message"], "Agent não encontrado.")
        self.assertEqual(self._ler("EXCLUIDO"), ("sem_tela", 4))

    def test_heartbeat_devolve_o_limite_ao_cheetah(self):
        self._criar_agent("DEV-1", workload_role="ai")
        self._mudar("DEV-1", "sem_tela", 7)

        resposta = processar_agent_heartbeat_service(AgentHeartbeatRequest(
            agent_id="DEV-1",
            name="DEV-1",
            host="10.0.0.1",
            port=8000,
            rpa_directory="C:\\RPA",
            status="online",
            session_status="unknown",
        ))

        self.assertEqual(resposta["status"], "success")
        self.assertEqual(resposta["workload_role"], "ai")
        self.assertEqual(resposta["ai_max_concurrent"], 7)


if __name__ == "__main__":
    unittest.main()
