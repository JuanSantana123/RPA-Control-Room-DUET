"""
Cadastro dos bancos de vetores do Conhecimento (tela "Bancos de vetores").

- O banco do Lion (pgvector) já vem pronto: só o nome muda, e ele não
  pode ser excluído. O endereço dele vem da configuração do servidor e
  nunca aparece na tela.
- Outro PostgreSQL: endereço sem senha; a senha fica criptografada à
  parte ou numa credencial do Cofre. É sempre chamado pelo Lion.
- Serviço HTTP (Qdrant, Pinecone...): molde livre, como o do provedor.
  Pode ser chamado pelo Lion ou pelas máquinas de IA.

Vários bancos podem ser usados ao mesmo tempo: cada base escolhe o seu.
Nenhuma chave, senha ou endereço do banco do Lion sai do servidor.
"""

from __future__ import annotations

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session

from baboon import assistants_service as servico
from baboon import knowledge_service as conhecimento
from baboon import vector_store_template as molde_banco
from baboon import vector_stores
from baboon.assistants_service import AssistantServiceError
from baboon.provider_template import MoldeInvalido
from core.db_wait import soltar_banco
from core.event_logger import log_event
from models import User, VaultCredential
from models.assistants import BaboonKnowledgeBase, BaboonVectorStore

TIPOS_CADASTRAVEIS = ("postgres", "http")
QUEM_CHAMA = ("lion", "maquinas_ia")
MAX_ENDERECO = 300
MAX_CHAVE = 400
_COMPONENT = "baboon"


def listar_bancos(db: Session) -> list[BaboonVectorStore]:
    """O banco do Lion primeiro, depois os outros por nome."""

    conhecimento.banco_padrao(db)
    bancos = db.query(BaboonVectorStore).order_by(BaboonVectorStore.name, BaboonVectorStore.id).all()
    bancos.sort(key=lambda b: b.kind != "lion")
    return bancos


def _obter(db: Session, store_id: int) -> BaboonVectorStore:
    banco = db.get(BaboonVectorStore, store_id) if isinstance(store_id, int) else None
    if banco is None:
        raise AssistantServiceError(404, "Banco de vetores não encontrado.")
    return banco


def bases_que_usam(db: Session, store_id: int) -> list[str]:
    linhas = (
        db.query(BaboonKnowledgeBase.name)
        .filter(BaboonKnowledgeBase.vector_store_id == store_id)
        .order_by(BaboonKnowledgeBase.name)
        .all()
    )
    return [nome for (nome,) in linhas]


def serializar_banco(db: Session, banco: BaboonVectorStore, *, para_quem_configura: bool = True) -> dict:
    """Quem só vê as conexões não recebe o nome da credencial nem do campo."""

    disponivel, motivo = vector_stores.disponibilidade(banco)
    credencial = None
    if para_quem_configura and banco.vault_credential_id:
        credencial = db.get(VaultCredential, banco.vault_credential_id)
    do_lion = banco.kind == "lion"
    return {
        "id": banco.id,
        "name": banco.name,
        "kind": banco.kind,
        "base_url": None if do_lion else banco.base_url,
        "template": banco.template if banco.kind == "http" else None,
        "has_api_key": bool(banco.api_key_encrypted or banco.vault_field_name),
        "vault_credential_id": credencial.id if credencial else None,
        "vault_credential_name": credencial.name if credencial else None,
        "vault_field_name": banco.vault_field_name if credencial else None,
        "key_in_url": bool(banco.key_in_url),
        "call_via": banco.call_via,
        "available": disponivel,
        "unavailable_reason": motivo,
        "bases": bases_que_usam(db, banco.id),
        "updated_at": banco.updated_at,
    }


def _endereco_do_postgres(valor: str | None) -> str:
    """Endereço sem senha: a senha vai no campo próprio, criptografada."""

    texto = (valor or "").strip()
    if not texto or len(texto) > MAX_ENDERECO or any(c.isspace() for c in texto):
        raise AssistantServiceError(422, "Use um endereço como postgresql://usuario@servidor:5432/banco.")
    try:
        url = make_url(texto)
    except ArgumentError:
        raise AssistantServiceError(
            422, "Use um endereço como postgresql://usuario@servidor:5432/banco."
        ) from None
    if url.password:
        raise AssistantServiceError(
            422, "Não coloque a senha no endereço do PostgreSQL: use o campo de senha, que fica criptografado."
        )
    if url.query:
        raise AssistantServiceError(422, "O endereço do PostgreSQL não pode ter parâmetros depois de \"?\".")
    try:
        vector_stores._url_do_postgres(texto, None)
    except vector_stores.VectorStoreError as erro:
        raise AssistantServiceError(422, erro.message) from None
    return texto


def _quem_chama(valor: str | None, atual: str | None) -> str:
    if valor is None:
        return atual or "maquinas_ia"
    if valor not in QUEM_CHAMA:
        raise AssistantServiceError(422, "Quem chama o banco: use lion ou maquinas_ia.")
    return valor


def salvar_banco(
    db: Session,
    actor: User,
    *,
    store_id: int | None,
    name: str,
    kind: str | None = None,
    base_url: str | None = None,
    template: dict | None = None,
    api_key: str | None = None,
    key_source: str | None = None,
    vault_credential_id: int | None = None,
    vault_field_name: str | None = None,
    key_in_url: bool = False,
    confirmation: str | None = None,
    call_via: str | None = None,
) -> BaboonVectorStore:
    """Cria ou edita. Sem `kind` na edição, o tipo atual continua."""

    nome = servico._nome(name)
    banco = _obter(db, store_id) if store_id else None
    if servico._nome_duplicado(db, BaboonVectorStore, nome, store_id):
        raise AssistantServiceError(409, "Já existe um banco de vetores com esse nome.")

    if banco is not None and banco.kind == "lion":
        if kind not in (None, "lion"):
            raise AssistantServiceError(422, "O banco do Lion é sempre o pgvector do servidor: só o nome muda.")
        banco.name = nome
        banco.updated_at = servico._utcnow()
        banco.updated_by_user_id = actor.id
        servico.registrar_auditoria(
            db, event="vector_store.update", outcome="changed", message="Banco de vetores salvo.",
            actor=actor, detail=f"{nome} (lion)",
        )
        db.commit()
        db.refresh(banco)
        return banco

    tipo = kind or (banco.kind if banco is not None else None)
    if tipo not in TIPOS_CADASTRAVEIS:
        raise AssistantServiceError(422, "Tipo de banco de vetores: use postgres ou http.")
    if banco is not None and tipo != banco.kind:
        bases = bases_que_usam(db, banco.id)
        if bases:
            raise AssistantServiceError(
                409,
                "Não dá para trocar o tipo de um banco em uso. Usam este banco: "
                + ", ".join(f'"{n}"' for n in bases) + ".",
            )

    chave_no_endereco = False
    liberando = False
    if tipo == "postgres":
        endereco = _endereco_do_postgres(base_url)
        molde = None
        quem_chama = "lion"
    else:
        endereco = servico._endereco(base_url)
        if template is None and banco is not None and banco.kind == "http":
            template = banco.template
        if template is None:
            raise AssistantServiceError(422, "Informe o molde do banco de vetores.")
        chave_no_endereco = bool(key_in_url)
        liberando = chave_no_endereco and not (banco is not None and banco.key_in_url)
        if liberando and (confirmation or "").strip() != servico.CONFIRMACAO_CHAVE_NO_ENDERECO:
            raise AssistantServiceError(
                422,
                f'Para permitir a chave no endereço, digite "{servico.CONFIRMACAO_CHAVE_NO_ENDERECO}" para '
                "confirmar. A chave pode ficar gravada em logs e proxies.",
            )
        try:
            molde = molde_banco.validar_molde(template, chave_no_endereco=chave_no_endereco)
        except MoldeInvalido as erro:
            raise AssistantServiceError(422, f"Molde inválido: {erro}") from None
        quem_chama = _quem_chama(call_via, banco.call_via if banco is not None else None)

    agora = servico._utcnow()
    if banco is None:
        banco = BaboonVectorStore(created_at=agora)
        db.add(banco)
        evento = "vector_store.create"
    else:
        evento = "vector_store.update"
    banco.name = nome
    banco.kind = tipo
    banco.base_url = endereco
    banco.template = molde
    banco.key_in_url = chave_no_endereco
    banco.call_via = quem_chama
    banco.updated_at = agora
    banco.updated_by_user_id = actor.id
    db.flush()

    chave = (api_key or "").strip() if key_source != "credential" else ""
    origem = servico._escolher_origem_da_chave(db, banco, key_source, vault_credential_id, vault_field_name, chave)
    if chave:
        if len(chave) > MAX_CHAVE:
            raise AssistantServiceError(422, "Senha ou chave inválida.")
        try:
            banco.api_key_encrypted = servico.criptografar(chave, associated_data=f"baboon_vector_store:{banco.id}")
        except Exception as erro:
            log_event(
                f"Falha ao proteger a chave do banco de vetores com a chave mestra do Vault ({type(erro).__name__}).",
                event="vector_store.encrypt_failed",
                category="SECURITY",
                component=_COMPONENT,
                status="error",
            )
            raise AssistantServiceError(503, "Não foi possível proteger a chave com o Vault deste servidor.") from erro

    servico.registrar_auditoria(
        db, event=evento, outcome="changed", message="Banco de vetores salvo.",
        actor=actor, detail=f"{nome} ({tipo}, chamado por {quem_chama}); chave {origem}",
    )
    if liberando:
        servico.registrar_auditoria(
            db, event="vector_store.key_in_url", outcome="changed",
            message="Chave no endereço liberada com confirmação.",
            actor=actor, detail=f"{nome}: a chave pode ficar gravada em logs e proxies",
        )
    db.commit()
    db.refresh(banco)
    return banco


def excluir_banco(db: Session, actor: User, store_id: int) -> None:
    banco = _obter(db, store_id)
    if banco.kind == "lion":
        raise AssistantServiceError(409, "O banco de vetores do Lion não pode ser excluído.")
    bases = bases_que_usam(db, banco.id)
    if bases:
        raise AssistantServiceError(
            409,
            "Estas bases guardam vetores neste banco: "
            + ", ".join(f'"{n}"' for n in bases)
            + ". Troque o banco nelas antes de excluir.",
        )
    servico.registrar_auditoria(
        db, event="vector_store.delete", outcome="changed", message="Banco de vetores excluído.",
        actor=actor, detail=banco.name,
    )
    db.delete(banco)
    db.commit()


def testar_banco(db: Session, actor: User, store_id: int) -> str:
    """Uma volta real no banco. Devolve o que ele respondeu (ex.: "pgvector 1.0.0")."""

    banco = _obter(db, store_id)
    nome = banco.name
    try:
        aberto = vector_stores.abrir(db, banco)
        soltar_banco(db)
        resposta = aberto.testar()
    except vector_stores.VectorStoreError as erro:
        servico.registrar_auditoria(
            db, event="vector_store.test", outcome="error", message="Teste de banco de vetores falhou.",
            actor=actor, detail=f"{nome}: {erro.code}",
        )
        db.commit()
        raise AssistantServiceError(502, erro.message) from erro
    servico.registrar_auditoria(
        db, event="vector_store.test", outcome="allowed", message="Teste de banco de vetores concluído.",
        actor=actor, detail=f"{nome}: {resposta}",
    )
    db.commit()
    return str(resposta)


def moldes_prontos() -> list[dict]:
    return [
        {
            "id": chave,
            "name": pronto["name"],
            "base_url": pronto["base_url"],
            "template": molde_banco.molde_pronto(chave),
        }
        for chave, pronto in molde_banco.MOLDES_PRONTOS.items()
    ]
