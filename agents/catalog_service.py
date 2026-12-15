# ============================================================
# SERVICE - CATÁLOGO DE AGENTS
# ============================================================
#
# Regras de negócio relacionadas a:
#
# - listagem;
# - consulta;
# - criação;
# - exclusão lógica.
#
# Comunicação HTTP com o Agent não pertence a este módulo.
# ============================================================

import logging
import secrets

from sqlalchemy import text
from sqlalchemy.orm import Session

from schemas.agents import AgentCreateRequest

from agents.workload import aceita_robo
from models import Execution, Schedule

from agents.repository import (
    atualizar_ambiente_agent,
    atualizar_disponibilidade_agent,
    atualizar_display_agent,

    # Atualiza a identidade Windows configurada para
    # execução de automações Desktop.
    atualizar_usuario_execucao_agent,

    buscar_agent_por_id,
    buscar_agent_por_id_para_atualizacao,
    criar_agent,
    desativar_agent,
    listar_agents_ativos,
    listar_agents_pendentes,
    listar_agents_para_execucao,
)

from agents.serializers import (
    serializar_agent_consulta,
    serializar_agent_criado,
    serializar_agent_execucao,
    serializar_agent_lista,
    serializar_agent_provisionamento,
)
# ============================================================
# SEGURANÇA DO TOKEN DO AGENT
# ============================================================
#
# O token é gerado em plaintext somente em memória.
# Antes da persistência, produzimos:
#
# - hash: utilizado para autenticação/lookup;
# - ciphertext: utilizado quando o Control Room precisa
#   recuperar o token original.
#
# O plaintext não será persistido em novos Agents.
# ============================================================

from agents.token_security import (
    AgentTokenSecurityError,
    proteger_agent_token,
)
from core.timezone import local_now_naive
from agents.enrollment_service import (
    invalidate_enrollment_grants,
    latest_enrollment_grant,
)

logger = logging.getLogger("control_room")


def listar_agents_service(db: Session):
    """
    Lista todos os Agents ativos para gerenciamento.
    """

    agents = listar_agents_ativos(db)

    return {
        "status": "success",
        "total": len(agents),
        "agents": [
            serializar_agent_lista(agent)
            for agent in agents
        ],
    }


def listar_agents_provisioning_service(db: Session):
    """Lista somente identidades que ainda não enviaram heartbeat."""

    agents = listar_agents_pendentes(db)
    provisionings = [
        serializar_agent_provisionamento(
            agent,
            latest_enrollment_grant(agent.agent_id, db),
        )
        for agent in agents
    ]
    return {
        "status": "success",
        "total": len(provisionings),
        "provisionings": provisionings,
    }


def listar_agents_disponiveis_execucao_service(
    db: Session,
):
    """
    Lista Agents ativos que podem aparecer na seleção
    de uma execução manual.
    """

    agents = listar_agents_para_execucao(db)

    return {
        "status": "success",
        "total": len(agents),
        "agents": [
            serializar_agent_execucao(agent)
            for agent in agents
        ],
    }


def consultar_agent_service(
    agent_id: str,
    db: Session,
):
    """
    Consulta um Agent específico.
    """

    agent = buscar_agent_por_id(
        db,
        agent_id,
    )

    if not agent:
        return {
            "status": "error",
            "message": "Agent não encontrado",
            "agent_id": agent_id,
        }

    return {
        "status": "success",
        "agent": serializar_agent_consulta(agent),
    }


def criar_agent_service(
    request: AgentCreateRequest,
    db: Session,
):
    """
    Cria o cadastro inicial de um Agent.

    Gera:
    - agent_id;
    - agent_token.

    O token permanece armazenado no Control Room e não é
    devolvido neste endpoint.
    """

    try:
        agent_id = (
            f"AGENT-{secrets.token_hex(4).upper()}"
        )

        # ====================================================
        # CREDENCIAL DO AGENT
        # ====================================================
        #
        # O token original nasce somente em memória.
        #
        # proteger_agent_token() devolve:
        #
        # 1. hash determinístico para autenticação;
        # 2. ciphertext Fernet recuperável pelo Control Room.
        #
        # O plaintext NÃO será enviado ao repository.
        # ====================================================

        agent_token = secrets.token_urlsafe(32)

        (
            agent_token_hash,
            agent_token_encrypted,
        ) = proteger_agent_token(
            agent_token
        )

        agent = criar_agent(
            db,
            agent_id=agent_id,
            agent_token_hash=agent_token_hash,
            agent_token_encrypted=agent_token_encrypted,

            # Ambiente escolhido administrativamente durante
            # a criação do Agent no Control Room.
            environment=request.environment,

            port=request.port,
            rpa_directory=request.rpa_directory,

            # Identidade Windows configurada para execução
            # de automações Desktop neste Agent.
            #
            # Pode permanecer None para preservar Agents
            # criados antes desta funcionalidade.
            execution_username=request.execution_username,
            execution_domain=request.execution_domain,
        )

        db.commit()
        db.refresh(agent)

        logger.info(
            "Device criado no Lion",
            extra={
                "event": "agent_created",
                "agent_id": agent.agent_id,
                "agent_port": agent.port,
            },
        )

        return {
            "status": "success",
            "message": "Agent criado com sucesso.",
            "agent": serializar_agent_criado(agent),
        }

    except AgentTokenSecurityError as error:

        db.rollback()

        logger.exception(
            "Configuração de segurança impediu a criação do Device",
            extra={
                "event": "agent_creation_security_configuration_missing",
                "agent_port": request.port,
                "error_type": type(error).__name__,
                "error_message": str(error),
            },
        )

        return {
            "status": "error",
            "error_code": "agent_token_key_unavailable",
            "message": (
                "O dispositivo não pôde ser criado porque a chave de proteção "
                "dos tokens dos Agents não está configurada no Control Room. "
                "Solicite ao administrador que configure SAVANNAZ_AGENT_TOKEN_KEY "
                "e reinicie o serviço antes de tentar novamente."
            ),
        }

    except Exception as error:

        db.rollback()

        logger.exception(
            "Erro ao criar Device no Lion",
            extra={
                "event": "agent_creation_failed",
                "agent_port": request.port,
                "error_type": type(error).__name__,
                "error_message": str(error),
            },
        )

        # O detalhe técnico já foi registrado pelo logger acima.
        # A API retorna somente uma mensagem controlada para não
        # expor informações internas do Control Room.
        return {
            "status": "error",
            "error_code": "agent_creation_failed",
            "message": "Não foi possível criar o Agent.",
        }


def excluir_agent_service(
    agent_id: str,
    db: Session,
):
    """
    Executa exclusão lógica de um Agent.

    O registro permanece no banco para preservar histórico
    de execuções relacionadas ao Agent.
    """

    try:
        agent = buscar_agent_por_id(
            db,
            agent_id,
        )

        if not agent:

            logger.warning(
                "Tentativa de excluir Device inexistente",
                extra={
                    "event": "agent_delete_not_found",
                    "agent_id": agent_id,
                },
            )

            return {
                "status": "error",
                "message": "Agent não encontrado",
                "agent_id": agent_id,
            }

        agent_name = agent.name
        agent_host = agent.host
        agent_port = agent.port

        desativar_agent(agent)
        invalidate_enrollment_grants(agent_id, db)

        db.commit()

        logger.info(
            "Device removido do Lion",
            extra={
                "event": "agent_deleted",
                "agent_id": agent_id,
                "agent_name": agent_name,
                "agent_host": agent_host,
                "agent_port": agent_port,
            },
        )

        return {
            "status": "success",
            "message": "Agent removido do Control Room",
            "agent_id": agent_id,
        }

    except Exception as error:

        db.rollback()

        logger.exception(
            "Erro ao excluir Device do Lion",
            extra={
                "event": "agent_delete_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
                "error_message": str(error),
            },
        )

        # O erro técnico permanece disponível somente nos logs.
        return {
            "status": "error",
            "message": "Não foi possível remover o Agent",
            "agent_id": agent_id,
        }


def cancelar_provisionamento_agent_service(
    agent_id: str,
    db: Session,
):
    """Cancela somente uma identidade que ainda não entrou em operação."""

    try:
        agent = buscar_agent_por_id_para_atualizacao(db, agent_id)
        if not agent or agent.is_active != 1:
            db.rollback()
            return {
                "status": "error",
                "error_code": "agent_provisioning_not_found",
                "message": "Provisionamento não encontrado.",
                "agent_id": agent_id,
            }

        # A decisão ocorre depois do SELECT FOR UPDATE. Um heartbeat já
        # confirmado transforma a identidade em Device operacional e impede
        # que uma tela desatualizada a cancele como se ainda fosse pendente.
        if agent.last_heartbeat is not None:
            db.rollback()
            return {
                "status": "error",
                "error_code": "agent_already_connected",
                "message": "O dispositivo já está conectado e não pode mais ser cancelado como provisionamento.",
                "agent_id": agent_id,
            }

        desativar_agent(agent)
        invalidate_enrollment_grants(agent_id, db)
        db.commit()
        logger.info(
            "Provisionamento de Device cancelado",
            extra={"event": "agent_provisioning_cancelled", "agent_id": agent_id},
        )
        return {
            "status": "success",
            "message": "Provisionamento cancelado com segurança.",
            "agent_id": agent_id,
        }
    except Exception as error:
        db.rollback()
        logger.exception(
            "Erro ao cancelar provisionamento de Device",
            extra={
                "event": "agent_provisioning_cancel_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
            },
        )
        return {
            "status": "error",
            "error_code": "agent_provisioning_cancel_failed",
            "message": "Não foi possível cancelar o provisionamento.",
            "agent_id": agent_id,
        }


# ============================================================
# ALTERAR AMBIENTE DO AGENT
# ============================================================

def alterar_ambiente_agent_service(
    agent_id: str,
    environment: str,
    db: Session,
):
    """
    Altera administrativamente o ambiente operacional
    de um Agent existente.

    Nesta etapa a alteração é apenas classificatória.

    Ainda NÃO:
    - bloqueia execuções;
    - altera Scheduler;
    - altera Robots;
    - altera configuração instalada no Agent.
    """

    try:

        agent = buscar_agent_por_id(
            db,
            agent_id,
        )

        if not agent or agent.is_active != 1:

            return {
                "status": "error",
                "message": "Agent não encontrado.",
                "agent_id": agent_id,
            }

        atualizar_ambiente_agent(
            agent,
            environment=environment,
        )

        db.commit()
        db.refresh(agent)

        logger.info(
            "Ambiente do Device alterado",
            extra={
                "event": "agent_environment_updated",
                "agent_id": agent.agent_id,
                "agent_environment": agent.environment,
            },
        )

        return {
            "status": "success",
            "message": "Ambiente do Agent alterado com sucesso.",
            "agent": serializar_agent_consulta(agent),
        }

    except Exception as error:

        db.rollback()

        logger.exception(
            "Erro ao alterar ambiente do Device",
            extra={
                "event": "agent_environment_update_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
            },
        )

        return {
            "status": "error",
            "message": (
                "Não foi possível alterar o ambiente do Agent."
            ),
            "agent_id": agent_id,
        }


# ============================================================
# ALTERAR DISPLAY DO AGENT
# ============================================================

def alterar_display_agent_service(
    agent_id: str,
    width: int,
    height: int,
    scale: int,
    db: Session,
):
    """
    Persiste a configuração de display desejada para o Agent.

    Nesta camada não alteramos fisicamente a resolução do Windows.
    Essa responsabilidade pertence ao RPA-Agent.
    """

    try:

        agent = buscar_agent_por_id(
            db,
            agent_id,
        )

        if not agent or agent.is_active != 1:

            return {
                "status": "error",
                "message": "Agent não encontrado.",
                "agent_id": agent_id,
            }

        atualizar_display_agent(
            agent,
            width=width,
            height=height,
            scale=scale,
        )

        db.commit()
        db.refresh(agent)

        logger.info(
            "Configuração de display do Device alterada",
            extra={
                "event": "agent_display_updated",
                "agent_id": agent.agent_id,
                "display_width": agent.display_width,
                "display_height": agent.display_height,
                "display_scale": agent.display_scale,
            },
        )

        return {
            "status": "success",
            "message": (
                "Configuração de display do Agent "
                "alterada com sucesso."
            ),
            "agent": serializar_agent_consulta(agent),
        }

    except Exception as error:

        db.rollback()

        logger.exception(
            "Erro ao alterar configuração de display do Device",
            extra={
                "event": "agent_display_update_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
            },
        )

        return {
            "status": "error",
            "message": (
                "Não foi possível alterar a configuração "
                "de display do Agent."
            ),
            "agent_id": agent_id,
        }


# ============================================================
# ALTERAR USUÁRIO WINDOWS DE EXECUÇÃO
# ============================================================

def alterar_usuario_execucao_agent_service(
    agent_id: str,
    execution_username: str,
    execution_domain: str,
    db: Session,
):
    """
    Configura a identidade Windows utilizada para executar
    automações Desktop em determinado Agent.

    Parameters
    ----------
    agent_id:
        Identificador do Agent que será configurado.

    execution_username:
        Nome da conta Windows utilizada para execução.

    execution_domain:
        Domínio Windows ou nome da máquina associado à conta.

    db:
        Sessão SQLAlchemy fornecida pela camada HTTP.

    IMPORTANTE
    ----------
    A senha NÃO pertence a esta configuração.

    Usuário e domínio identificam a conta.
    A credencial de autenticação será tratada posteriormente
    através do Vault.
    """

    try:

        agent = buscar_agent_por_id(
            db,
            agent_id,
        )

        # ----------------------------------------------------
        # VALIDA AGENT
        # ----------------------------------------------------

        if not agent or agent.is_active != 1:

            return {
                "status": "error",
                "message": "Agent não encontrado.",
                "agent_id": agent_id,
            }

        # ----------------------------------------------------
        # NORMALIZA A IDENTIDADE WINDOWS
        # ----------------------------------------------------
        #
        # Remove espaços acidentais nas extremidades.
        #
        # Não alteramos maiúsculas/minúsculas porque queremos
        # preservar a forma administrativa informada pelo
        # usuário no Control Room.
        # ----------------------------------------------------

        username_normalizado = execution_username.strip()
        domain_normalizado = execution_domain.strip()

        if not username_normalizado:

            return {
                "status": "error",
                "message": (
                    "Usuário Windows de execução não pode "
                    "ser vazio."
                ),
                "agent_id": agent_id,
            }

        if not domain_normalizado:

            return {
                "status": "error",
                "message": (
                    "Domínio Windows de execução não pode "
                    "ser vazio."
                ),
                "agent_id": agent_id,
            }

        # ----------------------------------------------------
        # PERSISTE CONFIGURAÇÃO
        # ----------------------------------------------------

        atualizar_usuario_execucao_agent(
            agent,
            execution_username=username_normalizado,
            execution_domain=domain_normalizado,
        )

        db.commit()
        db.refresh(agent)

        logger.info(
            "Usuário Windows de execução do Device alterado",
            extra={
                "event": "agent_execution_user_updated",
                "agent_id": agent.agent_id,
                "execution_username": agent.execution_username,
                "execution_domain": agent.execution_domain,
            },
        )

        return {
            "status": "success",
            "message": (
                "Usuário Windows de execução configurado "
                "com sucesso."
            ),
            "agent": serializar_agent_consulta(agent),
        }

    except Exception as error:

        db.rollback()

        logger.exception(
            "Erro ao alterar usuário Windows de execução do Device",
            extra={
                "event": "agent_execution_user_update_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
            },
        )

        return {
            "status": "error",
            "message": (
                "Não foi possível alterar o usuário Windows "
                "de execução do Agent."
            ),
            "agent_id": agent_id,
        }


WORKLOAD_ROLE_LABELS = {
    "rpa": "RPA",
    "ai": "IA",
    "rpa_ai": "RPA e IA",
}


def alterar_funcao_agent_service(
    agent_id: str,
    workload_role: str,
    db: Session,
):
    """Troca a Função do Device (RPA, IA ou RPA e IA).

    Usa a mesma trava das reservas. Tirar RPA de um Device só é permitido
    quando ele não tem robô na fila nem em execução e nenhum agendamento
    ativo aponta para ele; assim nenhuma execução fica presa sem aviso.
    """

    try:
        agent = buscar_agent_por_id(db, agent_id)
        if not agent or agent.is_active != 1:
            return {
                "status": "error",
                "message": "Agent não encontrado.",
                "agent_id": agent_id,
            }

        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:agent_id))"),
            {"agent_id": agent_id},
        )
        db.refresh(agent)

        funcao_anterior = agent.workload_role

        if funcao_anterior == workload_role:
            db.rollback()
            return {
                "status": "success",
                "message": "A Função do Device já estava definida.",
                "agent": serializar_agent_consulta(agent),
            }

        if aceita_robo(funcao_anterior) and not aceita_robo(workload_role):
            execucoes_abertas = (
                db.query(Execution.id)
                .filter(
                    Execution.agent_id == agent_id,
                    Execution.status.in_(("queued", "running")),
                )
                .count()
            )
            if execucoes_abertas:
                db.rollback()
                return {
                    "status": "error",
                    "message": (
                        "Este Device tem robô na fila ou em execução. "
                        "Aguarde terminar ou cancele antes de mudar a Função para IA."
                    ),
                    "agent_id": agent_id,
                }

            agendamentos_ativos = (
                db.query(Schedule.id)
                .filter(
                    Schedule.agent_id == agent_id,
                    Schedule.ativo == 1,
                )
                .count()
            )
            if agendamentos_ativos:
                db.rollback()
                return {
                    "status": "error",
                    "message": (
                        f"{agendamentos_ativos} agendamento(s) ativo(s) usam este Device. "
                        "Mude o Device desses agendamentos ou desative-os antes de "
                        "mudar a Função para IA."
                    ),
                    "agent_id": agent_id,
                }

        agent.workload_role = workload_role
        db.commit()
        db.refresh(agent)

        logger.info(
            "Função do Device alterada",
            extra={
                "event": "agent.workload_role.updated",
                "agent_id": agent.agent_id,
                "previous_role": funcao_anterior,
                "workload_role": agent.workload_role,
                "status": "success",
            },
        )

        return {
            "status": "success",
            "message": (
                f"Função do Device alterada para {WORKLOAD_ROLE_LABELS[workload_role]}."
            ),
            "agent": serializar_agent_consulta(agent),
        }

    except Exception as error:
        db.rollback()
        logger.exception(
            "Erro ao alterar a Função do Device",
            extra={
                "event": "agent.workload_role.update_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
                "status": "error",
            },
        )
        return {
            "status": "error",
            "message": "Não foi possível alterar a Função do Device.",
            "agent_id": agent_id,
        }


AI_RUN_MODE_LABELS = {
    "sem_tela": "sem tela",
    "sessao_aberta": "sessão aberta",
}


def alterar_ia_agent_service(
    agent_id: str,
    ai_run_mode: str,
    ai_max_concurrent: int,
    db: Session,
):
    """Define como o Device de IA roda as fontes e quantas ao mesmo tempo.

    Usa a mesma trava das reservas. Pode ser salvo em qualquer Função,
    para o Device já estar configurado quando virar IA. Perguntas em
    andamento não são interrompidas: o novo limite vale para as
    próximas, e o Cheetah o recebe no próximo heartbeat.
    """

    try:
        agent = buscar_agent_por_id(db, agent_id)
        if not agent or agent.is_active != 1:
            return {
                "status": "error",
                "message": "Agent não encontrado.",
                "agent_id": agent_id,
            }

        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:agent_id))"),
            {"agent_id": agent_id},
        )
        db.refresh(agent)

        modo_anterior = agent.ai_run_mode
        limite_anterior = agent.ai_max_concurrent

        if modo_anterior == ai_run_mode and limite_anterior == ai_max_concurrent:
            db.rollback()
            return {
                "status": "success",
                "message": "As configurações de IA do Device já estavam definidas.",
                "agent": serializar_agent_consulta(agent),
            }

        agent.ai_run_mode = ai_run_mode
        agent.ai_max_concurrent = ai_max_concurrent
        db.commit()
        db.refresh(agent)

        logger.info(
            "Configurações de IA do Device alteradas",
            extra={
                "event": "agent.ai_settings.updated",
                "agent_id": agent.agent_id,
                "previous_run_mode": modo_anterior,
                "ai_run_mode": agent.ai_run_mode,
                "previous_max_concurrent": limite_anterior,
                "ai_max_concurrent": agent.ai_max_concurrent,
                "status": "success",
            },
        )

        return {
            "status": "success",
            "message": (
                f"IA do Device: modo {AI_RUN_MODE_LABELS[ai_run_mode]}, "
                f"{ai_max_concurrent} pergunta(s) ao mesmo tempo."
            ),
            "agent": serializar_agent_consulta(agent),
        }

    except Exception as error:
        db.rollback()
        logger.exception(
            "Erro ao alterar as configurações de IA do Device",
            extra={
                "event": "agent.ai_settings.update_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
                "status": "error",
            },
        )
        return {
            "status": "error",
            "message": "Não foi possível alterar as configurações de IA do Device.",
            "agent_id": agent_id,
        }


def alterar_disponibilidade_agent_service(
    agent_id: str,
    accepting_work: bool,
    reason: str | None,
    db: Session,
):
    """Pausa ou retoma novas reservas sem interromper execuções em andamento."""

    try:
        agent = buscar_agent_por_id(db, agent_id)
        if not agent or agent.is_active != 1:
            return {
                "status": "error",
                "message": "Agent não encontrado.",
                "agent_id": agent_id,
            }

        # Usa a mesma trava das reservas de execução. Após esta mutação, uma
        # reserva nova não consegue atravessar usando um estado obsoleto.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:agent_id))"),
            {"agent_id": agent_id},
        )
        db.refresh(agent)

        atualizar_disponibilidade_agent(
            agent,
            accepting_work=accepting_work,
            maintenance_reason=reason,
            updated_at=local_now_naive(),
        )
        db.commit()
        db.refresh(agent)

        logger.info(
            "Disponibilidade operacional do Device alterada",
            extra={
                "event": "agent_operational_availability_updated",
                "agent_id": agent.agent_id,
                "accepting_work": agent.accepting_work,
                "status": "success",
            },
        )

        return {
            "status": "success",
            "message": (
                "Device liberado para novas execuções."
                if accepting_work
                else "Device colocado em manutenção."
            ),
            "agent": serializar_agent_consulta(agent),
        }

    except Exception as error:
        db.rollback()
        logger.exception(
            "Erro ao alterar disponibilidade operacional do Device",
            extra={
                "event": "agent_operational_availability_update_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
                "status": "error",
            },
        )
        return {
            "status": "error",
            "message": "Não foi possível alterar a disponibilidade do Device.",
            "agent_id": agent_id,
        }
