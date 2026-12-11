"""Modelos SQLAlchemy: Pastas, estágios, projetos, checkout, sessões de IDE e comentários de Desenvolvimento."""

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
# PASTAS DE DESENVOLVIMENTO
# ============================================================

class DevelopmentFolder(Base):
    """
    Representa uma pasta utilizada para organizar os projetos
    dentro da área de Desenvolvimento do SAVANNAZ CORE.

    Esta estrutura é separada de RobotFolder porque:

    - DevelopmentFolder organiza workspaces editáveis;
    - RobotFolder organiza robôs publicados / produção.

    Uma pasta pode possuir outra pasta como pai, permitindo
    uma árvore com quantidade ilimitada de níveis.

    Exemplo:

    Financeiro
    ├── Faturamento
    │   ├── Primeiro Faturamento
    │   └── Correção de Valores
    └── Cobrança
    """

    __tablename__ = "development_folders"

    # Identificador único da pasta.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nome exibido na árvore de Desenvolvimento.
    name = Column(
        String,
        nullable=False
    )

    # Pasta pai.
    #
    # NULL significa que esta pasta está na raiz.
    parent_id = Column(
        Integer,
        ForeignKey("development_folders.id"),
        nullable=True,
        index=True
    )

    # Usuário do Control Room que criou a pasta.
    #
    # Mantemos esta informação para auditoria.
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
    # 1 = pasta ativa
    # 0 = pasta removida
    #
    # Não apagamos fisicamente de imediato para preservar
    # rastreabilidade e referências futuras.
    is_active = Column(
        Integer,
        nullable=False,
        default=1
    )

# ============================================================
# ESTÁGIOS DO WORKFLOW - DESENVOLVIMENTO
# ============================================================

class DevelopmentStage(Base):
    """
    Representa uma coluna/etapa do Workflow de Desenvolvimento.

    O code é o identificador técnico estável utilizado pelo backend.

    Exemplos:
        BACKLOG
        IN_DEVELOPMENT
        READY_FOR_TEST
        IN_TEST
        HOMOLOGATION
        APPROVED
        PUBLISHED

    O name é somente o nome amigável exibido no Kanban.
    """

    __tablename__ = "development_stages"

    # Identificador interno do estágio.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Identificador técnico estável.
    #
    # Regras de negócio devem utilizar code e nunca depender
    # diretamente do ID numérico do estágio.
    code = Column(
        String,
        nullable=False,
        unique=True,
        index=True
    )

    # Nome amigável exibido no Kanban.
    name = Column(
        String,
        nullable=False
    )

    # Ordem visual da coluna no quadro.
    position = Column(
        Integer,
        nullable=False,
        unique=True,
        index=True
    )

    # Permite futuramente desativar um estágio sem remover
    # registros históricos associados a ele.
    is_active = Column(
        Integer,
        nullable=False,
        default=1,
        index=True
    )

    # Data de criação do estágio.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )
# ============================================================
# PROJETOS DE AUTOMAÇÃO - DESENVOLVIMENTO
# ============================================================

class AutomationProject(Base):
    """
    Representa um projeto editável dentro da área
    Desenvolvimento do SAVANNAZ CORE.

    AutomationProject NÃO é o mesmo que Robot.

    AutomationProject:
        - código-fonte editável;
        - workspace;
        - desenvolvimento;
        - testes;
        - futuras alterações de uma automação existente.

    Robot:
        - automação publicada;
        - versão disponível para execução;
        - utilizada por Agent, schedules e executions.

    Um projeto pode nascer de três maneiras:

    1. Automação nova:
       base_robot_id = NULL
       base_version = NULL
       base_template_id = NULL
       base_template_version = NULL

    2. Alteração de automação já publicada:
       base_robot_id = ID do Robot
       base_version = versão utilizada como base

    3. Automação nova baseada em Template:
       base_template_id = ID do Template
       base_template_version = versão utilizada como base

    Template é somente a origem inicial do Workspace.
    Depois da criação, o código pertence ao projeto.
    """

    __tablename__ = "automation_projects"

    # Identificador único do projeto.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nome do projeto exibido na área de Desenvolvimento
    # e no SAVANNAZ Studio.
    name = Column(
        String,
        nullable=False,
        index=True
    )

    # Descrição opcional da automação.
    description = Column(
        Text,
        nullable=True
    )
    # Arquivo Python utilizado como ponto de entrada oficial.
    # Projetos legados e novos começam com main.py por compatibilidade,
    # mas o desenvolvedor pode selecionar qualquer .py do Workspace.
    entrypoint_path = Column(
        String(1000),
        nullable=False,
        default="main.py",
        server_default="main.py",
    )

    # Pasta de Desenvolvimento onde o projeto está localizado.
    #
    # NULL permite que um projeto fique diretamente
    # na raiz da área Desenvolvimento.
    folder_id = Column(
        Integer,
        ForeignKey("development_folders.id"),
        nullable=True,
        index=True
    )

    # ========================================================
    # STATUS TÉCNICO DO PROJETO
    # ========================================================
    #
    # IMPORTANTE:
    #
    # Este campo NÃO representa a coluna do Kanban.
    #
    # Ele continua preservado porque já é utilizado pelo
    # Desenvolvimento para representar o estado técnico do
    # projeto, por exemplo:
    #
    # draft
    # modified
    # published
    #
    # O Workflow/Kanban utiliza current_stage_id.
    # ========================================================

    status = Column(
        String,
        nullable=False,
        default="draft",
        index=True
    )


    # ========================================================
    # WORKFLOW / KANBAN
    # ========================================================
    #
    # Identifica o estágio atual do projeto.
    #
    # Exemplos:
    #
    # BACKLOG
    # EM DESENVOLVIMENTO
    # PRONTO PARA TESTE
    # ...
    #
    # O vínculo é feito pela tabela development_stages.
    #
    # Nesta primeira migration permanece nullable=True porque
    # ainda vamos adaptar a criação de projetos no backend.
    #
    # Depois que development.py estiver utilizando o Workflow,
    # tornaremos esta coluna obrigatória no PostgreSQL.
    # ========================================================

    current_stage_id = Column(
        Integer,
        ForeignKey("development_stages.id"),
        nullable=True,
        index=True
    )

    # Robô publicado utilizado como origem deste projeto.
    #
    # NULL:
    #     automação completamente nova.
    #
    # Preenchido:
    #     projeto criado para alterar uma automação
    #     que já possui versão publicada.
    base_robot_id = Column(
        Integer,
        ForeignKey("robots.id"),
        nullable=True,
        index=True
    )

    # ========================================================
    # NOME HISTÓRICO DO ROBOT DE ORIGEM
    # ========================================================
    #
    # Guarda o nome do Robot exatamente quando ele é utilizado
    # como origem de um projeto de Desenvolvimento.
    #
    # Diferentemente de base_robot_id, este campo é um snapshot
    # histórico e NÃO depende da existência futura do Robot.
    #
    # Isso permite preservar:
    #
    #     Robô de origem
    #     FaturamentoNovo.zip
    #
    # mesmo que posteriormente o Robot seja excluído.
    #
    # NULL:
    #     projeto criado do zero ou registro legado cuja origem
    #     não pôde ser recuperada.
    # ========================================================

    base_robot_name = Column(
        String,
        nullable=True
    )


    # Versão publicada que originou o workspace atual.
    #
    # Exemplo:
    #
    # Robot:
    #     Primeiro Faturamento
    #     versão 4
    #
    # Projeto criado para alteração:
    #     base_robot_id = 12
    #     base_version = 4
    #
    # Quando uma nova versão for publicada futuramente,
    # poderemos atualizar esta referência.
    base_version = Column(
        Integer,
        nullable=True
    )



    # ========================================================
    # TEMPLATE DE ORIGEM
    # ========================================================
    #
    # Estes campos são somente um snapshot de proveniência.
    #
    # Eles NÃO criam uma dependência de runtime entre o projeto
    # e o Template e NÃO provocam atualização automática.
    #
    # Se o Template receber v4 depois que este projeto nasceu
    # da v3, o Workspace deste projeto continua exatamente como
    # estava.
    # ========================================================

    # Identidade do Template utilizado na criação.
    #
    # ON DELETE SET NULL permite preservar o projeto caso o
    # Template seja removido fisicamente no futuro.
    base_template_id = Column(
        Integer,
        ForeignKey(
            "automation_templates.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    # Nome do Template no momento em que o projeto foi criado.
    #
    # É um snapshot histórico independente da existência futura
    # do registro em automation_templates.
    base_template_name = Column(
        String(180),
        nullable=True
    )

    # ID exato do snapshot imutável utilizado na criação.
    base_template_version_id = Column(
        Integer,
        ForeignKey(
            "automation_template_versions.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )

    # Número amigável da versão utilizada:
    # 1, 2, 3...
    base_template_version = Column(
        Integer,
        nullable=True
    )


    # ========================================================
    # PLANEJAMENTO DO CARD / KANBAN
    # ========================================================
    #
    # Estes dados pertencem individualmente a este
    # AutomationProject.
    #
    # Portanto cada card do Kanban possui seus próprios:
    #
    # - responsáveis;
    # - datas;
    # - horas de esforço.
    #
    # Todos permanecem opcionais para não afetar projetos
    # antigos nem obrigar seu preenchimento na criação.
    # ========================================================


    # --------------------------------------------------------
    # RESPONSÁVEL FUNCIONAL
    # --------------------------------------------------------
    #
    # Usuário do SAVANNAZ responsável pela parte funcional
    # da demanda.
    #
    # NULL significa que ainda não foi definido.
    #
    # ON DELETE SET NULL preserva o projeto caso futuramente
    # o usuário associado seja removido fisicamente.
    # --------------------------------------------------------

    functional_responsible_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )


    # --------------------------------------------------------
    # RESPONSÁVEL TÉCNICO
    # --------------------------------------------------------
    #
    # Usuário do SAVANNAZ responsável pelo desenvolvimento
    # técnico da demanda.
    #
    # Este campo é independente do Checkout.
    #
    # Responsável técnico:
    #     quem responde pelo desenvolvimento.
    #
    # Checkout:
    #     quem possui o bloqueio de edição neste momento.
    # --------------------------------------------------------

    technical_responsible_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL"
        ),
        nullable=True,
        index=True
    )


    # --------------------------------------------------------
    # DATA DE INÍCIO
    # --------------------------------------------------------
    #
    # Data planejada/registrada para início da demanda.
    #
    # Armazenamos somente a data, sem horário.
    # --------------------------------------------------------

    start_date = Column(
        Date,
        nullable=True
    )


    # --------------------------------------------------------
    # PREVISÃO DE CONCLUSÃO
    # --------------------------------------------------------
    #
    # Data prevista para conclusão da demanda.
    #
    # Não representa a data real de publicação.
    # --------------------------------------------------------

    due_date = Column(
        Date,
        nullable=True
    )


    # --------------------------------------------------------
    # HORAS DE ESFORÇO DO CARD
    # --------------------------------------------------------
    #
    # Valor informado manualmente para ESTE projeto/card.
    #
    # Exemplos:
    #
    #     8
    #     16
    #     7.5
    #
    # Não existe cronômetro ou contabilização automática.
    # --------------------------------------------------------

    effort_hours = Column(
        Numeric(
            8,
            2
        ),
        nullable=True
    )
    # Usuário responsável pela criação do projeto.
    #
    # O frontend NÃO envia este valor arbitrariamente.
    # O backend deverá obter o usuário através da sessão
    # autenticada do Control Room.
    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Data de criação do projeto.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    # Última alteração do projeto.
    #
    # O SQLAlchemy atualizará automaticamente este campo
    # quando o registro for modificado pela aplicação.
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    # ========================================================
    # LIXEIRA / EXCLUSÃO LÓGICA
    # ========================================================
    #
    # deleted_at:
    #     Registra quando o projeto foi enviado para a Lixeira.
    #
    #     NULL:
    #         projeto não está atualmente excluído.
    #
    # deleted_by:
    #     Usuário que enviou o projeto para a Lixeira.
    #
    #     É nullable porque os projetos já existentes foram
    #     criados antes da implementação da Lixeira.
    #
    # Esses campos representam a exclusão ATUAL do projeto.
    #
    # Quando o projeto for restaurado, futuramente o backend
    # limpará deleted_at/deleted_by e registrará a restauração
    # separadamente nos logs/auditoria.
    # ========================================================

    deleted_at = Column(
        DateTime,
        nullable=True,
        index=True
    )

    deleted_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )


    # ========================================================
    # ESTADO ATIVO
    # ========================================================
    #
    # 1 = projeto ativo
    # 0 = projeto na Lixeira
    #
    # A exclusão permanente será uma operação diferente:
    #
    #     - remove o workspace físico;
    #     - remove definitivamente o registro do projeto.
    #
    # Portanto is_active = 0 NÃO significa que o projeto foi
    # apagado permanentemente.
    # ========================================================

    is_active = Column(
        Integer,
        nullable=False,
        default=1,
        index=True
    )



# ============================================================
# HISTÓRICO DE MOVIMENTAÇÃO DO WORKFLOW
# ============================================================

class ProjectStageHistory(Base):
    """
    Registra cada movimentação real de um AutomationProject
    entre estágios do Workflow.

    Exemplo:

        EM DESENVOLVIMENTO
            ->
        PRONTO PARA TESTE

    O histórico informa:
        - qual projeto foi movimentado;
        - estágio anterior;
        - novo estágio;
        - usuário responsável;
        - momento da alteração.
    """

    __tablename__ = "project_stage_history"

    # Identificador interno do evento.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Projeto que foi movimentado.
    #
    # ondelete="CASCADE" é importante porque o SAVANNAZ já possui
    # exclusão permanente de AutomationProject.
    #
    # Se o projeto for realmente apagado de forma permanente,
    # seus registros internos de workflow também são removidos.
    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )

    # Estágio anterior.
    #
    # Pode ser NULL para situações em que ainda não exista
    # estágio anterior conhecido.
    from_stage_id = Column(
        Integer,
        ForeignKey("development_stages.id"),
        nullable=True,
        index=True
    )

    # Novo estágio do projeto.
    to_stage_id = Column(
        Integer,
        ForeignKey("development_stages.id"),
        nullable=False,
        index=True
    )

    # Usuário do SAVANNAZ que realizou a movimentação.
    changed_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Momento da movimentação.
    changed_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True
    )

# ============================================================
# ============================================================
# CHECKOUT DE PROJETOS - DESENVOLVIMENTO
# ============================================================

class ProjectCheckout(Base):
    """
    Representa o Checkout exclusivo de um projeto.

    Um projeto pode possuir apenas um Checkout ativo por vez.
    O Checkout pertence ao usuário e permanece ativo até
    Checkin ou Force Release.
    """

    __tablename__ = "project_checkouts"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # UNIQUE garante somente um Checkout ativo por projeto.
    project_id = Column(
        Integer,
        ForeignKey("automation_projects.id"),
        nullable=False,
        unique=True
    )

    # Usuário proprietário do Checkout.
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Momento em que o Checkout foi realizado.
    # Não existe expiração automática.
    checked_out_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )


# ============================================================
# HISTÓRICO DE CHECKOUT DOS PROJETOS
# ============================================================
#
# ProjectCheckout representa apenas o lock atual.
# Esta tabela é append-only e mantém rastreabilidade funcional
# mesmo depois de Check-in / Force Release.
# ============================================================

class ProjectCheckoutHistory(Base):
    """Evento imutável do ciclo de Checkout de um AutomationProject."""

    __tablename__ = "project_checkout_history"

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Nullable + SET NULL preserva a auditoria mesmo se o projeto
    # for excluído permanentemente no futuro.
    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    project_name = Column(
        String(255),
        nullable=False,
    )

    event_type = Column(
        String(32),
        nullable=False,
        index=True,
    )

    actor_user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    actor_user_name = Column(
        String(255),
        nullable=False,
    )

    checkout_owner_user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    checkout_owner_user_name = Column(
        String(255),
        nullable=False,
    )

    checkout_started_at = Column(
        DateTime,
        nullable=True,
    )

    occurred_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True,
    )

# ============================================================
# SESSÕES DE DESENVOLVIMENTO POR IDE EXTERNA
# ============================================================

class DeveloperIdeSession(Base):
    """
    Representa uma sessão temporária criada quando um usuário
    abre um AutomationProject em uma IDE externa.

    Exemplos de IDE:
        - Visual Studio Code
        - PyCharm
        - Cursor
        - qualquer outra IDE selecionada pelo desenvolvedor

    IMPORTANTE:

    O SAVANNAZ não armazena o token real da sessão.

    São armazenados apenas hashes SHA-256 dos códigos utilizados
    pelo Developer Bridge.
    """

    __tablename__ = "developer_ide_sessions"


    # ========================================================
    # IDENTIFICADOR
    # ========================================================

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )


    # ========================================================
    # PROJETO
    # ========================================================
    #
    # Projeto de Desenvolvimento ao qual esta sessão pertence.
    #
    # Cada sessão de IDE fica vinculada a UM AutomationProject.
    # ========================================================

    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )


    # ========================================================
    # USUÁRIO
    # ========================================================
    #
    # Usuário do SAVANNAZ que iniciou a edição externa.
    # ========================================================

    user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )


    # ========================================================
    # CÓDIGO TEMPORÁRIO DE ABERTURA
    # ========================================================
    #
    # Quando o usuário clica em "Abrir em IDE", o Control Room
    # gera um código temporário.
    #
    # O código real NÃO é armazenado no banco.
    #
    # Guardamos apenas o SHA-256.
    # ========================================================

    launch_code_hash = Column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )


    # ========================================================
    # TOKEN DO DEVELOPER BRIDGE
    # ========================================================
    #
    # Depois que o aplicativo local recebe o launch_code,
    # ele troca esse código por um token de sessão.
    #
    # Novamente:
    # o token verdadeiro não fica salvo no banco.
    # ========================================================

    access_token_hash = Column(
        String(64),
        nullable=True,
        unique=True,
        index=True,
    )


    # ========================================================
    # EXPIRAÇÃO DO CÓDIGO DE ABERTURA
    # ========================================================

    launch_expires_at = Column(
        DateTime,
        nullable=False,
        index=True,
    )


    # ========================================================
    # DATA DO RESGATE
    # ========================================================
    #
    # Preenchido quando o Developer Bridge utiliza o launch_code.
    #
    # Isso também impede reutilizar o mesmo código duas vezes.
    # ========================================================

    redeemed_at = Column(
        DateTime,
        nullable=True,
    )


    # ========================================================
    # EXPIRAÇÃO DA SESSÃO
    # ========================================================

    expires_at = Column(
        DateTime,
        nullable=True,
        index=True,
    )


    # ========================================================
    # REVOGAÇÃO
    # ========================================================
    #
    # True:
    #     a sessão não pode mais ser utilizada.
    #
    # False:
    #     a sessão continua potencialmente válida.
    # ========================================================

    revoked = Column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
    )


    # ========================================================
    # AUDITORIA
    # ========================================================

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True,
    )


    # Última utilização conhecida da sessão.
    last_seen_at = Column(
        DateTime,
        nullable=True,
    )


# ============================================================
# COMENTÁRIOS DOS PROJETOS - KANBAN
# ============================================================

class ProjectComment(Base):
    """
    Representa um comentário livre associado a um
    AutomationProject.

    Um projeto pode possuir qualquer quantidade de comentários.

    Cada comentário registra:

    - projeto;
    - autor;
    - conteúdo;
    - criação;
    - última alteração.
    """

    __tablename__ = "project_comments"


    # Identificador único do comentário.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )


    # Projeto/card ao qual o comentário pertence.
    #
    # ON DELETE CASCADE:
    #     se o projeto for realmente excluído de forma
    #     permanente, seus comentários também são removidos.
    project_id = Column(
        Integer,
        ForeignKey(
            "automation_projects.id",
            ondelete="CASCADE"
        ),
        nullable=False,
        index=True
    )


    # Usuário do SAVANNAZ que escreveu o comentário.
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )


    # Texto livre do comentário.
    content = Column(
        Text,
        nullable=False
    )


    # Momento original da criação.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True
    )


    # Momento da última alteração.
    #
    # Inicialmente será igual ao momento de criação e será
    # atualizado automaticamente caso futuramente permitamos
    # edição do comentário.
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )


class ProjectCommentAttachment(Base):
    """Imagem anexada a um comentário de projeto.

    O caminho físico nunca é exposto pela API. Um anexo nasce pendente e só
    passa a pertencer a um comentário depois que esse comentário é persistido
    pelo mesmo usuário e no mesmo projeto.
    """

    __tablename__ = "project_comment_attachments"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(
        Integer,
        ForeignKey("automation_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    comment_id = Column(
        Integer,
        ForeignKey("project_comments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    uploaded_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    original_name = Column(String(255), nullable=False)
    media_type = Column(String(64), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    storage_key = Column(String(160), nullable=False, unique=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True,
    )
