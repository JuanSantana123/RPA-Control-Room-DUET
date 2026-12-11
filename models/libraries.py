"""Modelos SQLAlchemy: Bibliotecas reutilizáveis, versões, dependências, rascunhos e checkout."""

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
# BIBLIOTECAS REUTILIZÁVEIS
# ============================================================

class LibraryFolder(Base):
    """
    Representa uma pasta organizacional do catálogo global
    de Bibliotecas do SAVANNAZ CORE.

    Esta árvore é independente da estrutura Python existente
    DENTRO de cada biblioteca.

    Exemplo de catálogo:

        Bibliotecas
        └── Corporativo
            └── Financeiro
                └── Financeiro Core

    parent_id:
        NULL -> pasta na raiz do módulo Bibliotecas.

        ID preenchido -> subpasta de outra LibraryFolder.

    A autorreferência permite quantidade ilimitada de níveis.
    """

    __tablename__ = "library_folders"

    # Identificador único da pasta.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nome amigável exibido na árvore global de Bibliotecas.
    name = Column(
        String,
        nullable=False,
        index=True
    )

    # Pasta pai.
    #
    # ON DELETE SET NULL evita apagar bibliotecas/pastas filhas
    # caso futuramente uma pasta seja removida fisicamente.
    parent_id = Column(
        Integer,
        ForeignKey(
            "library_folders.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    # Usuário que criou a pasta.
    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Data de criação.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    # Data da última alteração.
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    # Exclusão lógica.
    #
    # 1 = pasta disponível na árvore.
    # 0 = pasta desativada/oculta.
    is_active = Column(
        Integer,
        nullable=False,
        default=1,
        index=True
    )


class Library(Base):
    """
    Representa uma biblioteca reutilizável gerenciada pelo SAVANNAZ CORE.

    A biblioteca possui uma identidade estável, enquanto cada publicação
    de código gera um registro imutável em LibraryVersion.

    Exemplos:

        name = "Financeiro"
        import_name = "financeiro"

        Uso dentro de uma automação:

            from financeiro.pagamentos import gerar_pagamento

    O código editável de uma biblioteca independente poderá utilizar um
    workspace próprio do módulo Bibliotecas. As versões publicadas nunca
    dependem diretamente desse workspace.
    """

    __tablename__ = "libraries"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nome amigável exibido na interface.
    name = Column(
        String,
        nullable=False,
        index=True
    )

    # Nome técnico utilizado nos imports Python.
    #
    # Deve ser único no SAVANNAZ para impedir duas bibliotecas diferentes
    # de disputarem o mesmo namespace de importação.
    #
    # Exemplo:
    #     Financeiro -> financeiro
    import_name = Column(
        String,
        nullable=False,
        unique=True,
        index=True
    )

    description = Column(
        Text,
        nullable=True
    )

    # Pasta ORGANIZACIONAL do catálogo global de Bibliotecas.
    #
    # IMPORTANTE:
    # Isto NÃO representa uma pasta interna do pacote Python.
    #
    # Exemplo:
    #
    #     Catálogo:
    #         Corporativo / Financeiro / Financeiro Core
    #
    #     Código da biblioteca:
    #         financeiro/
    #             __init__.py
    #             pagamentos/
    #                 pix.py
    #
    # São duas estruturas diferentes.
    #
    # NULL mantém compatibilidade com bibliotecas já existentes,
    # que passam a aparecer na raiz do módulo Bibliotecas.
    folder_id = Column(
        Integer,
        ForeignKey(
            "library_folders.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    # ========================================================
    # VERSÃO VIGENTE EM PRODUÇÃO
    # ========================================================
    #
    # Aponta explicitamente para a LibraryVersion que está vigente
    # em Produção para esta biblioteca.
    #
    # NULL:
    #     biblioteca ainda não possui nenhuma versão publicada.
    #
    # Preenchido:
    #     identifica a versão atual de Produção. Versões anteriores
    #     permanecem imutáveis em library_versions para histórico e
    #     para Releases antigos que ainda dependam delas.
    #
    # A publicação de uma nova versão atualiza SOMENTE este ponteiro;
    # nunca altera nem apaga a LibraryVersion anterior.
    # ========================================================
    production_version_id = Column(
        Integer,
        ForeignKey(
            "library_versions.id",
            name=(
                "fk_libraries_production_version_id_"
                "library_versions"
            ),
            ondelete="SET NULL",
            # Quebra explicitamente o ciclo de criação entre
            # libraries e library_versions em bancos novos.
            use_alter=True
        ),
        nullable=True,
        index=True
    )

    # Usuário que cadastrou a biblioteca no SAVANNAZ.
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

    # Exclusão/desativação lógica.
    #
    # Uma biblioteca desativada deixa de ficar disponível para novos
    # vínculos, mas suas versões continuam preservadas para projetos
    # e Releases que já dependam delas.
    is_active = Column(
        Integer,
        nullable=False,
        default=1,
        index=True
    )


class LibraryVersion(Base):
    """
    Representa uma versão publicada e imutável de uma Library.

    Uma versão pode ter duas origens:

    1. standalone
       A biblioteca foi desenvolvida diretamente no módulo Bibliotecas.

    2. robot
       O código existia dentro de uma automação publicada e foi
       publicado pelo SAVANNAZ como uma biblioteca reutilizável.

    IMPORTANTE:
    Quando a origem for um Robot, a versão da biblioteca recebe seu
    próprio artefato/snapshot. Outros projetos nunca importam código
    diretamente da pasta física do Robot de origem.
    """

    __tablename__ = "library_versions"

    __table_args__ = (
        UniqueConstraint(
            "library_id",
            "version",
            name="uq_library_versions_library_version"
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    library_id = Column(
        Integer,
        ForeignKey("libraries.id"),
        nullable=False,
        index=True
    )

    # Versão da biblioteca.
    #
    # Mantemos como String para suportar versionamento semântico:
    # 1.0.0, 1.1.0, 2.0.0 etc.
    version = Column(
        String,
        nullable=False,
        index=True
    )

    # Origem técnica desta versão.
    #
    # Valores previstos inicialmente:
    # - standalone
    # - robot
    source_type = Column(
        String,
        nullable=False,
        default="standalone",
        index=True
    )

    # Preenchido somente quando source_type = "robot".
    source_robot_id = Column(
        Integer,
        ForeignKey("robots.id"),
        nullable=True,
        index=True
    )

    # Versão do Robot que serviu de origem para o snapshot.
    source_robot_version = Column(
        Integer,
        nullable=True
    )

    # Caminho interno que foi publicado como biblioteca quando a origem
    # for uma automação.
    #
    # Exemplo:
    #     libs/kenan
    source_path = Column(
        String,
        nullable=True
    )

    # Caminho do artefato imutável da biblioteca.
    #
    # Exemplo:
    #     storage/libraries/12/2.0.0/library.zip
    artifact_path = Column(
        String,
        nullable=False
    )

    # Hash do artefato utilizado para garantir integridade e permitir
    # validação antes da execução.
    file_hash = Column(
        String,
        nullable=False
    )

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

    # Permite retirar uma versão da seleção para novos projetos sem
    # apagar o snapshot necessário aos projetos existentes.
    is_active = Column(
        Integer,
        nullable=False,
        default=1,
        index=True
    )


class ProjectLibraryDependency(Base):
    """
    Liga um AutomationProject a uma versão EXATA de uma biblioteca.

    Exemplo:

        Projeto A
            Financeiro -> 2.0.0

        Projeto B
            Financeiro -> 3.0.0

    O projeto não acompanha automaticamente a versão mais recente.

    Se o desenvolvedor editar a biblioteca dentro do projeto,
    ProjectLibraryDraft guarda a cópia de trabalho sem modificar
    esta LibraryVersion publicada.
    """

    __tablename__ = "project_library_dependencies"

    __table_args__ = (
        # Garante no banco que um projeto possua somente uma versão
        # publicada selecionada de cada biblioteca por vez.
        UniqueConstraint(
            "project_id",
            "library_id",
            name="uq_project_library_dependencies_project_library"
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    # Mantemos library_id explicitamente para permitir a constraint
    # projeto + biblioteca e impedir duas versões da mesma biblioteca
    # simultaneamente no mesmo projeto.
    library_id = Column(
        Integer,
        ForeignKey("libraries.id"),
        nullable=False,
        index=True
    )

    # Versão PUBLICADA utilizada como base pelo projeto.
    #
    # Exemplo:
    #
    #     Financeiro 2.0.0
    #
    # Se existir ProjectLibraryDraft, o draft poderá conter mudanças
    # locais ainda não publicadas, mas esta referência continua apontando
    # para a última versão publicada conhecida pelo projeto.
    library_version_id = Column(
        Integer,
        ForeignKey("library_versions.id"),
        nullable=False,
        index=True
    )

    # Usuário que adicionou ou atualizou a dependência.
    added_by = Column(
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


class ProjectLibraryDraft(Base):
    """
    Representa a cópia EDITÁVEL de uma biblioteca dentro de um
    AutomationProject.

    Exemplo:

        Financeiro 2.0.0 está publicada.

        Projeto A:
            usa Financeiro 2.0.0
            edita pagamentos.py
            -> ProjectLibraryDraft do Projeto A

        Projeto B:
            usa Financeiro 2.0.0
            edita outro arquivo
            -> outro ProjectLibraryDraft independente

    Assim uma automação nunca altera a versão 2.0.0 publicada
    nem interfere no draft de outra automação.

    Quando o projeto for publicado:

    - sem alterações:
        continua utilizando a LibraryVersion atual;

    - com alterações:
        o draft gera uma NOVA LibraryVersion;
        a versão antiga permanece intacta.
    """

    __tablename__ = "project_library_drafts"

    __table_args__ = (
        # Um projeto só pode possuir um draft ativo por biblioteca.
        UniqueConstraint(
            "project_id",
            "library_id",
            name="uq_project_library_drafts_project_library"
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Projeto proprietário exclusivo desta cópia de trabalho.
    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    # Biblioteca à qual o draft pertence.
    library_id = Column(
        Integer,
        ForeignKey("libraries.id"),
        nullable=False,
        index=True
    )

    # Versão publicada utilizada para criar esta cópia de trabalho.
    #
    # Biblioteca EXISTENTE:
    #     base_library_version_id -> Financeiro 2.0.0
    #
    # Biblioteca NOVA criada dentro de Desenvolvimento:
    #     base_library_version_id = NULL
    #
    # O NULL é necessário porque uma biblioteca nova ainda não possui
    # LibraryVersion até sua primeira publicação. Após a primeira
    # publicação, o projeto passa a apontar para a versão criada através
    # de ProjectLibraryDependency.
    #
    # Quando existir uma versão base, esta referência nunca muda
    # silenciosamente enquanto houver alterações pendentes no draft.
    base_library_version_id = Column(
        Integer,
        ForeignKey("library_versions.id"),
        nullable=True,
        index=True
    )

    # Caminho INTERNO do Control Room onde a cópia editável está salva.
    #
    # O frontend nunca deve escolher este caminho.
    #
    # Exemplo:
    #     workspaces/10/.savannaz/libraries/5/
    workspace_path = Column(
        String,
        nullable=False
    )

    # Indica se a cópia de trabalho possui diferença em relação
    # à LibraryVersion de origem.
    #
    # 0 = nenhuma alteração pendente.
    # 1 = biblioteca modificada dentro do projeto.
    is_modified = Column(
        Integer,
        nullable=False,
        default=0,
        index=True
    )

    # Usuário que criou a cópia de trabalho.
    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Último usuário que modificou o draft.
    #
    # Pode ficar NULL imediatamente após a criação.
    updated_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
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

# SAVANNAZ_LIBRARY_CHECKOUT_V1:MODELS
# ============================================================
# LIBRARY CHECKOUT
# ============================================================
#
# Lock global da identidade da Library.
# Um único library_id pode estar em edição por vez, mesmo quando
# existirem ProjectLibraryDrafts em projetos diferentes.
# ============================================================

class LibraryCheckout(Base):
    """Checkout global de uma Library no contexto de um projeto."""

    __tablename__ = "library_checkouts"

    __table_args__ = (
        UniqueConstraint(
            "library_id",
            name="uq_library_checkouts_library",
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    library_id = Column(
        Integer,
        ForeignKey(
            "libraries.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    checked_out_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )


class LibraryCheckoutHistory(Base):
    """Auditoria imutável de Checkout e Check-in de Library."""

    __tablename__ = "library_checkout_history"

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    library_id = Column(
        Integer,
        ForeignKey(
            "libraries.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    action = Column(
        String,
        nullable=False,
        index=True,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True,
    )
class RobotVersionLibraryDependency(Base):
    """
    Snapshot IMUTÁVEL das bibliotecas utilizadas por uma versão
    publicada de um Robot.

    O model Robot atual guarda a versão corrente como inteiro e ainda
    não possui uma tabela RobotVersion separada.

    Por isso o snapshot é identificado por:

        robot_id + robot_version + library_id

    Exemplo:

        Robot Primeiro Faturamento
        versão 7
            Financeiro 2.0.0

        Robot Primeiro Faturamento
        versão 8
            Financeiro 3.0.0

    Publicar a versão 8 NÃO altera o snapshot da versão 7.
    """

    __tablename__ = "robot_version_library_dependencies"

    __table_args__ = (
        UniqueConstraint(
            "robot_id",
            "robot_version",
            "library_id",
            name=(
                "uq_robot_version_library_dependencies_"
                "robot_version_library"
            )
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Robot publicado.
    robot_id = Column(
        Integer,
        ForeignKey("robots.id"),
        nullable=False,
        index=True
    )

    # Versão do Robot no momento da publicação.
    robot_version = Column(
        Integer,
        nullable=False,
        index=True
    )

    # Biblioteca usada por esta versão do Robot.
    library_id = Column(
        Integer,
        ForeignKey("libraries.id"),
        nullable=False,
        index=True
    )

    # Versão EXATA e imutável da biblioteca.
    library_version_id = Column(
        Integer,
        ForeignKey("library_versions.id"),
        nullable=False,
        index=True
    )

    # Projeto que originou a Release.
    #
    # SET NULL preserva o snapshot histórico mesmo se o projeto
    # de Desenvolvimento for apagado permanentemente.
    source_project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    # Usuário responsável pela publicação da Release.
    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True
    )
