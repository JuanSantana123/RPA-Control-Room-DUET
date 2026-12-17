"""Modelos SQLAlchemy dos Assistentes do SAVANNAZ Baboon.

Um Assistente é um chatbot montado por formulário (nome, instruções,
fontes, provedor de IA e papéis). As respostas usam trechos buscados
em Fontes: pacotes ZIP com código Python escrito pela TI.

Regras de segurança refletidas nestes modelos:

    - os dados consultados ficam na origem (banco, pasta de rede);
      o Lion guarda só a pergunta, a resposta e as referências citadas;
    - a referência usada para baixar um arquivo fica só no servidor;
      a tela recebe um identificador e o nome de exibição;
    - a chave de API do provedor é guardada criptografada com a
      chave mestra do Vault e nunca volta para a tela;
    - uma versão de Fonte é imutável e tem SHA-256 conferido antes
      de cada execução;
    - um Assistente sem papéis ou não publicado não aparece para
      ninguém na conversa.

As tabelas não usam o nome "agents": no Lion essa palavra
significa Devices (Cheetah).
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from database import Base


# Tipos de provedor aceitos:
#     anthropic          -> API do Claude;
#     openai_compatible  -> qualquer API no formato da OpenAI
#                           (GPT, Gemini, Ollama, LM Studio...).
AI_PROVIDER_KINDS = ("anthropic", "openai_compatible")

# Profundidade máxima da árvore de pastas dos assistentes.
ASSISTANT_FOLDER_MAX_DEPTH = 6


# ============================================================
# PROVEDORES DE IA
# ============================================================

class BaboonAiProvider(Base):
    """Conexão com um provedor de IA. A chave fica criptografada."""

    __tablename__ = "baboon_ai_providers"

    __table_args__ = (
        CheckConstraint(
            "kind IN ('anthropic', 'openai_compatible')",
            name="ck_baboon_ai_providers_kind",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(80), nullable=False, unique=True)

    # Só informativo, derivado do endereço (mantido por uma versão para
    # compatibilidade): o comportamento vem do molde.
    kind = Column(String(20), nullable=False)

    # Identificador do modelo (ex.: claude-opus-5-5, gpt-5, llama3).
    # Aceita {{global:NOME}}, como base_url e template: aqui fica o texto
    # escrito; o valor entra só no uso (baboon/provider_values.py).
    model = Column(String(80), nullable=False)

    # Endereço base da API (ex.: https://api.anthropic.com/v1,
    # http://127.0.0.1:11434/v1). O molde diz o caminho depois dele.
    base_url = Column(String(300), nullable=True)

    # Molde do provedor (baboon/provider_template.py): como montar o
    # pedido e onde ler a resposta. Nenhum provedor fica fixo no código.
    template = Column(JSONB, nullable=False)

    # Chave de API criptografada (AES-256-GCM, chave mestra do Vault,
    # associated_data "baboon_provider:{id}"). Nunca exibida.
    api_key_encrypted = Column(Text, nullable=True)

    # Chave vinda do Cofre, no lugar da digitada: credencial + nome do
    # campo (o Cofre recria os campos ao editar, então o id não serve).
    # vault_field_name preenchido e credencial nula = a credencial foi
    # excluída: o uso dá erro, nunca vira um pedido sem chave.
    vault_credential_id = Column(
        Integer,
        ForeignKey("vault_credentials.id", ondelete="SET NULL"),
        nullable=True,
    )
    vault_field_name = Column(Text, nullable=True)

    # Só quando base_url usa {{global:NOME}}: o servidor (esquema e host)
    # que valia quando o provedor foi salvo. Se a variável passar a
    # apontar para outro, a chave não sai até alguém salvar de novo.
    confirmed_origin = Column(String(300), nullable=True)

    # Liberado na tela, com confirmação digitada e auditoria: o molde
    # pode pôr {chave} depois do "?" em pedido.caminho. Desligado, a
    # chave só vai em cabeçalho.
    key_in_url = Column(Boolean, nullable=False, default=False, server_default="false")

    # "Este provedor age": a IA dele pode agir (ex.: usar um computador
    # na nuvem do provedor). Ligado na tela com confirmação digitada;
    # só pode ser usado por assistentes com "Pode agir".
    acts = Column(Boolean, nullable=False, default=False, server_default="false")

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    updated_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class BaboonAssistantSettings(Base):
    """
    Linha única com os limites padrão das perguntas e os tetos.

    Sem esta linha valem os padrões do código (e
    SAVANNAZ_ASSISTANTS_QUESTIONS_PER_MINUTE como valor inicial).
    Mudar um teto exige confirmação digitada e fica na auditoria.
    """

    __tablename__ = "baboon_assistant_settings"

    __table_args__ = (
        CheckConstraint("id = 1", name="ck_baboon_assistant_settings_single_row"),
    )

    id = Column(Integer, primary_key=True)

    # Padrões de cada pergunta (o assistente pode ter exceção).
    max_tool_calls = Column(Integer, nullable=False)
    call_timeout_seconds = Column(Integer, nullable=False)
    answer_deadline_seconds = Column(Integer, nullable=False)
    max_response_mb = Column(Integer, nullable=False)
    questions_per_minute = Column(Integer, nullable=False)

    # Tetos: nenhum padrão ou exceção passa deles.
    ceiling_tool_calls = Column(Integer, nullable=False)
    ceiling_deadline_seconds = Column(Integer, nullable=False)
    ceiling_response_mb = Column(Integer, nullable=False)

    # Segundos de cada operação de uma Fonte na máquina de IA.
    source_tool_timeout_seconds = Column(Integer, nullable=False, default=20, server_default="20")
    source_answer_timeout_seconds = Column(Integer, nullable=False, default=150, server_default="150")
    source_download_timeout_seconds = Column(Integer, nullable=False, default=60, server_default="60")

    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    updated_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


# ============================================================
# FONTES DE DADOS (CÓDIGO PYTHON DA TI)
# ============================================================

class BaboonSource(Base):
    """
    Fonte de dados. O código fica nas versões; aqui ficam o nome,
    a configuração sem segredo e a credencial opcional do Vault.
    """

    __tablename__ = "baboon_sources"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(80), nullable=False, unique=True)

    description = Column(String(500), nullable=True)

    # JSON entregue ao código da fonte (ex.: caminho da pasta).
    # Não deve conter segredos: para isso existe a credencial.
    config_json = Column(Text, nullable=False, default="{}")

    # Funções do fonte.py marcadas como "age" (mudam algo fora do
    # Lion). As outras só leem. Uma função que age só roda em
    # assistente com "Pode agir" e com aprovação de quem conversa.
    acting_tools = Column(JSONB, nullable=False, default=list, server_default="[]")

    # Credencial opcional do Vault, descriptografada só na hora de
    # executar e entregue ao código pela entrada padrão.
    vault_credential_id = Column(
        Integer,
        ForeignKey("vault_credentials.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonSourceVersion(Base):
    """Versão imutável do pacote ZIP de uma Fonte."""

    __tablename__ = "baboon_source_versions"

    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "version_number",
            name="uq_baboon_source_versions_number",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    source_id = Column(
        Integer,
        ForeignKey("baboon_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    version_number = Column(Integer, nullable=False)

    # SHA-256 do ZIP. Também é o nome do arquivo no armazenamento,
    # que nunca é exibido.
    sha256 = Column(String(64), nullable=False)

    size_bytes = Column(Integer, nullable=False)

    original_filename = Column(String(255), nullable=False)

    notes = Column(String(500), nullable=True)

    # O que o fonte.py oferece, lido na publicação (sem executar):
    # {"tools": [{"name", "description"}], "responder": bool,
    #  "baixar": bool}. NULL nas versões publicadas antes disso:
    # valem como só "buscar" + "baixar".
    capabilities_json = Column(Text, nullable=True)

    published_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    published_at = Column(DateTime, nullable=False, default=datetime.utcnow)


# ============================================================
# ASSISTENTES
# ============================================================

class BaboonAssistantFolder(Base):
    """
    Pasta para organizar assistentes. parent_id NULL é raiz.

    Pasta só é apagada vazia (sem subpastas e sem assistentes):
    as chaves estrangeiras usam RESTRICT para garantir isso
    também no banco.
    """

    __tablename__ = "baboon_assistant_folders"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(80), nullable=False)

    parent_id = Column(
        Integer,
        ForeignKey("baboon_assistant_folders.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonAssistant(Base):
    """Chatbot montado por formulário, sem código."""

    __tablename__ = "baboon_assistants"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(80), nullable=False, unique=True)

    description = Column(String(500), nullable=True)

    # Instruções de comportamento enviadas à IA.
    instructions = Column(Text, nullable=False, default="")

    provider_id = Column(
        Integer,
        ForeignKey("baboon_ai_providers.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Novo assistente nasce não publicado.
    published = Column(Boolean, nullable=False, default=False)

    # Versão publicada (produção) usada por quem conversa. Os campos
    # desta tabela são o rascunho: editar não muda a versão publicada.
    published_release_id = Column(
        Integer,
        ForeignKey("baboon_assistant_releases.id", ondelete="SET NULL", use_alter=True,
                   name="fk_baboon_assistants_published_release"),
        nullable=True,
    )

    # "Pode agir": liberado com confirmação digitada. Sem ele, o
    # assistente não usa provedor que age nem funções que agem.
    can_act = Column(Boolean, nullable=False, default=False, server_default="false")

    # Exceções opcionais aos limites da configuração. NULL = usa a
    # configuração. Na pergunta, nunca passam dos tetos atuais.
    max_tool_calls = Column(Integer, nullable=True)
    answer_deadline_seconds = Column(Integer, nullable=True)

    # Pasta onde o assistente aparece. NULL = raiz.
    folder_id = Column(
        Integer,
        ForeignKey("baboon_assistant_folders.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonAssistantRelease(Base):
    """
    Versão publicada de um assistente: cópia congelada do rascunho.

    Guarda instruções, limites, "Pode agir", o provedor (molde,
    modelo e endereço daquele momento) e a versão exata de cada Fonte.
    A chave de API e os papéis continuam valendo na hora.
    """

    __tablename__ = "baboon_assistant_releases"

    __table_args__ = (
        UniqueConstraint("assistant_id", "version_number", name="uq_baboon_assistant_release_number"),
    )

    id = Column(Integer, primary_key=True, index=True)

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    version_number = Column(Integer, nullable=False)

    snapshot = Column(JSONB, nullable=False)

    published_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    published_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonAssistantRole(Base):
    """Papel que pode conversar com o assistente."""

    __tablename__ = "baboon_assistant_roles"

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        primary_key=True,
    )

    role_id = Column(
        Integer,
        ForeignKey("roles.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class BaboonAssistantSource(Base):
    """Fonte consultada pelo assistente."""

    __tablename__ = "baboon_assistant_sources"

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        primary_key=True,
    )

    source_id = Column(
        Integer,
        ForeignKey("baboon_sources.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class BaboonAssistantDevice(Base):
    """Máquina de IA (Device) por onde o assistente roda.

    Escolhida no assistente; máquina nova nunca entra sozinha.
    """

    __tablename__ = "baboon_assistant_devices"

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        primary_key=True,
    )

    agent_id = Column(
        String,
        ForeignKey("agents.agent_id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


# ============================================================
# CONVERSAS
# ============================================================

class BaboonConversation(Base):
    """Conversa de uma pessoa com um assistente."""

    __tablename__ = "baboon_conversations"

    id = Column(Integer, primary_key=True, index=True)

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    title = Column(String(120), nullable=False)

    # Conversa de teste do rascunho: só quem edita o assistente vê.
    is_draft = Column(Boolean, nullable=False, default=False, server_default="false")

    # Sessão aberta no provedor (molde com "sessao"): valores guardados
    # dos passos, como o id da sessão. Nunca a chave.
    provider_state = Column(JSONB, nullable=True)

    # Ação esperando Aprovar/Negar de quem conversa. Sobrevive a um
    # reinício do Lion; vence em pending_expires_at.
    pending_action = Column(JSONB, nullable=True)
    pending_expires_at = Column(DateTime, nullable=True, index=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Usada pela retenção: conversas sem atividade há mais tempo
    # que o configurado são apagadas.
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)


class BaboonMessage(Base):
    """Mensagem de uma conversa."""

    __tablename__ = "baboon_messages"

    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="ck_baboon_messages_role",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    conversation_id = Column(
        Integer,
        ForeignKey("baboon_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    role = Column(String(20), nullable=False)

    content = Column(Text, nullable=False)

    # Avisos exibidos com a resposta (ex.: fonte indisponível), em JSON.
    notices_json = Column(Text, nullable=True)

    # Imagens devolvidas pelo provedor (ex.: tela do computador da IA),
    # em JSON: lista de data:image/png|jpeg|webp;base64. Nunca um
    # endereço remoto.
    images_json = Column(Text, nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonMessageReference(Base):
    """
    Arquivo devolvido por uma Fonte durante a conversa.

    Só referências gravadas aqui podem ser baixadas, e só pela
    dona da conversa. O valor de `reference` vai apenas para o
    código da Fonte; nunca é exibido.
    """

    __tablename__ = "baboon_message_references"

    id = Column(Integer, primary_key=True, index=True)

    conversation_id = Column(
        Integer,
        ForeignKey("baboon_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    message_id = Column(
        Integer,
        ForeignKey("baboon_messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    source_id = Column(
        Integer,
        ForeignKey("baboon_sources.id", ondelete="CASCADE"),
        nullable=False,
    )

    display_name = Column(String(255), nullable=False)

    reference = Column(Text, nullable=False)

    # Verdadeiro quando a IA citou este arquivo na resposta.
    cited = Column(Boolean, nullable=False, default=False)


# ============================================================
# AUDITORIA
# ============================================================

class BaboonAssistantAuditEvent(Base):
    """Evento consultável dos Assistentes (uso e configuração)."""

    __tablename__ = "baboon_assistant_audit_events"

    id = Column(Integer, primary_key=True, index=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)

    event = Column(String(60), nullable=False, index=True)

    # allowed, denied, error, changed.
    outcome = Column(String(20), nullable=False)

    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    actor_username = Column(String(150), nullable=True)

    assistant_id = Column(Integer, nullable=True, index=True)

    source_id = Column(Integer, nullable=True)

    detail = Column(String(500), nullable=True)

    client_ip = Column(String(64), nullable=True)

    request_id = Column(String(128), nullable=True)
