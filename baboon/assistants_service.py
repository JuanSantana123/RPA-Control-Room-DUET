"""Regras de negócio dos Assistentes do SAVANNAZ Baboon.

Acesso em duas camadas, sempre conferidas no servidor:

    1. permissão do perfil: Assistants:use/create/manage/audit;
    2. papéis de cada assistente: só quem tem um dos papéis ligados
       a um assistente publicado enxerga e conversa com ele.

A conferência é refeita em toda pergunta e em todo download, então
tirar um papel de um assistente vale na próxima chamada.

Dois modos de resposta, decididos pelo fonte.py publicado:

    - ferramentas: a IA configurada no assistente chama as funções
      públicas das Fontes (no máximo 5 por pergunta) e responde;
    - responder: a Fonte define `responder`; o próprio código dela
      responde e a IA do Lion não é chamada. Um assistente nesse
      modo tem só essa Fonte.

Nenhum erro bruto (de Fonte, do provedor ou do banco) volta para a
tela: cada falha vira uma mensagem conhecida em português.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from auth.permissions import usuario_tem_permissao
from baboon import ai_provider, provider_template, source_remote, sources
from core.event_logger import log_event
from core.request_context import get_client_ip, get_request_id, mark_domain_audit_event
from models import (
    BaboonAiProvider,
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantFolder,
    BaboonAssistantRole,
    BaboonAssistantSettings,
    BaboonAssistantSource,
    BaboonConversation,
    BaboonMessage,
    BaboonMessageReference,
    BaboonSource,
    BaboonSourceVersion,
    Role,
    User,
    UserRole,
    VaultCredential,
    VaultField,
)
from models.assistants import AI_PROVIDER_KINDS, ASSISTANT_FOLDER_MAX_DEPTH
from vault.crypto import criptografar, descriptografar


_COMPONENT = "BABOON_ASSISTANTS"

RESOURCE = "Assistants"

MAX_QUESTION_CHARS = 4000
MAX_HISTORY_MESSAGES = 10
MAX_CONFIG_CHARS = 8000


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _int_env(nome: str, padrao: int, minimo: int, maximo: int) -> int:
    try:
        valor = int(os.getenv(nome, "").strip() or padrao)
    except ValueError:
        return padrao
    return max(minimo, min(maximo, valor))


def retention_days() -> int:
    return _int_env("SAVANNAZ_ASSISTANTS_RETENTION_DAYS", 90, 1, 3650)


def questions_per_minute() -> int:
    return _int_env("SAVANNAZ_ASSISTANTS_QUESTIONS_PER_MINUTE", 10, 1, 600)


class AssistantServiceError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


# ============================================================
# CONFIGURAÇÕES (LIMITES PADRÃO E TETOS)
# ============================================================

CONFIRMACAO_TETOS = "ALTERAR LIMITES"
CONFIRMACAO_CHAVE_NO_ENDERECO = "CHAVE NO ENDEREÇO"

CAMPOS_DA_CONFIGURACAO = (
    "max_tool_calls",
    "call_timeout_seconds",
    "answer_deadline_seconds",
    "max_response_mb",
    "questions_per_minute",
    "ceiling_tool_calls",
    "ceiling_deadline_seconds",
    "ceiling_response_mb",
)

CAMPOS_DOS_TETOS = ("ceiling_tool_calls", "ceiling_deadline_seconds", "ceiling_response_mb")

# Faixas que nem um teto liberado pode passar: protegem o servidor
# de um valor digitado errado (ex.: 100000 consultas).
FAIXA_CONSULTAS = (1, 1000)
FAIXA_TEMPO_TOTAL = (10, 86400)
FAIXA_TEMPO_CHAMADA = (5, 86400)
FAIXA_RESPOSTA_MB = (1, 1024)
FAIXA_PERGUNTAS_POR_MINUTO = (1, 600)

TETO_PADRAO_CONSULTAS = 50
TETO_PADRAO_TEMPO_TOTAL = 1800
TETO_PADRAO_RESPOSTA_MB = 50


def _configuracao_padrao() -> dict:
    return {
        "max_tool_calls": ai_provider.MAX_TOOL_CALLS,
        "call_timeout_seconds": ai_provider.REQUEST_TIMEOUT_SECONDS,
        "answer_deadline_seconds": ai_provider.ANSWER_DEADLINE_SECONDS,
        "max_response_mb": ai_provider.MAX_RESPONSE_BYTES // (1024 * 1024),
        "questions_per_minute": questions_per_minute(),
        "ceiling_tool_calls": TETO_PADRAO_CONSULTAS,
        "ceiling_deadline_seconds": TETO_PADRAO_TEMPO_TOTAL,
        "ceiling_response_mb": TETO_PADRAO_RESPOSTA_MB,
    }


def _valores_configurados(db: Session) -> dict:
    linha = db.get(BaboonAssistantSettings, 1)
    if linha is None:
        return _configuracao_padrao()
    return {campo: getattr(linha, campo) for campo in CAMPOS_DA_CONFIGURACAO}


def obter_configuracoes(db: Session) -> dict:
    linha = db.get(BaboonAssistantSettings, 1)
    dados = _valores_configurados(db)
    dados["updated_at"] = linha.updated_at.isoformat() if linha and linha.updated_at else None
    return dados


def _inteiro(valor, nome: str, faixa: tuple[int, int]) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise AssistantServiceError(422, f"{nome}: informe um número inteiro.")
    minimo, maximo = faixa
    if not minimo <= valor <= maximo:
        raise AssistantServiceError(422, f"{nome}: use um valor entre {minimo} e {maximo}.")
    return valor


def _conferir_configuracao(dados: dict) -> None:
    _inteiro(dados["ceiling_tool_calls"], "Teto de consultas às Fontes", FAIXA_CONSULTAS)
    _inteiro(dados["ceiling_deadline_seconds"], "Teto de tempo total", FAIXA_TEMPO_TOTAL)
    _inteiro(dados["ceiling_response_mb"], "Teto do tamanho da resposta", FAIXA_RESPOSTA_MB)
    _inteiro(dados["max_tool_calls"], "Consultas às Fontes por pergunta", (1, dados["ceiling_tool_calls"]))
    _inteiro(
        dados["answer_deadline_seconds"], "Tempo total da pergunta",
        (FAIXA_TEMPO_TOTAL[0], dados["ceiling_deadline_seconds"]),
    )
    _inteiro(dados["max_response_mb"], "Tamanho da resposta", (1, dados["ceiling_response_mb"]))
    _inteiro(
        dados["call_timeout_seconds"], "Tempo por chamada",
        (FAIXA_TEMPO_CHAMADA[0], dados["answer_deadline_seconds"]),
    )
    _inteiro(dados["questions_per_minute"], "Perguntas por minuto por pessoa", FAIXA_PERGUNTAS_POR_MINUTO)


def salvar_configuracoes(db: Session, actor: User, *, confirmation: str | None = None, **campos) -> dict:
    atuais = _valores_configurados(db)
    novos = {campo: campos[campo] for campo in CAMPOS_DA_CONFIGURACAO}
    _conferir_configuracao(novos)
    tetos_mudaram = any(novos[c] != atuais[c] for c in CAMPOS_DOS_TETOS)
    if tetos_mudaram and (confirmation or "").strip() != CONFIRMACAO_TETOS:
        raise AssistantServiceError(422, f'Para mudar os tetos, digite "{CONFIRMACAO_TETOS}" para confirmar.')

    linha = db.get(BaboonAssistantSettings, 1)
    if linha is None:
        linha = BaboonAssistantSettings(id=1)
        db.add(linha)
    for campo, valor in novos.items():
        setattr(linha, campo, valor)
    linha.updated_at = _utcnow()
    linha.updated_by_user_id = actor.id

    mudancas = "; ".join(f"{c}: {atuais[c]} -> {novos[c]}" for c in CAMPOS_DA_CONFIGURACAO if atuais[c] != novos[c])
    if tetos_mudaram:
        registrar_auditoria(
            db, event="settings.ceilings", outcome="changed",
            message="Tetos dos Assistentes alterados com confirmação.", actor=actor, detail=mudancas,
        )
    else:
        registrar_auditoria(
            db, event="settings.update", outcome="changed",
            message="Configurações dos Assistentes salvas.", actor=actor, detail=mudancas or "sem mudança",
        )
    db.commit()
    return obter_configuracoes(db)


def _limites_efetivos(db: Session, assistente: BaboonAssistant) -> ai_provider.Limites:
    """Exceção do assistente ou padrão, sem passar dos tetos atuais."""

    dados = _valores_configurados(db)
    consultas = min(assistente.max_tool_calls or dados["max_tool_calls"], dados["ceiling_tool_calls"])
    prazo = min(
        assistente.answer_deadline_seconds or dados["answer_deadline_seconds"], dados["ceiling_deadline_seconds"]
    )
    resposta_mb = min(dados["max_response_mb"], dados["ceiling_response_mb"])
    return ai_provider.Limites(
        max_tool_calls=consultas,
        call_timeout_seconds=min(dados["call_timeout_seconds"], prazo),
        answer_deadline_seconds=prazo,
        max_response_bytes=resposta_mb * 1024 * 1024,
    )


def _excecoes_do_assistente(db: Session, max_tool_calls, answer_deadline_seconds) -> tuple[int | None, int | None]:
    dados = _valores_configurados(db)
    consultas = prazo = None
    if max_tool_calls is not None:
        consultas = _inteiro(max_tool_calls, "Consultas às Fontes por pergunta", (1, dados["ceiling_tool_calls"]))
    if answer_deadline_seconds is not None:
        prazo = _inteiro(
            answer_deadline_seconds, "Tempo total da pergunta",
            (FAIXA_TEMPO_TOTAL[0], dados["ceiling_deadline_seconds"]),
        )
    return consultas, prazo


# Mensagens exibidas para os códigos das Fontes e do provedor.
SOURCE_ERROR_MESSAGES = {
    "pacote_vazio": "O arquivo enviado está vazio.",
    "pacote_grande": "O pacote passa do tamanho permitido (20 MB compactado, 100 MB extraído).",
    "pacote_nao_zip": "O arquivo enviado não é um ZIP válido.",
    "pacote_muitos_arquivos": "O pacote tem arquivos demais (máximo 2000).",
    "pacote_caminho_invalido": "O pacote tem caminhos inválidos (absolutos, com '..' ou links).",
    "pacote_sem_fonte": "O pacote precisa ter o arquivo fonte.py na raiz.",
    "fonte_sintaxe": "O fonte.py tem erro de sintaxe ou não está em UTF-8.",
    "fonte_sem_funcoes": (
        "O fonte.py precisa ter ao menos uma função pública (nome sem _ no início) "
        "para a IA chamar, ou a função responder."
    ),
    "fonte_nome_funcao": "Nome de função inválido no fonte.py: use só letras, números e _ (até 64).",
    "fonte_assinatura": (
        "Uma função pública do fonte.py precisa receber (texto) ou (texto, contexto) "
        "e não pode ser async. Use _ no início do nome para funções internas."
    ),
    "fonte_muitas_funcoes": (
        "O fonte.py tem mais de 10 funções públicas. Use _ no início do nome para funções internas."
    ),
    "sem_baixar": "Esta fonte não tem a função baixar: o arquivo não pode ser baixado.",
    "pacote_ausente": "O pacote desta versão não foi encontrado no servidor.",
    "pacote_alterado": "O pacote desta versão foi alterado no disco (SHA-256 diferente) e não será executado.",
    "pacote_invalido": "Versão da fonte inválida.",
    "tempo_esgotado": "A fonte não respondeu dentro do tempo limite.",
    "arquivo_grande": "O arquivo passa do tamanho máximo de download (50 MB).",
    "resposta_invalida": "A fonte devolveu uma resposta fora do formato esperado.",
    "importacao": "O código da fonte falhou ao carregar.",
    "execucao": "O código da fonte falhou durante a execução.",
    "pedido_invalido": "Pedido inválido para a fonte.",
    "operacao_invalida": "Operação inválida para a fonte.",
    "sem_versao": "A fonte ainda não tem versão publicada.",
    "credencial": "Não foi possível ler a credencial do Vault ligada à fonte.",
    # Execução na máquina de IA (Device com Função IA ou RPA e IA).
    "sem_maquina_ia": (
        "Nenhuma máquina de IA disponível agora. Confira em Devices se há uma máquina "
        "com Função IA ou RPA e IA, online e liberada."
    ),
    "device_indisponivel": "A máquina de IA não respondeu. Tente de novo em instantes.",
    "device_recusou": "A máquina de IA recusou a conexão do Lion. Confira o cadastro do Device.",
    "device_sem_conta": "A máquina de IA não tem conta de execução Windows configurada.",
    "device_sem_funcao_ia": "O Device não está com a Função IA ou RPA e IA.",
    "pasta_desprotegida": "A máquina de IA não conseguiu proteger a pasta das fontes.",
    "pacote_inseguro": "O pacote tem caminhos ou arquivos não permitidos.",
    "pacote_sha256_diferente": "O pacote chegou diferente na máquina de IA.",
    "requirements_invalido": "O requirements.txt da fonte é inválido.",
    "pedido_grande": "O pedido para a fonte passa do limite permitido.",
    "conta_invalida": "A conta de execução da máquina de IA é inválida.",
    "senha_incorreta": "Usuário ou senha da conta de execução incorretos na máquina de IA.",
    "sem_permissao_lote": (
        "A conta de execução não tem o direito \"Fazer logon como um trabalho em lotes\" "
        "na máquina de IA. Peça à TI para liberar."
    ),
    "senha_expirada": "A senha da conta de execução expirou.",
    "conta_desativada": "A conta de execução está desativada.",
    "conta_bloqueada": "A conta de execução está bloqueada.",
    "senha_precisa_trocar": "A senha da conta de execução precisa ser trocada antes do uso.",
    "sem_servidor_logon": "A máquina de IA não encontrou o domínio para validar a conta de execução.",
    "conta_restrita": "Uma restrição da conta de execução impediu o logon na máquina de IA.",
    "fora_do_horario": "A conta de execução não pode fazer logon neste horário.",
    "logon_falhou": "O Windows recusou o logon da conta de execução.",
    "device_ocupado": "As máquinas de IA estão no limite de perguntas ao mesmo tempo. Tente de novo.",
    "ambiente_pendente": "As bibliotecas desta fonte ainda não foram instaladas na máquina de IA.",
    "instalacao_em_andamento": (
        "Outra instalação de bibliotecas está em andamento na máquina de IA. Tente de novo em instantes."
    ),
    "instalacao_falhou": "Não foi possível instalar as bibliotecas da fonte na máquina de IA.",
    "ambiente_falhou": "Não foi possível preparar o ambiente Python da fonte na máquina de IA.",
    "python_indisponivel": "O Python da máquina de IA não está disponível.",
    "processo_nao_criado": "O Windows não conseguiu iniciar a fonte com a conta de execução.",
    "python_nao_abriu": "O Python da fonte não conseguiu iniciar com a conta de execução.",
    "saida_grande": "A fonte devolveu mais dados que o permitido e foi encerrada.",
    "erro_na_fonte": "A fonte terminou sem resposta válida.",
    "modo_invalido": "O modo de execução da fonte é inválido.",
    "senha_nao_permitida": "No modo sessão aberta a máquina de IA não recebe a senha da conta.",
    "conta_execucao_desconhecida": (
        "A máquina de IA ainda não sabe qual é a conta de execução. Abra a sessão Windows "
        "do Device pelo SAVANNAZ (como nos robôs) e tente de novo."
    ),
    "conta_diferente": "A conta enviada não é a conta de execução da máquina de IA.",
    "sem_sessao_aberta": "A conta de execução não tem sessão Windows aberta na máquina de IA.",
    "sessao_indisponivel": "Não foi possível usar a sessão Windows aberta da máquina de IA.",
}

PROVIDER_ERROR_MESSAGES = {
    "chave_invalida": "A chave de API foi recusada pelo provedor.",
    "sem_permissao": "A chave de API não tem permissão para este modelo.",
    "modelo_inexistente": "O modelo informado não existe ou não está disponível para esta chave.",
    "limite_provedor": "O provedor de IA está limitando as chamadas. Tente de novo em instantes.",
    "pedido_recusado": "O provedor recusou o pedido. Confira o modelo e os campos do corpo no molde.",
    "provedor_indisponivel": "O provedor de IA está indisponível no momento.",
    "sem_conexao": "Não foi possível conectar ao provedor de IA a partir deste servidor.",
    "resposta_vazia": "O provedor de IA não devolveu resposta.",
    "sem_chave": "O provedor não tem chave de API cadastrada.",
    "sem_ferramentas": (
        "O modelo respondeu, mas não chamou funções. Ele precisa suportar chamada de "
        "funções (tool calling) para funcionar nos Assistentes."
    ),
    "molde_incompleto": (
        "Este assistente usa Fontes, mas o molde do provedor não tem os campos de funções "
        "(ferramenta, mensagens e resposta). Complete o molde do provedor."
    ),
    "molde_sem_pedido": (
        "O provedor respondeu, mas não veio pedido de função em {detalhe}. Confira "
        "resposta.pedidos_de_fonte no molde e se o modelo aceita chamada de funções."
    ),
    "molde_campo": "O pedido de função veio, mas o campo {detalhe} não foi encontrado nele. Confira o molde.",
    "molde_sem_texto": "O provedor respondeu, mas não veio texto em {detalhe}. Confira resposta.texto no molde.",
}


def mensagem_do_provedor(erro: "ai_provider.ProviderError") -> str:
    """Mensagem segura para a tela. `detalhe` é um lugar do molde, nunca um valor."""

    modelo = PROVIDER_ERROR_MESSAGES.get(erro.code, "Falha no provedor de IA.")
    return modelo.replace("{detalhe}", erro.detalhe or "o caminho do molde")

ANSWERED_BY_LION_AI = "lion_ai"
ANSWERED_BY_SOURCE = "source_code"


# ============================================================
# AUDITORIA
# ============================================================

def registrar_auditoria(
    db: Session,
    *,
    event: str,
    outcome: str,
    message: str,
    actor: User | None,
    assistant_id: int | None = None,
    source_id: int | None = None,
    detail: str | None = None,
) -> None:
    """Grava o evento consultável e o log estruturado. Não faz commit."""

    client_ip = get_client_ip()
    db.add(
        BaboonAssistantAuditEvent(
            created_at=_utcnow(),
            event=event,
            outcome=outcome,
            actor_user_id=actor.id if actor else None,
            actor_username=actor.username if actor else None,
            assistant_id=assistant_id,
            source_id=source_id,
            detail=detail[:500] if detail else None,
            client_ip=client_ip,
            request_id=get_request_id(),
        )
    )
    log_event(
        message,
        event=event,
        category="AUDIT",
        component=_COMPONENT,
        status=outcome,
        actor_user_id=actor.id if actor else None,
        actor_username=actor.username if actor else None,
        action=event,
        resource_type="assistant",
        resource_name=str(assistant_id or source_id or ""),
        client_ip=client_ip,
    )
    mark_domain_audit_event()


def listar_auditoria(
    db: Session,
    *,
    limit: int = 100,
    offset: int = 0,
    event: str | None = None,
    assistant_id: int | None = None,
) -> tuple[list[BaboonAssistantAuditEvent], int]:
    consulta = db.query(BaboonAssistantAuditEvent)
    if event:
        consulta = consulta.filter(BaboonAssistantAuditEvent.event == event)
    if assistant_id:
        consulta = consulta.filter(BaboonAssistantAuditEvent.assistant_id == assistant_id)
    total = consulta.count()
    itens = (
        consulta.order_by(BaboonAssistantAuditEvent.id.desc())
        .offset(max(0, offset))
        .limit(max(1, min(500, limit)))
        .all()
    )
    return itens, total


def nomes_da_auditoria(
    db: Session, itens: list[BaboonAssistantAuditEvent]
) -> tuple[dict[int, str], dict[int, str]]:
    """Nomes atuais dos assistentes e fontes citados na página."""

    assistentes = {i.assistant_id for i in itens if i.assistant_id}
    fontes = {i.source_id for i in itens if i.source_id}
    nomes_assistentes = (
        dict(db.query(BaboonAssistant.id, BaboonAssistant.name).filter(BaboonAssistant.id.in_(assistentes)).all())
        if assistentes else {}
    )
    nomes_fontes = (
        dict(db.query(BaboonSource.id, BaboonSource.name).filter(BaboonSource.id.in_(fontes)).all())
        if fontes else {}
    )
    return nomes_assistentes, nomes_fontes


# ============================================================
# VALIDAÇÕES COMUNS
# ============================================================

def _nome(valor: str | None, campo: str = "Nome", maximo: int = 80) -> str:
    texto = (valor or "").strip()
    if not texto:
        raise AssistantServiceError(422, f"{campo} é obrigatório.")
    if len(texto) > maximo:
        raise AssistantServiceError(422, f"{campo} pode ter no máximo {maximo} caracteres.")
    return texto


def _texto_opcional(valor: str | None, maximo: int) -> str | None:
    texto = (valor or "").strip()
    if len(texto) > maximo:
        raise AssistantServiceError(422, f"Texto pode ter no máximo {maximo} caracteres.")
    return texto or None


def _ids_existentes(db: Session, modelo, ids: list[int], rotulo: str) -> list[int]:
    unicos = sorted({int(i) for i in ids})
    if not unicos:
        return []
    encontrados = {linha[0] for linha in db.query(modelo.id).filter(modelo.id.in_(unicos)).all()}
    if len(encontrados) != len(unicos):
        raise AssistantServiceError(422, f"{rotulo} inexistente na seleção.")
    return unicos


def _papeis_do_usuario(db: Session, usuario: User) -> set[int]:
    return {linha[0] for linha in db.query(UserRole.role_id).filter(UserRole.user_id == usuario.id).all()}


def _nome_duplicado(db: Session, modelo, nome: str, ignorar_id: int | None = None) -> bool:
    consulta = db.query(modelo.id).filter(func.lower(modelo.name) == nome.lower())
    if ignorar_id:
        consulta = consulta.filter(modelo.id != ignorar_id)
    return consulta.first() is not None


# ============================================================
# PROVEDORES DE IA
# ============================================================

KIND_ANTHROPIC = "anthropic"
KIND_OPENAI = "openai_compatible"
ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"

# Modelos que aceitam a reserva automática do servidor (beta
# server-side-fallback-2026-07-01). Só usada ao montar o molde pronto
# do Claude para um pedido antigo, sem molde.
_MODELOS_COM_RESERVA = (
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-fable-5",
)


def molde_claude_para(modelo: str) -> dict:
    """Molde pronto do Claude; sem a reserva automática se o modelo não aceita."""

    molde = provider_template.molde_pronto("claude")
    if modelo not in _MODELOS_COM_RESERVA:
        molde["pedido"]["cabecalhos"].pop("anthropic-beta", None)
        molde["pedido"]["corpo"].pop("fallbacks", None)
    return molde


def _tipo_pelo_endereco(base_url: str) -> str:
    """Só informativo (coluna kind): o comportamento vem do molde."""

    host = (urlsplit(base_url).hostname or "").lower()
    return KIND_ANTHROPIC if host == "anthropic.com" or host.endswith(".anthropic.com") else KIND_OPENAI


def serializar_provedor(provedor: BaboonAiProvider) -> dict:
    return {
        "id": provedor.id,
        "name": provedor.name,
        "kind": provedor.kind,
        "model": provedor.model,
        "base_url": provedor.base_url,
        "template": provedor.template,
        "has_api_key": bool(provedor.api_key_encrypted),
        "key_in_url": bool(provedor.key_in_url),
        "runs_in_cloud": ai_provider.roda_na_nuvem(provedor.base_url),
        "updated_at": provedor.updated_at.isoformat() if provedor.updated_at else None,
    }


def moldes_prontos() -> list[dict]:
    return [
        {"id": "claude", "name": "Claude (Anthropic)", "base_url": ANTHROPIC_BASE_URL,
         "template": provider_template.molde_pronto("claude")},
        {"id": "openai", "name": "OpenAI (/chat/completions)", "base_url": "https://api.openai.com/v1",
         "template": provider_template.molde_pronto("openai")},
    ]


def listar_provedores(db: Session) -> list[BaboonAiProvider]:
    return db.query(BaboonAiProvider).order_by(func.lower(BaboonAiProvider.name)).all()


def _obter_provedor(db: Session, provider_id: int) -> BaboonAiProvider:
    provedor = db.get(BaboonAiProvider, provider_id)
    if not provedor:
        raise AssistantServiceError(404, "Provedor de IA não encontrado.")
    return provedor


def _modelo(valor: str | None, kind: str | None) -> str:
    texto = (valor or "").strip()
    if not texto:
        if kind != KIND_ANTHROPIC:
            raise AssistantServiceError(422, "Informe o modelo.")
        texto = ai_provider.DEFAULT_MODEL
    if len(texto) > 80 or any(c.isspace() for c in texto):
        raise AssistantServiceError(422, "Modelo inválido.")
    return texto


def salvar_provedor(
    db: Session,
    actor: User,
    *,
    provider_id: int | None,
    name: str,
    model: str | None,
    api_key: str | None,
    base_url: str | None = None,
    template: dict | None = None,
    kind: str | None = None,
    key_in_url: bool = False,
    confirmation: str | None = None,
) -> BaboonAiProvider:
    """
    O molde manda. `kind` só é lido em pedidos antigos, sem molde: aí o
    molde pronto do tipo é usado (Claude ou formato OpenAI).
    """

    nome = _nome(name)
    if kind is not None and kind not in AI_PROVIDER_KINDS:
        raise AssistantServiceError(422, "Tipo de provedor não suportado.")
    modelo = _modelo(model, kind if template is None else None)
    if kind == KIND_ANTHROPIC and template is None and not (base_url or "").strip():
        base_url = ANTHROPIC_BASE_URL
    try:
        endereco = ai_provider.validar_base_url(base_url)
    except ValueError as erro:
        raise AssistantServiceError(
            422, "Endereço base inválido: use http:// ou https://, sem usuário, senha ou parâmetros."
        ) from erro
    provedor = _obter_provedor(db, provider_id) if provider_id else None
    if template is None:
        if kind == KIND_ANTHROPIC:
            template = molde_claude_para(modelo)
        elif kind == KIND_OPENAI:
            template = provider_template.molde_pronto("openai")
        elif provedor is not None:
            template = provedor.template
        else:
            raise AssistantServiceError(422, "Informe o molde do provedor.")
    chave_no_endereco = bool(key_in_url)
    liberando = chave_no_endereco and not (provedor is not None and provedor.key_in_url)
    if liberando and (confirmation or "").strip() != CONFIRMACAO_CHAVE_NO_ENDERECO:
        raise AssistantServiceError(
            422,
            f'Para permitir a chave no endereço, digite "{CONFIRMACAO_CHAVE_NO_ENDERECO}" para confirmar. '
            "A chave pode ficar gravada em logs e proxies.",
        )
    try:
        provider_template.validar_molde(template, chave_no_endereco=chave_no_endereco)
    except provider_template.MoldeInvalido as erro:
        raise AssistantServiceError(422, f"Molde inválido: {erro}") from erro
    if _nome_duplicado(db, BaboonAiProvider, nome, provider_id):
        raise AssistantServiceError(409, "Já existe um provedor com esse nome.")

    agora = _utcnow()
    if provedor is not None:
        evento = "provider.update"
    else:
        provedor = BaboonAiProvider(created_at=agora)
        db.add(provedor)
        evento = "provider.create"

    tipo = _tipo_pelo_endereco(endereco)
    provedor.name = nome
    provedor.kind = tipo
    provedor.model = modelo
    provedor.base_url = endereco
    provedor.template = template
    provedor.key_in_url = chave_no_endereco
    provedor.updated_at = agora
    provedor.updated_by_user_id = actor.id
    db.flush()

    chave = (api_key or "").strip()
    if chave:
        if len(chave) > 400:
            raise AssistantServiceError(422, "Chave de API inválida.")
        try:
            provedor.api_key_encrypted = criptografar(chave, associated_data=f"baboon_provider:{provedor.id}")
        except Exception as erro:
            log_event(
                f"Falha ao proteger a chave do provedor com a chave mestra do Vault ({type(erro).__name__}).",
                event="provider.encrypt_failed",
                category="SECURITY",
                component=_COMPONENT,
                status="error",
            )
            raise AssistantServiceError(503, "Não foi possível proteger a chave com o Vault deste servidor.") from erro

    registrar_auditoria(
        db,
        event=evento,
        outcome="changed",
        message="Provedor de IA dos Assistentes salvo.",
        actor=actor,
        detail=f"{nome} ({tipo}, {provedor.model}); chave {'alterada' if chave else 'mantida'}",
    )
    if liberando:
        registrar_auditoria(
            db,
            event="provider.key_in_url",
            outcome="changed",
            message="Chave no endereço liberada com confirmação.",
            actor=actor,
            detail=f"{nome}: a chave pode ficar gravada em logs e proxies",
        )
    db.commit()
    db.refresh(provedor)
    return provedor


def excluir_provedor(db: Session, actor: User, provider_id: int) -> None:
    provedor = _obter_provedor(db, provider_id)
    registrar_auditoria(
        db,
        event="provider.delete",
        outcome="changed",
        message="Provedor de IA dos Assistentes excluído.",
        actor=actor,
        detail=provedor.name,
    )
    db.delete(provedor)
    db.commit()


def _chave_do_provedor(provedor: BaboonAiProvider) -> str | None:
    """Sem chave (ex.: IA local), os cabeçalhos com {chave} não vão no pedido."""

    if not provedor.api_key_encrypted:
        return None
    try:
        return descriptografar(provedor.api_key_encrypted, associated_data=f"baboon_provider:{provedor.id}")
    except Exception as erro:
        log_event(
            f"Falha ao abrir a chave do provedor de IA ({type(erro).__name__}).",
            event="provider.decrypt_failed",
            category="SECURITY",
            component=_COMPONENT,
            status="error",
        )
        raise AssistantServiceError(503, "Não foi possível abrir a chave do provedor com o Vault deste servidor.") from erro


def testar_provedor(db: Session, actor: User, provider_id: int) -> None:
    provedor = _obter_provedor(db, provider_id)
    try:
        ai_provider.testar_conexao(provedor.template, _chave_do_provedor(provedor), provedor.model, provedor.base_url)
    except ai_provider.ProviderError as erro:
        registrar_auditoria(
            db, event="provider.test", outcome="error", message="Teste de provedor falhou.",
            actor=actor, detail=f"{provedor.name}: {erro.code}" + (f" ({erro.detalhe})" if erro.detalhe else ""),
        )
        db.commit()
        raise AssistantServiceError(502, mensagem_do_provedor(erro)) from erro
    registrar_auditoria(
        db, event="provider.test", outcome="allowed", message="Teste de provedor concluído.",
        actor=actor, detail=provedor.name,
    )
    db.commit()


# ============================================================
# FONTES
# ============================================================

def _config(valor: dict | None) -> str:
    dados = valor or {}
    if not isinstance(dados, dict):
        raise AssistantServiceError(422, "A configuração da fonte deve ser um objeto JSON.")
    texto = json.dumps(dados, ensure_ascii=False)
    if len(texto) > MAX_CONFIG_CHARS:
        raise AssistantServiceError(422, "A configuração da fonte é grande demais.")
    return texto


def _versao_atual(db: Session, source_id: int) -> BaboonSourceVersion | None:
    return (
        db.query(BaboonSourceVersion)
        .filter(BaboonSourceVersion.source_id == source_id)
        .order_by(BaboonSourceVersion.version_number.desc())
        .first()
    )


def _capacidades(versao: BaboonSourceVersion | None) -> dict | None:
    return sources.capacidades(versao.capabilities_json) if versao else None


def serializar_versao(versao: BaboonSourceVersion) -> dict:
    capacidades = _capacidades(versao)
    return {
        "mode": "responder" if capacidades["responder"] else "tools",
        "tools": capacidades["tools"],
        "can_download": capacidades["baixar"],
        "id": versao.id,
        "version_number": versao.version_number,
        "sha256": versao.sha256,
        "size_bytes": versao.size_bytes,
        "original_filename": versao.original_filename,
        "notes": versao.notes,
        "published_at": versao.published_at.isoformat() if versao.published_at else None,
    }


def serializar_fonte(db: Session, fonte: BaboonSource) -> dict:
    versao = _versao_atual(db, fonte.id)
    credencial_nome = None
    if fonte.vault_credential_id:
        credencial = db.get(VaultCredential, fonte.vault_credential_id)
        credencial_nome = credencial.name if credencial else None
    try:
        config = json.loads(fonte.config_json or "{}")
    except json.JSONDecodeError:
        config = {}
    return {
        "id": fonte.id,
        "name": fonte.name,
        "description": fonte.description,
        "config": config,
        "vault_credential_id": fonte.vault_credential_id,
        "vault_credential_name": credencial_nome,
        "current_version": serializar_versao(versao) if versao else None,
        "assistant_count": db.query(BaboonAssistantSource)
        .filter(BaboonAssistantSource.source_id == fonte.id)
        .count(),
        "updated_at": fonte.updated_at.isoformat() if fonte.updated_at else None,
    }


def listar_fontes(db: Session) -> list[BaboonSource]:
    return db.query(BaboonSource).order_by(func.lower(BaboonSource.name)).all()


def _obter_fonte(db: Session, source_id: int) -> BaboonSource:
    fonte = db.get(BaboonSource, source_id)
    if not fonte:
        raise AssistantServiceError(404, "Fonte não encontrada.")
    return fonte


def _validar_credencial(db: Session, credential_id: int | None) -> int | None:
    if not credential_id:
        return None
    credencial = db.get(VaultCredential, credential_id)
    if not credencial or credencial.scope != "automation":
        raise AssistantServiceError(422, "Credencial do Vault inexistente ou de outro escopo.")
    return credencial.id


def salvar_fonte(
    db: Session,
    actor: User,
    *,
    source_id: int | None,
    name: str,
    description: str | None,
    config: dict | None,
    vault_credential_id: int | None,
) -> BaboonSource:
    nome = _nome(name)
    if _nome_duplicado(db, BaboonSource, nome, source_id):
        raise AssistantServiceError(409, "Já existe uma fonte com esse nome.")
    agora = _utcnow()
    if source_id:
        fonte = _obter_fonte(db, source_id)
        evento = "source.update"
    else:
        fonte = BaboonSource(created_at=agora, created_by_user_id=actor.id)
        db.add(fonte)
        evento = "source.create"
    fonte.name = nome
    fonte.description = _texto_opcional(description, 500)
    fonte.config_json = _config(config)
    fonte.vault_credential_id = _validar_credencial(db, vault_credential_id)
    fonte.updated_at = agora
    db.flush()
    registrar_auditoria(
        db, event=evento, outcome="changed", message="Fonte dos Assistentes salva.",
        actor=actor, source_id=fonte.id, detail=nome,
    )
    db.commit()
    db.refresh(fonte)
    return fonte


def excluir_fonte(db: Session, actor: User, source_id: int) -> None:
    fonte = _obter_fonte(db, source_id)
    registrar_auditoria(
        db, event="source.delete", outcome="changed", message="Fonte dos Assistentes excluída.",
        actor=actor, source_id=fonte.id, detail=fonte.name,
    )
    db.delete(fonte)
    db.commit()


def listar_versoes(db: Session, source_id: int) -> list[BaboonSourceVersion]:
    _obter_fonte(db, source_id)
    return (
        db.query(BaboonSourceVersion)
        .filter(BaboonSourceVersion.source_id == source_id)
        .order_by(BaboonSourceVersion.version_number.desc())
        .all()
    )


def publicar_versao(
    db: Session,
    actor: User,
    *,
    source_id: int,
    filename: str | None,
    content: bytes,
    notes: str | None,
) -> BaboonSourceVersion:
    fonte = _obter_fonte(db, source_id)
    try:
        pacote = sources.gravar_pacote(content)
    except sources.SourceError as erro:
        mensagem = SOURCE_ERROR_MESSAGES.get(erro.code, "Pacote inválido.")
        if erro.code in ("fonte_nome_funcao", "fonte_assinatura") and erro.detail:
            mensagem += f" Função: {erro.detail}."
        if erro.code == "requirements_invalido" and erro.detail:
            # Texto da regra: arquivo, linha e exemplo; nunca um endereço.
            mensagem += f" {erro.detail}"
        raise AssistantServiceError(422, mensagem) from erro

    if pacote.capabilities["responder"]:
        # Uma fonte com responder responde sozinha: não pode dividir
        # o assistente com outras fontes.
        conflitos = _assistentes_com_outras_fontes(db, fonte.id)
        if conflitos:
            raise AssistantServiceError(
                422,
                "Esta versão tem a função responder, mas a fonte está em assistente(s) junto com "
                f"outras fontes: {', '.join(conflitos)}. Deixe a fonte sozinha nesses assistentes "
                "antes de publicar.",
            )

    ultimo = _versao_atual(db, fonte.id)
    nome_arquivo = (filename or "fonte.zip").replace("\\", "/").rsplit("/", 1)[-1][:255] or "fonte.zip"
    versao = BaboonSourceVersion(
        source_id=fonte.id,
        version_number=(ultimo.version_number + 1) if ultimo else 1,
        sha256=pacote.sha256,
        size_bytes=pacote.size_bytes,
        capabilities_json=json.dumps(pacote.capabilities, ensure_ascii=False),
        original_filename=nome_arquivo,
        notes=_texto_opcional(notes, 500),
        published_by_user_id=actor.id,
        published_at=_utcnow(),
    )
    db.add(versao)
    fonte.updated_at = _utcnow()
    db.flush()
    registrar_auditoria(
        db, event="source.publish", outcome="changed", message="Versão de fonte publicada.",
        actor=actor, source_id=fonte.id,
        detail=(
            f"{fonte.name} v{versao.version_number} sha256={pacote.sha256}; "
            f"modo={'responder' if pacote.capabilities['responder'] else 'ferramentas'}; "
            f"funcoes={','.join(t['name'] for t in pacote.capabilities['tools']) or '-'}"
        ),
    )
    db.commit()
    db.refresh(versao)
    return versao


def _credencial_da_fonte(db: Session, fonte: BaboonSource) -> dict | None:
    """Abre a credencial do Vault só na hora de executar a Fonte."""

    if not fonte.vault_credential_id:
        return None
    credencial = db.get(VaultCredential, fonte.vault_credential_id)
    if not credencial:
        return None
    valores: dict[str, str] = {}
    campos = db.query(VaultField).filter(VaultField.credential_id == credencial.id).all()
    for campo in campos:
        if campo.is_secret:
            try:
                valores[campo.name] = descriptografar(campo.value, associated_data=f"vault_field:{credencial.id}")
            except Exception as erro:
                log_event(
                    f"Falha ao abrir credencial do Vault para uma fonte dos Assistentes ({type(erro).__name__}).",
                    event="source.credential_failed",
                    category="SECURITY",
                    component=_COMPONENT,
                    status="error",
                    resource_name=str(fonte.id),
                )
                raise sources.SourceError("credencial") from erro
        else:
            valores[campo.name] = campo.value
    return valores


def _config_da_fonte(fonte: BaboonSource) -> dict:
    try:
        dados = json.loads(fonte.config_json or "{}")
    except json.JSONDecodeError:
        return {}
    return dados if isinstance(dados, dict) else {}


@dataclass
class _FontePronta:
    """Tudo que é preciso para executar uma Fonte, lido antes da execução."""

    fonte: BaboonSource
    sha256: str | None
    capacidades: dict | None
    config: dict
    credencial: dict | None
    erro: str | None = None
    # Roda a Fonte numa máquina de IA; o mesmo para a pergunta toda.
    executor: sources.Executor | None = None


def _preparar_execucao(
    db: Session, fonte: BaboonSource, executor: sources.Executor | None = None
) -> _FontePronta:
    versao = _versao_atual(db, fonte.id)
    credencial = None
    erro = None if versao else "sem_versao"
    if versao:
        try:
            credencial = _credencial_da_fonte(db, fonte)
        except sources.SourceError as falha:
            erro = falha.code
    return _FontePronta(
        fonte=fonte,
        sha256=versao.sha256 if versao else None,
        capacidades=_capacidades(versao),
        config=_config_da_fonte(fonte),
        credencial=credencial,
        erro=erro,
        executor=executor,
    )


def _mensagem_fonte(codigo: str) -> str:
    return SOURCE_ERROR_MESSAGES.get(codigo, "falha na fonte.")


def testar_fonte(db: Session, actor: User, source_id: int, pergunta: str, funcao: str | None = None) -> dict:
    """
    Roda uma função da versão atual sem chamar a IA do Lion.

    Sem `funcao`: responder (se existir) ou a primeira função.
    """

    fonte = _obter_fonte(db, source_id)
    pergunta = _pergunta(pergunta)
    pronta = _preparar_execucao(db, fonte, source_remote.ExecutorRemoto(db))
    capacidades = pronta.capacidades or {"tools": [], "responder": False}
    nomes = [t["name"] for t in capacidades["tools"]]
    escolhida = (funcao or "").strip() or ("responder" if capacidades["responder"] else (nomes[0] if nomes else ""))
    if pronta.capacidades and escolhida != "responder" and escolhida not in nomes:
        raise AssistantServiceError(422, "Função não encontrada na versão atual desta fonte.")
    if escolhida == "responder" and pronta.capacidades and not capacidades["responder"]:
        raise AssistantServiceError(422, "Função não encontrada na versão atual desta fonte.")

    erro = pronta.erro
    detalhe = None
    resultados: list[sources.SearchResult] = []
    texto = None
    arquivos: list[str] = []
    if not erro:
        try:
            if escolhida == "responder":
                saida = sources.responder(
                    pronta.sha256, pergunta, [], pronta.config, pronta.credencial, executor=pronta.executor
                )
                texto = saida.texto
                arquivos = [nome for nome, _ in saida.arquivos]
            else:
                saida = sources.executar_ferramenta(
                    pronta.sha256, escolhida, nomes, pergunta, pronta.config, pronta.credencial,
                    executor=pronta.executor,
                )
                resultados, texto = saida.resultados, saida.texto
        except sources.SourceError as falha:
            erro, detalhe = falha.code, falha.detail
        except Exception as falha:  # proteção final
            erro, detalhe = "execucao", type(falha).__name__

    registrar_auditoria(
        db, event="source.test", outcome="error" if erro else "allowed",
        message="Teste de fonte.", actor=actor, source_id=fonte.id,
        detail=f"{escolhida or '-'}: " + (erro or f"{len(resultados)} trecho(s)"),
    )
    db.commit()
    return {
        "ok": erro is None,
        "function": escolhida or None,
        "error": _mensagem_fonte(erro) if erro else None,
        "error_detail": detalhe,
        "results": [{"text": r.texto, "file": r.arquivo} for r in resultados],
        "text": texto,
        "files": arquivos,
    }


def testar_busca(db: Session, actor: User, source_id: int, pergunta: str) -> dict:
    """Compatibilidade: teste sem escolher a função."""

    return testar_fonte(db, actor, source_id, pergunta)


# ============================================================
# PASTAS DOS ASSISTENTES
# ============================================================

def serializar_pasta(pasta: BaboonAssistantFolder) -> dict:
    return {
        "id": pasta.id,
        "name": pasta.name,
        "parent_id": pasta.parent_id,
        "updated_at": pasta.updated_at.isoformat() if pasta.updated_at else None,
    }


def listar_pastas(db: Session) -> list[BaboonAssistantFolder]:
    return db.query(BaboonAssistantFolder).order_by(func.lower(BaboonAssistantFolder.name)).all()


def mapa_pastas(db: Session) -> dict[int, tuple[str, int | None]]:
    return {
        pasta_id: (nome, pai)
        for pasta_id, nome, pai in db.query(
            BaboonAssistantFolder.id, BaboonAssistantFolder.name, BaboonAssistantFolder.parent_id
        ).all()
    }


def caminho_da_pasta(mapa: dict[int, tuple[str, int | None]], folder_id: int | None) -> list[str]:
    """Nomes da raiz até a pasta. Para em ciclo por segurança."""

    nomes: list[str] = []
    vistos: set[int] = set()
    atual = folder_id
    while atual is not None and atual in mapa and atual not in vistos:
        vistos.add(atual)
        nome, pai = mapa[atual]
        nomes.append(nome)
        atual = pai
    return list(reversed(nomes))


def _altura(mapa: dict[int, tuple[str, int | None]], folder_id: int) -> int:
    """Níveis da pasta até a subpasta mais funda (1 = sem subpastas)."""

    filhos: dict[int, list[int]] = {}
    for pasta_id, (_, pai) in mapa.items():
        if pai is not None:
            filhos.setdefault(pai, []).append(pasta_id)
    maior = 1
    pilha = [(folder_id, 1)]
    vistos: set[int] = set()
    while pilha:
        atual, nivel = pilha.pop()
        if atual in vistos:
            continue
        vistos.add(atual)
        maior = max(maior, nivel)
        pilha.extend((filho, nivel + 1) for filho in filhos.get(atual, []))
    return maior


def _travar_pastas(db: Session) -> None:
    """Serializa mudanças na árvore (nome repetido, ciclo, profundidade)."""

    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('savannaz_baboon_assistant_folders'))"))


def _obter_pasta(db: Session, folder_id: int) -> BaboonAssistantFolder:
    pasta = db.get(BaboonAssistantFolder, folder_id)
    if not pasta:
        raise AssistantServiceError(404, "Pasta não encontrada.")
    return pasta


def salvar_pasta(
    db: Session,
    actor: User,
    *,
    folder_id: int | None,
    name: str,
    parent_id: int | None,
) -> BaboonAssistantFolder:
    nome = _nome(name)
    if "/" in nome or "\\" in nome:
        raise AssistantServiceError(422, "O nome da pasta não pode ter / ou \\.")
    _travar_pastas(db)
    mapa = mapa_pastas(db)
    pai = parent_id or None
    if pai is not None and pai not in mapa:
        raise AssistantServiceError(422, "Pasta de destino inexistente.")
    if folder_id is not None and folder_id not in mapa:
        raise AssistantServiceError(404, "Pasta não encontrada.")

    if folder_id is not None:
        # Não pode ir para dentro dela mesma nem de uma subpasta dela.
        atual = pai
        while atual is not None:
            if atual == folder_id:
                raise AssistantServiceError(422, "Uma pasta não pode ficar dentro dela mesma ou de uma subpasta.")
            atual = mapa.get(atual, ("", None))[1]

    altura = _altura(mapa, folder_id) if folder_id is not None else 1
    profundidade_pai = len(caminho_da_pasta(mapa, pai))
    if profundidade_pai + altura > ASSISTANT_FOLDER_MAX_DEPTH:
        raise AssistantServiceError(422, f"As pastas podem ter no máximo {ASSISTANT_FOLDER_MAX_DEPTH} níveis.")

    for pasta_id, (outro_nome, outro_pai) in mapa.items():
        if pasta_id != folder_id and outro_pai == pai and outro_nome.lower() == nome.lower():
            raise AssistantServiceError(409, "Já existe uma pasta com esse nome neste lugar.")

    agora = _utcnow()
    if folder_id is not None:
        pasta = _obter_pasta(db, folder_id)
        evento = "folder.update"
    else:
        pasta = BaboonAssistantFolder(created_at=agora, created_by_user_id=actor.id)
        db.add(pasta)
        evento = "folder.create"
    pasta.name = nome
    pasta.parent_id = pai
    pasta.updated_at = agora
    db.flush()
    mapa[pasta.id] = (nome, pai)
    registrar_auditoria(
        db, event=evento, outcome="changed", message="Pasta de assistentes salva.", actor=actor,
        detail=" / ".join(caminho_da_pasta(mapa, pasta.id)),
    )
    db.commit()
    db.refresh(pasta)
    return pasta


def excluir_pasta(db: Session, actor: User, folder_id: int) -> None:
    """Só apaga pasta vazia: sem subpastas e sem assistentes."""

    _travar_pastas(db)
    pasta = _obter_pasta(db, folder_id)
    tem_subpasta = db.query(BaboonAssistantFolder.id).filter(BaboonAssistantFolder.parent_id == pasta.id).first()
    tem_assistente = db.query(BaboonAssistant.id).filter(BaboonAssistant.folder_id == pasta.id).first()
    if tem_subpasta or tem_assistente:
        raise AssistantServiceError(409, "A pasta não está vazia. Mova ou exclua as subpastas e os assistentes antes.")
    caminho = " / ".join(caminho_da_pasta(mapa_pastas(db), pasta.id))
    registrar_auditoria(
        db, event="folder.delete", outcome="changed", message="Pasta de assistentes excluída.",
        actor=actor, detail=caminho,
    )
    db.delete(pasta)
    db.commit()


# ============================================================
# ASSISTENTES (CONFIGURAÇÃO)
# ============================================================

def _obter_assistente(db: Session, assistant_id: int) -> BaboonAssistant:
    assistente = db.get(BaboonAssistant, assistant_id)
    if not assistente:
        raise AssistantServiceError(404, "Assistente não encontrado.")
    return assistente


def _ids_ligados(db: Session, modelo, coluna, assistant_id: int) -> list[int]:
    return sorted(linha[0] for linha in db.query(coluna).filter(modelo.assistant_id == assistant_id).all())


def _fonte_responde_sozinha(db: Session, source_id: int) -> bool:
    capacidades = _capacidades(_versao_atual(db, source_id))
    return bool(capacidades and capacidades["responder"])


def _modo(db: Session, source_ids: list[int]) -> str:
    """responder se alguma fonte ligada tem a função responder."""

    return "responder" if any(_fonte_responde_sozinha(db, i) for i in source_ids) else "tools"


def _assistentes_com_outras_fontes(db: Session, source_id: int) -> list[str]:
    nomes = []
    ligados = (
        db.query(BaboonAssistant)
        .join(BaboonAssistantSource, BaboonAssistantSource.assistant_id == BaboonAssistant.id)
        .filter(BaboonAssistantSource.source_id == source_id)
        .all()
    )
    for assistente in ligados:
        total = db.query(BaboonAssistantSource).filter(BaboonAssistantSource.assistant_id == assistente.id).count()
        if total > 1:
            nomes.append(assistente.name)
    return sorted(nomes, key=str.lower)


def serializar_assistente_admin(db: Session, assistente: BaboonAssistant) -> dict:
    role_ids = _ids_ligados(db, BaboonAssistantRole, BaboonAssistantRole.role_id, assistente.id)
    source_ids = _ids_ligados(db, BaboonAssistantSource, BaboonAssistantSource.source_id, assistente.id)
    limites = _limites_efetivos(db, assistente)
    return {
        "id": assistente.id,
        "name": assistente.name,
        "description": assistente.description,
        "instructions": assistente.instructions,
        "provider_id": assistente.provider_id,
        "folder_id": assistente.folder_id,
        "mode": _modo(db, source_ids),
        "published": bool(assistente.published),
        "role_ids": role_ids,
        "source_ids": source_ids,
        "max_tool_calls": assistente.max_tool_calls,
        "answer_deadline_seconds": assistente.answer_deadline_seconds,
        "effective_max_tool_calls": limites.max_tool_calls,
        "effective_answer_deadline_seconds": limites.answer_deadline_seconds,
        "created_by_user_id": assistente.created_by_user_id,
        "updated_at": assistente.updated_at.isoformat() if assistente.updated_at else None,
    }


def listar_assistentes_admin(db: Session) -> list[BaboonAssistant]:
    return db.query(BaboonAssistant).order_by(func.lower(BaboonAssistant.name)).all()


def pode_gerenciar(db: Session, usuario: User) -> bool:
    return usuario_tem_permissao(usuario, db, RESOURCE, "manage")


def _exigir_edicao(db: Session, usuario: User, assistente: BaboonAssistant) -> None:
    """Quem só tem create edita os assistentes que criou."""

    if pode_gerenciar(db, usuario):
        return
    if assistente.created_by_user_id != usuario.id:
        raise AssistantServiceError(403, "Você só pode editar assistentes criados por você.")


def salvar_assistente(
    db: Session,
    actor: User,
    *,
    assistant_id: int | None,
    name: str,
    description: str | None,
    instructions: str | None,
    provider_id: int | None,
    role_ids: list[int],
    source_ids: list[int],
    folder_id: int | None = None,
    max_tool_calls: int | None = None,
    answer_deadline_seconds: int | None = None,
) -> BaboonAssistant:
    nome = _nome(name)
    if _nome_duplicado(db, BaboonAssistant, nome, assistant_id):
        raise AssistantServiceError(409, "Já existe um assistente com esse nome.")
    instrucoes = (instructions or "").strip()
    if len(instrucoes) > 8000:
        raise AssistantServiceError(422, "As instruções podem ter no máximo 8000 caracteres.")
    if provider_id:
        _obter_provedor(db, provider_id)
    if folder_id and not db.get(BaboonAssistantFolder, folder_id):
        raise AssistantServiceError(422, "Pasta inexistente.")
    papeis = _ids_existentes(db, Role, role_ids, "Perfil")
    fontes = _ids_existentes(db, BaboonSource, source_ids, "Fonte")
    consultas, prazo = _excecoes_do_assistente(db, max_tool_calls, answer_deadline_seconds)
    if len(fontes) > 1 and any(_fonte_responde_sozinha(db, i) for i in fontes):
        raise AssistantServiceError(
            422,
            "Uma fonte com a função responder precisa ficar sozinha no assistente: "
            "o código dela responde sozinho, sem a IA do Lion.",
        )

    agora = _utcnow()
    if assistant_id:
        assistente = _obter_assistente(db, assistant_id)
        _exigir_edicao(db, actor, assistente)
        evento = "assistant.update"
    else:
        # Novo assistente nasce não publicado.
        assistente = BaboonAssistant(created_at=agora, created_by_user_id=actor.id, published=False)
        db.add(assistente)
        evento = "assistant.create"

    assistente.name = nome
    assistente.description = _texto_opcional(description, 500)
    assistente.instructions = instrucoes
    assistente.provider_id = provider_id or None
    assistente.folder_id = folder_id or None
    assistente.max_tool_calls = consultas
    assistente.answer_deadline_seconds = prazo
    assistente.updated_at = agora
    db.flush()

    db.query(BaboonAssistantRole).filter(BaboonAssistantRole.assistant_id == assistente.id).delete()
    db.query(BaboonAssistantSource).filter(BaboonAssistantSource.assistant_id == assistente.id).delete()
    for role_id in papeis:
        db.add(BaboonAssistantRole(assistant_id=assistente.id, role_id=role_id))
    for source_id in fontes:
        db.add(BaboonAssistantSource(assistant_id=assistente.id, source_id=source_id))

    registrar_auditoria(
        db, event=evento, outcome="changed", message="Assistente salvo.", actor=actor,
        assistant_id=assistente.id,
        detail=(
            f"{nome}; perfis={papeis}; fontes={fontes}; provedor={provider_id or '-'}; "
            f"pasta={folder_id or '-'}; consultas={consultas or 'padrão'}; tempo={prazo or 'padrão'}"
        ),
    )
    db.commit()
    db.refresh(assistente)
    return assistente


def publicar_assistente(db: Session, actor: User, assistant_id: int, published: bool) -> BaboonAssistant:
    assistente = _obter_assistente(db, assistant_id)
    source_ids = _ids_ligados(db, BaboonAssistantSource, BaboonAssistantSource.source_id, assistente.id)
    if published:
        # Fonte sem versão não tem código para rodar: o assistente
        # publicado só devolveria erro a quem pergunta.
        for source_id in source_ids:
            if _versao_atual(db, source_id) is None:
                fonte = db.get(BaboonSource, source_id)
                raise AssistantServiceError(
                    422,
                    f'A fonte "{fonte.name if fonte else source_id}" ainda não tem versão. '
                    "Envie o ZIP dela em Fontes de conhecimento antes de publicar.",
                )
    # No modo responder o código da fonte responde: provedor não é usado.
    if published and not assistente.provider_id and _modo(db, source_ids) != "responder":
        raise AssistantServiceError(422, "Escolha um provedor de IA antes de publicar.")
    assistente.published = bool(published)
    assistente.updated_at = _utcnow()
    registrar_auditoria(
        db, event="assistant.publish" if published else "assistant.unpublish", outcome="changed",
        message="Publicação de assistente alterada.", actor=actor, assistant_id=assistente.id,
        detail=assistente.name,
    )
    db.commit()
    db.refresh(assistente)
    return assistente


def excluir_assistente(db: Session, actor: User, assistant_id: int) -> None:
    assistente = _obter_assistente(db, assistant_id)
    registrar_auditoria(
        db, event="assistant.delete", outcome="changed", message="Assistente excluído.",
        actor=actor, assistant_id=assistente.id, detail=assistente.name,
    )
    db.delete(assistente)
    db.commit()


# ============================================================
# ACESSO DE QUEM CONVERSA
# ============================================================

def assistentes_disponiveis(db: Session, usuario: User) -> list[BaboonAssistant]:
    """Assistentes publicados ligados a um dos papéis da pessoa."""

    papeis = _papeis_do_usuario(db, usuario)
    if not papeis:
        return []
    return (
        db.query(BaboonAssistant)
        .join(BaboonAssistantRole, BaboonAssistantRole.assistant_id == BaboonAssistant.id)
        .filter(BaboonAssistant.published.is_(True), BaboonAssistantRole.role_id.in_(papeis))
        .distinct()
        .order_by(BaboonAssistant.name)
        .all()
    )


def autorizar_assistente(db: Session, usuario: User, assistant_id: int) -> BaboonAssistant:
    """
    Confere de novo, no servidor, se a pessoa pode usar o assistente.

    Assistente inexistente, não publicado ou sem papel em comum
    responde igual (404), para não revelar que ele existe.
    """

    assistente = db.get(BaboonAssistant, assistant_id)
    if assistente and assistente.published:
        papeis = _papeis_do_usuario(db, usuario)
        ligado = (
            db.query(BaboonAssistantRole)
            .filter(
                BaboonAssistantRole.assistant_id == assistente.id,
                BaboonAssistantRole.role_id.in_(papeis or {-1}),
            )
            .first()
        )
        if ligado:
            return assistente
    raise AssistantServiceError(404, "Assistente não encontrado.")


def serializar_assistente_publico(
    db: Session,
    assistente: BaboonAssistant,
    mapa: dict[int, tuple[str, int | None]] | None = None,
) -> dict:
    """Sem ids de fontes, perfis ou provedor: só o que a pessoa precisa ver."""

    mapa = mapa_pastas(db) if mapa is None else mapa
    source_ids = _ids_ligados(db, BaboonAssistantSource, BaboonAssistantSource.source_id, assistente.id)
    responde_sozinha = _modo(db, source_ids) == "responder"
    # A tela espera a pergunta por esse tempo (mais uma folga). Uma
    # fonte que responde sozinha tem o próprio prazo, fora dos limites.
    prazo = (
        sources.RESPONDER_TIMEOUT_SECONDS if responde_sozinha
        else _limites_efetivos(db, assistente).answer_deadline_seconds
    )
    return {
        "id": assistente.id,
        "name": assistente.name,
        "description": assistente.description,
        "folder_path": caminho_da_pasta(mapa, assistente.folder_id),
        "answered_by": ANSWERED_BY_SOURCE if responde_sozinha else ANSWERED_BY_LION_AI,
        "answer_deadline_seconds": int(prazo),
    }


# ============================================================
# CONVERSAS
# ============================================================

_ultima_limpeza = {"quando": None}
_limpeza_lock = threading.Lock()


def limpar_conversas_antigas(db: Session, *, forcar: bool = False) -> int:
    """Apaga conversas sem atividade além do prazo de guarda."""

    agora = _utcnow()
    with _limpeza_lock:
        ultima = _ultima_limpeza["quando"]
        if not forcar and ultima and agora - ultima < timedelta(hours=1):
            return 0
        _ultima_limpeza["quando"] = agora
    limite = agora - timedelta(days=retention_days())
    # Mensagens e referências saem junto (ON DELETE CASCADE).
    apagadas = (
        db.query(BaboonConversation)
        .filter(BaboonConversation.updated_at < limite)
        .delete(synchronize_session=False)
    )
    if apagadas:
        db.commit()
    return apagadas


def _pergunta(valor: str | None) -> str:
    texto = (valor or "").strip()
    if not texto:
        raise AssistantServiceError(422, "Escreva uma pergunta.")
    if len(texto) > MAX_QUESTION_CHARS:
        raise AssistantServiceError(422, f"A pergunta pode ter no máximo {MAX_QUESTION_CHARS} caracteres.")
    return texto


def _conversa_da_pessoa(db: Session, usuario: User, conversation_id: int) -> BaboonConversation:
    conversa = db.get(BaboonConversation, conversation_id)
    if not conversa or conversa.user_id != usuario.id:
        raise AssistantServiceError(404, "Conversa não encontrada.")
    return conversa


def listar_conversas(db: Session, usuario: User, assistant_id: int) -> list[BaboonConversation]:
    autorizar_assistente(db, usuario, assistant_id)
    limpar_conversas_antigas(db)
    return (
        db.query(BaboonConversation)
        .filter(BaboonConversation.user_id == usuario.id, BaboonConversation.assistant_id == assistant_id)
        .order_by(BaboonConversation.updated_at.desc())
        .limit(100)
        .all()
    )


def serializar_conversa_resumo(conversa: BaboonConversation) -> dict:
    return {
        "id": conversa.id,
        "assistant_id": conversa.assistant_id,
        "title": conversa.title,
        "updated_at": conversa.updated_at.isoformat() if conversa.updated_at else None,
    }


def _serializar_mensagem(db: Session, mensagem: BaboonMessage) -> dict:
    referencias = []
    if mensagem.role == "assistant":
        linhas = (
            db.query(BaboonMessageReference)
            .filter(BaboonMessageReference.message_id == mensagem.id, BaboonMessageReference.cited.is_(True))
            .order_by(BaboonMessageReference.id)
            .all()
        )
        referencias = [{"id": r.id, "name": r.display_name} for r in linhas]
    try:
        avisos = json.loads(mensagem.notices_json) if mensagem.notices_json else []
    except json.JSONDecodeError:
        avisos = []
    return {
        "id": mensagem.id,
        "role": mensagem.role,
        "content": mensagem.content,
        "files": referencias,
        "notices": [str(a) for a in avisos if isinstance(a, str)],
        "created_at": mensagem.created_at.isoformat() if mensagem.created_at else None,
    }


def obter_conversa(db: Session, usuario: User, conversation_id: int) -> dict:
    conversa = _conversa_da_pessoa(db, usuario, conversation_id)
    autorizar_assistente(db, usuario, conversa.assistant_id)
    mensagens = (
        db.query(BaboonMessage)
        .filter(BaboonMessage.conversation_id == conversa.id)
        .order_by(BaboonMessage.id)
        .all()
    )
    return {
        **serializar_conversa_resumo(conversa),
        "messages": [_serializar_mensagem(db, m) for m in mensagens],
    }


def excluir_conversa(db: Session, usuario: User, conversation_id: int) -> None:
    conversa = _conversa_da_pessoa(db, usuario, conversation_id)
    registrar_auditoria(
        db, event="conversation.delete", outcome="changed", message="Conversa apagada pela pessoa.",
        actor=usuario, assistant_id=conversa.assistant_id,
    )
    db.delete(conversa)
    db.commit()


def _verificar_limite(db: Session, usuario: User) -> None:
    desde = _utcnow() - timedelta(minutes=1)
    usadas = (
        db.query(func.count(BaboonAssistantAuditEvent.id))
        .filter(
            BaboonAssistantAuditEvent.actor_user_id == usuario.id,
            BaboonAssistantAuditEvent.event == "chat.ask",
            BaboonAssistantAuditEvent.outcome.in_(("allowed", "error")),
            BaboonAssistantAuditEvent.created_at >= desde,
        )
        .scalar()
    )
    if usadas >= _valores_configurados(db)["questions_per_minute"]:
        raise AssistantServiceError(429, "Muitas perguntas em pouco tempo. Aguarde um minuto e tente de novo.")


def _historico_da_conversa(db: Session, conversa: BaboonConversation | None) -> list[tuple[str, str]]:
    if not conversa:
        return []
    anteriores = (
        db.query(BaboonMessage)
        .filter(BaboonMessage.conversation_id == conversa.id)
        .order_by(BaboonMessage.id.desc())
        .limit(MAX_HISTORY_MESSAGES)
        .all()
    )
    historico = [(m.role, m.content) for m in reversed(anteriores)]
    # A API espera começar pela pessoa.
    while historico and historico[0][0] != "user":
        historico.pop(0)
    return historico


def _avisar_falha_fonte(fonte: BaboonSource, codigo: str, avisos: list[str]) -> None:
    aviso = f"A fonte \"{fonte.name}\" não respondeu: {_mensagem_fonte(codigo)}"
    if aviso not in avisos:
        avisos.append(aviso)
    log_event(
        f"Fonte dos Assistentes falhou durante uma pergunta ({codigo}).",
        event="source.search_failed",
        category="APPLICATION",
        component=_COMPONENT,
        status="error",
        resource_name=str(fonte.id),
    )


def _nomes_das_ferramentas(prontas: list[_FontePronta]) -> dict[str, tuple[_FontePronta, str]]:
    """
    Nome visto pela IA -> (fonte, função). Únicos entre fontes:
    s{id}_{funcao}, cortado em 64 caracteres, com contador se colidir.
    """

    mapa: dict[str, tuple[_FontePronta, str]] = {}
    for pronta in prontas:
        for ferramenta in pronta.capacidades["tools"]:
            base = f"s{pronta.fonte.id}_{ferramenta['name']}"[:64]
            nome, contador = base, 2
            while nome in mapa:
                sufixo = f"_{contador}"
                nome = base[: 64 - len(sufixo)] + sufixo
                contador += 1
            mapa[nome] = (pronta, ferramenta["name"])
    return mapa


def _salvar_resposta(
    db: Session,
    usuario: User,
    assistente: BaboonAssistant,
    conversa: BaboonConversation | None,
    pergunta: str,
    texto: str,
    avisos: list[str],
) -> tuple[BaboonConversation, BaboonMessage]:
    agora = _utcnow()
    if not conversa:
        conversa = BaboonConversation(
            assistant_id=assistente.id, user_id=usuario.id,
            title=pergunta[:117] + ("..." if len(pergunta) > 117 else ""),
            created_at=agora, updated_at=agora,
        )
        db.add(conversa)
        db.flush()
    conversa.updated_at = agora
    db.add(BaboonMessage(conversation_id=conversa.id, role="user", content=pergunta, created_at=agora))
    mensagem = BaboonMessage(
        conversation_id=conversa.id, role="assistant", content=texto,
        notices_json=json.dumps(avisos, ensure_ascii=False) if avisos else None,
        created_at=_utcnow(),
    )
    db.add(mensagem)
    db.flush()
    return conversa, mensagem


def _responder_pela_fonte(
    db: Session,
    usuario: User,
    assistente: BaboonAssistant,
    conversa: BaboonConversation | None,
    pergunta: str,
    pronta: _FontePronta,
) -> dict:
    """Modo responder: o código da fonte responde; a IA do Lion não é chamada."""

    fonte = pronta.fonte
    historico = [
        {"papel": "usuario" if role == "user" else "assistente", "texto": texto}
        for role, texto in _historico_da_conversa(db, conversa)
    ]
    codigo = pronta.erro
    saida = None
    if not codigo:
        try:
            saida = sources.responder(
                pronta.sha256, pergunta, historico, pronta.config, pronta.credencial,
                executor=pronta.executor,
            )
        except sources.SourceError as falha:
            codigo = falha.code
        except Exception as falha:  # proteção final
            codigo = "execucao"
            log_event(
                f"Fonte dos Assistentes falhou no modo responder ({type(falha).__name__}).",
                event="source.responder_failed", category="APPLICATION", component=_COMPONENT,
                status="error", resource_name=str(fonte.id),
            )
    if codigo or saida is None or not saida.texto.strip():
        codigo = codigo or "resposta_invalida"
        registrar_auditoria(
            db, event="chat.ask", outcome="error", message="A fonte não respondeu (modo responder).",
            actor=usuario, assistant_id=assistente.id, source_id=fonte.id,
            detail=f"modo=responder; fonte={fonte.id}; erro={codigo}",
        )
        db.commit()
        raise AssistantServiceError(502, f"A fonte \"{fonte.name}\" não respondeu: {_mensagem_fonte(codigo)}")

    avisos: list[str] = []
    arquivos = saida.arquivos
    if arquivos and not pronta.capacidades["baixar"]:
        avisos.append(f"A fonte \"{fonte.name}\" indicou arquivos, mas não tem a função baixar.")
        arquivos = []

    conversa, mensagem = _salvar_resposta(db, usuario, assistente, conversa, pergunta, saida.texto.strip(), avisos)
    vistos: set[str] = set()
    for nome, referencia in arquivos:
        if referencia in vistos:
            continue
        vistos.add(referencia)
        db.add(
            BaboonMessageReference(
                conversation_id=conversa.id, message_id=mensagem.id, source_id=fonte.id,
                display_name=nome[:255], reference=referencia, cited=True,
            )
        )
    registrar_auditoria(
        db, event="chat.ask", outcome="allowed", message="Pergunta respondida pelo código da fonte.",
        actor=usuario, assistant_id=assistente.id, source_id=fonte.id,
        # Sem o texto da pergunta: ele fica só na conversa da pessoa, que
        # segue a retenção e pode ser apagada; a auditoria não expira.
        detail=f"modo=responder; fonte={fonte.id}; arquivos={len(vistos)}",
    )
    db.commit()
    db.refresh(mensagem)
    return {"conversation": serializar_conversa_resumo(conversa), "message": _serializar_mensagem(db, mensagem)}


def enviar_pergunta(
    db: Session,
    usuario: User,
    *,
    assistant_id: int,
    conversation_id: int | None,
    question: str,
) -> dict:
    """Responde uma pergunta usando só as Fontes deste assistente."""

    assistente = autorizar_assistente(db, usuario, assistant_id)
    pergunta = _pergunta(question)
    _verificar_limite(db, usuario)

    if conversation_id:
        conversa = _conversa_da_pessoa(db, usuario, conversation_id)
        if conversa.assistant_id != assistente.id:
            raise AssistantServiceError(404, "Conversa não encontrada.")
    else:
        conversa = None

    # Só as Fontes ligadas a ESTE assistente.
    fontes = (
        db.query(BaboonSource)
        .join(BaboonAssistantSource, BaboonAssistantSource.source_id == BaboonSource.id)
        .filter(BaboonAssistantSource.assistant_id == assistente.id)
        .order_by(BaboonSource.id)
        .all()
    )
    # Um executor por pergunta: todas as chamadas dela ficam no mesmo Device.
    executor = source_remote.ExecutorRemoto(db)
    prontas = [_preparar_execucao(db, fonte, executor) for fonte in fontes]

    respondedora = next((p for p in prontas if p.capacidades and p.capacidades["responder"]), None)
    if respondedora:
        return _responder_pela_fonte(db, usuario, assistente, conversa, pergunta, respondedora)

    provedor = db.get(BaboonAiProvider, assistente.provider_id) if assistente.provider_id else None
    if not provedor:
        raise AssistantServiceError(409, "Este assistente está sem provedor de IA. Avise a TI.")

    avisos: list[str] = []
    usaveis = []
    for pronta in prontas:
        if pronta.erro:
            _avisar_falha_fonte(pronta.fonte, pronta.erro, avisos)
        else:
            usaveis.append(pronta)
    mapa = _nomes_das_ferramentas(usaveis)
    ferramentas = [
        ai_provider.ToolSpec(
            name=nome,
            description=(
                f"Fonte \"{pronta.fonte.name}\", função {funcao}. "
                + next(t["description"] for t in pronta.capacidades["tools"] if t["name"] == funcao)
            ).strip()[:1100],
        )
        for nome, (pronta, funcao) in mapa.items()
    ]
    usadas: list[str] = []

    def executar(nome: str, texto: str) -> ai_provider.ToolOutcome:
        pronta, funcao = mapa[nome]
        usadas.append(nome)
        permitidas = [t["name"] for t in pronta.capacidades["tools"]]
        try:
            saida = sources.executar_ferramenta(
                pronta.sha256, funcao, permitidas, texto, pronta.config, pronta.credencial,
                executor=pronta.executor,
            )
        except sources.SourceError as falha:
            _avisar_falha_fonte(pronta.fonte, falha.code, avisos)
            return ai_provider.ToolOutcome(error=f"A função falhou: {_mensagem_fonte(falha.code)}")
        except Exception as falha:  # proteção final
            _avisar_falha_fonte(pronta.fonte, "execucao", avisos)
            log_event(
                f"Ferramenta dos Assistentes falhou ({type(falha).__name__}).",
                event="source.tool_failed", category="APPLICATION", component=_COMPONENT,
                status="error", resource_name=str(pronta.fonte.id),
            )
            return ai_provider.ToolOutcome(error="A função falhou.")
        return ai_provider.ToolOutcome(
            excerpts=[
                ai_provider.Excerpt(texto=r.texto, arquivo=r.arquivo, origem=(pronta.fonte.id, r))
                for r in saida.resultados
            ],
            text=saida.texto,
        )

    fontes_texto = ", ".join(str(f.id) for f in fontes) or "-"
    try:
        resposta = ai_provider.responder(
            template=provedor.template,
            api_key=_chave_do_provedor(provedor),
            model=provedor.model,
            base_url=provedor.base_url,
            instructions=assistente.instructions or "",
            history=_historico_da_conversa(db, conversa),
            question=pergunta,
            tools=ferramentas,
            executar=executar,
            limites=_limites_efetivos(db, assistente),
        )
    except ai_provider.ProviderError as erro:
        registrar_auditoria(
            db, event="chat.ask", outcome="error", message="Pergunta sem resposta do provedor.",
            actor=usuario, assistant_id=assistente.id,
            detail=f"modo=ferramentas; provedor={erro.code}; fontes={fontes_texto}; chamadas={len(usadas)}",
        )
        db.commit()
        raise AssistantServiceError(502, mensagem_do_provedor(erro)) from erro

    texto = resposta.text
    if resposta.refused:
        texto = "O assistente não pode responder a esta pergunta."
    elif resposta.truncated:
        avisos.append("A resposta foi cortada por ser longa demais.")
    conversa, mensagem = _salvar_resposta(db, usuario, assistente, conversa, pergunta, texto, avisos)

    # Uma referência por arquivo; marcada como citada se algum trecho dele foi citado.
    por_chave: dict[tuple[int, str], BaboonMessageReference] = {}
    for indice, trecho in enumerate(resposta.excerpts):
        if not isinstance(trecho.origem, tuple):
            continue
        source_id, item = trecho.origem
        chave = (source_id, item.referencia)
        referencia = por_chave.get(chave)
        if not referencia:
            referencia = BaboonMessageReference(
                conversation_id=conversa.id, message_id=mensagem.id, source_id=source_id,
                display_name=item.arquivo[:255], reference=item.referencia, cited=False,
            )
            db.add(referencia)
            por_chave[chave] = referencia
        if indice in resposta.cited_indexes:
            referencia.cited = True

    citados = sorted({r.display_name for r in por_chave.values() if r.cited})
    registrar_auditoria(
        db, event="chat.ask", outcome="allowed", message="Pergunta respondida pelo assistente.",
        actor=usuario, assistant_id=assistente.id,
        # Sem o texto da pergunta (ver modo responder acima).
        detail=(
            f"modo=ferramentas; fontes={fontes_texto}; chamadas={resposta.tool_calls}"
            f" ({','.join(usadas) or '-'}); trechos={len(resposta.excerpts)}; citados={len(citados)}; "
            f"modelo={resposta.model}{'; recusada' if resposta.refused else ''}"
        )[:2000],
    )
    db.commit()
    db.refresh(mensagem)
    return {
        "conversation": serializar_conversa_resumo(conversa),
        "message": _serializar_mensagem(db, mensagem),
    }


def baixar_referencia(db: Session, usuario: User, reference_id: int) -> tuple[str, bytes]:
    """
    Baixa um arquivo citado. Só a dona da conversa, só com acesso
    atual ao assistente, e só referências devolvidas nessa conversa.
    """

    referencia = db.get(BaboonMessageReference, reference_id)
    if not referencia:
        raise AssistantServiceError(404, "Arquivo não encontrado.")
    conversa = _conversa_da_pessoa(db, usuario, referencia.conversation_id)
    assistente = autorizar_assistente(db, usuario, conversa.assistant_id)

    ligada = (
        db.query(BaboonAssistantSource)
        .filter(
            BaboonAssistantSource.assistant_id == assistente.id,
            BaboonAssistantSource.source_id == referencia.source_id,
        )
        .first()
    )
    if not ligada:
        raise AssistantServiceError(404, "Arquivo não encontrado.")

    fonte = _obter_fonte(db, referencia.source_id)
    pronta = _preparar_execucao(db, fonte, source_remote.ExecutorRemoto(db))
    try:
        if pronta.erro:
            raise sources.SourceError(pronta.erro)
        if not pronta.capacidades["baixar"]:
            raise sources.SourceError("sem_baixar")
        nome, conteudo = sources.baixar(
            pronta.sha256, referencia.reference, pronta.config, pronta.credencial,
            executor=pronta.executor,
        )
    except sources.SourceError as falha:
        registrar_auditoria(
            db, event="chat.download", outcome="error", message="Download de arquivo falhou.",
            actor=usuario, assistant_id=assistente.id, source_id=fonte.id,
            detail=f"{referencia.display_name}: {falha.code}",
        )
        db.commit()
        raise AssistantServiceError(502, SOURCE_ERROR_MESSAGES.get(falha.code, "A fonte não entregou o arquivo.")) from falha

    registrar_auditoria(
        db, event="chat.download", outcome="allowed", message="Arquivo entregue ao usuário.",
        actor=usuario, assistant_id=assistente.id, source_id=fonte.id,
        detail=f"{referencia.display_name} ({len(conteudo)} bytes)",
    )
    db.commit()
    return nome, conteudo
