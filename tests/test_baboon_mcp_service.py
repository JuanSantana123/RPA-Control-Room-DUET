"""Regras de segurança da administração do MCP (SAVANNAZ Baboon).

Cobre: token guardado só como hash, validade e revogação, pessoa
inativa ou sem permissão, IDOR na revogação, ferramenta desconhecida,
motivo obrigatório, auditoria de cada mudança e autorização de
ferramenta conferida a cada chamada.
"""

import json
import logging
import os
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api import baboon as baboon_api
from baboon import service
from baboon.mcp_tools import MCP_TOOL_CATALOG
from core.logging_config import JsonFormatter
from models import (
    Base,
    McpAuditEvent,
    McpSettings,
    McpToken,
    McpToolRole,
    McpToolSetting,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from schemas.baboon import McpTokenAdminSummary, McpTokenCreate, McpTokenSummary


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []
        self.formatter_json = JsonFormatter()

    def emit(self, record):
        self.records.append(json.loads(self.formatter_json.format(record)))


class BaboonMcpServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(
            self.engine,
            tables=[
                User.__table__,
                Role.__table__,
                UserRole.__table__,
                Permission.__table__,
                RolePermission.__table__,
                McpToken.__table__,
                McpToolSetting.__table__,
                McpToolRole.__table__,
                McpSettings.__table__,
                McpAuditEvent.__table__,
            ],
        )
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()

        self.operador = self._user("operador")
        self.outro = self._user("outro")
        self.admin = self._user("admin")

        self.role_operador = self._role(
            "Operador",
            [("MCP", "access"), ("Robots", "view"), ("Executions", "execute")],
        )
        self.role_admin = self._role("Admin MCP", [("MCP", "access"), ("MCP", "manage")])
        self._grant(self.operador, self.role_operador)
        self._grant(self.outro, self.role_operador)
        self._grant(self.admin, self.role_admin)

        self.capture = _Capture()
        self.logger = logging.getLogger("control_room")
        self.logger.addHandler(self.capture)

    def tearDown(self):
        self.logger.removeHandler(self.capture)
        self.db.close()
        self.engine.dispose()

    # ------------------------------------------------------------
    # Auxiliares
    # ------------------------------------------------------------

    def _user(self, username):
        user = User(username=username, name=username, password_hash="test-only", is_active=1)
        self.db.add(user)
        self.db.commit()
        return user

    def _permission(self, resource, action):
        permission = (
            self.db.query(Permission)
            .filter(Permission.resource == resource, Permission.action == action)
            .first()
        )
        if not permission:
            permission = Permission(resource=resource, action=action)
            self.db.add(permission)
            self.db.flush()
        return permission

    def _role(self, name, permissions):
        role = Role(name=name)
        self.db.add(role)
        self.db.flush()
        for resource, action in permissions:
            self.db.add(
                RolePermission(
                    role_id=role.id,
                    permission_id=self._permission(resource, action).id,
                )
            )
        self.db.commit()
        return role

    def _grant(self, user, role):
        self.db.add(UserRole(user_id=user.id, role_id=role.id))
        self.db.commit()

    def _enable_mcp(self):
        service.atualizar_configuracao_geral(
            self.db,
            executor=self.admin,
            enabled=True,
            calls_per_minute=60,
            executions_per_hour=20,
            reason="Piloto do MCP",
        )

    def _enable_tool(self, name, role_ids):
        return service.atualizar_ferramenta(
            self.db,
            executor=self.admin,
            tool_name=name,
            enabled=True,
            role_ids=role_ids,
            reason="Liberar para o piloto",
        )

    def _token(self, user, scope="read"):
        return service.criar_token_mcp(self.db, usuario=user, name="Claude Desktop", scope=scope)

    # ------------------------------------------------------------
    # Tokens
    # ------------------------------------------------------------

    def test_token_is_stored_only_as_hash_and_never_logged(self):
        registro, token = self._token(self.operador)

        self.assertTrue(token.startswith("svz_mcp_"))
        self.assertGreater(len(token), 40)
        self.assertEqual(registro.token_hash, service.calcular_hash_token_mcp(token))
        self.assertEqual(registro.token_prefix, token[:12])
        self.assertTrue(registro.expires_at - registro.created_at == timedelta(days=30))

        for row in self.db.query(McpToken).all():
            self.assertNotIn(token, json.dumps({c.name: str(getattr(row, c.name)) for c in McpToken.__table__.columns}))
        for row in self.db.query(McpAuditEvent).all():
            self.assertNotIn(token, json.dumps({c.name: str(getattr(row, c.name)) for c in McpAuditEvent.__table__.columns}))
        self.assertNotIn(token, json.dumps(self.capture.records))
        self.assertIn("mcp.token.created", [r["event"] for r in self.capture.records])

    def test_token_lifetime_and_scope_are_validated(self):
        with self.assertRaises(service.McpServiceError):
            service.criar_token_mcp(self.db, usuario=self.operador, name="x", scope="read", expires_in_days=91)
        with self.assertRaises(service.McpServiceError):
            service.criar_token_mcp(self.db, usuario=self.operador, name="x", scope="admin")
        with self.assertRaises(service.McpServiceError):
            service.criar_token_mcp(self.db, usuario=self.operador, name="   ", scope="read")

    def test_valid_token_resolves_owner(self):
        registro, token = self._token(self.operador)
        resolved, user = service.validar_token_mcp(self.db, token)
        self.assertEqual(resolved.id, registro.id)
        self.assertEqual(user.id, self.operador.id)

    def test_unknown_revoked_and_expired_tokens_are_rejected(self):
        for value in [None, "", "abc", "svz_mcp_nao-existe"]:
            with self.assertRaises(service.McpAccessDenied):
                service.validar_token_mcp(self.db, value)

        registro, token = self._token(self.operador)
        registro.expires_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1)
        self.db.commit()
        with self.assertRaises(service.McpAccessDenied):
            service.validar_token_mcp(self.db, token)

        registro, token = self._token(self.operador)
        service.revogar_token_mcp(self.db, token_id=registro.id, executor=self.operador, pode_gerenciar_outros=False)
        with self.assertRaises(service.McpAccessDenied):
            service.validar_token_mcp(self.db, token)

    def test_inactive_user_or_lost_permission_rejects_token(self):
        _, token = self._token(self.operador)
        self.operador.is_active = 0
        self.db.commit()
        with self.assertRaises(service.McpAccessDenied):
            service.validar_token_mcp(self.db, token)

        _, token = self._token(self.outro)
        self.db.query(UserRole).filter(UserRole.user_id == self.outro.id).delete()
        self.db.commit()
        with self.assertRaises(service.McpAccessDenied):
            service.validar_token_mcp(self.db, token)

    def test_user_cannot_revoke_someone_elses_token(self):
        registro, _ = self._token(self.outro)
        with self.assertRaises(service.McpServiceError) as denied:
            service.revogar_token_mcp(self.db, token_id=registro.id, executor=self.operador, pode_gerenciar_outros=False)
        self.assertEqual(denied.exception.status_code, 404)
        self.db.refresh(registro)
        self.assertFalse(registro.revoked)

        service.revogar_token_mcp(self.db, token_id=registro.id, executor=self.admin, pode_gerenciar_outros=True)
        self.db.refresh(registro)
        self.assertTrue(registro.revoked)
        self.assertEqual(registro.revoked_by_user_id, self.admin.id)

    def test_listing_only_returns_own_tokens(self):
        self._token(self.operador)
        self._token(self.outro)
        own = service.listar_tokens_usuario(self.db, self.operador.id)
        self.assertEqual({item.user_id for item in own}, {self.operador.id})
        self.assertEqual(len(service.listar_todos_tokens(self.db)), 2)

    def test_list_contracts_never_carry_token_or_hash(self):
        for model in (McpTokenSummary, McpTokenAdminSummary):
            self.assertFalse({"token", "token_hash"} & set(model.model_fields))

    def test_token_creation_rejects_api_bearer(self):
        request = SimpleNamespace(headers={"authorization": "Bearer api-token"})
        payload = McpTokenCreate(name="Codex")
        with self.assertRaises(HTTPException) as denied:
            baboon_api.criar_token(payload, request, db=self.db, usuario=self.operador)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(self.db.query(McpToken).count(), 0)

    def test_role_options_expose_only_id_and_name(self):
        options = baboon_api.listar_roles_ferramentas(db=self.db, usuario=self.admin)
        names = [option.name for option in options]
        self.assertEqual(names, sorted(names))
        self.assertIn(self.role_operador.id, {option.id for option in options})
        self.assertEqual(set(type(options[0]).model_fields), {"id", "name"})

    # ------------------------------------------------------------
    # Configuração
    # ------------------------------------------------------------

    def test_everything_starts_disabled(self):
        self.assertFalse(service.obter_configuracao_geral(self.db).enabled)
        tools = service.listar_ferramentas(self.db)
        self.assertEqual([t.name for t in tools], [t.name for t in MCP_TOOL_CATALOG])
        self.assertTrue(all(not t.enabled and t.role_ids == () for t in tools))

    def test_unknown_tool_and_missing_reason_are_rejected(self):
        with self.assertRaises(service.McpServiceError) as unknown:
            self._enable_tool("apagar_tudo", [self.role_operador.id])
        self.assertEqual(unknown.exception.status_code, 404)

        with self.assertRaises(service.McpServiceError) as no_reason:
            service.atualizar_ferramenta(
                self.db, executor=self.admin, tool_name="listar_robos",
                enabled=True, role_ids=[], reason="  ",
            )
        self.assertEqual(no_reason.exception.status_code, 422)

        with self.assertRaises(service.McpServiceError):
            service.atualizar_configuracao_geral(
                self.db, executor=self.admin, enabled=True,
                calls_per_minute=60, executions_per_hour=20, reason="",
            )

        with self.assertRaises(service.McpServiceError):
            self._enable_tool("listar_robos", [999999])

        self.assertEqual(self.db.query(McpToolSetting).count(), 0)
        self.assertEqual(self.db.query(McpSettings).count(), 0)

    def test_every_configuration_change_is_audited_with_reason(self):
        self._enable_mcp()
        self._enable_tool("listar_robos", [self.role_operador.id])
        service.atualizar_ferramenta(
            self.db, executor=self.admin, tool_name="listar_robos",
            enabled=False, role_ids=[], reason="Fim do piloto",
        )

        events = self.db.query(McpAuditEvent).order_by(McpAuditEvent.id).all()
        self.assertEqual(
            [e.event for e in events],
            ["mcp.settings.updated", "mcp.tool.updated", "mcp.tool.updated"],
        )
        self.assertEqual(events[-1].reason, "Fim do piloto")
        self.assertEqual(events[-1].actor_username, "admin")

        total, items = service.listar_auditoria_mcp(self.db, tool_name="listar_robos")
        self.assertEqual(total, 2)
        self.assertEqual(items[0].reason, "Fim do piloto")

    def test_orphan_tool_rows_are_ignored(self):
        self.db.add(McpToolSetting(tool_name="ferramenta_retirada", enabled=True, update_reason="antiga"))
        self.db.commit()
        self.assertNotIn("ferramenta_retirada", [t.name for t in service.listar_ferramentas(self.db)])

    # ------------------------------------------------------------
    # Autorização de ferramenta
    # ------------------------------------------------------------

    def test_tool_authorization_requires_every_gate(self):
        registro, _ = self._token(self.operador, scope="read")

        def allowed(tool, token=registro, user=self.operador):
            try:
                service.autorizar_ferramenta(self.db, token=token, usuario=user, tool_name=tool)
                return True
            except service.McpAccessDenied:
                return False

        # MCP desligado.
        self._enable_tool("listar_robos", [self.role_operador.id])
        self.assertFalse(allowed("listar_robos"))

        # MCP ligado, ferramenta ligada para a Role da pessoa.
        self._enable_mcp()
        self.assertTrue(allowed("listar_robos"))
        self.assertEqual(
            service.listar_ferramentas_disponiveis(self.db, token=registro, usuario=self.operador),
            ["listar_robos"],
        )

        # Ferramenta ligada, mas sem a Role da pessoa.
        self._enable_tool("listar_versoes_robo", [self.role_admin.id])
        self.assertFalse(allowed("listar_versoes_robo"))

        # Role liberada, mas a pessoa não tem a permissão RBAC (Agents:view).
        self._enable_tool("listar_devices", [self.role_operador.id])
        self.assertFalse(allowed("listar_devices"))

        # Token "read" não usa ferramenta de execução.
        self._enable_tool("executar_robo", [self.role_operador.id])
        self.assertFalse(allowed("executar_robo"))
        execute_token, _ = self._token(self.operador, scope="read_execute")
        self.assertTrue(allowed("executar_robo", token=execute_token))

        # Ferramenta desconhecida.
        self.assertFalse(allowed("apagar_tudo"))

        # Desligar a ferramenta corta na chamada seguinte.
        service.atualizar_ferramenta(
            self.db, executor=self.admin, tool_name="listar_robos",
            enabled=False, role_ids=[self.role_operador.id], reason="Pausa",
        )
        self.assertFalse(allowed("listar_robos"))

        # Remover a Role da pessoa corta na chamada seguinte.
        self.db.query(UserRole).filter(UserRole.user_id == self.operador.id).delete()
        self.db.commit()
        self.assertFalse(allowed("executar_robo", token=execute_token))

    def test_kill_switch_blocks_enabled_tools(self):
        registro, _ = self._token(self.operador)
        self._enable_mcp()
        self._enable_tool("listar_robos", [self.role_operador.id])
        service.atualizar_configuracao_geral(
            self.db, executor=self.admin, enabled=False,
            calls_per_minute=60, executions_per_hour=20, reason="Incidente",
        )
        with self.assertRaises(service.McpAccessDenied):
            service.autorizar_ferramenta(self.db, token=registro, usuario=self.operador, tool_name="listar_robos")


if __name__ == "__main__":
    unittest.main()
