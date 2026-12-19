"""Libera um Device preso por uma execução, a pedido do operador.

Fala primeiro com o Cheetah. Só finaliza a Execution como "unknown"
quando a máquina confirma que não está com ela ou quando não há como
confirmar; nesse caso a mensagem diz isso. Execuções na fila nunca são
alteradas aqui.
"""


import requests

from agents.token_security import descriptografar_agent_token
from core.agent_transport import agent_post
from core.timezone import local_now_naive
from database import SessionLocal
from executions.dispatch_tracking import despacho_em_andamento
from executions.reconciliation import reconciliar_execucao_running
from models import Agent, Execution


MENSAGEM_LIBERADA = "Máquina liberada pelo operador. Estado final desconhecido."


def _chamar_device(agent: dict, caminho: str, execution_id: int):
    """Retorna (status HTTP, corpo). (None, {}) quando não há resposta."""
    try:
        token = descriptografar_agent_token(agent["token"])
        response = agent_post(
            f"https://{agent['host']}:{agent['port']}{caminho}",
            fingerprint=agent["fingerprint"],
            json={"execution_id": execution_id},
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except (requests.RequestException, ValueError):
        return None, {}

    try:
        corpo = response.json()
    except ValueError:
        corpo = {}
    return response.status_code, corpo if isinstance(corpo, dict) else {}


def _finalizar_como_desconhecida(execution_id: int) -> str | None:
    """Atualização condicional: não sobrescreve um resultado já recebido."""
    db = SessionLocal()
    try:
        linhas = (
            db.query(Execution)
            .filter(Execution.id == execution_id, Execution.status == "running")
            .update(
                {
                    Execution.status: "unknown",
                    Execution.finished_at: local_now_naive(),
                    Execution.error_message: MENSAGEM_LIBERADA,
                },
                synchronize_session=False,
            )
        )
        db.commit()
        if linhas == 1:
            return "unknown"
        return (
            db.query(Execution.status).filter(Execution.id == execution_id).scalar()
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def liberar_maquina(agent_id: str, execution_id: int) -> dict:
    def responder(status, message, release_status=None, execution_status=None):
        return {
            "status": status,
            "message": message,
            "agent_id": agent_id,
            "execution_id": execution_id,
            "release_status": release_status,
            "execution_status": execution_status,
        }

    db = SessionLocal()
    try:
        agent = db.query(Agent).filter(Agent.agent_id == agent_id).first()
        if agent is None:
            return responder("error", "Dispositivo não encontrado.")

        # Pode não existir aqui: o Cheetah ainda segura uma execução
        # de um banco anterior.
        execucao = db.query(Execution).filter(Execution.id == execution_id).first()
        if execucao is not None and execucao.agent_id != agent_id:
            return responder("error", "A execução não pertence a este dispositivo.")

        status_atual = execucao.status if execucao is not None else None
        pid = execucao.pid if execucao is not None else None
        dados_agent = {
            "host": agent.host,
            "port": agent.port,
            "fingerprint": agent.tls_cert_sha256,
            "token": agent.agent_token_encrypted,
        }
    finally:
        db.close()

    if status_atual == "queued":
        return responder(
            "error",
            "Esta execução ainda está na fila e não ocupa a máquina.",
            execution_status=status_atual,
        )
    if despacho_em_andamento(execution_id):
        return responder(
            "error",
            "O robô ainda está sendo enviado para a máquina. Aguarde o fim do envio.",
            execution_status=status_atual,
        )

    em_aberto = status_atual == "running"
    http, corpo = _chamar_device(dados_agent, "/execution/release", execution_id)
    cheetah_antigo = http == 404
    if cheetah_antigo:
        http, corpo = _chamar_device(dados_agent, "/execution/stop", execution_id)

    aceito = http == 200 and corpo.get("status") == "success"
    if aceito and (cheetah_antigo or corpo.get("release_status") == "stopping"):
        return responder(
            "success",
            "O robô está sendo encerrado. A máquina fica livre assim que ele terminar.",
            "stopping",
            status_atual,
        )

    outra = corpo.get("current_execution_id")
    nao_esta_com_ela = http == 200 and (
        aceito or ("current_execution_id" in corpo and str(outra) != str(execution_id))
    )

    if not nao_esta_com_ela:
        if http is None:
            motivo = (
                "A máquina não respondeu. Quando ela voltar, confira se o robô "
                "ainda está aberto."
            )
        else:
            motivo = (
                "O Cheetah não conseguiu liberar a máquina. Atualize o Cheetah ou "
                "reinicie o serviço dele."
            )
        if not em_aberto:
            return responder("error", motivo, execution_status=status_atual)
        return responder(
            "success",
            f"Execução encerrada como Desconhecido. {motivo}",
            "database_only",
            _finalizar_como_desconhecida(execution_id),
        )

    complemento = f" Agora ela está com a execução #{outra}." if outra else ""
    if not em_aberto:
        return responder(
            "success", f"Máquina liberada.{complemento}", "released", status_atual
        )

    # O Cheetah pode ainda ter o resultado final real desta execução.
    reconciliacao = reconciliar_execucao_running(execution_id)
    if reconciliacao.get("status") == "reconciled":
        status_final = reconciliacao.get("execution_status")
    else:
        status_final = _finalizar_como_desconhecida(execution_id)
        if reconciliacao.get("reason") == "different_agent_execution_process_exists":
            complemento += (
                f" O processo {pid} ainda existe na máquina: confira no "
                "Gerenciador de Tarefas."
            )
    return responder(
        "success", f"Máquina liberada.{complemento}", "released", status_final
    )
