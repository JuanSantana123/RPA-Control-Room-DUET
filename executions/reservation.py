"""Reserva atômica do Device para execução direta, liberação de reserva
que não chegou à execução e claim da próxima execução da fila.

Extraído de executions/service.py sem mudança de comportamento;
executions.service continua reexportando estas funções.
"""

from sqlalchemy import text
from database import SessionLocal
from agents.workload import aceita_robo
from core.timezone import local_now_naive
from models import (
    Agent,
    Execution,
)
from executions.queue_observability import registrar_falha_finalizacao_reserva_execucao


# ============================================================
# RESERVA ATÔMICA DO AGENT PARA EXECUÇÃO DIRETA
# ============================================================
def _reservar_execucao_direta(
    *,
    agent_id: str,
    source_type: str,
    robot_id: int | None,
    robot_version: int | None,
    project_id: int | None,
    robot_name: str,
    robot_filename: str,
    user_id: int | None,
    declared_variables: list[str] | None = None,
):
    """
    Tenta reservar atomicamente um Agent para uma execução
    iniciada diretamente pelo usuário.

    A própria linha Execution(status="running") representa a
    reserva lógica do Agent no Control Room.

    Retornos:
        reserved:
            reserva criada e execution_id retornado.

        busy:
            já existe outra Execution running para o Agent.

    CONCORRÊNCIA:
    O Control Room utiliza PostgreSQL.

    pg_advisory_xact_lock() cria um lock transacional associado
    ao Agent. Processos concorrentes que tentarem reservar o mesmo
    Agent serão serializados até o término da transação.

    O lock é liberado automaticamente pelo PostgreSQL no COMMIT
    ou ROLLBACK, inclusive em caso de exceção.
    """

    db = SessionLocal()

    try:

        # --------------------------------------------------------
        # LOCK TRANSACIONAL POR AGENT
        # --------------------------------------------------------
        #
        # hashtext(agent_id) produz uma chave determinística a partir
        # do identificador textual do Agent.
        #
        # pg_advisory_xact_lock() mantém o lock somente durante esta
        # transação. Não precisamos liberar manualmente.
        #
        # IMPORTANTE:
        # A Queue utiliza exatamente o mesmo namespace/chave.
        # Assim execução direta e Worker da fila disputam o mesmo lock.
        # --------------------------------------------------------

        db.execute(
            text(
                """
                SELECT pg_advisory_xact_lock(
                    hashtext(:agent_id)
                )
                """
            ),
            {
                "agent_id": agent_id,
            },
        )

        # --------------------------------------------------------
        # CONFIRMA QUE NÃO EXISTE RESERVA ATIVA
        # --------------------------------------------------------
        #
        # Esta consulta acontece DEPOIS de obter o advisory lock.
        # Portanto outro processo tentando reservar o mesmo Agent
        # precisa aguardar esta transação terminar.
        # --------------------------------------------------------

        estado_agent = (
            db.query(Agent.accepting_work, Agent.workload_role)
            .filter(
                Agent.agent_id == agent_id,
                Agent.is_active == 1,
            )
            .first()
        )

        if estado_agent is None or estado_agent.accepting_work is not True:
            db.rollback()
            return {"status": "unavailable"}

        # A Função é lida sob o mesmo lock usado na troca de Função.
        if not aceita_robo(estado_agent.workload_role):
            db.rollback()
            return {"status": "unavailable", "reason": "agent_workload_role"}

        execucao_running = (
            db.query(Execution.id)
            .filter(
                Execution.agent_id == agent_id,
                Execution.status == "running",
            )
            .first()
        )

        if execucao_running:

            db.rollback()

            return {
                "status": "busy",
            }

        # --------------------------------------------------------
        # CRIA A EXECUTION QUE REPRESENTA A RESERVA DO AGENT
        # --------------------------------------------------------
        #
        # Para Robot publicado, robot_version registra a versão
        # exata selecionada para esta execução.
        #
        # Para Development, robot_version permanece None.
        # --------------------------------------------------------

        execucao = Execution(
            source_type=source_type,
            robot_id=robot_id,
            robot_version=robot_version,
            project_id=project_id,
            robot_name=robot_name,
            robot_filename=robot_filename,
            agent_id=agent_id,
            user_id=user_id,
            # Development: nomes declarados no pacote; Robot: None.
            declared_variables=declared_variables,
            status="running",
            started_at=local_now_naive(),
        )

        db.add(execucao)

        # Obtém o ID ainda dentro da mesma transação e, portanto,
        # enquanto o advisory lock continua pertencendo à sessão.
        db.flush()

        execution_id = execucao.id

        # O COMMIT persiste a reserva e libera automaticamente
        # o pg_advisory_xact_lock().
        db.commit()

        return {
            "status": "reserved",
            "execution_id": execution_id,
        }

    except Exception:

        # O ROLLBACK também libera automaticamente o advisory lock.
        db.rollback()
        raise

    finally:

        db.close()


def _finalizar_reserva_execucao(
    *,
    execution_id: int,
    message: str,
):
    """
    Finaliza como error uma Execution reservada no banco quando
    sabemos que o Robot NÃO chegou a iniciar no Agent.

    O UPDATE exige status="running" para não sobrescrever um
    callback terminal que possa ter chegado concorrentemente.
    """

    db = SessionLocal()

    try:

        linhas = (
            db.query(Execution)
            .filter(
                Execution.id == execution_id,
                Execution.status == "running",
            )
            .update(
                {
                    Execution.status: "error",
                    Execution.finished_at: local_now_naive(),
                    Execution.error_message: message,
                },
                synchronize_session=False,
            )
        )

        if linhas == 1:
            db.commit()
        else:
            db.rollback()

        return linhas == 1

    except Exception as error:

        db.rollback()

        registrar_falha_finalizacao_reserva_execucao(
            execution_id=execution_id,
            error=error,
        )

        raise

    finally:

        db.close()


def _claim_execucao_queued(
    execution_id: int,
    agent_id: str,
):
    """
    Tenta retirar atomicamente uma Execution da fila.

    A proteção acontece em duas dimensões:

    1. a própria Execution precisa continuar queued;
    2. o Agent não pode possuir outra Execution running.

    CONCORRÊNCIA:
    O PostgreSQL utiliza pg_advisory_xact_lock() para serializar
    todas as tentativas de reserva do mesmo Agent.

    A execução direta e a Queue utilizam a mesma chave baseada
    em agent_id. Portanto os dois fluxos não conseguem reservar
    simultaneamente o mesmo Agent.

    Retornos:
        claimed:
            Execution passou de queued para running.

        claim_lost:
            Execution já foi consumida por outro Worker.

        agent_busy:
            outra Execution já ocupa o Agent.
    """

    db = SessionLocal()

    try:

        # --------------------------------------------------------
        # LOCK TRANSACIONAL POR AGENT
        # --------------------------------------------------------
        #
        # Precisa ser exatamente o mesmo mecanismo utilizado por
        # _reservar_execucao_direta().
        #
        # Isso serializa:
        #
        #   execução direta  <-> execução direta
        #   execução direta  <-> Queue
        #   Queue            <-> Queue
        #
        # para o mesmo Agent.
        # --------------------------------------------------------

        db.execute(
            text(
                """
                SELECT pg_advisory_xact_lock(
                    hashtext(:agent_id)
                )
                """
            ),
            {
                "agent_id": agent_id,
            },
        )

        # --------------------------------------------------------
        # CONFIRMA QUE A EXECUTION AINDA ESTÁ NA FILA
        # --------------------------------------------------------

        execucao = (
            db.query(Execution)
            .filter(
                Execution.id == execution_id,
                Execution.agent_id == agent_id,
                Execution.status == "queued",
            )
            .first()
        )

        if not execucao:

            db.rollback()

            return {
                "status": "claim_lost",
            }

        # --------------------------------------------------------
        # CONFIRMA QUE O AGENT CONTINUA LIVRE
        # --------------------------------------------------------

        estado_agent = (
            db.query(Agent.accepting_work, Agent.workload_role)
            .filter(
                Agent.agent_id == agent_id,
                Agent.is_active == 1,
            )
            .first()
        )

        if estado_agent is None or estado_agent.accepting_work is not True:
            db.rollback()
            return {"status": "agent_unavailable"}

        if not aceita_robo(estado_agent.workload_role):
            db.rollback()
            return {"status": "agent_unavailable", "reason": "agent_workload_role"}

        outra_execucao_running = (
            db.query(Execution.id)
            .filter(
                Execution.agent_id == agent_id,
                Execution.status == "running",
                Execution.id != execution_id,
            )
            .first()
        )

        if outra_execucao_running:

            db.rollback()

            return {
                "status": "agent_busy",
            }

        # --------------------------------------------------------
        # PROMOVE QUEUED -> RUNNING
        # --------------------------------------------------------

        started_at = local_now_naive()

        linhas_atualizadas = (
            db.query(Execution)
            .filter(
                Execution.id == execution_id,
                Execution.agent_id == agent_id,
                Execution.status == "queued",
            )
            .update(
                {
                    Execution.status: "running",
                    Execution.started_at: started_at,
                },
                synchronize_session=False,
            )
        )

        if linhas_atualizadas != 1:

            db.rollback()

            return {
                "status": "claim_lost",
            }

        # Persiste a transição e libera automaticamente
        # o advisory lock transacional.
        db.commit()

        return {
            "status": "claimed",
            "started_at": started_at,
        }

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()


# ============================================================
# DEVOLUÇÃO À FILA DE EXECUÇÃO QUE NÃO CHEGOU AO DEVICE
# ============================================================

def _devolver_execucao_para_fila(
    *,
    execution_id: int,
    agent_id: str,
) -> bool:
    """
    Desfaz o claim de uma Execution da fila quando o Device
    ficou ocupado antes do deploy.

    A Execution volta de running para queued sem PID e sem
    started_at. queued_at e priority são preservados, mantendo
    a posição original na fila.

    Retorna True quando a Execution foi devolvida. Retorna False
    quando ela já mudou de estado por outro caminho.
    """

    db = SessionLocal()

    try:
        linhas = (
            db.query(Execution)
            .filter(
                Execution.id == execution_id,
                Execution.agent_id == agent_id,
                Execution.status == "running",
                Execution.pid.is_(None),
            )
            .update(
                {
                    Execution.status: "queued",
                    Execution.started_at: None,
                },
                synchronize_session=False,
            )
        )

        if linhas == 1:
            db.commit()
        else:
            db.rollback()

        return linhas == 1

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
