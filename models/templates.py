"""Modelos SQLAlchemy: Templates de automação, versões e dependências de bibliotecas."""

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
# TEMPLATES DE AUTOMAÇÃO
# ============================================================

class AutomationTemplate(Base):
    """
    Representa um Template reutilizável para iniciar novos
    AutomationProjects.

    O Template possui identidade estável, enquanto o código
    publicado fica preservado em AutomationTemplateVersion.

    A versão atual é apenas o ponto de entrada padrão para
    novos projetos. Projetos já criados não recebem alterações
    quando uma nova versão do Template é publicada.
    """

    __tablename__ = "automation_templates"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nome amigável exibido no catálogo de Templates.
    name = Column(
        String(180),
        nullable=False,
        unique=True,
        index=True
    )

    # Descrição opcional do objetivo/uso recomendado.
    description = Column(
        Text,
        nullable=True
    )

    # ========================================================
    # VERSÃO ATUAL
    # ========================================================
    #
    # Aponta para a versão selecionada por padrão quando um
    # novo projeto é criado a partir deste Template.
    #
    # O ponteiro pode voltar para uma versão anterior sem
    # apagar nenhuma versão publicada.
    # ========================================================

    current_version_id = Column(
        Integer,
        ForeignKey(
            "automation_template_versions.id",
            name="fk_templates_current_version",
            ondelete="SET NULL",
            use_alter=True
        ),
        nullable=True,
        index=True
    )

    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    # 1 = disponível para novos projetos.
    # 0 = oculto/desativado, preservando todo o histórico.
    is_active = Column(
        Integer,
        nullable=False,
        default=1,
        index=True
    )


class AutomationTemplateVersion(Base):
    """
    Snapshot imutável de uma versão publicada de Template.

    O ZIP completo é armazenado no repositório físico do
    Control Room e identificado por SHA-256.
    """

    __tablename__ = "automation_template_versions"

    __table_args__ = (
        UniqueConstraint(
            "template_id",
            "version",
            name=(
                "uq_automation_template_versions_"
                "template_version"
            )
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    template_id = Column(
        Integer,
        ForeignKey(
            "automation_templates.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    # Versionamento inteiro e automático:
    # v1, v2, v3...
    version = Column(
        Integer,
        nullable=False,
        index=True
    )

    # Nome original do ZIP enviado pelo usuário.
    filename = Column(
        String,
        nullable=False
    )

    # Caminho do snapshot imutável.
    #
    # Novos registros utilizam caminho relativo à raiz do
    # Control Room para facilitar portabilidade.
    artifact_path = Column(
        String,
        nullable=False
    )

    # SHA-256 do ZIP completo.
    file_hash = Column(
        String(64),
        nullable=False
    )

    # Usuário responsável pela publicação.
    published_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    published_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True
    )

# ============================================================
# BIBLIOTECAS DAS VERSÕES DE TEMPLATE
# ============================================================

class TemplateVersionLibraryDependency(Base):
    """
    Snapshot imutável das bibliotecas utilizadas por uma versão
    específica de AutomationTemplate.

    Exemplo:

        Template Padrão SAVANNAZ
            v3
                logging_core -> 2.0.0
                excel_utils  -> 4.1.0

            v4
                logging_core -> 3.0.0
                excel_utils  -> 4.1.0

    IMPORTANTE
    ----------
    A dependência pertence à VERSÃO do Template e não ao Template
    de forma global.

    Dessa forma:

    - alterar as bibliotecas de um Template não modifica versões
      anteriores;
    - AutomationTemplateVersion permanece imutável;
    - LibraryVersion permanece imutável;
    - projetos criados anteriormente não recebem atualizações;
    - uma nova composição de bibliotecas exige uma nova versão
      do Template.

    Esta tabela registra somente versões PUBLICADAS das Libraries.
    """

    __tablename__ = "template_version_library_dependencies"

    __table_args__ = (
        # Uma mesma versão de Template só pode utilizar uma versão
        # publicada de cada Library.
        #
        # Impede, por exemplo:
        #
        #     Template v3
        #         logging_core 2.0.0
        #         logging_core 3.0.0
        #
        UniqueConstraint(
            "template_version_id",
            "library_id",
            name="uq_tplver_libdep_library",
        ),
    )

    # ========================================================
    # IDENTIFICADOR
    # ========================================================

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    # ========================================================
    # VERSÃO DO TEMPLATE
    # ========================================================

    # Snapshot específico do Template.
    #
    # ON DELETE CASCADE:
    #     se uma AutomationTemplateVersion for removida
    #     fisicamente, suas dependências deixam de possuir
    #     significado e são removidas junto.
    template_version_id = Column(
        Integer,
        ForeignKey(
            "automation_template_versions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # ========================================================
    # BIBLIOTECA
    # ========================================================

    # Identidade estável da Library.
    #
    # Mantemos library_id explicitamente para:
    #
    # - impedir duas versões da mesma Library;
    # - facilitar consultas;
    # - validar consistência da composição.
    library_id = Column(
        Integer,
        ForeignKey("libraries.id"),
        nullable=False,
        index=True,
    )

    # ========================================================
    # REFERÊNCIA LEGADA DE VERSÃO
    # ========================================================
    #
    # Templates atuais NÃO fixam uma LibraryVersion.
    #
    # O Template registra somente quais Libraries fazem parte
    # de sua composição através de library_id.
    #
    # Quando um novo AutomationProject é criado, a versão
    # vigente em Produção é resolvida naquele instante através
    # de Library.production_version_id.
    #
    # Este campo existe apenas para preservar histórico de
    # vínculos criados antes dessa regra de domínio.
    # Novos registros devem mantê-lo como NULL.
    legacy_library_version_id = Column(
        Integer,
        ForeignKey("library_versions.id"),
        nullable=True,
    )

    # ========================================================
    # AUDITORIA
    # ========================================================

    # Usuário que registrou esta dependência durante a
    # publicação/criação da versão do Template.
    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
