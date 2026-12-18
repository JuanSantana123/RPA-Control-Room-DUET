"""
Bancos de vetores do Conhecimento.

Três tipos, todos com as mesmas operações (testar, criar_colecao,
gravar, buscar, apagar_documento, apagar_colecao):

- lion: o banco de vetores do próprio Lion (pgvector num banco separado
  do principal). O endereço vem só da configuração do servidor,
  SAVANNAZ_VECTOR_DATABASE_URL, e nunca aparece na tela;
- postgres: outro PostgreSQL com pgvector. Endereço na tela, senha
  guardada criptografada ou no Cofre;
- http: qualquer serviço por um molde JSON (vector_store_template).

O banco guarda só o id do trecho, o id do documento e o vetor. Quem
busca recebe ids e confere tudo de novo no banco principal (documento
pronto, não revogado, base certa e permissão de leitura).

Cada base usa uma coleção própria, savannaz_kb_<base>_v<geração>. O
nome é conferido antes de virar SQL ou endereço.
"""

from __future__ import annotations

import logging
import math
import os
import re
import threading
from dataclasses import dataclass

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

from baboon import ai_provider
from baboon import vector_store_template as molde_banco
from baboon.provider_template import MoldeInvalido
from core.event_logger import log_event

ENV_DO_LION = "SAVANNAZ_VECTOR_DATABASE_URL"
HNSW_MAXIMO = 2000
HALFVEC_MAXIMO = 4000
DIMENSOES_MAXIMAS = 16000
TIMEOUT_SECONDS = 60
MAX_RESPOSTA_BYTES = 20 * 1024 * 1024

_COMPONENT = "baboon"
_NOME_DA_COLECAO = re.compile(r"^savannaz_kb_\d{1,18}_v\d{1,9}$")

_MENSAGENS_HTTP = {
    "chave_invalida": "O banco de vetores recusou a chave. Confira a chave cadastrada.",
    "sem_permissao": "A chave não tem permissão para essa operação no banco de vetores.",
    "modelo_inexistente": "O banco de vetores não encontrou o endereço ou a coleção. Confira o molde.",
    "limite_provedor": "O banco de vetores pediu para esperar (limite de uso). Tente de novo mais tarde.",
    "pedido_recusado": "O banco de vetores recusou o pedido. Confira o molde.",
    "sem_conexao": "Não foi possível conectar ao banco de vetores.",
    "provedor_indisponivel": "O banco de vetores não respondeu como esperado.",
}


class VectorStoreError(Exception):
    """Falha controlada. `message` é segura para mostrar a quem configura."""

    def __init__(self, code: str, message: str):
        super().__init__(code)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Ponto:
    chunk_id: int
    document_id: int
    vetor: list[float]


def conferir_colecao(nome: str) -> str:
    if not isinstance(nome, str) or not _NOME_DA_COLECAO.match(nome):
        raise VectorStoreError("colecao_invalida", "Nome de coleção inválido.")
    return nome


def _conferir_vetor(vetor) -> list[float]:
    if not isinstance(vetor, (list, tuple)) or not vetor or len(vetor) > DIMENSOES_MAXIMAS:
        raise VectorStoreError("vetor_invalido", "Vetor inválido.")
    saida = []
    for numero in vetor:
        if isinstance(numero, bool) or not isinstance(numero, (int, float)) or not math.isfinite(numero):
            raise VectorStoreError("vetor_invalido", "Vetor inválido.")
        saida.append(float(numero))
    return saida


# ============================================================
# DISPONIBILIDADE E ENDEREÇOS
# ============================================================

def _url_do_lion() -> URL | None:
    valor = (os.environ.get(ENV_DO_LION) or "").strip()
    if not valor:
        return None
    try:
        url = make_url(valor)
    except ArgumentError:
        raise VectorStoreError("endereco_invalido", f"{ENV_DO_LION} não é um endereço válido.") from None
    if not url.drivername.startswith("postgresql"):
        raise VectorStoreError("endereco_invalido", f"{ENV_DO_LION} precisa ser um endereço PostgreSQL.")
    return url


def _url_do_postgres(base_url: str, senha: str | None) -> URL:
    """Endereço da tela (sem senha) + senha guardada à parte."""

    try:
        url = make_url((base_url or "").strip())
    except ArgumentError:
        raise VectorStoreError("endereco_invalido", "Endereço do PostgreSQL inválido.") from None
    if not url.drivername.startswith("postgresql") or not url.host or not url.database:
        raise VectorStoreError(
            "endereco_invalido", "Use um endereço como postgresql://usuario@servidor:5432/banco."
        )
    return url.set(password=senha) if senha else url


def disponibilidade(store) -> tuple[bool, str | None]:
    """(pode usar, motivo quando não pode). Não conecta em nada."""

    try:
        if store.kind == "lion":
            if _url_do_lion() is None:
                return False, f"O banco de vetores do Lion não está configurado neste servidor ({ENV_DO_LION})."
            return True, None
        if store.kind == "postgres":
            _url_do_postgres(store.base_url or "", None)
            return True, None
        if store.kind == "http":
            if not (store.base_url or "").strip():
                return False, "Falta o endereço do banco de vetores."
            molde_banco.validar_molde(store.template, chave_no_endereco=bool(store.key_in_url))
            return True, None
    except VectorStoreError as erro:
        return False, erro.message
    except MoldeInvalido as erro:
        return False, f"Molde inválido: {erro}"
    return False, "Tipo de banco de vetores desconhecido."


def _chave_do_banco(db, store) -> str | None:
    """Senha (postgres) ou chave (http), lida só na hora de usar."""

    from baboon import assistants_service as servico

    if store.vault_field_name:
        return servico._chave_da_credencial(db, store)
    if not store.api_key_encrypted:
        return None
    try:
        return servico.descriptografar(store.api_key_encrypted, associated_data=f"baboon_vector_store:{store.id}")
    except Exception as erro:
        log_event(
            f"Falha ao abrir a chave do banco de vetores ({type(erro).__name__}).",
            event="vector_store.decrypt_failed",
            category="SECURITY",
            component=_COMPONENT,
            status="error",
        )
        raise VectorStoreError(
            "chave_indisponivel", "Não foi possível abrir a chave do banco de vetores com o Vault deste servidor."
        ) from erro


def abrir(db, store, *, transport=None):
    """O banco pronto para usar. Não conecta até a primeira operação."""

    disponivel, motivo = disponibilidade(store)
    if not disponivel:
        raise VectorStoreError("indisponivel", motivo or "Banco de vetores indisponível.")
    if store.kind == "lion":
        return BancoPgvector(_url_do_lion())
    if store.kind == "postgres":
        return BancoPgvector(_url_do_postgres(store.base_url, _chave_do_banco(db, store)))
    chave = _chave_do_banco(db, store)
    if transport is None and store.call_via == "maquinas_ia":
        from baboon import ai_remote

        transport = ai_remote.criar_transporte(db)
    return BancoHttp(store, chave, transport)


# ============================================================
# PGVECTOR (LION OU OUTRO POSTGRESQL)
# ============================================================

_ENGINES: dict[str, object] = {}
_ENGINES_LOCK = threading.Lock()


def _engine(url: URL):
    chave = url.render_as_string(hide_password=False)
    with _ENGINES_LOCK:
        engine = _ENGINES.get(chave)
        if engine is None:
            engine = create_engine(
                url,
                pool_pre_ping=True,
                pool_size=2,
                max_overflow=3,
                pool_recycle=1800,
                connect_args={"connect_timeout": 10, "application_name": "savannaz-vetores"},
            )
            _ENGINES[chave] = engine
        return engine


def descartar_conexoes() -> None:
    """Fecha as conexões guardadas (troca de senha, testes)."""

    with _ENGINES_LOCK:
        for engine in _ENGINES.values():
            engine.dispose()
        _ENGINES.clear()


def _literal(vetor: list[float]) -> str:
    return "[" + ",".join(repr(n) for n in vetor) + "]"


class BancoPgvector:
    def __init__(self, url: URL):
        self._url = url

    def _falha(self, erro: Exception, operacao: str) -> VectorStoreError:
        log_event(
            f"Banco de vetores (pgvector) falhou em {operacao} ({type(erro).__name__}).",
            event="vector_store.pgvector_failed",
            category="INTEGRATION",
            component=_COMPONENT,
            status="error",
            level=logging.WARNING,
        )
        return VectorStoreError("sem_conexao", "Não foi possível usar o banco de vetores (PostgreSQL).")

    def _conectar(self):
        return _engine(self._url).begin()

    def _dimensoes(self, conexao, colecao: str) -> int | None:
        return conexao.execute(
            text(
                "SELECT a.atttypmod FROM pg_attribute a "
                "WHERE a.attrelid = to_regclass(:t) AND a.attname = 'embedding' AND NOT a.attisdropped"
            ),
            {"t": f'public."{colecao}"'},
        ).scalar()

    def testar(self) -> str:
        try:
            with self._conectar() as conexao:
                versao = conexao.execute(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                ).scalar()
        except SQLAlchemyError as erro:
            raise self._falha(erro, "testar") from None
        if not versao:
            raise VectorStoreError(
                "sem_pgvector",
                "pgvector não está instalado nesse banco. Um administrador do banco precisa rodar "
                "CREATE EXTENSION vector; nele.",
            )
        return f"pgvector {versao}"

    def criar_colecao(self, colecao: str, dimensoes: int) -> None:
        conferir_colecao(colecao)
        if isinstance(dimensoes, bool) or not isinstance(dimensoes, int) or not 1 <= dimensoes <= DIMENSOES_MAXIMAS:
            raise VectorStoreError("vetor_invalido", f"O tamanho do vetor precisa ser de 1 a {DIMENSOES_MAXIMAS}.")
        tabela = f'"{colecao}"'
        try:
            with self._conectar() as conexao:
                atual = self._dimensoes(conexao, colecao)
                if atual is not None and atual != dimensoes:
                    raise VectorStoreError(
                        "tamanho_errado", "A coleção já existe com outro tamanho de vetor. Refaça os vetores da base."
                    )
                conexao.execute(text(
                    f"CREATE TABLE IF NOT EXISTS {tabela} ("
                    "chunk_id bigint PRIMARY KEY, document_id bigint NOT NULL, "
                    f"embedding vector({dimensoes}) NOT NULL)"
                ))
                conexao.execute(text(f'CREATE INDEX IF NOT EXISTS "{colecao}_doc" ON {tabela} (document_id)'))
                if dimensoes <= HNSW_MAXIMO:
                    conexao.execute(text(
                        f'CREATE INDEX IF NOT EXISTS "{colecao}_hnsw" ON {tabela} '
                        "USING hnsw (embedding vector_cosine_ops)"
                    ))
                elif dimensoes <= HALFVEC_MAXIMO:
                    conexao.execute(text(
                        f'CREATE INDEX IF NOT EXISTS "{colecao}_hnsw" ON {tabela} '
                        f"USING hnsw ((embedding::halfvec({dimensoes})) halfvec_cosine_ops)"
                    ))
        except SQLAlchemyError as erro:
            raise self._falha(erro, "criar_colecao") from None

    def gravar(self, colecao: str, pontos: list[Ponto]) -> None:
        conferir_colecao(colecao)
        if not pontos:
            return
        linhas = [
            {"c": int(p.chunk_id), "d": int(p.document_id), "v": _literal(_conferir_vetor(p.vetor))}
            for p in pontos
        ]
        try:
            with self._conectar() as conexao:
                dimensoes = self._dimensoes(conexao, colecao)
                if dimensoes is None:
                    raise VectorStoreError("sem_colecao", "A coleção da base não existe no banco de vetores.")
                if any(len(p.vetor) != dimensoes for p in pontos):
                    raise VectorStoreError(
                        "tamanho_errado", "O vetor tem outro tamanho que o da coleção. Refaça os vetores da base."
                    )
                conexao.execute(
                    text(
                        f'INSERT INTO "{colecao}" (chunk_id, document_id, embedding) '
                        "VALUES (:c, :d, CAST(:v AS vector)) "
                        "ON CONFLICT (chunk_id) DO UPDATE SET document_id = EXCLUDED.document_id, "
                        "embedding = EXCLUDED.embedding"
                    ),
                    linhas,
                )
        except SQLAlchemyError as erro:
            raise self._falha(erro, "gravar") from None

    def buscar(self, colecao: str, vetor: list[float], limite: int) -> list[int]:
        conferir_colecao(colecao)
        vetor = _conferir_vetor(vetor)
        limite = max(1, min(int(limite), 200))
        try:
            with self._conectar() as conexao:
                dimensoes = self._dimensoes(conexao, colecao)
                if dimensoes is None:
                    return []
                if len(vetor) != dimensoes:
                    raise VectorStoreError(
                        "tamanho_errado", "A pergunta virou um vetor de outro tamanho que o da base."
                    )
                if HNSW_MAXIMO < dimensoes <= HALFVEC_MAXIMO:
                    ordem = f"embedding::halfvec({dimensoes}) <=> CAST(:v AS halfvec({dimensoes}))"
                else:
                    ordem = "embedding <=> CAST(:v AS vector)"
                conexao.execute(text("SET LOCAL hnsw.ef_search = 100"))
                linhas = conexao.execute(
                    text(f'SELECT chunk_id FROM "{colecao}" ORDER BY {ordem} LIMIT :n'),
                    {"v": _literal(vetor), "n": limite},
                ).scalars().all()
        except SQLAlchemyError as erro:
            raise self._falha(erro, "buscar") from None
        return [int(i) for i in linhas]

    def apagar_documento(self, colecao: str, document_id: int) -> None:
        conferir_colecao(colecao)
        try:
            with self._conectar() as conexao:
                if self._dimensoes(conexao, colecao) is None:
                    return
                conexao.execute(text(f'DELETE FROM "{colecao}" WHERE document_id = :d'), {"d": int(document_id)})
        except SQLAlchemyError as erro:
            raise self._falha(erro, "apagar_documento") from None

    def apagar_colecao(self, colecao: str) -> None:
        conferir_colecao(colecao)
        try:
            with self._conectar() as conexao:
                conexao.execute(text(f'DROP TABLE IF EXISTS "{colecao}"'))
        except SQLAlchemyError as erro:
            raise self._falha(erro, "apagar_colecao") from None

    def _definicao_do_indice(self, colecao: str) -> str:
        conferir_colecao(colecao)
        with self._conectar() as conexao:
            return conexao.execute(
                text("SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' AND indexname = :n"),
                {"n": f"{colecao}_hnsw"},
            ).scalar() or ""


# ============================================================
# HTTP (MOLDE)
# ============================================================

class BancoHttp:
    def __init__(self, store, chave: str | None, transport=None):
        self._store = store
        self._molde = store.template
        self._chave = chave
        self._transport = transport

    def _chamar(self, operacao: str, variaveis: dict):
        metodo, caminho, corpo = molde_banco.montar(self._molde, operacao, variaveis)
        imitacao = {
            "pedido": {"caminho": caminho, "cabecalhos": self._molde.get("cabecalhos") or {}},
            "resposta": self._molde.get("resposta") or {},
        }
        url = ai_provider._url(imitacao, self._store.base_url, self._chave)
        try:
            return ai_provider._enviar(
                imitacao,
                self._store.base_url,
                self._chave,
                corpo,
                TIMEOUT_SECONDS,
                self._transport,
                [],
                MAX_RESPOSTA_BYTES,
                metodo=metodo,
                url=url,
                status_ok=molde_banco.status_aceitos(self._molde, operacao),
            )
        except ai_provider.ProviderError as erro:
            mensagem = _MENSAGENS_HTTP.get(erro.code, _MENSAGENS_HTTP["provedor_indisponivel"])
            if erro.mensagem:
                mensagem = f"{mensagem} Resposta: {erro.mensagem}"
            raise VectorStoreError(erro.code, mensagem) from None

    def testar(self) -> str:
        self._chamar("testar", {})
        return "Conectado"

    def criar_colecao(self, colecao: str, dimensoes: int) -> None:
        conferir_colecao(colecao)
        if molde_banco.tem_operacao(self._molde, "criar_colecao"):
            self._chamar("criar_colecao", {"colecao": colecao, "dimensoes": dimensoes})

    def gravar(self, colecao: str, pontos: list[Ponto]) -> None:
        conferir_colecao(colecao)
        base_id = int(colecao.split("_")[2])
        lote = molde_banco.lote_de_gravacao(self._molde)
        for inicio in range(0, len(pontos), lote):
            preenchidos = [
                molde_banco.montar_ponto(self._molde, {
                    "id": int(p.chunk_id),
                    "id_texto": str(p.chunk_id),
                    "vetor": _conferir_vetor(p.vetor),
                    "documento_id": int(p.document_id),
                    "documento_id_texto": str(p.document_id),
                    "base_id": base_id,
                    "colecao": colecao,
                })
                for p in pontos[inicio:inicio + lote]
            ]
            self._chamar("gravar", {"colecao": colecao, "pontos": preenchidos})

    def buscar(self, colecao: str, vetor: list[float], limite: int) -> list[int]:
        conferir_colecao(colecao)
        limite = max(1, min(int(limite), 200))
        resposta = self._chamar("buscar", {"colecao": colecao, "vetor": _conferir_vetor(vetor), "limite": limite})
        return molde_banco.ler_ids(self._molde, resposta)[:limite]

    def apagar_documento(self, colecao: str, document_id: int) -> None:
        conferir_colecao(colecao)
        self._chamar("apagar_documento", {
            "colecao": colecao,
            "documento_id": int(document_id),
            "documento_id_texto": str(document_id),
        })

    def apagar_colecao(self, colecao: str) -> None:
        conferir_colecao(colecao)
        if molde_banco.tem_operacao(self._molde, "apagar_colecao"):
            self._chamar("apagar_colecao", {"colecao": colecao})
