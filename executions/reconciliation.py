"""Reconcilia execuções running com o estado real do Device e encerra
execuções que o Device não rastreia mais.

Extraído de executions/service.py sem mudança de comportamento;
executions.service continua reexportando estas funções.
"""

from datetime import datetime
import threading
import time

import requests
from core.agent_transport import agent_get
from core.timezone import bound_reported_end, local_now_naive
from database import SessionLocal
from models import (
    Agent,
    Execution,
)
from agents.token_security import descriptografar_agent_token
from executions.dispatch_tracking import despacho_em_andamento
from executions.reconciliation_observability import (
    registrar_reconciliacao_unknown,
    registrar_reconciliacao_estado_agent,
)


# Tempo contínuo em que a máquina precisa afirmar que não conhece a
# execução antes de o Lion desistir dela sozinho.
LIBERACAO_AUTOMATICA_SEGUNDOS = 120

_sem_rastreio_desde: dict[int, float] = {}
_sem_rastreio_lock = threading.Lock()


def agora_monotonico() -> float:
    return time.monotonic()


def _sem_rastreio_por_tempo_suficiente(execution_id: int) -> bool:
    agora = agora_monotonico()
    with _sem_rastreio_lock:
        desde = _sem_rastreio_desde.setdefault(execution_id, agora)
    return agora - desde >= LIBERACAO_AUTOMATICA_SEGUNDOS


def reconciliar_execucao_running(
    execution_id: int,
):
    """
    Reconcilia e libera sozinha a execução que o Device não conhece.

    Só conta o tempo em que o Device respondeu, de forma contínua, que
    não está com a execução. Qualquer outra resposta zera a contagem.
    """
    resultado = _reconciliar_execucao_running(execution_id)

    if not resultado.pop("device_livre_desta_execucao", False):
        with _sem_rastreio_lock:
            _sem_rastreio_desde.pop(execution_id, None)
        return resultado

    if not _sem_rastreio_por_tempo_suficiente(execution_id):
        return resultado

    with _sem_rastreio_lock:
        _sem_rastreio_desde.pop(execution_id, None)
    return _finalizar_sem_rastreio(execution_id)


def _registrar_pid_recuperado(execution_id: int, pid) -> None:
    """Guarda o PID de um Robot que demorou a iniciar."""
    if not isinstance(pid, int) or pid <= 0:
        return
    db = SessionLocal()
    try:
        db.query(Execution).filter(
            Execution.id == execution_id,
            Execution.status == "running",
            Execution.pid.is_(None),
        ).update({Execution.pid: pid}, synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _reconciliar_execucao_running(
    execution_id: int,
):
    """
    Reconcilia uma Execution que continua como "running" no
    Control Room com o estado real conhecido pelo Agent.

    Esta função existe principalmente para recuperar situações
    em que:

        Robot terminou no Agent
                ↓
        callback final falhou
                ↓
        Control Room permaneceu com status "running"

    IMPORTANTE:
    - indisponibilidade do Agent NÃO vira erro da execução;
    - Agent ainda executando NÃO altera a Execution;
    - somente um resultado final pertencente ao MESMO
      execution_id pode finalizar a Execution.
    """

    db = SessionLocal()

    try:

        # ====================================================
        # 1. CARREGA A EXECUÇÃO
        # ====================================================

        execucao = (
            db.query(Execution)
            .filter(
                Execution.id == execution_id
            )
            .first()
        )

        if not execucao:

            return {
                "status": "ignored",
                "reason": "execution_not_found",
            }

        # Só reconciliamos execuções ainda abertas.
        if execucao.status != "running":

            return {
                "status": "ignored",
                "reason": "execution_not_running",
            }

        # ====================================================
        # 2. CARREGA O AGENT DONO DA EXECUÇÃO
        # ====================================================

        agent = (
            db.query(Agent)
            .filter(
                Agent.agent_id == execucao.agent_id,
                Agent.is_active == 1,
            )
            .first()
        )

        if not agent:

            # Não concluímos nada.
            #
            # Ausência/inatividade do Agent não prova que o
            # Robot falhou.
            return {
                "status": "waiting",
                "reason": "agent_not_available",
            }

        agent_id = agent.agent_id
        agent_host = agent.host
        agent_port = agent.port
        agent_tls_cert_sha256 = agent.tls_cert_sha256
        agent_token_encrypted = agent.agent_token_encrypted

        # ====================================================
        # PID REGISTRADO PELO CONTROL ROOM
        # ====================================================
        #
        # Guardamos o PID antes de fechar a sessão do banco.
        #
        # Esse PID será utilizado somente se o Agent informar
        # que atualmente conhece outra execution_id.
        #
        # Nesse cenário, consultaremos o próprio Agent para
        # descobrir se o processo antigo ainda existe na VM.
        # ====================================================

        execution_pid = execucao.pid

    finally:

        db.close()

    # ========================================================
    # 3. CONSULTA O ESTADO REAL DO AGENT
    # ========================================================
    #
    # A chamada HTTP acontece fora da sessão de banco.
    # Não mantemos transação aberta durante operação de rede.
    # ========================================================

    try:

        agent_token = descriptografar_agent_token(
            agent_token_encrypted
        )

        response = agent_get(
            (
                f"https://{agent_host}:"
                f"{agent_port}/execution/status"
            ),
            fingerprint=agent_tls_cert_sha256,
            headers={
                "Authorization": (
                    f"Bearer {agent_token}"
                )
            },
            timeout=5,
        )

        if response.status_code != 200:

            return {
                "status": "waiting",
                "reason": "agent_http_error",
            }

        try:

            estado_agent = response.json()

        except ValueError:

            return {
                "status": "waiting",
                "reason": "agent_invalid_json",
            }

    except requests.RequestException:

        # Falha de rede não é evidência de falha do Robot.
        return {
            "status": "waiting",
            "reason": "agent_unreachable",
        }

    except Exception:

        # Também não convertemos falhas internas de consulta
        # em resultado falso da automação.
        return {
            "status": "waiting",
            "reason": "agent_status_unavailable",
        }

    # ========================================================
    # 4. ANALISA A ÚLTIMA EXECUÇÃO CONHECIDA PELO AGENT
    # ========================================================

    last_execution = (
        estado_agent.get("last_execution")
        or {}
    )

    agent_execution_id = last_execution.get(
        "execution_id"
    )

    agent_execution_status = last_execution.get(
        "status"
    )

    # Cheetah 1.0.14+ informa a execução ativa mesmo na preparação.
    active_execution_id = estado_agent.get("active_execution_id")
    if (
        active_execution_id is not None
        and str(active_execution_id) == str(execution_id)
        and str(agent_execution_id) != str(execution_id)
    ):
        return {
            "status": "running",
            "reason": "agent_confirms_running",
        }

    # O resultado precisa pertencer EXATAMENTE à Execution
    # que estamos reconciliando.
    #
    # Nunca usamos o resultado de outra execução para
    # finalizar esta.
    if str(agent_execution_id) != str(execution_id):

        # ====================================================
        # EXECUÇÃO NÃO É MAIS A CONHECIDA PELO AGENT
        # ====================================================
        #
        # Isso NÃO significa automaticamente que a execução
        # antiga terminou.
        #
        # Exemplo:
        #
        # Control Room:
        #     Execution 372 = running
        #     PID = 11868
        #
        # Agent:
        #     já conhece outra execution_id
        #
        # Antes, o Control Room simplesmente retornava
        # "different_agent_execution" e a Execution 372 podia
        # permanecer eternamente como "running".
        #
        # Agora consultamos o próprio Agent para descobrir se
        # o PID registrado para a execução antiga ainda existe
        # na máquina.
        # ====================================================

        if execution_pid is None:

            # Sem PID não temos evidência suficiente para
            # afirmar que o processo desapareceu.
            #
            # Portanto, preservamos o comportamento seguro:
            # a execução continua aguardando reconciliação.
            if despacho_em_andamento(execution_id):
                return {
                    "status": "waiting",
                    "reason": "dispatch_in_progress",
                }

            # Cheetah antigo ocupado pode estar preparando justamente
            # esta execução: só o estado livre, ou outra execução ativa
            # declarada, prova que ela não está na máquina.
            return {
                "status": "waiting",
                "reason": "different_agent_execution_without_pid",
                "device_livre_desta_execucao": (
                    estado_agent.get("execution_status") == "idle"
                    or active_execution_id is not None
                ),
            }

        try:

            # ------------------------------------------------
            # CONSULTA O PID NA PRÓPRIA MÁQUINA DO AGENT
            # ------------------------------------------------
            #
            # O endpoint /execution/process/{pid} apenas
            # verifica a existência do processo.
            #
            # Ele NÃO encerra nem modifica o processo.
            # ------------------------------------------------

            process_response = agent_get(
                (
                    f"https://{agent_host}:"
                    f"{agent_port}/execution/process/"
                    f"{execution_pid}"
                ),
                fingerprint=agent_tls_cert_sha256,
                headers={
                    "Authorization": (
                        f"Bearer {agent_token}"
                    )
                },
                timeout=5,
            )

            # Se o Agent não conseguiu responder corretamente,
            # não alteramos o status da Execution.
            if process_response.status_code != 200:

                return {
                    "status": "waiting",
                    "reason": "process_check_http_error",
                }

            try:

                process_state = process_response.json()

            except ValueError:

                return {
                    "status": "waiting",
                    "reason": "process_check_invalid_json",
                }

        except requests.RequestException:

            # Falha de rede não prova que o processo morreu.
            return {
                "status": "waiting",
                "reason": "process_check_unreachable",
            }

        except Exception:

            # Qualquer falha inesperada durante a consulta
            # também mantém a Execution intacta.
            return {
                "status": "waiting",
                "reason": "process_check_unavailable",
            }

        processo_existe = process_state.get(
            "exists"
        )

        # ====================================================
        # PID AINDA EXISTE
        # ====================================================
        #
        # Mesmo que o Agent já esteja apontando para outra
        # execution_id, não vamos finalizar automaticamente
        # uma Execution cujo PID ainda está presente.
        # ====================================================

        if processo_existe is True:

            return {
                "status": "waiting",
                "reason": "different_agent_execution_process_exists",
            }

        # ====================================================
        # AGENT NÃO CONSEGUIU DETERMINAR
        # ====================================================
        #
        # exists=None significa que o próprio Agent não teve
        # evidência suficiente para dizer se o PID existe.
        #
        # Portanto, também não alteramos o banco.
        # ====================================================

        if processo_existe is not False:

            return {
                "status": "waiting",
                "reason": "process_existence_unknown",
            }

        # ====================================================
        # PROCESSO NÃO EXISTE MAIS
        # ====================================================
        #
        # Agora temos as duas evidências:
        #
        # 1. o Agent já não reconhece esta execution_id como
        #    sua execução atual/última;
        #
        # 2. o PID registrado pelo Control Room não existe
        #    mais na máquina do Agent.
        #
        # Não sabemos se o Robot terminou com success, error
        # ou stopped. Portanto o estado correto é "unknown".
        # ====================================================

        db = SessionLocal()

        try:

            # ------------------------------------------------
            # ATUALIZAÇÃO CONDICIONAL
            # ------------------------------------------------
            #
            # Revalidamos que a Execution continua "running".
            #
            # Isso evita sobrescrever um callback final que
            # possa ter chegado enquanto consultávamos o Agent.
            # ------------------------------------------------

            execucao = (
                db.query(Execution)
                .filter(
                    Execution.id == execution_id,
                    Execution.agent_id == agent_id,
                    Execution.status == "running",
                )
                .first()
            )

            if not execucao:

                return {
                    "status": "ignored",
                    "reason": "execution_already_finalized",
                }

            execucao.status = "unknown"
            execucao.finished_at = local_now_naive()
            execucao.error_message = (
                "Estado final desconhecido. "
                "O processo não está mais presente no Agent."
            )

            db.commit()

        except Exception:

            db.rollback()
            raise

        finally:

            db.close()

        registrar_reconciliacao_unknown(
            execution_id=execution_id,
            agent_id=agent_id,
            pid=execution_pid,
        )

        return {
            "status": "reconciled",
            "execution_id": execution_id,
            "execution_status": "unknown",
            "reason": "process_no_longer_exists",
        }

    # Ainda está realmente rodando.
    if agent_execution_status == "running":
        if execution_pid is None:
            _registrar_pid_recuperado(execution_id, last_execution.get("pid"))

        return {
            "status": "running",
            "reason": "agent_confirms_running",
        }

    # Só aceitamos estados terminais conhecidos.
    if agent_execution_status not in {
        "success",
        "error",
        "stopped",
    }:

        return {
            "status": "waiting",
            "reason": "agent_result_not_terminal",
        }

    # ========================================================
    # 5. FINALIZA DE FORMA CONDICIONAL
    # ========================================================
    #
    # Reabrimos uma sessão e verificamos novamente status
    # "running".
    #
    # Isso evita sobrescrever um callback que tenha chegado
    # enquanto consultávamos o Agent.
    # ========================================================

    db = SessionLocal()

    try:

        execucao = (
            db.query(Execution)
            .filter(
                Execution.id == execution_id,
                Execution.agent_id == agent_id,
                Execution.status == "running",
            )
            .first()
        )

        if not execucao:

            return {
                "status": "ignored",
                "reason": "execution_already_finalized",
            }

        finished_at = last_execution.get(
            "finished_at"
        )

        finished_at_db = local_now_naive()

        if finished_at:

            try:

                finished_at_db = bound_reported_end(
                    datetime.fromisoformat(finished_at),
                    execucao.started_at,
                    finished_at_db,
                )

            except (TypeError, ValueError):
                pass

        execucao.status = agent_execution_status
        execucao.finished_at = finished_at_db

        # Em sucesso não deixamos mensagem de erro residual.
        if agent_execution_status == "success":

            execucao.error_message = None

        else:

            execucao.error_message = (
                last_execution.get("message")
                or (
                    "Resultado final recuperado "
                    "diretamente do Agent."
                )
            )

        db.commit()

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()

    registrar_reconciliacao_estado_agent(
        execution_id=execution_id,
        agent_id=agent_id,
        status_after=agent_execution_status,
    )

    return {
        "status": "reconciled",
        "execution_id": execution_id,
        "execution_status": agent_execution_status,
    }


def encerrar_execucao_nao_rastreada(
    execution_id: int,
):
    """
    Chamada quando o operador pede STOP e o Agent responde que
    não acompanha mais esta Execution (por exemplo, depois de
    reiniciar o serviço do Cheetah).

    Primeiro aplica a reconciliação normal: resultado final do
    Agent ou consulta do PID. Somente quando o Agent confirma
    que não está executando esta Execution e o Control Room não
    tem PID para procurar, a Execution vira "unknown" para não
    permanecer "running" indefinidamente.

    Nunca marca "unknown" enquanto o PID ainda existir ou quando
    o Agent não conseguir confirmar o estado do processo.
    """

    resultado = reconciliar_execucao_running(
        execution_id=execution_id
    )

    if resultado.get("reason") != "different_agent_execution_without_pid":

        return resultado

    return _finalizar_sem_rastreio(execution_id)


def _finalizar_sem_rastreio(execution_id: int):
    """Marca "unknown" a execução que o Device não conhece e sem PID."""

    db = SessionLocal()

    try:

        execucao = (
            db.query(Execution)
            .filter(
                Execution.id == execution_id,
                Execution.status == "running",
                Execution.pid.is_(None),
            )
            .first()
        )

        if not execucao:

            return {
                "status": "ignored",
                "reason": "execution_already_finalized",
            }

        agent_id = execucao.agent_id
        execucao.status = "unknown"
        execucao.finished_at = local_now_naive()
        execucao.error_message = (
            "Estado final desconhecido. "
            "O Agent não acompanha mais esta execução "
            "e não havia PID registrado para verificar o processo."
        )
        db.commit()

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()

    registrar_reconciliacao_unknown(
        execution_id=execution_id,
        agent_id=agent_id,
        pid=None,
    )

    return {
        "status": "reconciled",
        "execution_id": execution_id,
        "execution_status": "unknown",
        "reason": "agent_not_tracking_without_pid",
    }
