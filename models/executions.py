"""Modelos SQLAlchemy: Execuções e agendamentos."""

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
# EXECUÇÕES
# ============================================================
class Execution(Base):

    __tablename__ = "executions"
    __table_args__ = (
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_executions_priority",
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # ========================================================
    # ORIGEM DA EXECUÇÃO
    # ========================================================
    #
    # Identifica de onde esta execução foi iniciada.
    #
    # Valores atuais:
    #
    # robot
    #     Execução normal de um Robot publicado.
    #
    # development
    #     Execução temporária de um AutomationProject
    #     diretamente pela área de Desenvolvimento.
    #
    # As execuções já existentes continuam sendo "robot".
    # ========================================================

    source_type = Column(
        String,
        nullable=False,
        default="robot",
        index=True
    )

    # ========================================================
    # ROBOT PUBLICADO
    # ========================================================
    #
    # Continua preenchido normalmente para todas as execuções
    # atuais de Robots, Scheduler e fila.
    #
    # Agora é nullable porque uma execução de Desenvolvimento
    # ainda pode não possuir nenhum Robot publicado.
    # ========================================================

    robot_id = Column(
        Integer,
        ForeignKey("robots.id"),
        nullable=True
    )



     # ========================================================
    # VERSÃO EXATA DO ROBOT EXECUTADO
    # ========================================================
    #
    # Para source_type="robot", registra a versão publicada
    # exata associada a esta Execution.
    #
    # Isso é importante principalmente para Queue e Scheduler:
    # uma nova publicação do Robot não pode alterar a versão
    # que uma Execution já criada deverá executar.
    #
    # Para source_type="development", permanece NULL.
    # ========================================================

    robot_version = Column(
        Integer,
        nullable=True,
        index=True
    )
    # ========================================================
    # PROJETO DE DESENVOLVIMENTO
    # ========================================================
    #
    # Preenchido quando source_type = "development".
    #
    # Em uma execução normal de Robot permanece NULL.
    #
    # ON DELETE SET NULL permite preservar o histórico da
    # execução mesmo se o projeto for apagado permanentemente.
    # ========================================================

    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    robot_name = Column(
        String,
        nullable=False
    )

    robot_filename = Column(
        String,
        nullable=False
    )

    agent_id = Column(
    String,
    ForeignKey("agents.agent_id"),
    nullable=False
)

    # Usuário do Control Room que iniciou esta execução.
    #
    # Não é enviado para o Agent.
    # Serve para manter o contexto de autorização da execução,
    # principalmente quando o RPA solicitar uma credencial do Vault.
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    # Identifica o agendamento que originou esta execução.
    #
    # Pode ser nulo quando a execução foi iniciada
    # manualmente pelo usuário.
    # ========================================================
    # AGENDAMENTO DE ORIGEM
    # ========================================================
    #
    # Identifica o Schedule que originou esta execução.
    #
    # A Execution é o histórico permanente da execução.
    # O Schedule é apenas a configuração responsável por
    # gerar execuções futuras.
    #
    # Portanto, excluir um Schedule NÃO pode excluir nem
    # impedir a preservação das Executions já realizadas.
    #
    # ON DELETE SET NULL garante no próprio PostgreSQL que,
    # quando o Schedule for removido, somente a referência
    # histórica schedule_id será limpa.
    #
    # schedule_run_id continua preservado para identificar
    # a ocorrência originalmente criada pelo Scheduler.
    # ========================================================

    schedule_id = Column(
        Integer,
        ForeignKey(
            "schedules.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    # Identifica de forma única uma ocorrência específica
    # de um agendamento.
    #
    # Exemplo:
    # O mesmo Schedule pode executar às 08:00, 09:00 e 10:00.
    # Cada uma dessas ocorrências terá um schedule_run_id diferente.
    #
    # Isso também permite impedir que uma mesma ocorrência
    # seja criada duas vezes pelo scheduler.
    schedule_run_id = Column(
        String,
        nullable=True,
        unique=True,
        index=True
    )


    # PID do processo Python do robô no Agent.
    # Permite identificar o processo específico
    # responsável por esta execução.
    pid = Column(
        Integer,
        nullable=True
    )

    status = Column(
        String,
        nullable=False,
        default="running"
    )

    # Prioridade operacional da fila. Não altera uma execução que já começou.
    priority = Column(
        String,
        nullable=False,
        default="normal",
        index=True
    )

    # Instante em que a solicitação entrou na fila. Permanece preenchido depois
    # do claim para preservar o tempo de espera observado.
    queued_at = Column(
        DateTime,
        nullable=True,
        index=True
    )

    started_at = Column(
        DateTime,
        nullable=True
    )

    finished_at = Column(
        DateTime,
        nullable=True
    )

    error_message = Column(
        String,
        nullable=True
    )

    # Variáveis globais que o código do projeto lê numa execução de
    # Development, conferidas no pedido de execução. Execuções de Robot
    # usam RobotVersion.declared_variables; aqui fica NULL.
    declared_variables = Column(
        JSONB,
        nullable=True
    )

# ============================================================
# AGENDAMENTOS
# ============================================================

class Schedule(Base):

    __tablename__ = "schedules"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    robot_id = Column(
        Integer,
        ForeignKey("robots.id"),
        nullable=False
    )

    # Usuário do Control Room que criou o agendamento.
    # O Scheduler usará esse ID quando criar a Execution.
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    agent_id = Column(
        String,
        ForeignKey("agents.agent_id"),
        nullable=True
    )

    tipo = Column(
        String,
        nullable=False
    )

    data_inicio = Column(
        DateTime,
        nullable=False
    )

    horario = Column(
        String,
        nullable=False
    )

    dias_semana = Column(
        String,
        nullable=True
    )

    # Intervalo é opcional.
    # Quando desativado, o agendamento ocorre uma vez
    # no horário definido.
    intervalo_ativo = Column(
        Integer,
        nullable=False,
        default=0
    )

    intervalo_valor = Column(
        Integer,
        nullable=True
    )

    intervalo_unidade = Column(
        String,
        nullable=True
    )

    horario_fim = Column(
        String,
        nullable=True
    )

    ativo = Column(
        Integer,
        nullable=False,
        default=1
    )

    proxima_execucao = Column(
        DateTime,
        nullable=True
    )

    ultima_execucao = Column(
        DateTime,
        nullable=True
    )

    # Define como o Scheduler reage quando o Control Room volta
    # depois da janela de tolerância de uma ocorrência.
    #
    # run_once: materializa uma execução atrasada e retoma a agenda.
    # skip: registra a perda e avança sem executar a ocorrência antiga.
    misfire_policy = Column(
        String,
        nullable=False,
        default="run_once"
    )

    # Pequenos atrasos de polling/startup ainda são considerados pontuais.
    misfire_grace_seconds = Column(
        Integer,
        nullable=False,
        default=300
    )

    # Mantém evidência operacional da ocorrência mais recente ignorada.
    ultima_ocorrencia_perdida = Column(
        DateTime,
        nullable=True
    )
