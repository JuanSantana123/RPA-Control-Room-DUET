# ============================================================
# SERIALIZERS - AGENTS
# ============================================================
#
# Centraliza a transformação das entidades SQLAlchemy em
# estruturas que podem ser retornadas pela API.
#
# Nenhum serializer expõe agent_token.
# ============================================================

from core.agent_health import describe_agent_health
from core.timezone import local_now_naive
from agents.workload import (
    DEFAULT_AI_MAX_CONCURRENT,
    DEFAULT_AI_RUN_MODE,
    DEFAULT_WORKLOAD_ROLE,
)


def _normalizar_resolucoes(display_supported):
    """Mantém apenas modos de vídeo válidos recebidos de telemetria externa."""

    if not isinstance(display_supported, list):
        return []

    resolucoes = []

    for display_mode in display_supported:
        if not isinstance(display_mode, dict):
            continue

        width = display_mode.get("width")
        height = display_mode.get("height")

        if (
            isinstance(width, int)
            and not isinstance(width, bool)
            and width > 0
            and isinstance(height, int)
            and not isinstance(height, bool)
            and height > 0
        ):
            resolucoes.append({"width": width, "height": height})

    return resolucoes


def serializar_agent_lista(agent):
    """
    Serializa um Agent para a tela administrativa.
    """

    health_state, heartbeat_age_seconds = describe_agent_health(
        agent.status,
        agent.last_heartbeat,
    )

    return {
        "agent_id": agent.agent_id,
        "name": agent.name,
        "environment": agent.environment,
        "host": agent.host,
        "port": agent.port,
        "rpa_directory": agent.rpa_directory,
        "status": agent.status,
        "accepting_work": agent.accepting_work,
        "maintenance_reason": agent.maintenance_reason,
        "workload_role": agent.workload_role or DEFAULT_WORKLOAD_ROLE,
        "ai_run_mode": agent.ai_run_mode or DEFAULT_AI_RUN_MODE,
        "ai_max_concurrent": agent.ai_max_concurrent or DEFAULT_AI_MAX_CONCURRENT,
        "availability_updated_at": (
            agent.availability_updated_at.isoformat()
            if agent.availability_updated_at
            else None
        ),
        "last_heartbeat": (
            agent.last_heartbeat.isoformat()
            if agent.last_heartbeat
            else None
        ),
        "heartbeat_age_seconds": heartbeat_age_seconds,
        "health_state": health_state,
        # Identidade Windows configurada para execução Desktop.
        #
        # Estes campos não contêm senha.
        "session_status": agent.session_status,

        # Usuário atualmente detectado na sessão Windows.
        # Este campo é telemetria enviada pelo Agent.
        "username": agent.username,

        # Identidade Windows configurada administrativamente
        # para executar automações Desktop neste Agent.
        "execution_username": agent.execution_username,
        "execution_domain": agent.execution_domain,
        # Referência da Credencial de Dispositivo Windows associada.
        # Somente o ID: nenhum campo do Vault é carregado aqui.
        "execution_credential_id": agent.execution_credential_id,
        # Configuração desejada de display.
        "display_width": agent.display_width,
        "display_height": agent.display_height,
        "display_scale": agent.display_scale,
        # Último estado real informado pelo RPA-Agent.
        "display_current": (
            {
                "width": agent.display_current_width,
                "height": agent.display_current_height,
            }
            if (
                agent.display_current_width is not None
                and agent.display_current_height is not None
            )
            else None
        ),

        # Resoluções que a própria máquina informou suportar.
        "display_supported": _normalizar_resolucoes(agent.display_supported),
    }


def serializar_agent_execucao(agent):
    """
    Serializa um Agent para seleção durante execução manual.

    O agent_token deliberadamente não faz parte da resposta.
    """

    return {
        "agent_id": agent.agent_id,
        "name": agent.name,
        "environment": agent.environment,
        "host": agent.host,
        "port": agent.port,
        "status": agent.status,
        "accepting_work": agent.accepting_work,
        "maintenance_reason": agent.maintenance_reason,
        "workload_role": agent.workload_role or DEFAULT_WORKLOAD_ROLE,
        "ai_run_mode": agent.ai_run_mode or DEFAULT_AI_RUN_MODE,
        "ai_max_concurrent": agent.ai_max_concurrent or DEFAULT_AI_MAX_CONCURRENT,
        "session_status": agent.session_status,

        # Usuário atualmente detectado na sessão Windows.
        "username": agent.username,

        # Usuário que DEVE executar as automações Desktop.
        "execution_username": agent.execution_username,
        "execution_domain": agent.execution_domain,
    }


def serializar_agent_consulta(agent):
    """
    Serializa os dados retornados pela consulta individual.
    """

    health_state, heartbeat_age_seconds = describe_agent_health(
        agent.status,
        agent.last_heartbeat,
    )

    return {
        "agent_id": agent.agent_id,
        "name": agent.name,
        "environment": agent.environment,
        "host": agent.host,
        "port": agent.port,
        "rpa_directory": agent.rpa_directory,
        "status": agent.status,
        "accepting_work": agent.accepting_work,
        "maintenance_reason": agent.maintenance_reason,
        "workload_role": agent.workload_role or DEFAULT_WORKLOAD_ROLE,
        "ai_run_mode": agent.ai_run_mode or DEFAULT_AI_RUN_MODE,
        "ai_max_concurrent": agent.ai_max_concurrent or DEFAULT_AI_MAX_CONCURRENT,
        "availability_updated_at": (
            agent.availability_updated_at.isoformat()
            if agent.availability_updated_at
            else None
        ),
        "last_heartbeat": (
            agent.last_heartbeat.isoformat()
            if agent.last_heartbeat
            else None
        ),
        "heartbeat_age_seconds": heartbeat_age_seconds,
        "health_state": health_state,
        "session_status": agent.session_status,
        "username": agent.username,

        # Identidade Windows configurada administrativamente
        # para executar automações Desktop neste Agent.
        #
        # Estes campos representam a conta que DEVE executar
        # os Robots, e não o usuário atualmente detectado
        # pela telemetria da sessão Windows.
        "execution_username": agent.execution_username,
        "execution_domain": agent.execution_domain,

        # Configuração desejada de display.
        "display_width": agent.display_width,
        "display_height": agent.display_height,
        "display_scale": agent.display_scale,
        # Último estado real informado pelo RPA-Agent.
        "display_current": (
            {
                "width": agent.display_current_width,
                "height": agent.display_current_height,
            }
            if (
                agent.display_current_width is not None
                and agent.display_current_height is not None
            )
            else None
        ),

        # Resoluções suportadas reportadas pela própria máquina.
        "display_supported": _normalizar_resolucoes(agent.display_supported),
    }


def serializar_agent_criado(agent):
    """
    Serializa o retorno da criação inicial do Agent.
    """

    return {
        "agent_id": agent.agent_id,
        "name": agent.name,
        "environment": agent.environment,
        "port": agent.port,
        "rpa_directory": agent.rpa_directory,

        # Identidade Windows configurada para execução Desktop.
        "execution_username": agent.execution_username,
        "execution_domain": agent.execution_domain,

        "status": agent.status,
    }


def serializar_agent_provisionamento(agent, latest_grant=None, *, now=None):
    """Serializa uma pendência sem expor convite, hash ou token do Device."""

    current_time = now or local_now_naive()
    expired = bool(
        latest_grant
        and latest_grant.consumed_at is None
        and latest_grant.expires_at <= current_time
    )
    return {
        "agent_id": agent.agent_id,
        "name": agent.name or agent.agent_id,
        "environment": agent.environment,
        "status": "expired" if expired else "waiting",
        "created_at": (
            latest_grant.created_at.isoformat()
            if latest_grant and latest_grant.created_at
            else None
        ),
        "expires_at": (
            latest_grant.expires_at.isoformat()
            if latest_grant and latest_grant.expires_at
            else None
        ),
    }

