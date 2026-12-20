"""E-mail da própria ferramenta: uma linha só, usada pelo servidor."""

from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text

from database import Base


class EmailSettings(Base):
    __tablename__ = "email_settings"
    __table_args__ = (CheckConstraint("id = 1", name="ck_email_settings_single_row"),)

    id = Column(Integer, primary_key=True, autoincrement=False, default=1)

    host = Column(String(253), nullable=False)
    port = Column(Integer, nullable=False)
    security = Column(String(16), nullable=False)  # starttls | ssl | none
    from_name = Column(String(120), nullable=False, default="")
    from_address = Column(String(254), nullable=False)

    auth_mode = Column(String(16), nullable=False)  # none | password | oauth
    username = Column(String(254), nullable=False, default="")
    # Digitado: criptografado com a chave mestra do Vault. Da credencial:
    # só a referência; o valor é lido na hora do envio.
    secret_encrypted = Column(Text, nullable=True)
    vault_credential_id = Column(Integer, ForeignKey("vault_credentials.id", ondelete="SET NULL"), nullable=True)
    vault_username_field = Column(String(255), nullable=True)
    vault_secret_field = Column(String(255), nullable=True)
    # De variáveis globais: o nome como cadastrado, que não muda depois de criado.
    username_variable = Column(String(64), nullable=True)
    secret_variable = Column(String(64), nullable=True)
    oauth_token_url = Column(String(500), nullable=False, default="")
    oauth_client_id = Column(String(255), nullable=False, default="")
    oauth_scope = Column(String(500), nullable=False, default="")

    code_minutes = Column(Integer, nullable=False, default=10)
    code_attempts = Column(Integer, nullable=False, default=5)
    resend_seconds = Column(Integer, nullable=False, default=60)

    # Último teste de envio com sucesso desta configuração.
    tested_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
