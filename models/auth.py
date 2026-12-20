"""Modelos SQLAlchemy: Usuários, desafios de autenticação, perfis, permissões, rate limit e sessões."""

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
# USUÁRIOS
# ============================================================

class User(Base):
    # Define o nome da tabela que será criada no SQLite.
    __tablename__ = "users"

    # Identificador único do usuário.
    # É a chave primária da tabela.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nome utilizado pelo usuário para fazer login.
    # unique=True impede dois usuários com o mesmo username.
    # nullable=False significa que esse campo é obrigatório.
    username = Column(
        String,
        unique=True,
        nullable=False,
        index=True
    )

    # Guarda a senha de forma segura através de um hash.
    # A senha original NÃO será armazenada aqui.
    password_hash = Column(
        String,
        nullable=False
    )

    # Nome de identificação do usuário no sistema.
    # Pode ser diferente do username utilizado no login.
    name = Column(
        String,
        nullable=False
    )

    # Indica se o usuário está ativo.
    # 1 = ativo
    # 0 = desativado
    is_active = Column(
        Integer,
        nullable=False,
        default=1
    )

    # Controles de primeiro acesso e autenticação em dois fatores. Instalações
    # existentes são preservadas pela migração; novos usuários exigem MFA.
    must_change_password = Column(Integer, nullable=False, default=0, server_default=text("0"))
    mfa_required = Column(Integer, nullable=False, default=1, server_default=text("1"))
    mfa_enabled = Column(Integer, nullable=False, default=0, server_default=text("0"))
    mfa_secret_encrypted = Column(Text, nullable=True)
    mfa_recovery_codes_hashes = Column(Text, nullable=True)
    mfa_enrolled_at = Column(DateTime, nullable=True)
    password_changed_at = Column(DateTime, nullable=True)
    # Validade da senha inicial. Preenchida = ainda não fez o primeiro acesso.
    initial_password_expires_at = Column(DateTime, nullable=True)

    # Código de acesso por e-mail. ``email_normalized`` (minúsculas) é a
    # cópia única; ``email`` fica como a pessoa digitou.
    email = Column(String(length=254), nullable=True)
    email_normalized = Column(String(length=254), nullable=True, unique=True)
    # totp = aplicativo autenticador; email = código enviado por e-mail.
    second_factor = Column(String(length=16), nullable=False, default="totp", server_default=text("'totp'"))

    # Idioma escolhido pela pessoa; vazio segue o padrão da empresa.
    locale = Column(String(length=16), nullable=True)

    # Guarda automaticamente a data e hora
    # em que o usuário foi criado.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )


class UserAuthChallenge(Base):
    """Desafio de curta duração usado antes de uma sessão completa existir."""

    __tablename__ = "user_auth_challenges"

    id = Column(Integer, primary_key=True, index=True)
    token_hash = Column(String(length=64), nullable=False, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    phase = Column(String(length=32), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    attempts = Column(Integer, nullable=False, default=0, server_default=text("0"))
    consumed_at = Column(DateTime, nullable=True)
    pending_secret_encrypted = Column(Text, nullable=True)
    # Código por e-mail: só o HMAC dele, a validade e o controle de envios.
    email_code_hash = Column(String(length=64), nullable=True)
    email_code_expires_at = Column(DateTime, nullable=True)
    email_sent_at = Column(DateTime, nullable=True)
    email_sends = Column(Integer, nullable=False, default=0, server_default=text("0"))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP"))


# ============================================================
# ROLES
# ============================================================

class Role(Base):
    """
    Representa um perfil de acesso do Control Room.

    Uma Role agrupa permissões que poderão ser atribuídas
    a vários usuários.

    Um usuário também poderá possuir várias Roles.
    """

    __tablename__ = "roles"

    # Identificador único da Role.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Nome da Role.
    #
    # Exemplos:
    # - Administrador
    # - Operador
    # - Analista
    name = Column(
        String,
        unique=True,
        nullable=False,
        index=True
    )

    # Descrição opcional da Role.
    description = Column(
        String,
        nullable=True
    )

    # Data e hora de criação da Role.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )


# ============================================================
# RELAÇÃO USUÁRIO ↔ ROLE
# ============================================================

class UserRole(Base):
    """
    Tabela intermediária da relação muitos-para-muitos
    entre usuários e Roles.

    Um usuário pode possuir várias Roles.

    Uma Role pode pertencer a vários usuários.
    """

    __tablename__ = "user_roles"


    # ========================================================
    # INTEGRIDADE DA ASSOCIAÇÃO USUÁRIO ↔ ROLE
    # ========================================================
    #
    # Um usuário pode possuir várias Roles, porém a mesma Role
    # não pode ser associada duas vezes ao mesmo usuário.
    #
    # Esta constraint é necessária no banco de dados porque
    # somente verificar a existência da associação no Python
    # não protege contra duas requisições concorrentes.
    # ========================================================

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "role_id",
            name="uq_user_roles_user_role",
        ),
    )

    # Identificador interno do relacionamento.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Usuário associado à Role.
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Role associada ao usuário.
    role_id = Column(
        Integer,
        ForeignKey("roles.id"),
        nullable=False,
        index=True
    )




    # ============================================================
# PERMISSÕES GENÉRICAS DO CONTROL ROOM
# ============================================================

class Permission(Base):
    """
    Representa uma permissão disponível no Control Room.

    A permissão é composta por:
    - resource: recurso/módulo do sistema.
    - action: ação permitida nesse recurso.

    Exemplos:
        Agents + view
        Agents + create
        Executions + cancel
        Vault + use

    As permissões são armazenadas como dados no banco.
    Isso permite que as Roles sejam totalmente customizáveis,
    sem precisar criar uma Role específica no código.
    """

    __tablename__ = "permissions"

    # Identificador único da permissão.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Recurso do Control Room ao qual a permissão pertence.
    #
    # Exemplos:
    # - agents
    # - executions
    # - schedules
    # - vault
    resource = Column(
        String,
        nullable=False,
        index=True
    )

    # Ação permitida sobre o recurso.
    #
    # Exemplos:
    # - view
    # - create
    # - edit
    # - delete
    # - execute
    # - cancel
    # - use
    action = Column(
        String,
        nullable=False,
        index=True
    )


class RolePermission(Base):
    """
    Relaciona uma Role às permissões que ela possui.

    Uma Role pode possuir várias permissões.
    Uma mesma permissão pode ser utilizada por várias Roles.
    """

    __tablename__ = "role_permissions"

    # ========================================================
    # INTEGRIDADE DA ASSOCIAÇÃO ROLE ↔ PERMISSION
    # ========================================================
    #
    # Uma Role pode possuir várias permissões, mas a mesma
    # Permission não pode aparecer duas vezes na mesma Role.
    #
    # A garantia precisa existir no PostgreSQL para também
    # proteger operações concorrentes.
    # ========================================================

    __table_args__ = (
        UniqueConstraint(
            "role_id",
            "permission_id",
            name="uq_role_permissions_role_permission",
        ),
    )

    # Identificador interno do relacionamento.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Role que receberá a permissão.
    role_id = Column(
        Integer,
        ForeignKey("roles.id"),
        nullable=False,
        index=True
    )

    # Permissão concedida à Role.
    permission_id = Column(
        Integer,
        ForeignKey("permissions.id"),
        nullable=False,
        index=True
    )



# ============================================================
# RATE LIMIT DE AUTENTICAÇÃO
# ============================================================

class AuthRateLimit(Base):
    """
    Armazena o estado persistente do rate limit utilizado
    pelos endpoints públicos de autenticação.

    A chave lógica do controle é:

        username + ip_address

    Isso permite compartilhar o estado entre diferentes
    processos ou instâncias do Control Room que utilizem
    o mesmo PostgreSQL.

    O registro NÃO armazena senha, token ou session_id.
    """

    __tablename__ = "auth_rate_limits"

    __table_args__ = (
        UniqueConstraint(
            "username",
            "ip_address",
            name="uq_auth_rate_limits_username_ip",
        ),
    )

    # Identificador interno do registro.
    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Username normalizado utilizado na tentativa.
    #
    # Não existe ForeignKey para users porque também precisamos
    # contabilizar tentativas contra usernames inexistentes.
    username = Column(
        String,
        nullable=False,
        index=True,
    )

    # Endereço IP de origem da tentativa.
    ip_address = Column(
        String,
        nullable=False,
        index=True,
    )

    # Quantidade de falhas consecutivas registradas para
    # esta combinação username + IP.
    failed_attempts = Column(
        Integer,
        nullable=False,
        default=0,
    )

    # Momento da falha de autenticação mais recente.
    last_failed_at = Column(
        DateTime,
        nullable=True,
    )

    # Enquanto este campo estiver no futuro, novas tentativas
    # para a combinação username + IP deverão receber HTTP 429.
    blocked_until = Column(
        DateTime,
        nullable=True,
        index=True,
    )

    # Data de criação do registro de controle.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    # Última alteração do estado do rate limit.
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
# ============================================================
# SESSÕES DOS USUÁRIOS
# ============================================================

class UserSession(Base):
    # Define a tabela que armazenará as sessões
    # dos usuários autenticados.
    __tablename__ = "user_sessions"

    # Identificador interno da sessão no banco.
    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # SHA-256 do identificador aleatório da sessão do navegador.
    #
    # O valor original vai somente no cookie HttpOnly utilizado
    # pelo Frontend; o banco guarda apenas o hash
    # (auth.session_credentials.hash_credencial).
    session_id = Column(
        String,
        unique=True,
        nullable=True,
        index=True
    )

    # Token independente utilizado para autenticação
    # através de Authorization: Bearer <token>.
    #
    # Esse token NÃO é o mesmo session_id.
    #
    # Ele será utilizado pelo Swagger e por clientes
    # de API que precisarem autenticar diretamente.
    #
    # Assim como session_id, o banco guarda somente o SHA-256
    # do token entregue ao cliente.
    access_token = Column(
        String,
        unique=True,
        nullable=True,
        index=True
    )

    # Identifica o usuário dono da sessão.
    #
    # Esse campo referencia o usuário cadastrado
    # na tabela "users".
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    # Data e hora em que a sessão foi criada.
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    # Data e hora em que a sessão irá expirar.
    expires_at = Column(
        DateTime,
        nullable=False
    )

    # Indica se a sessão foi revogada.
    #
    # 0 = sessão válida
    # 1 = sessão revogada
    revoked = Column(
        Integer,
        nullable=False,
        default=0
    )

    # Última ação real da pessoa no navegador (POST /auth/activity).
    #
    # A sessão do navegador expira depois de 30 minutos sem uso.
    # As atualizações automáticas das telas não alteram este campo.
    # Fica vazio nos tokens da API, que expiram só por tempo total.
    last_activity_at = Column(
        DateTime,
        nullable=True
    )

    # Motivo da revogação, quando conhecido:
    # logout, replaced (login em outro computador), idle ou expired.
    revoked_reason = Column(
        String(32),
        nullable=True
    )
