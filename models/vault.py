"""Modelos SQLAlchemy: Pastas, credenciais e campos do Vault."""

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
# VAULT
# ============================================================

class VaultFolder(Base):
    """
    Representa uma pasta dentro do Vault.

    Permite criar uma estrutura hierárquica, por exemplo:

    Credenciais
    └── Empresa 1
        ├── Financeiro
        └── RH
    """

    __tablename__ = "vault_folders"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    name = Column(
        String,
        nullable=False
    )

    # Permite uma pasta ficar dentro de outra pasta.
    # NULL significa que é uma pasta raiz.
    parent_id = Column(
        Integer,
        ForeignKey("vault_folders.id"),
        nullable=True
    )


class VaultCredential(Base):
    """
    Representa uma credencial cadastrada dentro
    de uma pasta do Vault.

    Exemplo:

    Empresa 1
    └── Financeiro
        └── usuario_1
    """

    __tablename__ = "vault_credentials"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    name = Column(
        String,
        nullable=False
    )


    # ========================================================
    # ESCOPO DA CREDENCIAL
    # ========================================================
    #
    # automation:
    #     credencial tradicional utilizada por Robots.
    #
    # device:
    #     identidade utilizada por um Agent para autenticação
    #     ou desbloqueio de sessão Windows.
    #
    # As credenciais já existentes serão consideradas
    # automaticamente como "automation".
    # ========================================================

    scope = Column(
        String,
        nullable=False,
        default="automation",
        index=True,
    )


    # ========================================================
    # TIPO DA CREDENCIAL
    # ========================================================
    #
    # generic:
    #     credenciais livres existentes hoje no Vault.
    #
    # windows:
    #     identidade Windows utilizada pelos Devices.
    #
    # Futuramente poderemos acrescentar outros tipos sem criar
    # uma nova tabela de credenciais.
    # ========================================================

    credential_type = Column(
        String,
        nullable=False,
        default="generic",
        index=True,
    )

    # ========================================================
    # PASTA DA CREDENCIAL
    # ========================================================
    #
    # Credenciais de Automação continuam pertencendo a uma pasta.
    #
    # Credenciais de Device não precisam participar da árvore
    # organizacional utilizada atualmente pelo Vault:
    #
    #     scope = "automation" -> folder_id preenchido
    #     scope = "device"     -> folder_id pode ser NULL
    #
    # A validação dessa regra será feita também no service.
    # ========================================================

    folder_id = Column(
        Integer,
        ForeignKey(
            "vault_folders.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    created_at = Column(
        DateTime,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        nullable=False
    )


class VaultField(Base):
    """
    Representa um campo pertencente a uma credencial.

    Exemplo:

    usuario_1
    ├── Username
    ├── Password
    ├── Host
    └── Token

    Cada campo decide individualmente se é secreto.
    """

    __tablename__ = "vault_fields"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    # Credencial à qual este campo pertence.
    credential_id = Column(
        Integer,
        ForeignKey("vault_credentials.id"),
        nullable=False
    )

    # Nome do campo.
    # Exemplo: Username, Password, Host, Token.
    name = Column(
        String,
        nullable=False
    )

    # Valor armazenado.
    #
    # Se is_secret = False:
    #     valor normal.
    #
    # Se is_secret = True:
    #     valor criptografado com AES-256-GCM.
    value = Column(
        Text,
        nullable=False
    )

    # Define se este campo deve ser tratado como secreto.
    is_secret = Column(
        Boolean,
        nullable=False,
        default=False
    )

    # Versão da criptografia utilizada.
    # Começaremos com a versão 1.
    encryption_version = Column(
        Integer,
        nullable=False,
        default=1
    )

    created_at = Column(
        DateTime,
        nullable=False
    )

    updated_at = Column(
        DateTime,
        nullable=False
    )
