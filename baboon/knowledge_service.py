"""Bases de conhecimento dos Agentes.

Uma base guarda documentos (arquivo subido pela tela ou página de site).
O Lion lê o texto, quebra em trechos e busca por palavra no PostgreSQL;
os trechos encontrados vão para a IA como dado, com a citação.

Acesso por papel, em três níveis:

    ler         -> vê a base e os documentos; a busca do agente usa a base
                   só para quem lê;
    contribuir  -> põe, revoga e reprocessa documentos;
    promover    -> muda a base, seus papéis e exclui.

Quem gerencia os Agentes e quem criou a base têm "promover".
O nome do arquivo guardado no servidor nunca vai para a tela.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import func
from sqlalchemy.orm import Session

from auth.permissions import usuario_tem_permissao
from baboon import knowledge_extract, sources, vector_stores
from baboon.assistants_service import (
    RESOURCE,
    AssistantServiceError,
    _papeis_do_usuario,
    _utcnow,
    pode_gerenciar,
    registrar_auditoria,
)
from models import (
    BaboonAiProvider,
    BaboonAssistant,
    BaboonAssistantKnowledge,
    BaboonAssistantSettings,
    BaboonKnowledgeBase,
    BaboonKnowledgeBaseRole,
    BaboonKnowledgeChunk,
    BaboonKnowledgeDocument,
    BaboonVectorCleanup,
    BaboonVectorStore,
    User,
)
from models.assistants import KNOWLEDGE_LEVELS

ORDEM_DOS_NIVEIS = {nivel: posicao for posicao, nivel in enumerate(KNOWLEDGE_LEVELS)}

FAIXA_TRECHO = (200, 20000)
FAIXA_TOP_K = (1, 50)
MAX_URL_CHARS = 2000
ARQUIVO_PADRAO_MB = 50
NOME_DO_BANCO_PADRAO = "Lion (pgvector)"


def knowledge_root() -> Path:
    """Pasta dos arquivos das bases (fica com os dados preservados)."""

    return sources.storage_root() / "knowledge"


def _pasta_dos_arquivos() -> Path:
    return knowledge_root() / "files"


def caminho_do_arquivo(storage_key: str) -> Path:
    """Caminho no servidor. Só para o Lion; nunca vai para a tela."""

    if not storage_key or not storage_key.isalnum():
        raise AssistantServiceError(404, "Arquivo não encontrado.")
    return _pasta_dos_arquivos() / storage_key


def _guardar(conteudo: bytes) -> str:
    pasta = _pasta_dos_arquivos()
    pasta.mkdir(parents=True, exist_ok=True)
    chave = uuid.uuid4().hex
    temporario = pasta / f"{chave}.tmp"
    temporario.write_bytes(conteudo)
    os.replace(temporario, pasta / chave)
    return chave


def _apagar_arquivo(storage_key: str | None) -> None:
    if not storage_key:
        return
    try:
        caminho_do_arquivo(storage_key).unlink(missing_ok=True)
    except (OSError, AssistantServiceError):
        pass


# ============================================================
# ACESSO
# ============================================================

def nivel_na_base(db: Session, usuario: User, base: BaboonKnowledgeBase) -> str | None:
    if pode_gerenciar(db, usuario) or base.created_by_user_id == usuario.id:
        return "promover"
    papeis = _papeis_do_usuario(db, usuario)
    if not papeis:
        return None
    niveis = [
        linha[0]
        for linha in db.query(BaboonKnowledgeBaseRole.level)
        .filter(BaboonKnowledgeBaseRole.base_id == base.id, BaboonKnowledgeBaseRole.role_id.in_(papeis))
        .all()
    ]
    return max(niveis, key=ORDEM_DOS_NIVEIS.__getitem__) if niveis else None


def _tem(nivel: str | None, minimo: str) -> bool:
    return nivel is not None and ORDEM_DOS_NIVEIS[nivel] >= ORDEM_DOS_NIVEIS[minimo]


def bases_que_le(db: Session, usuario: User, base_ids: list[int] | None = None) -> list[int]:
    """Ids das bases (entre base_ids, se dado) que a pessoa lê."""

    consulta = db.query(BaboonKnowledgeBase)
    if base_ids is not None:
        if not base_ids:
            return []
        consulta = consulta.filter(BaboonKnowledgeBase.id.in_(base_ids))
    return [b.id for b in consulta.all() if _tem(nivel_na_base(db, usuario, b), "ler")]


def _base_com_nivel(db: Session, usuario: User, base_id: int, minimo: str) -> BaboonKnowledgeBase:
    base = db.get(BaboonKnowledgeBase, base_id)
    nivel = nivel_na_base(db, usuario, base) if base is not None else None
    if not _tem(nivel, "ler"):
        raise AssistantServiceError(404, "Base de conhecimento não encontrada.")
    if not _tem(nivel, minimo):
        raise AssistantServiceError(403, f'Você precisa do nível "{minimo}" nesta base.')
    return base


def obter_base(db: Session, usuario: User, base_id: int) -> BaboonKnowledgeBase:
    return _base_com_nivel(db, usuario, base_id, "ler")


def _documento_com_nivel(db: Session, usuario: User, document_id: int, minimo: str) -> BaboonKnowledgeDocument:
    documento = db.get(BaboonKnowledgeDocument, document_id)
    if documento is None:
        raise AssistantServiceError(404, "Documento não encontrado.")
    try:
        _base_com_nivel(db, usuario, documento.base_id, minimo)
    except AssistantServiceError as erro:
        if erro.status_code == 404:
            raise AssistantServiceError(404, "Documento não encontrado.") from erro
        raise
    return documento


# ============================================================
# BASES
# ============================================================

def _inteiro(valor, nome: str, faixa: tuple[int, int]) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise AssistantServiceError(422, f"{nome}: informe um número inteiro.")
    if not faixa[0] <= valor <= faixa[1]:
        raise AssistantServiceError(422, f"{nome}: use um valor entre {faixa[0]} e {faixa[1]}.")
    return valor


def _papeis_validos(db: Session, roles) -> list[tuple[int, str]]:
    from models import Role

    vistos: dict[int, str] = {}
    for role_id, nivel in roles or []:
        if nivel not in KNOWLEDGE_LEVELS:
            raise AssistantServiceError(422, "Nível inválido. Use ler, contribuir ou promover.")
        if db.get(Role, role_id) is None:
            raise AssistantServiceError(422, "Papel não encontrado.")
        vistos[int(role_id)] = nivel
    return sorted(vistos.items())


def nome_da_colecao(base_id: int, geracao: int) -> str:
    """Onde ficam os vetores de uma base, numa geração (troca de modelo ou banco cria outra)."""

    return f"savannaz_kb_{int(base_id)}_v{int(geracao)}"


def banco_padrao(db: Session) -> BaboonVectorStore:
    """O banco de vetores do próprio Lion (pgvector). A migração já cria; aqui só garante."""

    banco = db.query(BaboonVectorStore).filter(BaboonVectorStore.kind == "lion").order_by(BaboonVectorStore.id).first()
    if banco is None:
        agora = _utcnow()
        banco = BaboonVectorStore(
            name=NOME_DO_BANCO_PADRAO, kind="lion", call_via="lion", created_at=agora, updated_at=agora,
        )
        db.add(banco)
        db.commit()
        db.refresh(banco)
    return banco


def opcoes_de_significado(db: Session) -> dict:
    """O que a tela da base oferece para a busca por significado: os
    provedores de embeddings (sem chave nem molde) e os bancos de vetores
    (só nome e tipo). O banco do Lion vem primeiro."""

    from baboon import assistants_service as servico

    banco_padrao(db)
    provedores = servico.listar_provedores(db, purpose=servico.USO_EMBEDDINGS)
    bancos = db.query(BaboonVectorStore).order_by(BaboonVectorStore.name, BaboonVectorStore.id).all()
    bancos.sort(key=lambda b: b.kind != "lion")
    return {
        "providers": [
            {"id": p.id, "name": p.name, "model": p.model, "model_options": list(p.model_options or [])}
            for p in provedores
        ],
        "vector_stores": [_opcao_de_banco(b) for b in bancos],
    }


def _opcao_de_banco(banco: BaboonVectorStore) -> dict:
    disponivel, motivo = vector_stores.disponibilidade(banco)
    return {
        "id": banco.id, "name": banco.name, "kind": banco.kind,
        "available": disponivel, "unavailable_reason": motivo,
    }


def _mandar_para_limpeza(db: Session, base: BaboonKnowledgeBase) -> None:
    """A coleção atual da base deixa de valer: a limpeza apaga os vetores dela depois."""

    if base.id is None or not base.vector_store_id or not base.vector_generation:
        return
    db.add(BaboonVectorCleanup(
        vector_store_id=base.vector_store_id,
        collection=nome_da_colecao(base.id, base.vector_generation),
        created_at=_utcnow(),
    ))


def _significado_conferido(db: Session, provider_id, modelo, store_id) -> tuple[int, str, int]:
    provedor = db.get(BaboonAiProvider, provider_id) if isinstance(provider_id, int) else None
    if provedor is None:
        raise AssistantServiceError(422, "Para buscar por significado, escolha o provedor de embeddings.")
    if (provedor.purpose or "conversa") != "embeddings":
        raise AssistantServiceError(422, f"Esse provedor é de {provedor.purpose or 'conversa'}: escolha um provedor de embeddings.")
    texto = (modelo or "").strip()
    if not 1 <= len(texto) <= 80 or any(c.isspace() for c in texto):
        raise AssistantServiceError(422, "Modelo de embeddings: use de 1 a 80 caracteres, sem espaços.")
    banco = db.get(BaboonVectorStore, store_id) if isinstance(store_id, int) else None
    if banco is None:
        raise AssistantServiceError(422, "Para buscar por significado, escolha o banco de vetores.")
    disponivel, motivo = vector_stores.disponibilidade(banco)
    if not disponivel:
        raise AssistantServiceError(422, f'O banco de vetores "{banco.name}" não está disponível: {motivo}')
    return provedor.id, texto, banco.id


def salvar_base(
    db: Session,
    usuario: User,
    *,
    base_id: int | None,
    name: str,
    description: str | None,
    chunk_size: int,
    chunk_overlap: int,
    top_k: int,
    roles,
    semantic_enabled: bool | None = None,
    embedding_provider_id: int | None = None,
    embedding_model: str | None = None,
    vector_store_id: int | None = None,
) -> BaboonKnowledgeBase:
    """
    `semantic_enabled=None` mantém a busca por significado como está.
    Ligar, ou trocar provedor, modelo ou banco, abre uma nova geração de
    vetores: os documentos voltam para a fila e a coleção antiga vai
    para a limpeza.
    """
    if base_id is None:
        if not (pode_gerenciar(db, usuario) or usuario_tem_permissao(usuario, db, RESOURCE, "create")):
            raise AssistantServiceError(403, "Você não pode criar bases de conhecimento.")
        base = BaboonKnowledgeBase(created_by_user_id=usuario.id, created_at=_utcnow())
    else:
        base = _base_com_nivel(db, usuario, base_id, "promover")

    nome = (name or "").strip()
    if not 1 <= len(nome) <= 80:
        raise AssistantServiceError(422, "Nome: use de 1 a 80 caracteres.")
    descricao = (description or "").strip() or None
    if descricao and len(descricao) > 500:
        raise AssistantServiceError(422, "Descrição: use até 500 caracteres.")
    _inteiro(chunk_size, "Tamanho do trecho", FAIXA_TRECHO)
    _inteiro(chunk_overlap, "Sobreposição", (0, chunk_size // 2))
    _inteiro(top_k, "Trechos por busca", FAIXA_TOP_K)
    papeis = _papeis_validos(db, roles)
    significado = None
    if semantic_enabled:
        significado = _significado_conferido(db, embedding_provider_id, embedding_model, vector_store_id)

    repetida = (
        db.query(BaboonKnowledgeBase.id)
        .filter(func.lower(BaboonKnowledgeBase.name) == nome.lower(), BaboonKnowledgeBase.id != (base.id or 0))
        .first()
    )
    if repetida:
        raise AssistantServiceError(409, "Já existe uma base com este nome.")

    # Trecho mudou: os documentos lidos voltam para a fila. Os trechos
    # antigos seguem na busca até a nova leitura de cada um terminar.
    reler = base.id is not None and (base.chunk_size, base.chunk_overlap) != (chunk_size, chunk_overlap)
    base.name, base.description = nome, descricao
    base.chunk_size, base.chunk_overlap, base.top_k = chunk_size, chunk_overlap, top_k
    base.updated_at = _utcnow()
    if base.id is None:
        db.add(base)
    db.flush()
    vetores = "mantidos"
    ligada_antes = bool(base.semantic_enabled)
    atual = (base.embedding_provider_id, base.embedding_model, base.vector_store_id)
    if semantic_enabled is not None and not semantic_enabled and ligada_antes:
        _mandar_para_limpeza(db, base)
        base.semantic_enabled = False
        db.query(BaboonKnowledgeDocument).filter(BaboonKnowledgeDocument.base_id == base.id).update(
            {"vector_status": "desligada", "vector_detail": None, "vector_attempts": 0},
            synchronize_session=False,
        )
        vetores = "desligados"
    elif significado is not None and (not ligada_antes or atual != significado):
        if ligada_antes:
            _mandar_para_limpeza(db, base)
        base.embedding_provider_id, base.embedding_model, base.vector_store_id = significado
        base.semantic_enabled = True
        base.vector_generation = (base.vector_generation or 0) + 1
        # O tamanho dos vetores vem do primeiro documento da geração nova.
        base.embedding_dimensions = None
        db.query(BaboonKnowledgeDocument).filter(
            BaboonKnowledgeDocument.base_id == base.id, BaboonKnowledgeDocument.status == "pronta"
        ).update(
            {"vector_status": "pendente", "vector_detail": None, "vector_attempts": 0},
            synchronize_session=False,
        )
        vetores = f"geracao {base.vector_generation}"
    db.query(BaboonKnowledgeBaseRole).filter(BaboonKnowledgeBaseRole.base_id == base.id).delete()
    for role_id, nivel in papeis:
        db.add(BaboonKnowledgeBaseRole(base_id=base.id, role_id=role_id, level=nivel))
    relidos = 0
    if reler:
        relidos = (
            db.query(BaboonKnowledgeDocument)
            .filter(BaboonKnowledgeDocument.base_id == base.id, BaboonKnowledgeDocument.status.in_(("pronta", "falha")))
            .update(
                {"status": "pendente", "status_detail": None, "attempts": 0, "next_attempt_at": None,
                 "updated_at": _utcnow()},
                synchronize_session=False,
            )
        )
    registrar_auditoria(
        db, event="knowledge.base_save", outcome="changed",
        message="Base de conhecimento " + ("criada." if base_id is None else "salva."), actor=usuario,
        detail=(
            f"base={base.id}; papeis={','.join(f'{r}:{n}' for r, n in papeis) or '-'}; relidos={relidos}; "
            f"vetores={vetores}"
        ),
    )
    db.commit()
    db.refresh(base)
    if relidos or vetores.startswith("geracao"):
        _acordar_worker()
    return base


def agentes_que_usam(db: Session, base_id: int) -> list[str]:
    nomes = {
        linha[0]
        for linha in db.query(BaboonAssistant.name)
        .join(BaboonAssistantKnowledge, BaboonAssistantKnowledge.assistant_id == BaboonAssistant.id)
        .filter(BaboonAssistantKnowledge.base_id == base_id)
        .all()
    }
    nomes.update(
        linha[0]
        for linha in db.query(BaboonAssistant.name).filter(BaboonAssistant.chat_files_base_id == base_id).all()
    )
    return sorted(nomes, key=str.lower)


def excluir_base(db: Session, usuario: User, base_id: int) -> None:
    base = _base_com_nivel(db, usuario, base_id, "promover")
    usados = agentes_que_usam(db, base.id)
    if usados:
        raise AssistantServiceError(
            409, "Esta base é usada pelos agentes: " + ", ".join(usados) + ". Tire a base deles antes de excluir.",
        )
    chaves = [
        linha[0]
        for linha in db.query(BaboonKnowledgeDocument.storage_key)
        .filter(BaboonKnowledgeDocument.base_id == base.id)
        .all()
    ]
    if base.semantic_enabled:
        _mandar_para_limpeza(db, base)
    db.query(BaboonKnowledgeChunk).filter(BaboonKnowledgeChunk.base_id == base.id).delete()
    db.query(BaboonKnowledgeDocument).filter(BaboonKnowledgeDocument.base_id == base.id).delete()
    db.query(BaboonKnowledgeBaseRole).filter(BaboonKnowledgeBaseRole.base_id == base.id).delete()
    registrar_auditoria(
        db, event="knowledge.base_delete", outcome="changed", message="Base de conhecimento excluída.",
        actor=usuario, detail=f"base={base.id}; documentos={len(chaves)}",
    )
    db.delete(base)
    db.commit()
    for chave in chaves:
        _apagar_arquivo(chave)


def _contagens(db: Session, base_id: int) -> dict[str, int]:
    linhas = (
        db.query(BaboonKnowledgeDocument.status, func.count(BaboonKnowledgeDocument.id))
        .filter(BaboonKnowledgeDocument.base_id == base_id)
        .group_by(BaboonKnowledgeDocument.status)
        .all()
    )
    return {status: total for status, total in linhas}


def serializar_base(db: Session, usuario: User, base: BaboonKnowledgeBase) -> dict:
    papeis = (
        db.query(BaboonKnowledgeBaseRole)
        .filter(BaboonKnowledgeBaseRole.base_id == base.id)
        .order_by(BaboonKnowledgeBaseRole.role_id)
        .all()
    )
    return {
        "id": base.id,
        "name": base.name,
        "description": base.description,
        "chunk_size": base.chunk_size,
        "chunk_overlap": base.chunk_overlap,
        "top_k": base.top_k,
        "roles": [{"role_id": p.role_id, "level": p.level} for p in papeis],
        "my_level": nivel_na_base(db, usuario, base),
        "documents": _contagens(db, base.id),
        "used_by": agentes_que_usam(db, base.id),
        "updated_at": base.updated_at.isoformat() if base.updated_at else None,
        **_significado_da_base(db, base),
    }


def _significado_da_base(db: Session, base: BaboonKnowledgeBase) -> dict:
    provedor = db.get(BaboonAiProvider, base.embedding_provider_id) if base.embedding_provider_id else None
    banco = db.get(BaboonVectorStore, base.vector_store_id) if base.vector_store_id else None
    vetores = {}
    if base.semantic_enabled:
        vetores = {
            estado: total
            for estado, total in db.query(BaboonKnowledgeDocument.vector_status, func.count(BaboonKnowledgeDocument.id))
            .filter(BaboonKnowledgeDocument.base_id == base.id, BaboonKnowledgeDocument.status == "pronta")
            .group_by(BaboonKnowledgeDocument.vector_status)
            .all()
        }
    return {
        "semantic_enabled": bool(base.semantic_enabled),
        "embedding_provider_id": provedor.id if provedor else None,
        "embedding_provider_name": provedor.name if provedor else None,
        "embedding_model": base.embedding_model,
        "vector_store_id": banco.id if banco else None,
        "vector_store_name": banco.name if banco else None,
        "vector_generation": base.vector_generation or 0,
        "vectors": vetores,
    }


def listar_bases(db: Session, usuario: User) -> list[dict]:
    bases = db.query(BaboonKnowledgeBase).order_by(func.lower(BaboonKnowledgeBase.name)).all()
    return [serializar_base(db, usuario, b) for b in bases if _tem(nivel_na_base(db, usuario, b), "ler")]


# ============================================================
# DOCUMENTOS
# ============================================================

def _limite_arquivo_bytes(db: Session) -> int:
    linha = db.get(BaboonAssistantSettings, 1)
    megas = linha.knowledge_max_file_mb if linha is not None and linha.knowledge_max_file_mb else ARQUIVO_PADRAO_MB
    return int(megas) * 1024 * 1024


def _nome_do_arquivo(nome: str) -> str:
    limpo = os.path.basename((nome or "").replace("\\", "/")).strip()
    limpo = "".join(c for c in limpo if c.isprintable())
    return (limpo or "arquivo")[:255]


def _acordar_worker() -> None:
    from baboon.knowledge_worker import acordar_worker_conhecimento

    acordar_worker_conhecimento()


def _ativos(db: Session, base_id: int):
    return db.query(BaboonKnowledgeDocument).filter(
        BaboonKnowledgeDocument.base_id == base_id, BaboonKnowledgeDocument.status != "revogada"
    )


def adicionar_arquivo(db: Session, usuario: User, base_id: int, nome: str, conteudo: bytes) -> BaboonKnowledgeDocument:
    base = _base_com_nivel(db, usuario, base_id, "contribuir")
    if not conteudo:
        raise AssistantServiceError(422, "O arquivo está vazio.")
    limite = _limite_arquivo_bytes(db)
    if len(conteudo) > limite:
        raise AssistantServiceError(413, f"O arquivo passa do limite de {limite // (1024 * 1024)} MB.")
    nome = _nome_do_arquivo(nome)
    try:
        tipo = knowledge_extract.detectar_tipo(nome, conteudo)
    except knowledge_extract.TipoRecusado as erro:
        raise AssistantServiceError(
            422, "Tipo de arquivo não aceito. Use PDF, DOCX, XLSX, TXT, CSV, MD ou HTML.",
        ) from erro
    resumo = hashlib.sha256(conteudo).hexdigest()
    if _ativos(db, base.id).filter(BaboonKnowledgeDocument.sha256 == resumo).first():
        raise AssistantServiceError(409, "Este arquivo já está nesta base.")
    chave = _guardar(conteudo)
    agora = _utcnow()
    documento = BaboonKnowledgeDocument(
        base_id=base.id, kind="arquivo", title=nome, content_type=tipo, size_bytes=len(conteudo),
        sha256=resumo, storage_key=chave, status="pendente", created_by_user_id=usuario.id,
        created_at=agora, updated_at=agora,
    )
    db.add(documento)
    db.flush()
    registrar_auditoria(
        db, event="knowledge.document_add", outcome="changed", message="Arquivo posto na base de conhecimento.",
        actor=usuario, detail=f"base={base.id}; documento={documento.id}; tipo={tipo}; bytes={len(conteudo)}",
    )
    db.commit()
    db.refresh(documento)
    _acordar_worker()
    return documento


def _url_valida(url: str) -> str:
    texto = (url or "").strip()
    if not texto or len(texto) > MAX_URL_CHARS or any(c.isspace() for c in texto):
        raise AssistantServiceError(422, "Endereço inválido.")
    partes = urlsplit(texto)
    if partes.scheme.lower() not in ("http", "https") or not partes.hostname:
        raise AssistantServiceError(422, "Use um endereço que comece com http:// ou https://.")
    return texto


def adicionar_site(db: Session, usuario: User, base_id: int, url: str) -> BaboonKnowledgeDocument:
    base = _base_com_nivel(db, usuario, base_id, "contribuir")
    endereco = _url_valida(url)
    if _ativos(db, base.id).filter(BaboonKnowledgeDocument.url == endereco).first():
        raise AssistantServiceError(409, "Este endereço já está nesta base.")
    agora = _utcnow()
    documento = BaboonKnowledgeDocument(
        base_id=base.id, kind="site", title=endereco[:255], url=endereco, status="pendente",
        created_by_user_id=usuario.id, created_at=agora, updated_at=agora,
    )
    db.add(documento)
    db.flush()
    registrar_auditoria(
        db, event="knowledge.document_add", outcome="changed", message="Site posto na base de conhecimento.",
        actor=usuario, detail=f"base={base.id}; documento={documento.id}; tipo=site",
    )
    db.commit()
    db.refresh(documento)
    _acordar_worker()
    return documento


def revogar_documento(db: Session, usuario: User, document_id: int) -> BaboonKnowledgeDocument:
    documento = _documento_com_nivel(db, usuario, document_id, "contribuir")
    db.query(BaboonKnowledgeChunk).filter(BaboonKnowledgeChunk.document_id == documento.id).delete()
    base = db.get(BaboonKnowledgeBase, documento.base_id)
    if base.semantic_enabled and base.vector_store_id and base.vector_generation and documento.vector_status != "desligada":
        # Os vetores do documento saem do banco de vetores pela limpeza.
        db.add(BaboonVectorCleanup(
            vector_store_id=base.vector_store_id, document_id=documento.id, created_at=_utcnow(),
            collection=nome_da_colecao(base.id, base.vector_generation),
        ))
    documento.vector_status, documento.vector_detail, documento.vector_attempts = "desligada", None, 0
    documento.status, documento.status_detail = "revogada", None
    documento.chunk_count, documento.updated_at = 0, _utcnow()
    registrar_auditoria(
        db, event="knowledge.document_revoke", outcome="changed", message="Documento revogado da base.",
        actor=usuario, detail=f"base={documento.base_id}; documento={documento.id}",
    )
    db.commit()
    return documento


def reprocessar_documento(db: Session, usuario: User, document_id: int) -> BaboonKnowledgeDocument:
    """Volta a pendente: lê o arquivo de novo ou baixa o site outra vez."""

    documento = _documento_com_nivel(db, usuario, document_id, "contribuir")
    if documento.status == "processando":
        raise AssistantServiceError(409, "O documento está sendo processado agora.")
    if documento.status == "revogada" and documento.sha256 and documento.kind == "arquivo":
        if _ativos(db, documento.base_id).filter(BaboonKnowledgeDocument.sha256 == documento.sha256).first():
            raise AssistantServiceError(409, "Este arquivo já está nesta base.")
    documento.status, documento.status_detail = "pendente", None
    documento.attempts, documento.next_attempt_at, documento.updated_at = 0, None, _utcnow()
    registrar_auditoria(
        db, event="knowledge.document_reprocess", outcome="changed", message="Documento enviado para processar de novo.",
        actor=usuario, detail=f"base={documento.base_id}; documento={documento.id}",
    )
    db.commit()
    _acordar_worker()
    return documento


def baixar_documento(db: Session, usuario: User, document_id: int) -> tuple[str, bytes]:
    """Arquivo guardado, para quem lê a base. Revogado não sai; site abre pelo endereço."""

    documento = _documento_com_nivel(db, usuario, document_id, "ler")
    if documento.status == "revogada":
        raise AssistantServiceError(404, "Documento não encontrado.")
    if documento.kind == "site":
        raise AssistantServiceError(409, "Este documento é uma página de site: abra pelo endereço.")
    try:
        conteudo = caminho_do_arquivo(documento.storage_key or "").read_bytes()
    except (OSError, AssistantServiceError) as falha:
        raise AssistantServiceError(404, "O arquivo guardado não foi encontrado.") from falha
    registrar_auditoria(
        db, event="knowledge.document_download", outcome="allowed", message="Documento da base entregue.",
        actor=usuario, detail=f"base={documento.base_id}; documento={documento.id}; bytes={len(conteudo)}",
    )
    db.commit()
    return documento.title, conteudo


def listar_documentos(db: Session, usuario: User, base_id: int) -> list[dict]:
    base = _base_com_nivel(db, usuario, base_id, "ler")
    documentos = (
        db.query(BaboonKnowledgeDocument)
        .filter(BaboonKnowledgeDocument.base_id == base.id)
        .order_by(BaboonKnowledgeDocument.created_at.desc(), BaboonKnowledgeDocument.id.desc())
        .all()
    )
    return [serializar_documento(d) for d in documentos]


def serializar_documento(documento: BaboonKnowledgeDocument) -> dict:
    return {
        "id": documento.id,
        "base_id": documento.base_id,
        "kind": documento.kind,
        "title": documento.title,
        "url": documento.url,
        "content_type": documento.content_type,
        "size_bytes": documento.size_bytes or 0,
        "status": documento.status,
        "status_detail": documento.status_detail,
        "chunk_count": documento.chunk_count or 0,
        "processed_at": documento.processed_at.isoformat() if documento.processed_at else None,
        "created_at": documento.created_at.isoformat() if documento.created_at else None,
        "vector_status": documento.vector_status or "desligada",
        "vector_detail": documento.vector_detail,
    }
