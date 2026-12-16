"""Caracterização do despacho de execução (_executar_robot).

Estes testes fixam o comportamento ATUAL de cada saída do despacho
antes de dividir a função em fases. Banco, Device e helpers externos
são substituídos por dublês; todos os pontos de substituição ficam na
fixture ``despacho``. Ao mover código, só a fixture deve mudar: os
asserts continuam provando que nada mudou.

Limite conhecido: os dublês não detectam instâncias SQLAlchemy
desanexadas (detached). O recarregamento de atributos do Agent antes
de fechar a sessão no caminho da fila precisa de validação real.
"""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import requests

import executions.service as service
from models import Agent, AutomationProject, Execution, Robot
from schemas.executions import ExecutionRequest


AGENT_ID = "AGENT-1"
ROBOT_ID = 7
PROJECT_ID = 11
RESERVED_ID = 501
QUEUED_ID = 55
NEW_QUEUED_ID = 900

BASE = "https://10.0.0.5:8443"
HEALTH = f"{BASE}/health"
STATUS = f"{BASE}/execution/status"
UPLOAD = f"{BASE}/robots/upload"
RUN = f"{BASE}/execution/run"


class Resposta:
    def __init__(self, status_code=200, payload=None, json_invalido=False):
        self.status_code = status_code
        self._payload = payload
        self._json_invalido = json_invalido

    def json(self):
        if self._json_invalido:
            raise ValueError("json inválido")
        return self._payload


class Consulta:
    def __init__(self, resultado):
        self._resultado = resultado

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._resultado


class BancoFalso:
    def __init__(self, despacho):
        self._despacho = despacho

    def query(self, modelo):
        return Consulta(self._despacho.tabelas.get(modelo))

    def add(self, objeto):
        self._despacho.adicionados.append(objeto)

    def commit(self):
        if self._despacho.falha_commit is not None:
            raise self._despacho.falha_commit
        self._despacho.commits += 1

    def refresh(self, objeto):
        if getattr(objeto, "id", None) is None:
            objeto.id = NEW_QUEUED_ID

    def rollback(self):
        self._despacho.rollbacks += 1

    def close(self):
        pass


class Despacho:
    def __init__(self, tmp_path):
        self.artefato = tmp_path / "robo_faturas.zip"
        self.artefato.write_bytes(b"conteudo do pacote")

        self.agent = SimpleNamespace(
            agent_id=AGENT_ID,
            name="Device Financeiro",
            host="10.0.0.5",
            port=8443,
            accepting_work=True,
            is_active=1,
            workload_role="rpa",
            execution_credential_id=None,
            tls_cert_sha256="ab" * 32,
            agent_token_encrypted="token-cifrado",
            status="online",
        )
        self.robot = SimpleNamespace(id=ROBOT_ID, name="Robo Faturas", version="1.2.0")
        self.project = SimpleNamespace(id=PROJECT_ID, name="Projeto Notas", is_active=1)
        self.execucao = SimpleNamespace(
            id=RESERVED_ID,
            user_id=3,
            robot_version="1.2.0",
            robot_filename="robo_faturas.zip",
            status="running",
            pid=None,
            finished_at=None,
            error_message=None,
        )
        self.tabelas = {
            Agent: self.agent,
            Robot: self.robot,
            AutomationProject: self.project,
            Execution: self.execucao,
        }
        self.adicionados = []
        self.commits = 0
        self.rollbacks = 0
        self.falha_commit = None

        self.respostas = {
            HEALTH: Resposta(payload={"status": "online"}),
            STATUS: Resposta(payload={"execution_status": "idle"}),
            UPLOAD: Resposta(payload={"status": "success", "filename": "robo_faturas.zip"}),
            RUN: Resposta(payload={"status": "success", "pid": 4321}),
        }
        self.chamadas = []

        self.sessao_windows = MagicMock(return_value={"success": True, "status": "ready"})
        self.reservar = MagicMock(return_value={"status": "reserved", "execution_id": RESERVED_ID})
        self.claim = MagicMock(return_value={"status": "claimed"})
        self.finalizar = MagicMock(return_value=True)
        self.devolver = MagicMock(return_value=True)
        self.build = MagicMock(return_value=SimpleNamespace(package_path=self.artefato))
        self.variaveis = MagicMock(return_value=[])
        self.registros = {}

    def _http(self, metodo, url, **kwargs):
        self.chamadas.append((metodo, url))
        resposta = self.respostas[url]
        if isinstance(resposta, BaseException):
            raise resposta
        return resposta

    def http_get(self, url, **kwargs):
        return self._http("GET", url, **kwargs)

    def http_post(self, url, **kwargs):
        return self._http("POST", url, **kwargs)

    def resolver_versao(self, *, db, robot, version):
        return (
            SimpleNamespace(filename="robo_faturas.zip", version=version),
            self.artefato,
        )

    def logs(self):
        return {nome for nome, mock in self.registros.items() if mock.called}

    def urls(self):
        return [url for _, url in self.chamadas]

    def executar(self, **campos):
        campos.setdefault("robot_id", ROBOT_ID)
        campos.setdefault("user_id", 3)
        return service._executar_robot(AGENT_ID, ExecutionRequest(**campos))


@pytest.fixture
def despacho(tmp_path, monkeypatch):
    d = Despacho(tmp_path)

    monkeypatch.setattr(service, "SessionLocal", lambda: BancoFalso(d))
    monkeypatch.setattr(service, "agent_get", d.http_get)
    monkeypatch.setattr(service, "agent_post", d.http_post)
    monkeypatch.setattr(service, "descriptografar_agent_token", lambda valor: "token-claro")
    monkeypatch.setattr(service, "garantir_sessao_windows_agent", d.sessao_windows)
    monkeypatch.setattr(service, "obter_contexto_execucao_log", lambda **kwargs: {})
    monkeypatch.setattr(service, "_resolver_robot_version_execucao", d.resolver_versao)
    monkeypatch.setattr(service, "_reservar_execucao_direta", d.reservar)
    monkeypatch.setattr(service, "_claim_execucao_queued", d.claim)
    monkeypatch.setattr(service, "_finalizar_reserva_execucao", d.finalizar)
    monkeypatch.setattr(service, "_devolver_execucao_para_fila", d.devolver)
    monkeypatch.setattr(service, "build_project_package", d.build)
    monkeypatch.setattr(service, "_variaveis_declaradas_pacote", d.variaveis)
    monkeypatch.setattr(service.uuid, "uuid4", lambda: SimpleNamespace(hex="abc123"))

    for nome in dir(service):
        if nome.startswith("registrar_"):
            mock = MagicMock(name=nome)
            d.registros[nome] = mock
            monkeypatch.setattr(service, nome, mock)

    return d


# ============================================================
# SUCESSO
# ============================================================

def test_direct_robot_success_deploys_runs_and_saves_pid(despacho):
    resultado = despacho.executar()

    assert resultado == {
        "status": "success",
        "message": "Robot enviado para o Agent e execução iniciada",
        "agent_id": AGENT_ID,
        "source_type": "robot",
        "robot_id": ROBOT_ID,
        "project_id": None,
        "robot_name": "Robo Faturas",
        "filename": "robo_faturas.zip",
        "version": "1.2.0",
        "execution_id": RESERVED_ID,
        "deploy": {"status": "success", "filename": "robo_faturas.zip"},
        "execution": {"status": "success", "pid": 4321},
    }
    assert despacho.urls() == [HEALTH, STATUS, UPLOAD, RUN]
    despacho.reservar.assert_called_once_with(
        agent_id=AGENT_ID,
        source_type="robot",
        robot_id=ROBOT_ID,
        robot_version="1.2.0",
        project_id=None,
        robot_name="Robo Faturas",
        robot_filename="robo_faturas.zip",
        user_id=3,
        declared_variables=None,
    )
    despacho.claim.assert_not_called()
    despacho.finalizar.assert_not_called()
    assert despacho.execucao.pid == 4321
    assert despacho.execucao.status == "running"
    assert despacho.logs() == set()


def test_queued_robot_success_claims_instead_of_reserving(despacho):
    despacho.execucao.id = QUEUED_ID

    resultado = despacho.executar(execution_id=QUEUED_ID, user_id=None)

    assert resultado["status"] == "success"
    despacho.claim.assert_called_once_with(execution_id=QUEUED_ID, agent_id=AGENT_ID)
    despacho.reservar.assert_not_called()
    assert despacho.urls() == [HEALTH, STATUS, UPLOAD, RUN]
    assert despacho.execucao.pid == 4321


def test_development_success_builds_package_with_generated_name(despacho):
    resultado = despacho.executar(source_type="development", robot_id=None, project_id=PROJECT_ID)

    assert resultado["status"] == "success"
    assert resultado["source_type"] == "development"
    assert resultado["project_id"] == PROJECT_ID
    assert resultado["robot_id"] is None
    assert resultado["robot_name"] == "Projeto Notas"
    assert resultado["filename"] == f"development_project_{PROJECT_ID}_abc123.zip"
    assert resultado["version"] is None
    chamada = despacho.build.call_args.kwargs
    assert chamada["project_id"] == PROJECT_ID
    assert chamada["output_path"].name == f"development_project_{PROJECT_ID}_abc123.zip"
    assert despacho.urls() == [HEALTH, STATUS, UPLOAD, RUN]


# ============================================================
# VALIDAÇÃO DE CONTEXTO (sem contato com o Device)
# ============================================================

def test_unknown_agent(despacho):
    despacho.tabelas[Agent] = None

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent não encontrado",
        "agent_id": AGENT_ID,
    }
    assert despacho.chamadas == []


def test_agent_in_maintenance_rejects_direct_request(despacho):
    despacho.agent.accepting_work = False

    assert despacho.executar() == {
        "status": "error",
        "message": "O Device está em manutenção e não aceita novas execuções.",
        "agent_id": AGENT_ID,
        "agent_unavailable": True,
        "reason": "agent_maintenance",
    }
    assert despacho.chamadas == []


def test_agent_in_maintenance_keeps_queued_request_queued(despacho):
    despacho.agent.accepting_work = False

    resultado = despacho.executar(execution_id=QUEUED_ID)

    assert resultado["status"] == "queued"
    assert resultado["reason"] == "agent_maintenance"
    despacho.claim.assert_not_called()


def test_removed_agent_rejects_direct_request(despacho):
    despacho.agent.is_active = 0

    assert despacho.executar() == {
        "status": "error",
        "message": "O Device foi removido e não aceita novas execuções.",
        "agent_id": AGENT_ID,
        "agent_unavailable": True,
        "reason": "agent_removed",
    }
    assert despacho.chamadas == []
    assert despacho.adicionados == []


def test_removed_agent_keeps_queued_request_queued(despacho):
    despacho.agent.is_active = 0

    resultado = despacho.executar(execution_id=QUEUED_ID)

    assert resultado["status"] == "queued"
    assert resultado["reason"] == "agent_removed"
    despacho.claim.assert_not_called()
    assert despacho.chamadas == []


def test_removed_busy_agent_does_not_create_queued_execution(despacho):
    despacho.agent.is_active = 0
    despacho.respostas[STATUS] = Resposta(payload={"execution_status": "running"})

    resultado = despacho.executar()

    assert resultado["status"] == "error"
    assert resultado["reason"] == "agent_removed"
    assert despacho.adicionados == []


def test_invalid_source_type(despacho):
    assert despacho.executar(source_type="script") == {
        "status": "error",
        "message": "Origem de execução inválida",
        "source_type": "script",
    }


def test_robot_id_required(despacho):
    assert despacho.executar(robot_id=None) == {
        "status": "error",
        "message": "robot_id é obrigatório para execução de Robot",
        "agent_id": AGENT_ID,
    }


def test_unknown_robot(despacho):
    despacho.tabelas[Robot] = None

    assert despacho.executar() == {
        "status": "error",
        "message": "Robot não encontrado",
        "robot_id": ROBOT_ID,
        "agent_id": AGENT_ID,
    }


def test_queued_robot_execution_not_found(despacho):
    despacho.tabelas[Execution] = None

    assert despacho.executar(execution_id=QUEUED_ID) == {
        "status": "error",
        "message": "Execução de Robot da fila não encontrada.",
        "execution_id": QUEUED_ID,
        "robot_id": ROBOT_ID,
        "agent_id": AGENT_ID,
    }


def test_queued_robot_execution_without_frozen_version(despacho):
    despacho.execucao.robot_version = None

    assert despacho.executar(execution_id=QUEUED_ID) == {
        "status": "error",
        "message": "Execução da fila não possui RobotVersion congelada.",
        "execution_id": QUEUED_ID,
        "robot_id": ROBOT_ID,
        "agent_id": AGENT_ID,
    }


def test_project_id_required(despacho):
    assert despacho.executar(source_type="development", robot_id=None) == {
        "status": "error",
        "message": "project_id é obrigatório para execução de Desenvolvimento",
        "agent_id": AGENT_ID,
    }


def test_unknown_active_project(despacho):
    despacho.tabelas[AutomationProject] = None

    assert despacho.executar(source_type="development", robot_id=None, project_id=PROJECT_ID) == {
        "status": "error",
        "message": "AutomationProject ativo não encontrado",
        "project_id": PROJECT_ID,
        "agent_id": AGENT_ID,
    }


def test_queued_development_execution_not_found(despacho):
    despacho.tabelas[Execution] = None

    assert despacho.executar(
        source_type="development", robot_id=None, project_id=PROJECT_ID, execution_id=QUEUED_ID
    ) == {
        "status": "error",
        "message": "Execução de Desenvolvimento da fila não encontrada",
        "execution_id": QUEUED_ID,
        "project_id": PROJECT_ID,
        "agent_id": AGENT_ID,
    }


def test_queued_development_reuses_frozen_package(despacho):
    despacho.execucao.id = QUEUED_ID
    despacho.execucao.robot_filename = "development_project_11_frozen.zip"

    resultado = despacho.executar(
        source_type="development", robot_id=None, project_id=PROJECT_ID, execution_id=QUEUED_ID
    )

    # O pacote congelado fica em BUILD_REPOSITORY/executions, ausente aqui.
    assert resultado == {
        "status": "error",
        "message": "Arquivo do Robot não encontrado no Control Room",
        "robot_id": None,
        "robot_name": "Projeto Notas",
        "filename": "development_project_11_frozen.zip",
    }
    despacho.build.assert_not_called()
    despacho.claim.assert_called_once_with(execution_id=QUEUED_ID, agent_id=AGENT_ID)


def test_development_build_failure(despacho):
    despacho.build.side_effect = RuntimeError("falha no build")

    assert despacho.executar(source_type="development", robot_id=None, project_id=PROJECT_ID) == {
        "status": "error",
        "message": "Não foi possível montar o pacote do projeto",
        "project_id": PROJECT_ID,
        "agent_id": AGENT_ID,
    }
    assert despacho.logs() == {"registrar_falha_build_pacote_desenvolvimento"}
    assert despacho.chamadas == []


# ============================================================
# CLAIM DA FILA
# ============================================================

def test_queue_claim_lost(despacho):
    despacho.claim.return_value = {"status": "claim_lost"}

    assert despacho.executar(execution_id=QUEUED_ID) == {
        "status": "error",
        "message": "Execução já foi retirada da fila por outro Worker.",
        "execution_id": RESERVED_ID,
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "claim_lost": True,
    }
    assert despacho.chamadas == []


def test_queue_claim_agent_busy(despacho):
    despacho.claim.return_value = {"status": "agent_busy"}

    resultado = despacho.executar(execution_id=QUEUED_ID)

    assert resultado["status"] == "queued"
    assert resultado["agent_busy"] is True
    assert despacho.chamadas == []


def test_queue_claim_agent_unavailable(despacho):
    despacho.claim.return_value = {"status": "agent_unavailable"}

    assert despacho.executar(execution_id=QUEUED_ID) == {
        "status": "queued",
        "message": "Device em manutenção; execução mantida na fila.",
        "execution_id": RESERVED_ID,
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "agent_unavailable": True,
    }


def test_queue_claim_fills_missing_user_from_execution(despacho):
    despacho.claim.return_value = {"status": "claim_lost"}
    request = ExecutionRequest(robot_id=ROBOT_ID, execution_id=QUEUED_ID, user_id=None)

    service._executar_robot(AGENT_ID, request)

    assert request.user_id == 3


# ============================================================
# ARTEFATO
# ============================================================

def test_missing_artifact(despacho):
    despacho.artefato.unlink()

    assert despacho.executar() == {
        "status": "error",
        "message": "Arquivo do Robot não encontrado no Control Room",
        "robot_id": ROBOT_ID,
        "robot_name": "Robo Faturas",
        "filename": "robo_faturas.zip",
    }
    assert despacho.logs() == {"registrar_artefato_execucao_nao_encontrado"}
    assert despacho.chamadas == []
    despacho.reservar.assert_not_called()


def test_unsupported_artifact_extension(despacho, tmp_path):
    outro = tmp_path / "robo_faturas.exe"
    outro.write_bytes(b"x")
    despacho.artefato = outro

    resultado = despacho.executar()

    assert resultado == {
        "status": "error",
        "message": "Formato de Robot não suportado para execução",
        "robot_id": ROBOT_ID,
        "robot_name": "Robo Faturas",
        "filename": "robo_faturas.zip",
        "extensao": ".exe",
        "formato_permitido": ".zip",
    }
    assert despacho.chamadas == []


# ============================================================
# /health DO DEVICE
# ============================================================

def test_health_unreachable_marks_agent_offline(despacho):
    despacho.respostas[HEALTH] = requests.ConnectionError("sem rota")

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent está offline ou indisponível",
        "agent_id": AGENT_ID,
    }
    assert despacho.agent.status == "offline"
    assert despacho.logs() == {"registrar_falha_health_agent"}
    assert despacho.urls() == [HEALTH]
    despacho.reservar.assert_not_called()


def test_health_http_error_marks_agent_offline(despacho):
    despacho.respostas[HEALTH] = Resposta(status_code=503)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent respondeu com erro no /health",
        "agent_id": AGENT_ID,
        "http_status": 503,
    }
    assert despacho.agent.status == "offline"
    assert despacho.logs() == {"registrar_erro_http_health_agent"}


def test_health_invalid_json_keeps_agent_status(despacho):
    despacho.respostas[HEALTH] = Resposta(json_invalido=True)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent retornou JSON inválido no /health",
        "agent_id": AGENT_ID,
    }
    assert despacho.agent.status == "online"
    assert despacho.logs() == {"registrar_json_invalido_health_agent"}


def test_health_not_online_marks_agent_offline(despacho):
    despacho.respostas[HEALTH] = Resposta(payload={"status": "starting"})

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent não está online",
        "agent_id": AGENT_ID,
        "health": {"status": "starting"},
    }
    assert despacho.agent.status == "offline"
    assert despacho.logs() == {"registrar_agent_nao_online_execucao"}


# ============================================================
# SESSÃO WINDOWS
# ============================================================

def test_windows_session_preparation_failure(despacho):
    despacho.sessao_windows.side_effect = RuntimeError("cofre indisponível")

    assert despacho.executar() == {
        "status": "error",
        "message": "Não foi possível preparar a sessão Windows do Agent.",
        "agent_id": AGENT_ID,
    }
    assert despacho.logs() == {"registrar_falha_preparacao_sessao_windows"}
    assert despacho.urls() == [HEALTH]


def test_windows_session_not_ready_uses_agent_message(despacho):
    despacho.sessao_windows.return_value = {
        "success": False,
        "status": "locked",
        "message": "Sessão bloqueada.",
    }

    assert despacho.executar() == {
        "status": "error",
        "message": "Sessão bloqueada.",
        "agent_id": AGENT_ID,
        "session_status": "locked",
    }
    assert despacho.logs() == {"registrar_sessao_windows_indisponivel"}


def test_windows_session_not_ready_without_message(despacho):
    despacho.sessao_windows.return_value = {"success": False, "status": "no_session"}

    resultado = despacho.executar()

    assert resultado["message"] == "Sessão Windows do Agent não está pronta para execução."
    assert resultado["session_status"] == "no_session"


# ============================================================
# /execution/status DO DEVICE
# ============================================================

def test_status_unreachable(despacho):
    despacho.respostas[STATUS] = requests.ConnectionError("caiu")

    assert despacho.executar() == {
        "status": "error",
        "message": "Não foi possível consultar o status de execução do Agent",
        "agent_id": AGENT_ID,
    }
    assert despacho.logs() == {"registrar_falha_consulta_status_agent"}
    assert despacho.agent.status == "online"


def test_status_http_error(despacho):
    despacho.respostas[STATUS] = Resposta(status_code=500)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent respondeu com erro ao consultar status",
        "agent_id": AGENT_ID,
        "http_status": 500,
    }
    assert despacho.logs() == {"registrar_erro_http_status_agent"}


def test_status_invalid_json(despacho):
    despacho.respostas[STATUS] = Resposta(json_invalido=True)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent retornou JSON inválido",
        "agent_id": AGENT_ID,
    }
    assert despacho.logs() == {"registrar_json_invalido_status_agent"}


def test_busy_device_queues_new_execution(despacho):
    despacho.respostas[STATUS] = Resposta(payload={"execution_status": "running"})

    resultado = despacho.executar()

    assert resultado == {
        "status": "queued",
        "message": "Agent está ocupado. Execução adicionada à fila.",
        "execution_id": NEW_QUEUED_ID,
        "agent_id": AGENT_ID,
        "source_type": "robot",
        "robot_id": ROBOT_ID,
        "project_id": None,
        "robot_name": "Robo Faturas",
        "execution_status": "running",
    }
    assert len(despacho.adicionados) == 1
    fila = despacho.adicionados[0]
    assert fila.status == "queued"
    assert fila.priority == "normal"
    assert fila.robot_version == "1.2.0"
    assert fila.started_at is None
    assert isinstance(fila.queued_at, datetime)
    despacho.reservar.assert_not_called()
    assert despacho.urls() == [HEALTH, STATUS]


def test_busy_device_queue_insert_failure_is_logged_and_raised(despacho):
    despacho.respostas[STATUS] = Resposta(payload={"execution_status": "running"})
    despacho.falha_commit = RuntimeError("banco caiu")

    with pytest.raises(RuntimeError, match="banco caiu"):
        despacho.executar()

    assert despacho.logs() == {"registrar_falha_criacao_fila_execucao"}


def test_busy_device_after_claim_returns_same_execution_to_queue(despacho):
    """O item reivindicado volta para a fila; nenhuma Execution nova é
    criada e o Worker recebe agent_busy para aguardar."""
    despacho.execucao.id = QUEUED_ID
    despacho.respostas[STATUS] = Resposta(payload={"execution_status": "running"})

    resultado = despacho.executar(execution_id=QUEUED_ID)

    assert resultado == {
        "status": "queued",
        "message": "Agent está ocupado. Execução mantida na fila.",
        "execution_id": QUEUED_ID,
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "agent_busy": True,
        "execution_status": "running",
    }
    despacho.claim.assert_called_once()
    despacho.devolver.assert_called_once_with(execution_id=QUEUED_ID, agent_id=AGENT_ID)
    assert despacho.adicionados == []
    despacho.reservar.assert_not_called()
    assert despacho.urls() == [HEALTH, STATUS]


def test_direct_busy_device_does_not_touch_queue_claim(despacho):
    despacho.respostas[STATUS] = Resposta(payload={"execution_status": "running"})

    despacho.executar()

    despacho.devolver.assert_not_called()


def test_health_failure_after_claim_leaves_finalization_to_worker(despacho):
    """O despacho só responde erro; o Worker da fila (executions.queue)
    é quem muda a Execution reivindicada de running para error."""
    despacho.respostas[HEALTH] = requests.ConnectionError("sem rota")

    resultado = despacho.executar(execution_id=QUEUED_ID)

    despacho.claim.assert_called_once()
    assert resultado["status"] == "error"
    despacho.finalizar.assert_not_called()
    assert despacho.execucao.status == "running"


# ============================================================
# RESERVA DIRETA
# ============================================================

def test_reservation_busy_queues_new_execution(despacho):
    despacho.reservar.return_value = {"status": "busy"}

    assert despacho.executar() == {
        "status": "queued",
        "message": "Agent foi reservado por outra execução. Execução adicionada à fila.",
        "execution_id": NEW_QUEUED_ID,
        "agent_id": AGENT_ID,
        "source_type": "robot",
        "robot_id": ROBOT_ID,
        "project_id": None,
        "robot_name": "Robo Faturas",
        "execution_status": "running",
    }
    assert despacho.adicionados[0].status == "queued"
    assert despacho.urls() == [HEALTH, STATUS]


def test_reservation_busy_queue_insert_failure_rolls_back_and_raises(despacho):
    despacho.reservar.return_value = {"status": "busy"}
    despacho.falha_commit = RuntimeError("banco caiu")

    with pytest.raises(RuntimeError, match="banco caiu"):
        despacho.executar()

    assert despacho.rollbacks == 1
    assert despacho.logs() == set()


def test_reservation_unavailable(despacho):
    despacho.reservar.return_value = {"status": "unavailable"}

    assert despacho.executar() == {
        "status": "error",
        "message": "O Device entrou em manutenção antes da reserva.",
        "agent_id": AGENT_ID,
    }
    assert despacho.urls() == [HEALTH, STATUS]


# ============================================================
# DEPLOY
# ============================================================

def test_deploy_communication_failure_finalizes_reservation(despacho):
    despacho.respostas[UPLOAD] = requests.ConnectionError("caiu")

    assert despacho.executar() == {
        "status": "error",
        "message": "Não foi possível fazer upload do Robot para o Agent",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
    }
    despacho.finalizar.assert_called_once_with(
        execution_id=RESERVED_ID,
        message="Não foi possível fazer upload do Robot para o Agent.",
    )
    assert despacho.logs() == {"registrar_falha_comunicacao_deploy"}
    assert RUN not in despacho.urls()


def test_deploy_http_error_finalizes_reservation(despacho):
    despacho.respostas[UPLOAD] = Resposta(status_code=413)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent recusou o deploy do Robot",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "http_status": 413,
    }
    despacho.finalizar.assert_called_once_with(
        execution_id=RESERVED_ID,
        message="Agent recusou o deploy do Robot. HTTP 413.",
    )
    assert despacho.logs() == {"registrar_deploy_recusado"}
    assert RUN not in despacho.urls()


def test_deploy_invalid_json_finalizes_reservation(despacho):
    despacho.respostas[UPLOAD] = Resposta(json_invalido=True)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent retornou JSON inválido no deploy",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
    }
    despacho.finalizar.assert_called_once_with(
        execution_id=RESERVED_ID,
        message="Agent retornou resposta inválida durante o deploy do Robot.",
    )
    assert despacho.logs() == {"registrar_json_invalido_deploy"}
    assert RUN not in despacho.urls()


def test_deploy_refused_with_known_message(despacho):
    despacho.respostas[UPLOAD] = Resposta(
        payload={"status": "error", "message": "ZIP possui taxa de compressão suspeita."}
    )

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent recusou o pacote do Robot. ZIP possui taxa de compressão suspeita.",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
    }
    despacho.finalizar.assert_called_once_with(
        execution_id=RESERVED_ID,
        message="Agent recusou o pacote do Robot. ZIP possui taxa de compressão suspeita.",
    )
    assert despacho.logs() == {"registrar_deploy_recusado"}
    assert RUN not in despacho.urls()


def test_deploy_refused_with_unsafe_message_is_replaced(despacho):
    despacho.respostas[UPLOAD] = Resposta(
        payload={"status": "error", "message": "Traceback em C:\\ProgramData\\x"}
    )

    resultado = despacho.executar()

    assert resultado["message"] == (
        "Agent recusou o pacote do Robot. Consulte o log do Device para detalhes."
    )
    assert RUN not in despacho.urls()


# ============================================================
# INÍCIO DA EXECUÇÃO (/execution/run)
# ============================================================

def test_run_timeout_leaves_execution_for_reconciliation(despacho):
    despacho.respostas[RUN] = requests.Timeout("lento")

    assert despacho.executar() == {
        "status": "running",
        "message": (
            "Confirmação do Agent não foi recebida no prazo. "
            "A execução será reconciliada automaticamente."
        ),
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "execution_id": RESERVED_ID,
        "confirmation_pending": True,
    }
    assert despacho.execucao.status == "running"
    assert despacho.logs() == {"registrar_timeout_inicio_execucao"}
    despacho.finalizar.assert_not_called()


def test_run_communication_failure_leaves_execution_for_reconciliation(despacho):
    despacho.respostas[RUN] = requests.ConnectionError("caiu")

    assert despacho.executar() == {
        "status": "running",
        "message": (
            "Não foi possível confirmar imediatamente "
            "o início da execução no Agent. "
            "A execução será reconciliada automaticamente."
        ),
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "execution_id": RESERVED_ID,
        "confirmation_pending": True,
    }
    assert despacho.execucao.status == "running"
    assert despacho.logs() == {"registrar_falha_comunicacao_inicio_execucao"}


def test_run_http_error_marks_execution_error(despacho):
    despacho.respostas[RUN] = Resposta(status_code=409)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent recusou o comando de execução",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "execution_id": RESERVED_ID,
        "http_status": 409,
    }
    assert despacho.execucao.status == "error"
    assert despacho.execucao.finished_at is not None
    assert despacho.execucao.error_message == "Agent recusou o comando de execução. HTTP 409."
    assert despacho.logs() == {"registrar_comando_execucao_recusado"}


def test_run_invalid_json_marks_execution_error(despacho):
    despacho.respostas[RUN] = Resposta(json_invalido=True)

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent retornou JSON inválido na execução",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "execution_id": RESERVED_ID,
    }
    assert despacho.execucao.status == "error"
    assert despacho.execucao.error_message == (
        "Agent retornou uma resposta inválida ao iniciar a execução."
    )
    assert despacho.logs() == {"registrar_json_invalido_inicio_execucao"}


def test_run_success_without_pid_marks_execution_error(despacho):
    despacho.respostas[RUN] = Resposta(payload={"status": "success"})

    assert despacho.executar() == {
        "status": "error",
        "message": "Agent não confirmou a criação do processo do Robot.",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "execution_id": RESERVED_ID,
    }
    assert despacho.execucao.status == "error"
    assert despacho.execucao.error_message == (
        "Agent informou início da execução sem disponibilizar o PID do processo."
    )
    assert despacho.execucao.pid is None
    assert despacho.logs() == {"registrar_execucao_iniciada_sem_pid"}


def test_run_success_without_pid_keeps_already_finished_execution(despacho):
    despacho.execucao.status = "completed"
    despacho.respostas[RUN] = Resposta(payload={"status": "success"})

    resultado = despacho.executar()

    assert resultado["status"] == "error"
    assert despacho.execucao.status == "completed"
    assert despacho.execucao.error_message is None


def test_run_refused_by_agent_saves_pid_and_marks_error(despacho):
    despacho.respostas[RUN] = Resposta(
        payload={"status": "error", "pid": 99, "message": "Robot já em execução"}
    )

    assert despacho.executar() == {
        "status": "error",
        "message": "Robot já em execução",
        "agent_id": AGENT_ID,
        "robot_id": ROBOT_ID,
        "execution_id": RESERVED_ID,
        "robot_name": "Robo Faturas",
        "filename": "robo_faturas.zip",
        "deploy": {"status": "success", "filename": "robo_faturas.zip"},
        "execution": {"status": "error", "pid": 99, "message": "Robot já em execução"},
    }
    assert despacho.execucao.pid == 99
    assert despacho.execucao.status == "error"
    assert despacho.execucao.error_message == "Robot já em execução"
    assert despacho.logs() == {"registrar_falha_inicio_execucao"}


def test_run_refused_without_message_uses_default(despacho):
    despacho.respostas[RUN] = Resposta(payload={"status": "error"})

    resultado = despacho.executar()

    assert resultado["message"] == "Agent recusou a execução do Robot"
    assert despacho.execucao.error_message == "Agent recusou a execução do Robot"
    assert despacho.execucao.pid is None
