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
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR

from database import Base


# Tipos de provedor aceitos:
#     anthropic          -> API do Claude;
#     openai_compatible  -> qualquer API no formato da OpenAI
#                           (GPT, Gemini, Ollama, LM Studio...).
AI_PROVIDER_KINDS = ("anthropic", "openai_compatible")

# Profundidade máxima da árvore de pastas dos assistentes.
ASSISTANT_FOLDER_MAX_DEPTH = 6

# Níveis de acesso de um papel a uma base de conhecimento:
#     ler         -> vê a base e os documentos; a busca usa a base;
#     contribuir  -> também põe, revoga e reprocessa documentos;
#     promover    -> também muda a base, seus papéis e exclui.
KNOWLEDGE_LEVELS = ("ler", "contribuir", "promover")

# Estados de um documento da base.
KNOWLEDGE_DOCUMENT_STATES = ("pendente", "processando", "pronta", "falha", "revogada")

# Uso de um provedor de IA: responder nos agentes ou preparar vetores.
AI_PROVIDER_PURPOSES = ("conversa", "embeddings", "documentos")

# Onde ficam os vetores de uma base: o banco padrão do Lion (pgvector),
# outro PostgreSQL com pgvector ou um serviço por HTTP (molde livre).
VECTOR_STORE_KINDS = ("lion", "postgres", "http")
VECTOR_STORE_CALL_VIA = ("lion", "maquinas_ia")
VECTOR_STATES = ("desligada", "pendente", "processando", "pronta", "falha")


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
        CheckConstraint(
            "purpose IN ('conversa', 'embeddings', 'documentos')",
            name="ck_baboon_ai_providers_purpose",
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

    # Modelos que o agente pode escolher, além do padrão (lista de texto
    # editável na tela; "Buscar modelos" só preenche esta lista).
    # NULL = só o modelo padrão.
    model_options = Column(JSONB, nullable=True)

    # "Este provedor age": a IA dele pode agir (ex.: usar um computador
    # na nuvem do provedor). Ligado na tela com confirmação digitada;
    # só pode ser usado por assistentes com "Pode agir".
    acts = Column(Boolean, nullable=False, default=False, server_default="false")

    # conversa = responde nos agentes; embeddings = transforma trechos
    # das bases em vetores. Um nunca faz o papel do outro.
    purpose = Column(String(12), nullable=False, default="conversa", server_default="conversa")

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    updated_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class BaboonVectorStore(Base):
    """
    Banco de vetores. Várias bases podem usar o mesmo; cada base escolhe o seu.

    - lion: o banco separado do Lion (pgvector), endereço vindo da
      configuração do servidor (SAVANNAZ_VECTOR_DATABASE_URL), nunca da tela;
    - postgres: outro PostgreSQL com pgvector (endereço sem senha;
      a senha fica criptografada ou no Cofre);
    - http: qualquer serviço (Qdrant, Pinecone, Weaviate...) por molde JSON.
    """

    __tablename__ = "baboon_vector_stores"

    __table_args__ = (
        CheckConstraint("kind IN ('lion', 'postgres', 'http')", name="ck_baboon_vector_stores_kind"),
        CheckConstraint("call_via IN ('lion', 'maquinas_ia')", name="ck_baboon_vector_stores_call_via"),
    )

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(80), nullable=False, unique=True)

    kind = Column(String(10), nullable=False)

    # http: endereço base do serviço; postgres: endereço sem senha.
    base_url = Column(String(300), nullable=True)

    # http: molde das operações (baboon/vector_store_template.py).
    template = Column(JSONB, nullable=True)

    # Senha ou chave criptografada (associated_data "baboon_vector_store:{id}").
    api_key_encrypted = Column(Text, nullable=True)

    vault_credential_id = Column(
        Integer,
        ForeignKey("vault_credentials.id", ondelete="SET NULL"),
        nullable=True,
    )
    vault_field_name = Column(Text, nullable=True)

    key_in_url = Column(Boolean, nullable=False, default=False, server_default="false")

    # Quem chama o serviço: o próprio Lion ou as máquinas de IA (Cheetah),
    # para quando só elas alcançam o serviço.
    call_via = Column(String(12), nullable=False, default="lion", server_default="lion")

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    updated_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class BaboonVectorCleanup(Base):
    """
    Vetores a apagar num banco de vetores (documento tirado, base excluída
    ou refeita). document_id nulo = apagar a coleção inteira.
    Fica aqui até o banco confirmar; assim nada sobra solto.
    """

    __tablename__ = "baboon_vector_cleanup"

    id = Column(Integer, primary_key=True, index=True)

    vector_store_id = Column(
        Integer,
        ForeignKey("baboon_vector_stores.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    collection = Column(String(120), nullable=False)

    document_id = Column(Integer, nullable=True)

    attempts = Column(Integer, nullable=False, default=0, server_default="0")

    last_error = Column(String(300), nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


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
        CheckConstraint(
            "pdf_reader_location IN ('lion', 'cheetah')",
            name="ck_baboon_assistant_settings_pdf_reader_location",
        ),
        CheckConstraint(
            "pdf_reader IN ('pypdf', 'pdfminer', 'pypdfium2', 'externo', 'proprio')",
            name="ck_baboon_assistant_settings_pdf_reader",
        ),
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

    # "Telas novas de Agentes": ligado por quem gerencia, para todos.
    new_screens = Column(Boolean, nullable=False, default=False, server_default="false")

    # Bases de conhecimento: tamanho de um arquivo subido e leitura de site.
    knowledge_max_file_mb = Column(Integer, nullable=False, default=50, server_default="50")
    site_max_mb = Column(Integer, nullable=False, default=10, server_default="10")
    site_timeout_seconds = Column(Integer, nullable=False, default=30, server_default="30")
    site_max_redirects = Column(Integer, nullable=False, default=5, server_default="5")

    # Anexos do chat (privados de cada pedido). Tipos: lista de
    # "pdf", "docx", "xlsx", "txt", "csv", "md", "html".
    attachment_types = Column(JSONB, nullable=True)
    attachment_max_mb = Column(Integer, nullable=False, default=20, server_default="20")
    attachment_max_files = Column(Integer, nullable=False, default=5, server_default="5")
    attachment_expiry_days = Column(Integer, nullable=False, default=7, server_default="7")
    # Quanto texto dos anexos vai para a IA por pergunta (caracteres).
    attachment_text_max_chars = Column(Integer, nullable=False, default=100000, server_default="100000")

    # Filtro de conteúdo da empresa, conferido por código em toda pergunta
    # e resposta de todos os agentes: {"blocked_terms": [...], "mask":
    # ["cpf", "email", "cartao"]}. Vazio = sem filtro.
    content_filter = Column(JSONB, nullable=True)

    # Leitura de arquivos e sites: onde ("lion" ou "cheetah", a máquina
    # de IA), para todos os tipos, e qual leitor de PDF. "externo" usa um provedor de
    # documentos (molde livre), guardado em pdf_reader_provider_id.
    pdf_reader_location = Column(String(10), nullable=False, default="lion", server_default="lion")
    pdf_reader = Column(String(12), nullable=False, default="pypdf", server_default="pypdf")
    pdf_reader_provider_id = Column(
        Integer,
        ForeignKey("baboon_ai_providers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    # "proprio" usa o ZIP enviado pelo cliente.
    pdf_reader_package_id = Column(
        Integer,
        ForeignKey("baboon_pdf_reader_packages.id", ondelete="RESTRICT"),
        nullable=True,
    )
    # Segundos para ler um PDF na máquina de IA (OCR é demorado).
    pdf_reader_timeout_seconds = Column(Integer, nullable=False, default=300, server_default="300")

    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    updated_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class BaboonPdfReaderPackage(Base):
    """
    Leitor de PDF do cliente (ZIP com leitor.py), imutável.

    sha256 é o do pacote pronto para o Cheetah (ZIP enviado mais o
    fonte.py do SAVANNAZ), guardado junto dos pacotes das Fontes.
    """

    __tablename__ = "baboon_pdf_reader_packages"

    __table_args__ = (
        Index("uq_baboon_pdf_reader_packages_name", text("lower(name)"), unique=True),
        UniqueConstraint("sha256", name="uq_baboon_pdf_reader_packages_sha256"),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    sha256 = Column(String(64), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Fica mesmo se a pessoa sair do SAVANNAZ.
    created_by_username = Column(String(100), nullable=False)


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

    # Versão esperando as máquinas de IA ficarem prontas. Enquanto isso,
    # a publicada continua respondendo.
    pending_release_id = Column(
        Integer,
        ForeignKey("baboon_assistant_releases.id", ondelete="SET NULL", use_alter=True,
                   name="fk_baboon_assistants_pending_release"),
        nullable=True,
    )

    # "all" = espera todas as máquinas; "any" = basta uma pronta.
    pending_mode = Column(String(10), nullable=True)

    # "Pode agir": liberado com confirmação digitada. Sem ele, o
    # assistente não usa provedor que age nem funções que agem.
    can_act = Column(Boolean, nullable=False, default=False, server_default="false")

    # Exceções opcionais aos limites da configuração. NULL = usa a
    # configuração. Na pergunta, nunca passam dos tetos atuais.
    max_tool_calls = Column(Integer, nullable=True)
    answer_deadline_seconds = Column(Integer, nullable=True)

    # Modelo deste agente. NULL = o modelo do provedor.
    model = Column(String(80), nullable=True)

    # Fixo estrito: só o modelo escolhido responde. Ignora as reservas
    # e recusa resposta de outro modelo ("modelo trocado").
    strict_model = Column(Boolean, nullable=False, default=False, server_default="false")

    # Otimização: caracteres de cada resultado de ferramenta que vão
    # para a IA. NULL = sem corte.
    tool_result_max_chars = Column(Integer, nullable=True)

    # Otimização: caracteres das mensagens antigas que voltam para a IA.
    # NULL = vale só a quantidade (memory_turns).
    history_max_chars = Column(Integer, nullable=True)

    # Criatividade (0 a 2) enviada só se o molde do provedor tiver
    # {{criatividade}}. NULL = o padrão do provedor.
    creativity = Column(Float, nullable=True)

    # Saída: "text" (livre) ou "json" (conferido pelo esquema, se houver).
    output_format = Column(String(10), nullable=False, default="text", server_default="text")
    output_schema = Column(JSONB, nullable=True)

    # Proteções (regras fixas antes das instruções). Só quem gerencia
    # muda. NULL = o texto padrão do SAVANNAZ.
    guardrails = Column(Text, nullable=True)
    # Filtro de conteúdo próprio do agente, somado ao da empresa (nunca o
    # desliga): {"blocked_terms": [...], "mask": [...], "topic_terms": [...]}.
    content_filter = Column(JSONB, nullable=True)

    # Ícone (nome de um ícone do sistema) e responsável. NULL = nenhum.
    icon = Column(String(40), nullable=True)
    owner_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Memória da conversa: "none" (só a pergunta), "turns" (últimos N
    # turnos; NULL = o padrão de hoje) ou "summary" (resumo + últimos).
    memory_mode = Column(String(10), nullable=False, default="turns", server_default="turns")
    memory_turns = Column(Integer, nullable=True)

    # Perguntas prontas mostradas no chat vazio (lista de textos, até 10).
    starter_prompts = Column(JSONB, nullable=True)

    # Modelo reserva: usado só quando o provedor falha (tempo, 5xx,
    # 429). NULL = desligado.
    fallback_model = Column(String(80), nullable=True)
    # Provedores reserva, na ordem de uso, tentados depois do modelo
    # reserva: [{"provider_id": 2, "model": null}]. NULL = nenhum.
    fallback_providers = Column(JSONB(none_as_null=True), nullable=True)

    # Arquivos recebidos no chat: "request" (ficam só no pedido) ou
    # "base" (também entram na base escolhida).
    chat_files_mode = Column(String(10), nullable=False, default="request", server_default="request")
    chat_files_base_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_bases.id", ondelete="SET NULL"),
        nullable=True,
    )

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

    # SHA-256 do snapshot como foi publicado (NULL nas versões antigas).
    snapshot_sha256 = Column(String(64), nullable=True)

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


class BaboonAssistantFavorite(Base):
    """Agente marcado como favorito por uma pessoa (só para ela)."""

    __tablename__ = "baboon_assistant_favorites"

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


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


class BaboonAssistantReleaseDevice(Base):
    """Máquina de IA de uma versão e o estado do preparo nela.

    A versão é imutável; esta lista não. Dá para pôr e tirar máquina
    sem publicar de novo.
    """

    __tablename__ = "baboon_assistant_release_devices"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pendente', 'instalando', 'pronta', 'falhou')",
            name="ck_baboon_release_device_status",
        ),
    )

    release_id = Column(
        Integer,
        ForeignKey("baboon_assistant_releases.id", ondelete="CASCADE"),
        primary_key=True,
    )

    agent_id = Column(
        String,
        ForeignKey("agents.agent_id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )

    status = Column(String(20), nullable=False, default="pendente")

    # Modo de execução em que a máquina foi preparada. Trocou, prepara de novo.
    run_mode = Column(String(20), nullable=True)

    # Só código seguro; nunca a resposta da máquina.
    error_code = Column(String(60), nullable=True)

    attempts = Column(Integer, nullable=False, default=0)

    next_attempt_at = Column(DateTime, nullable=True)

    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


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

    # Memória por resumo: o resumo do que saiu da janela de turnos e o id
    # da última mensagem que ele já cobre.
    memory_summary = Column(Text, nullable=True)
    memory_summary_until = Column(Integer, nullable=True)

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

    __table_args__ = (
        CheckConstraint(
            "source_id IS NOT NULL OR knowledge_document_id IS NOT NULL",
            name="ck_baboon_message_references_origin",
        ),
    )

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

    # Uma das duas: a Fonte que devolveu o arquivo ou o documento da
    # base de conhecimento citado.
    source_id = Column(
        Integer,
        ForeignKey("baboon_sources.id", ondelete="CASCADE"),
        nullable=True,
    )

    knowledge_document_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    display_name = Column(String(255), nullable=False)

    reference = Column(Text, nullable=False)

    # Verdadeiro quando a IA citou este arquivo na resposta.
    cited = Column(Boolean, nullable=False, default=False)


# ============================================================
# BASES DE CONHECIMENTO
# ============================================================

class BaboonKnowledgeBase(Base):
    """
    Base de conhecimento: documentos que o Lion lê e busca por palavra.

    Diferente de uma Fonte (código Python que roda no Cheetah): aqui o
    arquivo é subido pela tela ou é um site, e o texto fica no Lion.
    """

    __tablename__ = "baboon_knowledge_bases"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(80), nullable=False, unique=True)

    description = Column(String(500), nullable=True)

    # Quebra em trechos (caracteres) e quantos trechos a busca devolve.
    chunk_size = Column(Integer, nullable=False, default=1200)
    chunk_overlap = Column(Integer, nullable=False, default=150)
    top_k = Column(Integer, nullable=False, default=5)

    # Busca por significado (opcional). Desligada = só busca por palavra.
    semantic_enabled = Column(Boolean, nullable=False, default=False, server_default="false")

    # Provedor (uso embeddings) e modelo que transformam os trechos em vetores.
    embedding_provider_id = Column(
        Integer,
        ForeignKey("baboon_ai_providers.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    embedding_model = Column(String(80), nullable=True)

    vector_store_id = Column(
        Integer,
        ForeignKey("baboon_vector_stores.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    # Tamanho dos vetores, lido da primeira resposta do provedor.
    embedding_dimensions = Column(Integer, nullable=True)

    # Sobe a cada troca de provedor, modelo ou banco: a coleção antiga
    # vai para a limpeza e os documentos são refeitos na nova.
    vector_generation = Column(Integer, nullable=False, default=0, server_default="0")

    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonKnowledgeBaseRole(Base):
    """Papel com acesso à base e o nível (ler, contribuir, promover)."""

    __tablename__ = "baboon_knowledge_base_roles"

    __table_args__ = (
        CheckConstraint(
            "level IN ('ler', 'contribuir', 'promover')",
            name="ck_baboon_knowledge_base_roles_level",
        ),
    )

    base_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_bases.id", ondelete="CASCADE"),
        primary_key=True,
    )

    role_id = Column(
        Integer,
        ForeignKey("roles.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )

    level = Column(String(12), nullable=False)


class BaboonAssistantDefaults(Base):
    """
    Padrões que a instalação já seguia antes de o Lion mudar o dele.

    Linha única, gravada só pela migração e só em quem já usava: assim um
    padrão novo não muda nada sozinho na atualização. Vale enquanto
    ninguém salvar Configurações (BaboonAssistantSettings).
    """

    __tablename__ = "baboon_assistant_defaults"

    __table_args__ = (
        CheckConstraint("id = 1", name="ck_baboon_assistant_defaults_single_row"),
        CheckConstraint(
            "pdf_reader_location IN ('lion', 'cheetah')",
            name="ck_baboon_assistant_defaults_pdf_reader_location",
        ),
    )

    id = Column(Integer, primary_key=True)
    pdf_reader_location = Column(String(10), nullable=False)


class BaboonKnowledgeDocument(Base):
    """
    Documento de uma base: arquivo subido ou página de site.

    `storage_key` é o nome do arquivo guardado no servidor; nunca vai
    para a tela. Revogado sai da busca e não conta como repetido.
    """

    __tablename__ = "baboon_knowledge_documents"

    __table_args__ = (
        CheckConstraint("kind IN ('arquivo', 'site')", name="ck_baboon_knowledge_documents_kind"),
        CheckConstraint(
            "status IN ('pendente', 'processando', 'pronta', 'falha', 'revogada')",
            name="ck_baboon_knowledge_documents_status",
        ),
        CheckConstraint(
            "vector_status IN ('desligada', 'pendente', 'processando', 'pronta', 'falha')",
            name="ck_baboon_knowledge_documents_vector_status",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    base_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    kind = Column(String(10), nullable=False)

    # Nome mostrado: o nome do arquivo ou o título da página.
    title = Column(String(255), nullable=False)

    url = Column(Text, nullable=True)

    # pdf, docx, xlsx, txt, csv, md ou html (do conteúdo, não da extensão).
    content_type = Column(String(10), nullable=True)

    size_bytes = Column(Integer, nullable=False, default=0)

    sha256 = Column(String(64), nullable=True)

    storage_key = Column(String(80), nullable=True)

    status = Column(String(12), nullable=False, default="pendente", index=True)

    # Motivo da falha ou aviso ("sem texto"). Nunca traz caminho nem exceção.
    status_detail = Column(String(500), nullable=True)

    chunk_count = Column(Integer, nullable=False, default=0)
    attempts = Column(Integer, nullable=False, default=0)

    # Pendente que espera uma máquina de IA: antes desta hora ninguém pega.
    next_attempt_at = Column(DateTime, nullable=True)

    processing_started_at = Column(DateTime, nullable=True)
    processed_at = Column(DateTime, nullable=True)

    # Vetores do documento (busca por significado), separado da leitura.
    vector_status = Column(String(12), nullable=False, default="desligada", server_default="desligada", index=True)
    vector_detail = Column(String(500), nullable=True)
    vector_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    vector_started_at = Column(DateTime, nullable=True)

    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonKnowledgeChunk(Base):
    """
    Trecho de um documento, com o lugar ("página 3", "aba Férias,
    linhas 1-40") e o texto sem acento usado na busca.
    """

    __tablename__ = "baboon_knowledge_chunks"

    __table_args__ = (
        Index(
            "ix_baboon_knowledge_chunks_search_vector",
            "search_vector",
            postgresql_using="gin",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    document_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    base_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    position = Column(Integer, nullable=False)

    location = Column(String(120), nullable=False)

    text = Column(Text, nullable=False)

    search_text = Column(Text, nullable=False)

    # Preenchido no PostgreSQL (to_tsvector 'portuguese' do search_text).
    search_vector = Column(TSVECTOR().with_variant(Text(), "sqlite"), nullable=True)


class BaboonAssistantKnowledge(Base):
    """Base de conhecimento usada pelo agente (rascunho)."""

    __tablename__ = "baboon_assistant_knowledge"

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        primary_key=True,
    )

    base_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_bases.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class BaboonChatAttachment(Base):
    """
    Arquivo anexado a um pedido no chat. Privado: só quem anexou vê e
    baixa. Vence em `expires_at` (o arquivo e o texto são apagados).
    """

    __tablename__ = "baboon_chat_attachments"

    id = Column(Integer, primary_key=True, index=True)

    owner_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Preenchidos quando a pergunta com o anexo é enviada.
    conversation_id = Column(
        Integer,
        ForeignKey("baboon_conversations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    message_id = Column(
        Integer,
        ForeignKey("baboon_messages.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    filename = Column(String(255), nullable=False)

    content_type = Column(String(10), nullable=False)

    size_bytes = Column(Integer, nullable=False)

    sha256 = Column(String(64), nullable=False)

    storage_key = Column(String(80), nullable=True)

    extracted_text = Column(Text, nullable=True)

    # "pronto", "sem_texto" ou "vencido".
    status = Column(String(12), nullable=False, default="pronto")

    # Documento criado quando o agente incorpora o anexo a uma base.
    knowledge_document_id = Column(
        Integer,
        ForeignKey("baboon_knowledge_documents.id", ondelete="SET NULL"),
        nullable=True,
    )

    expires_at = Column(DateTime, nullable=False, index=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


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

    # Só em chat.ask: quanto a pergunta levou e se foi teste do rascunho.
    # Eventos antigos ficam NULL (a tela mostra "—").
    duration_ms = Column(Integer, nullable=True)
    is_draft = Column(Boolean, nullable=True)


# Estados de uma execução (pergunta) e de cada etapa.
ASSISTANT_RUN_STATUSES = (
    "na_fila", "rodando", "aguardando_aprovacao", "concluida", "falhou", "cancelada", "interrompida",
)
ASSISTANT_RUN_STEP_KINDS = ("ia", "fonte", "conhecimento", "aprovacao", "mcp", "leitor_pdf")
ASSISTANT_RUN_STEP_STATUSES = (
    "rodando", "ok", "falhou", "cancelada", "aguardando", "aprovada", "negada", "interrompida",
)


class BaboonAssistantRun(Base):
    """
    Uma pergunta a um agente: estado, quem perguntou e quanto levou.

    Nunca guarda o texto da pergunta, a entrada ou a saída das funções:
    só o que a tela Execuções mostra. A conversa continua sendo o
    lugar do texto.
    """

    __tablename__ = "baboon_assistant_runs"

    id = Column(Integer, primary_key=True, index=True)

    # Identificador que a tela manda na pergunta para poder cancelá-la.
    run_key = Column(String(36), nullable=True, unique=True)

    # Sem chave estrangeira, como na Auditoria: apagar o agente não
    # apaga o histórico. O nome fica como estava na hora.
    assistant_id = Column(Integer, nullable=True, index=True)
    assistant_name = Column(String(200), nullable=True)

    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    user_name = Column(String(150), nullable=True)

    conversation_id = Column(
        Integer, ForeignKey("baboon_conversations.id", ondelete="SET NULL"), nullable=True, index=True,
    )

    is_draft = Column(Boolean, nullable=False, default=False)

    status = Column(String(30), nullable=False, index=True)

    # Código e aviso já mostrados a quem perguntou (nunca o erro técnico).
    error_code = Column(String(60), nullable=True)
    error_message = Column(String(500), nullable=True)

    cancel_requested = Column(Boolean, nullable=False, default=False)

    # Máquinas que a execução esperava enquanto estava na fila.
    queue_devices = Column(JSONB, nullable=True)

    started_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in ASSISTANT_RUN_STATUSES) + ")",
            name="ck_baboon_assistant_runs_status",
        ),
    )


class BaboonAssistantRunStep(Base):
    """
    Uma etapa de uma execução: chamada à IA, função de Fonte, busca no
    Conhecimento ou espera por aprovação. Cada tentativa numa máquina é
    uma etapa.

    run_id NULL: uso de máquina fora de uma pergunta (Testar Fonte,
    Testar conexão). Conta na ocupação e não aparece em Execuções.
    """

    __tablename__ = "baboon_assistant_run_steps"

    id = Column(Integer, primary_key=True, index=True)

    run_id = Column(
        Integer, ForeignKey("baboon_assistant_runs.id", ondelete="CASCADE"), nullable=True, index=True,
    )

    position = Column(Integer, nullable=False)

    kind = Column(String(20), nullable=False)

    # Nome da função da Fonte ou da ação esperando aprovação.
    name = Column(String(200), nullable=True)

    agent_id = Column(String(100), nullable=True, index=True)
    device_name = Column(String(200), nullable=True)
    # Id enviado à máquina nesta chamada: acha lá o texto do erro.
    request_id = Column(String(64), nullable=True)
    attempt = Column(Integer, nullable=True)

    status = Column(String(20), nullable=False, index=True)
    error_code = Column(String(60), nullable=True)

    started_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "kind IN (" + ", ".join(f"'{s}'" for s in ASSISTANT_RUN_STEP_KINDS) + ")",
            name="ck_baboon_assistant_run_steps_kind",
        ),
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in ASSISTANT_RUN_STEP_STATUSES) + ")",
            name="ck_baboon_assistant_run_steps_status",
        ),
    )


# ============================================================
# USO E CUSTO DA IA (só números, nunca texto da conversa)
# ============================================================

AI_USAGE_KINDS = ("conversa", "reserva", "resumo", "conserto_json", "embeddings", "teste_conexao")
AI_USAGE_ORIGINS = ("medido", "estimado", "desconhecido")
# Por que a chamada ficou sem custo.
AI_USAGE_NO_COST_REASONS = ("modelo_sem_preco", "parte_sem_preco", "tokens_desconhecidos")


class BaboonAiPrice(Base):
    """
    Preço de um modelo de um provedor, por milhão de tokens. Editar cria
    uma versão nova: o custo já gravado nunca muda. Preço vazio = não
    informado (custo fica vazio, nunca 0).
    """

    __tablename__ = "baboon_ai_prices"

    __table_args__ = (
        UniqueConstraint("provider_id", "model", "version", name="uq_baboon_ai_price_version"),
    )

    id = Column(Integer, primary_key=True, index=True)
    provider_id = Column(
        Integer, ForeignKey("baboon_ai_providers.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    model = Column(String(80), nullable=False)
    version = Column(Integer, nullable=False)
    input_per_million = Column(Numeric(18, 6), nullable=True)
    output_per_million = Column(Numeric(18, 6), nullable=True)
    cache_read_per_million = Column(Numeric(18, 6), nullable=True)
    cache_write_per_million = Column(Numeric(18, 6), nullable=True)
    currency = Column(String(3), nullable=False)
    valid_from = Column(DateTime, nullable=False)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonAiUsage(Base):
    """
    Uma chamada à IA: tokens, origem dos números e custo calculado na
    hora. Sem chaves estrangeiras (como a Auditoria): apagar agente,
    execução ou preço não apaga o histórico de custo.
    """

    __tablename__ = "baboon_ai_usage"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(Integer, nullable=True, index=True)
    step_id = Column(Integer, nullable=True)
    assistant_id = Column(Integer, nullable=True, index=True)
    release_id = Column(Integer, nullable=True)
    provider_id = Column(Integer, nullable=True, index=True)
    provider_name = Column(String(80), nullable=True)
    model_requested = Column(String(80), nullable=True)
    model_used = Column(String(80), nullable=True)
    kind = Column(String(20), nullable=False)
    attempt = Column(Integer, nullable=True)
    input_tokens = Column(Integer, nullable=True)
    input_uncached_tokens = Column(Integer, nullable=True)
    cache_read_tokens = Column(Integer, nullable=True)
    cache_write_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    reasoning_tokens = Column(Integer, nullable=True)
    origin = Column(String(15), nullable=False)
    # Otimizações ligadas no agente (baboon/optimization.py). NULL = nenhuma.
    strategy = Column(String(60), nullable=True)
    # Entrada dividida por parte (usage.PARTES_DA_ENTRADA): só números,
    # estimados, somando input_tokens. NULL = chamada sem divisão.
    input_parts = Column(JSONB(none_as_null=True), nullable=True)
    price_id = Column(Integer, nullable=True)
    cost = Column(Numeric(18, 8), nullable=True)
    currency = Column(String(3), nullable=True)
    # NULL = tem custo, ou linha gravada antes desta coluna existir.
    no_cost_reason = Column(String(20), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)

    __table_args__ = (
        CheckConstraint(
            "kind IN (" + ", ".join(f"'{s}'" for s in AI_USAGE_KINDS) + ")",
            name="ck_baboon_ai_usage_kind",
        ),
        CheckConstraint(
            "origin IN (" + ", ".join(f"'{s}'" for s in AI_USAGE_ORIGINS) + ")",
            name="ck_baboon_ai_usage_origin",
        ),
        CheckConstraint(
            "no_cost_reason IN (" + ", ".join(f"'{s}'" for s in AI_USAGE_NO_COST_REASONS) + ")",
            name="ck_baboon_ai_usage_no_cost_reason",
        ),
    )


AI_BUDGET_SCOPES = ("agent", "folder", "global")
AI_BUDGET_PERIODS = ("day", "month")
AI_BUDGET_UNITS = ("tokens", "money")


class BaboonAiBudget(Base):
    """
    Orçamento de IA de um agente, de uma pasta (com subpastas) ou da
    empresa. Só avisa, nunca bloqueia. Tabela vazia = sem aviso. Regras em baboon/budgets.py.
    """

    __tablename__ = "baboon_ai_budgets"

    id = Column(Integer, primary_key=True, index=True)
    scope = Column(String(10), nullable=False)
    assistant_id = Column(
        Integer, ForeignKey("baboon_assistants.id", ondelete="CASCADE"), nullable=True, index=True,
    )
    folder_id = Column(
        Integer, ForeignKey("baboon_assistant_folders.id", ondelete="CASCADE"), nullable=True, index=True,
    )
    period = Column(String(10), nullable=False)
    unit = Column(String(10), nullable=False)
    # Só quando unit = money.
    currency = Column(String(3), nullable=True)
    limit_value = Column(Numeric(20, 6), nullable=False)
    # E-mail quando chega ao limite (baboon/budget_alerts.py). O texto é do cliente.
    email_enabled = Column(Boolean, nullable=False, default=False)
    email_to = Column(JSON, nullable=True)
    email_subject = Column(String(200), nullable=True)
    email_body = Column(Text, nullable=True)
    # Começo do período (UTC) do último aviso: um aviso por período.
    email_period = Column(DateTime, nullable=True)
    email_status = Column(String(10), nullable=True)
    email_attempts = Column(Integer, nullable=False, default=0)
    email_attempted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint(
            "email_status IS NULL OR email_status IN ('sending', 'sent', 'partial', 'failed')",
            name="ck_baboon_ai_budget_email_status",
        ),
        CheckConstraint("scope IN ('agent', 'folder', 'global')", name="ck_baboon_ai_budget_scope"),
        CheckConstraint("period IN ('day', 'month')", name="ck_baboon_ai_budget_period"),
        CheckConstraint("unit IN ('tokens', 'money')", name="ck_baboon_ai_budget_unit"),
        CheckConstraint("limit_value > 0", name="ck_baboon_ai_budget_limit"),
    )


# ============================================================
# SERVIDORES MCP (ferramentas de fora)
# ============================================================

MCP_TRANSPORTS = ("stdio", "http")
MCP_AUTH_MODES = ("none", "vault", "client_credentials", "oauth_user")
# off: a IA não vê; read: usa sem aprovação; act: pede aprovação (padrão).
MCP_TOOL_POLICIES = ("off", "read", "act")


class BaboonMcpServer(Base):
    """
    Servidor MCP de fora (ex.: Power BI), chamado pelas máquinas de IA
    (Cheetah) pela ponte MCP. Nada é fixo: comando, endereço, login e
    ferramentas vêm da tela.

    - stdio: programa local na máquina (command + args + env);
    - http: servidor remoto (url + headers).

    Segredos nunca ficam aqui em texto: vêm do Cofre (vault_credential_id)
    ou, no login por pessoa, de baboon_mcp_user_tokens (criptografados).
    """

    __tablename__ = "baboon_mcp_servers"

    __table_args__ = (
        CheckConstraint(
            "transport IN (" + ", ".join(f"'{s}'" for s in MCP_TRANSPORTS) + ")",
            name="ck_baboon_mcp_servers_transport",
        ),
        CheckConstraint(
            "auth_mode IN (" + ", ".join(f"'{s}'" for s in MCP_AUTH_MODES) + ")",
            name="ck_baboon_mcp_servers_auth_mode",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(80), nullable=False, unique=True)

    description = Column(Text, nullable=True)

    transport = Column(String(10), nullable=False)

    # stdio
    command = Column(String(300), nullable=True)
    args = Column(JSONB, nullable=True)
    # Variáveis sem segredo (ex.: PATH com a pasta do Node).
    env = Column(JSONB, nullable=True)

    # http
    url = Column(String(500), nullable=True)
    # Cabeçalhos sem segredo.
    headers = Column(JSONB, nullable=True)

    auth_mode = Column(String(20), nullable=False, default="none", server_default="none")

    # Detalhes do login sem segredo: header, prefix, token_field,
    # client_secret_field, authorization_endpoint, token_endpoint,
    # client_id, scopes, resource.
    auth = Column(JSONB, nullable=True)

    vault_credential_id = Column(
        Integer,
        ForeignKey("vault_credentials.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Variáveis com segredo: {"NOME_DA_VARIAVEL": "campo do Cofre"}.
    secret_env = Column(JSONB, nullable=True)

    timeout_seconds = Column(Integer, nullable=False, default=60, server_default="60")

    # Versão do MCP que o servidor aceitou no último teste.
    protocol_version = Column(String(20), nullable=True)

    # Ícone que o próprio servidor mandou (data:image conferida); NULL = genérico.
    icon = Column(Text, nullable=True)

    # Ferramentas lidas do servidor (nome, título, descrição, campos, dicas).
    tools = Column(JSONB, nullable=True)
    # {"nome da ferramenta": "off" | "read" | "act"}; sem entrada = "act".
    tool_policies = Column(JSONB, nullable=True)
    tools_updated_at = Column(DateTime, nullable=True)

    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonMcpServerDevice(Base):
    """Máquina de IA que pode rodar o servidor. Sem nenhuma, usa as do agente."""

    __tablename__ = "baboon_mcp_server_devices"

    server_id = Column(
        Integer,
        ForeignKey("baboon_mcp_servers.id", ondelete="CASCADE"),
        primary_key=True,
    )

    agent_id = Column(
        String,
        ForeignKey("agents.agent_id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class BaboonMcpUserToken(Base):
    """
    Login de uma pessoa num servidor MCP (OAuth). Guarda o token, nunca
    a senha. Criptografado com a chave mestra do Vault (associated_data
    "mcp_token:{server_id}:{user_id}"). Apagado em "Desconectar".
    """

    __tablename__ = "baboon_mcp_user_tokens"

    __table_args__ = (
        UniqueConstraint("server_id", "user_id", name="uq_baboon_mcp_user_tokens_server_user"),
    )

    id = Column(Integer, primary_key=True, index=True)

    server_id = Column(
        Integer,
        ForeignKey("baboon_mcp_servers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    tokens_encrypted = Column(Text, nullable=False)

    expires_at = Column(DateTime, nullable=True)

    scope = Column(Text, nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class BaboonMcpOauthState(Base):
    """
    Login por pessoa em andamento (10 minutos, uso único). O state fica
    só em hash; o code_verifier (PKCE) fica criptografado.
    """

    __tablename__ = "baboon_mcp_oauth_states"

    id = Column(Integer, primary_key=True, index=True)

    state_hash = Column(String(64), nullable=False, unique=True)

    server_id = Column(
        Integer,
        ForeignKey("baboon_mcp_servers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    verifier_encrypted = Column(Text, nullable=False)

    redirect_uri = Column(String(500), nullable=False)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False, index=True)


class BaboonAssistantMcpServer(Base):
    """Servidor MCP usado pelo agente (rascunho) e as ferramentas escolhidas."""

    __tablename__ = "baboon_assistant_mcp_servers"

    assistant_id = Column(
        Integer,
        ForeignKey("baboon_assistants.id", ondelete="CASCADE"),
        primary_key=True,
    )

    server_id = Column(
        Integer,
        ForeignKey("baboon_mcp_servers.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )

    # Nomes das ferramentas que o agente usa.
    tools = Column(JSONB, nullable=False, default=list)
