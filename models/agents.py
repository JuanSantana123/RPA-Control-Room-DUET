"""Modelos SQLAlchemy: Devices (Agents) e convites de enrollment."""

# Importa os tipos de coluna e recursos necessários
# para definir as tabelas do banco de dados.
from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    Date,
    Numeric,
    Text,
    Boolean,
    Index,
    UniqueConstraint,
    CheckConstraint,
    text,
)
# JSONB é utilizado para armazenar estruturas dinâmicas
# específicas do PostgreSQL, como as resoluções suportadas
# reportadas pelo RPA-Agent.
from sqlalchemy.dialects.postgresql import JSONB

# Importa a classe Base usada pelo SQLAlchemy
# para registrar os modelos do banco.
from database import Base

# Importa datetime para registrar a data e hora
# de criação dos usuários.
from datetime import datetime

# ============================================================
# AGENT
# ============================================================

class Agent(Base):

    __tablename__ = "agents"
    __table_args__ = (
        CheckConstraint(
            "(accepting_work AND maintenance_reason IS NULL) OR "
            "(NOT accepting_work AND maintenance_reason IS NOT NULL "
            "AND length(btrim(maintenance_reason)) > 0)",
            name="ck_agents_operational_availability",
        ),
        CheckConstraint(
            "workload_role IN ('rpa', 'ai', 'rpa_ai')",
            name="ck_agents_workload_role",
        ),
        CheckConstraint(
            "ai_run_mode IN ('sem_tela', 'sessao_aberta')",
            name="ck_agents_ai_run_mode",
        ),
        CheckConstraint(
            "ai_max_concurrent BETWEEN 1 AND 32",
            name="ck_agents_ai_max_concurrent",
        ),
    )

    agent_id = Column(
        String,
        primary_key=True,
        index=True
    )


    # ========================================================
    # ========================================================
    # PROTEÇÃO DO TOKEN DO AGENT
    # ========================================================
    #
    # O token original NÃO é persistido no banco.
    #
    # agent_token_hash:
    #     impressão digital SHA-256 utilizada para localizar
    #     e autenticar o Agent sem armazenar plaintext.
    #
    # agent_token_encrypted:
    #     versão recuperável protegida por Fernet, utilizada
    #     somente quando o Control Room precisa enviar a
    #     credencial original ao próprio Agent.
    # ========================================================

    agent_token_hash = Column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
    )

    agent_token_encrypted = Column(
        Text,
        nullable=False,
    )

    name = Column(
        String,
        nullable=False
    )

    host = Column(
        String,
        nullable=True
    )

    port = Column(
        Integer,
        nullable=False
    )

    # Impressão digital SHA-256 do certificado HTTPS do Cheetah, recebida
    # no vínculo do instalador. O Lion só conversa com o Device que
    # apresentar exatamente este certificado.
    tls_cert_sha256 = Column(
        String(64),
        nullable=True,
    )

    rpa_directory = Column(
        String,
        nullable=False
    )

    status = Column(
        String,
        nullable=False,
        default="pending"
    )

    # Controle administrativo independente de conectividade e soft delete.
    # False impede novas reservas, mas não encerra trabalho já em execução.
    accepting_work = Column(
        Boolean,
        nullable=False,
        default=True,
        index=True,
    )

    maintenance_reason = Column(
        String(240),
        nullable=True,
    )

    availability_updated_at = Column(
        DateTime,
        nullable=True,
    )

    # Função operacional: rpa, ai ou rpa_ai (ver agents/workload.py).
    # Independente de conexão, manutenção e exclusão lógica.
    workload_role = Column(
        String(16),
        nullable=False,
        default="rpa",
        server_default="rpa",
        index=True,
    )

    # Como as fontes dos Assistentes rodam neste Device:
    # sem_tela (logon sem área de trabalho a cada pergunta) ou
    # sessao_aberta (sessão Windows aberta da conta de execução).
    ai_run_mode = Column(
        String(16),
        nullable=False,
        default="sem_tela",
        server_default="sem_tela",
    )

    # "Perguntas ao mesmo tempo": fontes que o Device roda juntas (1-32).
    ai_max_concurrent = Column(
        Integer,
        nullable=False,
        default=4,
        server_default="4",
    )

    # ========================================================
    # AMBIENTE OPERACIONAL DO AGENT
    # ========================================================
    #
    # Define em qual ambiente esta máquina pode ser utilizada.
    #
    # Valores atualmente suportados:
    #
    # development:
    #     Desenvolvimento / Homologação.
    #
    # production:
    #     Produção.
    #
    # Nesta primeira etapa o campo é apenas classificatório.
    # As regras que impedirão Robots de Produção de utilizarem
    # Agents de Desenvolvimento serão implementadas depois.
    # ========================================================

    environment = Column(
        String,
        nullable=False,
        default="development",
        index=True
    )

    last_heartbeat = Column(
    DateTime,
    nullable=True
    )
        # Status atual da sessão Windows do Agent.
    #
    # Exemplos:
    # - unknown
    # - ready
    # - error
    session_status = Column(
        String,
        nullable=False,
        default="unknown"
    )

    # Usuário atualmente associado à sessão Windows.
    #
    # Pode ser nulo quando não existe uma sessão
    # Windows identificada.
    username = Column(
    String,
    nullable=True
    )

    # ========================================================
    # USUÁRIO WINDOWS DE EXECUÇÃO
    # ========================================================
    #
    # Define qual conta Windows deve ser utilizada para
    # executar automações Desktop neste Agent.
    #
    # Estes campos representam CONFIGURAÇÃO administrativa.
    #
    # Eles são diferentes de "username", que representa somente
    # o usuário atualmente detectado na sessão Windows através
    # da telemetria enviada pelo RPA-Agent.
    #
    # Exemplo:
    #
    # execution_domain   = "RPA"
    # execution_username = "savannaz_rpa"
    #
    # A senha NÃO é armazenada nestes campos.
    # A credencial de autenticação será tratada separadamente
    # através do Vault do SAVANNAZ.
    #
    # nullable=True é mantido nesta etapa para preservar
    # compatibilidade com Agents já cadastrados antes desta
    # funcionalidade.
    # ========================================================

    execution_username = Column(
        String,
        nullable=True,
    )

    execution_domain = Column(
        String,
        nullable=True,
    )

    # ========================================================
    # CREDENCIAL WINDOWS DE EXECUÇÃO
    # ========================================================
    #
    # Referencia a credencial do Vault utilizada para criar
    # ou desbloquear a sessão Windows deste Agent.
    #
    # IMPORTANTE:
    #
    # - o Agent NÃO armazena senha;
    # - a senha permanece protegida no Vault;
    # - este campo guarda somente o ID da credencial;
    # - execution_username / execution_domain permanecem
    #   temporariamente por compatibilidade com o fluxo atual.
    #
    # ondelete="SET NULL":
    #     se futuramente uma credencial for removida, o Agent
    #     permanece cadastrado, porém sem identidade de execução.
    # ========================================================

    execution_credential_id = Column(
        Integer,
        ForeignKey(
            "vault_credentials.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )
    # ========================================================
    # CONFIGURAÇÃO DE DISPLAY
    # ========================================================
    #
    # Configuração desejada para a sessão Windows deste Agent.
    #
    # O Control Room persiste a configuração.
    # O Agent será responsável por aplicá-la fisicamente
    # antes da execução de um Robot.
    # ========================================================

    display_width = Column(
        Integer,
        nullable=False,
        default=1920,
    )

    display_height = Column(
        Integer,
        nullable=False,
        default=1080,
    )

    display_scale = Column(
        Integer,
        nullable=False,
        default=100,
    )


    # ========================================================
    # TELEMETRIA DE DISPLAY
    # ========================================================
    #
    # Diferentemente de display_width/display_height, estes
    # campos NÃO representam configuração desejada.
    #
    # Eles representam o último estado real informado pelo
    # RPA-Agent através do heartbeat.
    #
    # display_current_width / display_current_height:
    #     resolução efetivamente detectada no Windows.
    #
    # display_supported:
    #     resoluções que o Windows/driver informou como
    #     disponíveis naquela máquina.
    #
    # Esses dados permitem que o Control Room continue exibindo
    # a última capacidade conhecida mesmo entre heartbeats ou
    # após reiniciar o servidor.
    # ========================================================

    display_current_width = Column(
        Integer,
        nullable=True,
    )

    display_current_height = Column(
        Integer,
        nullable=True,
    )

    display_supported = Column(
        JSONB,
        nullable=False,
        default=list,
    )


    # Indica se o Agent continua cadastrado e disponível

    # Indica se o Agent continua cadastrado e disponível
    # para utilização pelo Control Room.
    #
    # 1 = Agent ativo
    # 0 = Agent removido logicamente
    #
    # A exclusão lógica permite remover o Agent da operação
    # sem apagar seu registro do banco, preservando assim
    # o histórico das execuções associadas a ele.
    is_active = Column(
        Integer,
        nullable=False,
        default=1
    )


class AgentEnrollmentGrant(Base):
    """Convite temporário, de uso único, para vincular um Cheetah."""

    __tablename__ = "agent_enrollment_grants"

    id = Column(Integer, primary_key=True, index=True)
    grant_hash = Column(String(length=64), nullable=False, unique=True, index=True)
    agent_id = Column(
        String,
        ForeignKey("agents.agent_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expires_at = Column(DateTime, nullable=False, index=True)
    consumed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP"))

    __table_args__ = (
        Index(
            "uq_agent_enrollment_grants_active_agent",
            "agent_id",
            unique=True,
            postgresql_where=text("consumed_at IS NULL"),
            sqlite_where=text("consumed_at IS NULL"),
        ),
    )
