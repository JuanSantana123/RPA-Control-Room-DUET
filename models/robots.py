"""Modelos SQLAlchemy: Pastas, robôs publicados e versões imutáveis."""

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
# PASTAS DE ROBÔS
# ============================================================

class RobotFolder(Base):

    __tablename__ = "robot_folders"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    name = Column(
        String,
        nullable=False
    )

    parent_id = Column(
        Integer,
        ForeignKey("robot_folders.id"),
        nullable=True
    )


# ============================================================
# ROBOTS
# ============================================================

class Robot(Base):

    __tablename__ = "robots"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    name = Column(
        String,
        nullable=False
    )

    filename = Column(
        String,
        nullable=False
    )

    version = Column(
        Integer,
        nullable=False,
        default=1
    )

    file_hash = Column(
        String,
        nullable=False
    )

    file_path = Column(
        String,
        nullable=False
    )

    folder_id = Column(
        Integer,
        ForeignKey("robot_folders.id"),
        nullable=True
    )


# ============================================================
# VERSÕES PUBLICADAS DE ROBOTS
# ============================================================

class RobotVersion(Base):
    """
    Representa uma versão PUBLICADA e IMUTÁVEL de um Robot.

    Robot continua sendo a identidade operacional da automação
    e mantém, por compatibilidade, o ponteiro para a versão atual.

    RobotVersion preserva cada Release individualmente:

        Robot 25
            v1 -> artefato + hash
            v2 -> artefato + hash
            v3 -> artefato + hash

    Depois de criada, uma RobotVersion não deve ser alterada
    silenciosamente pela aplicação.
    """

    __tablename__ = "robot_versions"

    # Um Robot só pode possuir uma ocorrência de cada versão.
    __table_args__ = (
        UniqueConstraint(
            "robot_id",
            "version",
            name="uq_robot_versions_robot_version"
        ),
    )

    # Identificador interno da versão publicada.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Robot ao qual esta versão pertence.
    #
    # ON DELETE CASCADE acompanha o hard delete do próprio Robot.
    # A limpeza física dos artefatos será tratada separadamente
    # pelo backend antes/depois da confirmação da operação.
    robot_id = Column(
        Integer,
        ForeignKey(
            "robots.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    # Número imutável da versão.
    #
    # Exemplo:
    #     1
    #     2
    #     3
    version = Column(
        Integer,
        nullable=False,
        index=True
    )

    # Nome físico do pacote publicado.
    filename = Column(
        String,
        nullable=False
    )

    # Caminho do artefato imutável desta versão.
    #
    # Releases novos utilizarão caminho relativo à raiz do
    # Control Room. Registros legados poderão temporariamente
    # manter caminho absoluto durante a migração.
    artifact_path = Column(
        String,
        nullable=False
    )

    # SHA-256 do artefato físico desta versão.
    #
    # O backend sempre deverá validar este hash antes de utilizar
    # o pacote para restauração/desenvolvimento.
    file_hash = Column(
        String,
        nullable=False
    )

    # Projeto de Desenvolvimento que originou o Release.
    #
    # Pode ser NULL para versões antigas/importadas que não tenham
    # origem conhecida.
    source_project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    # Usuário responsável pela publicação.
    #
    # Nullable permite registrar versões legadas cujo autor
    # original não possa ser determinado com segurança.
    published_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    # Data original da publicação quando conhecida.
    published_at = Column(
        DateTime,
        nullable=True,
        index=True
    )

    # Momento em que este registro entrou no catálogo
    # de RobotVersions do SAVANNAZ.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True
    )

    # Nomes das variáveis globais que este Release declarou em
    # savannaz-variables.json. Gravado na publicação e nunca alterado:
    # o Cheetah só recebe valores de nomes que estão nesta lista.
    declared_variables = Column(
        JSONB,
        nullable=False,
        default=list
    )
