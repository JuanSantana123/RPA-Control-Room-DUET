"""Modelos SQLAlchemy das variáveis globais.

Uma variável global é um valor de configuração (não secreto) cadastrado
uma vez no Lion e entregue, como variável de ambiente, só aos Robots que
a declaram em ``savannaz-variables.json``. Senhas e tokens ficam no Vault.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from database import Base


class GlobalVariable(Base):
    __tablename__ = "global_variables"

    id = Column(Integer, primary_key=True, index=True)

    # Nome como o operador digitou; não muda depois de criado.
    name = Column(String(64), nullable=False)

    # Nome em minúsculas: impede "Email" e "email" ao mesmo tempo,
    # porque no Windows as variáveis de ambiente não diferenciam maiúsculas.
    name_normalized = Column(String(64), nullable=False, unique=True)

    value = Column(Text, nullable=False)
    comment = Column(String(500), nullable=False, default="", server_default="")

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class GlobalVariableEvent(Base):
    """Histórico de criação, edição e exclusão.

    Guarda o nome, e não uma chave estrangeira, para o histórico
    continuar legível depois que a variável é excluída.
    """

    __tablename__ = "global_variable_events"

    id = Column(Integer, primary_key=True, index=True)
    variable_name = Column(String(64), nullable=False, index=True)
    action = Column(String(16), nullable=False)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    old_comment = Column(String(500), nullable=True)
    new_comment = Column(String(500), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
