"""Função do Device (RPA, IA, RPA e IA): contrato, RBAC e regras de despacho."""

import os
import unittest
from datetime import date, time
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from agents.workload import (
    AI_ROLES,
    DEFAULT_WORKLOAD_ROLE,
    ROBOT_ROLES,
    WORKLOAD_ROLES,
    aceita_ia,
    aceita_robo,
)
from api import agents as agents_api
from baboon.mcp_read_tools import DeviceMcp
from schemas import agents as agent_schemas
from schemas.agents import AgentWorkloadRoleUpdateRequest


RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"

if RUN_DATABASE_TESTS:
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    import models  # noqa: F401
    from agents.catalog_service import alterar_funcao_agent_service
    from agents.repository import listar_agents_para_execucao
    from api.schedules import opcoes_agendamento
    from database import SessionLocal, criar_banco, engine
    from executions.reservation import _reservar_execucao_direta
    from models import Agent, Execution, Robot, Schedule
    from scheduler.execution import _selecionar_agent


class WorkloadRoleRulesTests(unittest.TestCase):
    def test_funcoes_e_capacidades(self):
        self.assertEqual(WORKLOAD_ROLES, ("rpa", "ai", "rpa_ai"))
        self.assertEqual(DEFAULT_WORKLOAD_ROLE, "rpa")
        self.assertEqual(set(ROBOT_ROLES), {"rpa", "rpa_ai"})
        self.assertEqual(set(AI_ROLES), {"ai", "rpa_ai"})

        self.assertTrue(aceita_robo("rpa"))
        self.assertTrue(aceita_robo("rpa_ai"))
        self.assertFalse(aceita_robo("ai"))
        self.assertFalse(aceita_ia("rpa"))
        self.assertTrue(aceita_ia("ai"))
        self.assertTrue(aceita_ia("rpa_ai"))

    def test_valor_ausente_segue_o_padrao_rpa(self):
        self.assertTrue(aceita_robo(None))
        self.assertFalse(aceita_ia(None))

    def test_pedido_aceita_somente_funcoes_conhecidas(self):
        for role in WORKLOAD_ROLES:
            self.assertEqual(
                AgentWorkloadRoleUpdateRequest(workload_role=role).workload_role,
                role,
            )
        for invalid in ("gpu", "RPA", "", None):
            with self.assertRaises(ValidationError):
                AgentWorkloadRoleUpdateRequest(workload_role=invalid)
        with self.assertRaises(ValidationError):
            AgentWorkloadRoleUpdateRequest()

    def test_contratos_publicos_expoem_a_funcao(self):
        self.assertIn("workload_role", agent_schemas.AgentCatalogItem.model_fields)
        self.assertIn("workload_role", agent_schemas.AgentExecutionItem.model_fields)
        self.assertIn("funcao", DeviceMcp.model_fields)

    def test_rota_exige_agents_edit_e_usa_contrato_de_mutacao(self):
        route = next(
            route for route in agents_api.router.routes
            if route.path == "/agents/{agent_id}/workload-role" and "PATCH" in route.methods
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


class WorkloadRoleFrontendContractTests(unittest.TestCase):
    """A tela de Devices usa os mesmos valores e o mesmo campo do backend."""

    def test_tipo_typescript_acompanha_o_backend(self):
        import re
        import typing
        from pathlib import Path

        source = (
            Path(__file__).resolve().parents[1] / "frontend" / "src" / "types" / "agents.ts"
        ).read_text(encoding="utf-8")

        tipo = re.search(r"export type AgentWorkloadRole =(.*?);", source, re.DOTALL)
        self.assertIsNotNone(tipo)
        valores_ts = set(re.findall(r'"(\w+)"', tipo.group(1)))
        valores_api = set(typing.get_args(
            AgentWorkloadRoleUpdateRequest.model_fields["workload_role"].annotation
        ))
        self.assertEqual(valores_ts, set(WORKLOAD_ROLES))
        self.assertEqual(valores_api, set(WORKLOAD_ROLES))

        interface = re.search(r"export interface Agent \{(.*?)\n\}", source, re.DOTALL)
        self.assertIsNotNone(interface)
        self.assertRegex(interface.group(1), r"\n\s*workload_role\??\s*:\s*AgentWorkloadRole;")


@unittest.skipUnless(
    RUN_DATABASE_TESTS,
    "Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)
class WorkloadRoleDatabaseTests(unittest.TestCase):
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

    def _funcao(self, agent_id):
        with Session(engine) as session:
            return session.get(Agent, agent_id).workload_role

    def _mudar(self, agent_id, role):
        db = SessionLocal()
        try:
            return alterar_funcao_agent_service(agent_id, role, db)
        finally:
            db.close()

    def test_device_novo_nasce_rpa_e_banco_rejeita_funcao_invalida(self):
        self._criar_agent("DEV-1")
        self.assertEqual(self._funcao("DEV-1"), "rpa")

        with self.assertRaises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE agents SET workload_role = 'gpu' WHERE agent_id = 'DEV-1'")
                )

    def test_troca_para_ia_bloqueada_com_robo_na_fila(self):
        self._criar_agent("DEV-1")
        with Session(engine) as session:
            session.add(Execution(
                agent_id="DEV-1", robot_name="r", robot_filename="r.zip", status="queued",
            ))
            session.commit()

        resultado = self._mudar("DEV-1", "ai")

        self.assertEqual(resultado["status"], "error")
        self.assertIn("robô na fila ou em execução", resultado["message"])
        self.assertEqual(self._funcao("DEV-1"), "rpa")

        # Acrescentar IA mantém RPA, então a fila não bloqueia.
        self.assertEqual(self._mudar("DEV-1", "rpa_ai")["status"], "success")
        self.assertEqual(self._funcao("DEV-1"), "rpa_ai")

    def test_troca_para_ia_bloqueada_por_agendamento_ativo(self):
        self._criar_agent("DEV-1")
        with Session(engine) as session:
            robot = Robot(name="r", filename="r.zip", file_hash="h", file_path="p")
            session.add(robot)
            session.flush()
            session.add(Schedule(
                robot_id=robot.id, agent_id="DEV-1", tipo="daily",
                data_inicio=date(2026, 12, 14), horario=time(9, 0), ativo=1,
            ))
            session.commit()

        resultado = self._mudar("DEV-1", "ai")

        self.assertEqual(resultado["status"], "error")
        self.assertIn("1 agendamento(s) ativo(s)", resultado["message"])
        self.assertEqual(self._funcao("DEV-1"), "rpa")

    def test_device_de_ia_fica_fora_de_toda_escolha_de_robo(self):
        self._criar_agent("A-IA", last_heartbeat=None)
        self._criar_agent("B-RPA")
        with engine.begin() as connection:
            connection.execute(text(
                "UPDATE agents SET last_heartbeat = now()"
            ))

        resultado = self._mudar("A-IA", "ai")
        self.assertEqual(resultado["status"], "success")
        self.assertEqual(resultado["agent"]["workload_role"], "ai")

        db = SessionLocal()
        try:
            selecionaveis = {agent.agent_id for agent in listar_agents_para_execucao(db)}
            self.assertEqual(selecionaveis, {"B-RPA"})

            automatico = _selecionar_agent(db, SimpleNamespace(agent_id=None))
            self.assertEqual(automatico.agent_id, "B-RPA")
            fixo = _selecionar_agent(db, SimpleNamespace(agent_id="A-IA"))
            self.assertIsNone(fixo)
        finally:
            db.close()

        opcoes = opcoes_agendamento()
        self.assertEqual({agent["agent_id"] for agent in opcoes["agents"]}, {"B-RPA"})

        reserva = _reservar_execucao_direta(
            agent_id="A-IA", source_type="robot", robot_id=None, robot_version=None,
            project_id=None, robot_name="r", robot_filename="r.zip", user_id=None,
        )
        self.assertEqual(reserva, {"status": "unavailable", "reason": "agent_workload_role"})
        with Session(engine) as session:
            self.assertEqual(session.query(Execution).count(), 0)

    def test_mesma_funcao_nao_altera_nada(self):
        self._criar_agent("DEV-1")
        resultado = self._mudar("DEV-1", "rpa")
        self.assertEqual(resultado["status"], "success")
        self.assertEqual(resultado["message"], "A Função do Device já estava definida.")


if __name__ == "__main__":
    unittest.main()
