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

import copy
import csv
import io
import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import func, text
from sqlalchemy.orm import Session, object_session

from agents.workload import AI_ROLES
from auth.permissions import usuario_tem_permissao
from baboon import ai_provider, ai_remote, provider_session, provider_template, provider_values, source_remote, sources
from core.db_wait import soltar_banco
from core.event_logger import log_event
from core.timezone import get_control_room_timezone, get_control_room_timezone_name
from core.request_context import get_client_ip, get_request_id, mark_domain_audit_event
from models import (
    Agent,
    BaboonAiProvider,
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantDevice,
    BaboonAssistantFolder,
    BaboonAssistantRelease,
    BaboonAssistantRole,
    BaboonAssistantSettings,
    BaboonAssistantSource,
    BaboonConversation,
    BaboonMessage,
    BaboonMessageReference,
    BaboonSource,
    BaboonSourceVersion,
    GlobalVariable,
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


def _utc_sem_fuso(valor: datetime) -> datetime:
    """Datas do banco são UTC sem fuso; uma data com fuso vira o mesmo instante em UTC."""

    if valor.tzinfo is None:
        return valor
    return valor.astimezone(UTC).replace(tzinfo=None)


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
CONFIRMACAO_PODE_AGIR = "PODE AGIR"
# Sem "Pode agir", o Lion nega sozinho cada pedido do provedor; se ele
# insistir mais que isso, a sessão é encerrada.
MAX_NEGACOES_AUTOMATICAS = 10
MAX_IMAGENS_POR_MENSAGEM = 4

CAMPOS_DA_CONFIGURACAO = (
    "max_tool_calls",
    "call_timeout_seconds",
    "answer_deadline_seconds",
    "max_response_mb",
    "questions_per_minute",
    "ceiling_tool_calls",
    "ceiling_deadline_seconds",
    "ceiling_response_mb",
    "source_tool_timeout_seconds",
    "source_answer_timeout_seconds",
    "source_download_timeout_seconds",
)

# Tempos das Fontes: um cliente antigo que não manda estes campos
# mantém os valores salvos.
CAMPOS_DOS_TEMPOS_DAS_FONTES = (
    "source_tool_timeout_seconds",
    "source_answer_timeout_seconds",
    "source_download_timeout_seconds",
)

CAMPOS_DOS_TETOS = ("ceiling_tool_calls", "ceiling_deadline_seconds", "ceiling_response_mb")

# Faixas que nem um teto liberado pode passar: protegem o servidor
# de um valor digitado errado (ex.: 100000 consultas).
FAIXA_CONSULTAS = (1, 1000)
FAIXA_TEMPO_TOTAL = (10, 86400)
FAIXA_TEMPO_CHAMADA = (5, 86400)
FAIXA_RESPOSTA_MB = (1, 1024)
FAIXA_PERGUNTAS_POR_MINUTO = (1, 600)
FAIXA_TEMPO_FONTE = (5, 86400)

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
        "source_tool_timeout_seconds": sources.SEARCH_TIMEOUT_SECONDS,
        "source_answer_timeout_seconds": sources.RESPONDER_TIMEOUT_SECONDS,
        "source_download_timeout_seconds": sources.DOWNLOAD_TIMEOUT_SECONDS,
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
    _inteiro(dados["source_tool_timeout_seconds"], "Tempo de uma função da Fonte", FAIXA_TEMPO_FONTE)
    _inteiro(dados["source_answer_timeout_seconds"], "Tempo da Fonte que responde", FAIXA_TEMPO_FONTE)
    _inteiro(dados["source_download_timeout_seconds"], "Tempo para baixar arquivo da Fonte", FAIXA_TEMPO_FONTE)


def salvar_configuracoes(db: Session, actor: User, *, confirmation: str | None = None, **campos) -> dict:
    atuais = _valores_configurados(db)
    novos = {
        campo: atuais[campo] if campo in CAMPOS_DOS_TEMPOS_DAS_FONTES and campos.get(campo) is None else campos[campo]
        for campo in CAMPOS_DA_CONFIGURACAO
    }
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
            message="Tetos dos Agentes alterados com confirmação.", actor=actor, detail=mudancas,
        )
    else:
        registrar_auditoria(
            db, event="settings.update", outcome="changed",
            message="Configurações dos Agentes salvas.", actor=actor, detail=mudancas or "sem mudança",
        )
    db.commit()
    return obter_configuracoes(db)


def _limites_efetivos(db: Session, assistente: BaboonAssistant) -> ai_provider.Limites:
    """Exceção do assistente ou padrão, sem passar dos tetos atuais."""

    return _limites(db, assistente.max_tool_calls, assistente.answer_deadline_seconds)


def _limites(db: Session, max_tool_calls: int | None, answer_deadline_seconds: int | None) -> ai_provider.Limites:
    """Exceções (do rascunho ou da versão publicada) limitadas pelos tetos de hoje."""

    dados = _valores_configurados(db)
    consultas = min(max_tool_calls or dados["max_tool_calls"], dados["ceiling_tool_calls"])
    prazo = min(answer_deadline_seconds or dados["answer_deadline_seconds"], dados["ceiling_deadline_seconds"])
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
        "funções (tool calling) para funcionar nos Agentes."
    ),
    "molde_incompleto": (
        "Este agente usa Fontes, mas o molde do provedor não tem os campos de funções "
        "(ferramenta, mensagens e resposta). Complete o molde do provedor."
    ),
    "molde_sem_pedido": (
        "O provedor respondeu, mas não veio pedido de função em {detalhe}. Confira "
        "resposta.pedidos_de_fonte no molde e se o modelo aceita chamada de funções."
    ),
    "molde_campo": "O pedido de função veio, mas o campo {detalhe} não foi encontrado nele. Confira o molde.",
    "molde_sem_texto": "O provedor respondeu, mas não veio texto em {detalhe}. Confira resposta.texto no molde.",
    "molde_sem_aprovacao": (
        "O provedor avisou que quer agir, mas o pedido não foi encontrado em {detalhe}. Confira buscar e lista no molde."
    ),
    "aprovacao_invalida": "Esta ação não pode ser aprovada por aqui. O molde do provedor só sabe negar este pedido.",
    # A chamada à IA sai da máquina de IA (Cheetah), não do Lion.
    "sem_maquina_ia": (
        "Nenhuma máquina de IA disponível. Em Devices, confira se há um Device online "
        "com Função IA ou RPA e IA."
    ),
    "maquinas_ia_ocupadas": (
        "As máquinas de IA estão ocupadas com outras perguntas. Tente de novo em instantes "
        "ou aumente \"Perguntas ao mesmo tempo\" no Device."
    ),
    "maquina_ia_conta": "A conta de execução da máquina de IA foi recusada pelo Windows. Confira a conta do Device.",
    "maquina_ia_falhou": "A máquina de IA não conseguiu fazer a chamada ao provedor.",
    "sem_conexao_maquina": (
        "A máquina de IA não conseguiu conectar ao provedor. Confira se ela alcança o "
        "endereço do provedor (rede, firewall ou proxy)."
    ),
    "certificado_maquina": (
        "A máquina de IA não confiou no certificado do provedor. Confira os certificados "
        "do Windows nessa máquina."
    ),
    "tempo_ia": (
        "O provedor de IA não respondeu a tempo. Se acontecer sempre, confira se a máquina "
        "de IA alcança o endereço do provedor."
    ),
    "resposta_grande": "A resposta do provedor passou do tamanho permitido.",
    "pedido_grande_ia": "A pergunta ficou grande demais para enviar à máquina de IA. Comece uma nova conversa.",
}


def mensagem_do_provedor(erro: "ai_provider.ProviderError", *, para_quem_configura: bool = False) -> str:
    """Mensagem segura para a tela. `detalhe` é um lugar do molde, nunca um valor.

    Quem configura também vê o que o provedor disse (curto, sem chave e
    sem a pergunta): sem isso não dá para corrigir o molde. Quem só
    conversa nunca vê."""

    modelo = PROVIDER_ERROR_MESSAGES.get(erro.code, "Falha no provedor de IA.")
    texto = modelo.replace("{detalhe}", erro.detalhe or "o caminho do molde")
    if para_quem_configura and erro.mensagem:
        texto += f" Detalhe: {erro.mensagem}"
    return texto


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
    """Grava o evento consultável e o log estruturado. Não faz commit.

    Começa o detalhe com as máquinas de IA usadas desde o evento anterior
    deste pedido (qual atendeu e quais falharam), quando houver.
    """

    maquinas = source_remote.tirar_maquinas_usadas()
    if maquinas:
        detail = f"{maquinas}; {detail}" if detail else maquinas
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


def _consulta_da_auditoria(
    db: Session,
    *,
    event: str | None,
    assistant_id: int | None,
    start: datetime | None,
    end: datetime | None,
    actor: str | None,
    outcome: str | None,
):
    """Filtros comuns da tela e do CSV. Período: start incluído, end não."""

    consulta = db.query(BaboonAssistantAuditEvent)
    if event:
        consulta = consulta.filter(BaboonAssistantAuditEvent.event == event)
    if assistant_id:
        consulta = consulta.filter(BaboonAssistantAuditEvent.assistant_id == assistant_id)
    if start is not None:
        consulta = consulta.filter(BaboonAssistantAuditEvent.created_at >= _utc_sem_fuso(start))
    if end is not None:
        consulta = consulta.filter(BaboonAssistantAuditEvent.created_at < _utc_sem_fuso(end))
    pessoa = (actor or "").strip()
    if pessoa:
        consulta = consulta.filter(BaboonAssistantAuditEvent.actor_username.icontains(pessoa, autoescape=True))
    if outcome:
        consulta = consulta.filter(BaboonAssistantAuditEvent.outcome == outcome)
    return consulta


def listar_auditoria(
    db: Session,
    *,
    limit: int = 100,
    offset: int = 0,
    event: str | None = None,
    assistant_id: int | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    actor: str | None = None,
    outcome: str | None = None,
) -> tuple[list[BaboonAssistantAuditEvent], int]:
    consulta = _consulta_da_auditoria(
        db, event=event, assistant_id=assistant_id, start=start, end=end, actor=actor, outcome=outcome
    )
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


def agentes_para_filtro_da_auditoria(db: Session) -> list[dict[str, int | str]]:
    """Todos os agentes (publicados ou não), por nome, para o filtro.

    Só id e nome: quem audita não precisa ver configuração.
    """

    linhas = db.query(BaboonAssistant.id, BaboonAssistant.name).all()
    linhas.sort(key=lambda linha: (linha.name.casefold(), linha.id))
    return [{"id": linha.id, "name": linha.name} for linha in linhas]


AUDITORIA_CSV_MAXIMO = 10000
_INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _celula_segura(valor) -> str:
    """Texto que planilha nenhuma executa como fórmula."""

    texto = "" if valor is None else str(valor)
    return f"'{texto}" if texto.startswith(_INICIO_DE_FORMULA) else texto


def exportar_auditoria_csv(
    db: Session,
    usuario: User,
    *,
    event: str | None = None,
    assistant_id: int | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    actor: str | None = None,
    outcome: str | None = None,
) -> str:
    """CSV para Excel em português: BOM UTF-8, ponto e vírgula, horário do
    Control Room. Até AUDITORIA_CSV_MAXIMO linhas, as mais novas. A própria
    exportação fica na auditoria."""

    fuso = get_control_room_timezone()
    consulta = _consulta_da_auditoria(
        db, event=event, assistant_id=assistant_id, start=start, end=end, actor=actor, outcome=outcome
    )
    itens = consulta.order_by(BaboonAssistantAuditEvent.id.desc()).limit(AUDITORIA_CSV_MAXIMO).all()
    nomes_assistentes, nomes_fontes = nomes_da_auditoria(db, itens)
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow([
        f"Data e hora ({get_control_room_timezone_name()})", "Evento", "Resultado", "Pessoa",
        "Agente", "Fonte", "Detalhe", "IP", "Pedido",
    ])
    for item in itens:
        quando = item.created_at.replace(tzinfo=UTC).astimezone(fuso).strftime("%d/%m/%Y %H:%M:%S")
        escritor.writerow([
            _celula_segura(valor) for valor in (
                quando,
                item.event,
                item.outcome,
                item.actor_username,
                nomes_assistentes.get(item.assistant_id) if item.assistant_id else None,
                nomes_fontes.get(item.source_id) if item.source_id else None,
                item.detail,
                item.client_ip,
                item.request_id,
            )
        ])
    registrar_auditoria(
        db, event="audit.export", outcome="allowed", message="Auditoria exportada em CSV.",
        actor=usuario, detail=f"{len(itens)} linha(s)",
    )
    db.commit()
    return "\ufeff" + saida.getvalue()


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


def _problema_do_provedor(db: Session, provedor: BaboonAiProvider) -> tuple[str | None, str | None]:
    """(endereço de verdade, o que impede o uso agora). Não abre a chave."""

    try:
        resolvido = _resolver_provedor(db, provedor)
    except AssistantServiceError as erro:
        return None, erro.message
    try:
        if provedor.vault_field_name:
            _campo_da_chave(db, provedor)
    except AssistantServiceError as erro:
        return resolvido.base_url, erro.message
    return resolvido.base_url, None


def serializar_provedor(provedor: BaboonAiProvider, *, para_quem_configura: bool = True) -> dict:
    """Quem só escolhe o provedor num assistente não vê a credencial nem o problema."""

    db = object_session(provedor)
    endereco, problema = _problema_do_provedor(db, provedor)
    credencial = None
    if para_quem_configura and provedor.vault_credential_id:
        credencial = db.get(VaultCredential, provedor.vault_credential_id)
    return {
        "id": provedor.id,
        "name": provedor.name,
        "kind": provedor.kind,
        "model": provedor.model,
        "base_url": provedor.base_url,
        "template": provedor.template,
        "has_api_key": bool(provedor.api_key_encrypted or provedor.vault_field_name),
        "vault_credential_id": credencial.id if credencial else None,
        "vault_credential_name": credencial.name if credencial else None,
        "vault_field_name": provedor.vault_field_name if para_quem_configura else None,
        "config_error": problema if para_quem_configura else None,
        "key_in_url": bool(provedor.key_in_url),
        "acts": bool(provedor.acts),
        "runs_in_cloud": ai_provider.roda_na_nuvem(endereco),
        "updated_at": provedor.updated_at.isoformat() if provedor.updated_at else None,
    }


def moldes_prontos() -> list[dict]:
    return [
        {"id": "claude", "name": "Claude (Anthropic)", "base_url": ANTHROPIC_BASE_URL,
         "template": provider_template.molde_pronto("claude")},
        {"id": "openai", "name": "OpenAI (/chat/completions)", "base_url": "https://api.openai.com/v1",
         "template": provider_template.molde_pronto("openai")},
        {"id": "openai_agents", "name": "ChatGPT Agents (computer use)", "base_url": "https://api.openai.com/v1",
         "template": provider_template.molde_pronto("openai_agents")},
    ]


def listar_provedores(db: Session) -> list[BaboonAiProvider]:
    return db.query(BaboonAiProvider).order_by(func.lower(BaboonAiProvider.name)).all()


def _obter_provedor(db: Session, provider_id: int) -> BaboonAiProvider:
    provedor = db.get(BaboonAiProvider, provider_id)
    if not provedor:
        raise AssistantServiceError(404, "Provedor de IA não encontrado.")
    return provedor


def _modelo(valor: str | None, kind: str | None, *, com_variavel: bool = False) -> str:
    texto = (valor or "").strip()
    if com_variavel and provider_values.usa_variavel(texto) and len(texto) <= 80:
        return texto
    if not texto:
        if kind != KIND_ANTHROPIC:
            raise AssistantServiceError(422, "Informe o modelo.")
        texto = ai_provider.DEFAULT_MODEL
    if len(texto) > 80 or any(c.isspace() for c in texto):
        raise AssistantServiceError(422, "Modelo inválido.")
    return texto


def _endereco(valor: str | None) -> str:
    try:
        return ai_provider.validar_base_url(valor)
    except ValueError as erro:
        raise AssistantServiceError(
            422, "Endereço base inválido: use http:// ou https://, sem usuário, senha ou parâmetros."
        ) from erro


def _trocar_variaveis(db: Session, valor, onde: str):
    """O valor de verdade de um campo que aceita {{global:NOME}}."""

    try:
        return provider_values.resolver(db, valor)
    except provider_values.ValorIndisponivel as erro:
        raise AssistantServiceError(422, f"{onde}: {erro}") from erro


def _molde_conferido(template, *, chave_no_endereco: bool) -> None:
    try:
        provider_template.validar_molde(template, chave_no_endereco=chave_no_endereco)
    except provider_template.MoldeInvalido as erro:
        raise AssistantServiceError(422, ai_provider.sem_valores_escondidos(f"Molde inválido: {erro}")) from erro


def opcoes_de_credencial(db: Session) -> list[dict]:
    """Credenciais de automação e os nomes dos campos. Nunca um valor."""

    campos: dict[int, list[str]] = {}
    for credential_id, nome in db.query(VaultField.credential_id, VaultField.name).order_by(VaultField.id).all():
        nomes = campos.setdefault(credential_id, [])
        if nome not in nomes:
            nomes.append(nome)
    return [
        {"id": i, "name": n, "fields": campos.get(i, [])}
        for i, n in db.query(VaultCredential.id, VaultCredential.name)
        .filter(VaultCredential.scope == "automation")
        .order_by(VaultCredential.name)
        .all()
    ]


def opcoes_de_variavel(db: Session) -> list[dict]:
    """Nomes das variáveis globais. Nunca um valor."""

    linhas = db.query(GlobalVariable.name, GlobalVariable.hidden).order_by(GlobalVariable.name_normalized).all()
    return [{"name": nome, "hidden": bool(escondida)} for nome, escondida in linhas]


def _escolher_origem_da_chave(
    db: Session, provedor: BaboonAiProvider, key_source: str | None,
    vault_credential_id: int | None, vault_field_name: str | None, chave: str,
) -> str:
    """Grava de onde vem a chave e devolve o texto da auditoria (sem valor)."""

    if key_source == "credential":
        credencial = db.get(VaultCredential, _validar_credencial(db, vault_credential_id) or 0)
        campo = vault_field_name or ""
        existe = credencial is not None and db.query(VaultField.id).filter(
            VaultField.credential_id == credencial.id, VaultField.name == campo
        ).first()
        if not existe:
            raise AssistantServiceError(422, "Escolha a credencial e o campo dela que guarda a chave.")
        provedor.vault_credential_id = credencial.id
        provedor.vault_field_name = campo
        provedor.api_key_encrypted = None
        return f'da credencial "{credencial.name}", campo "{campo}"'
    if key_source == "typed" or chave:
        provedor.vault_credential_id = None
        provedor.vault_field_name = None
        if not chave and not provedor.api_key_encrypted:
            return "sem chave"
    return "alterada" if chave else "mantida"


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
    acts: bool | None = None,
    key_source: str | None = None,
    vault_credential_id: int | None = None,
    vault_field_name: str | None = None,
) -> BaboonAiProvider:
    """
    Modelo, endereço e molde são guardados como foram escritos, com
    {{global:NOME}} se houver; as conferências usam o valor de hoje.

    O molde manda. `kind` só é lido em pedidos antigos, sem molde: aí o
    molde pronto do tipo é usado (Claude ou formato OpenAI).
    """

    nome = _nome(name)
    if kind is not None and kind not in AI_PROVIDER_KINDS:
        raise AssistantServiceError(422, "Tipo de provedor não suportado.")
    texto_modelo = _modelo(model, kind if template is None else None, com_variavel=True)
    modelo = _modelo(_trocar_variaveis(db, texto_modelo, "Modelo"), None)
    if kind == KIND_ANTHROPIC and template is None and not (base_url or "").strip():
        base_url = ANTHROPIC_BASE_URL
    texto_endereco = (base_url or "").strip().rstrip("/")
    endereco = _endereco(_trocar_variaveis(db, texto_endereco, "Endereço base"))
    endereco_com_variavel = provider_values.usa_variavel(texto_endereco)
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
    _molde_conferido(_trocar_variaveis(db, template, "Molde"), chave_no_endereco=chave_no_endereco)
    if _nome_duplicado(db, BaboonAiProvider, nome, provider_id):
        raise AssistantServiceError(409, "Já existe um provedor com esse nome.")
    age = bool(provedor.acts) if acts is None and provedor is not None else bool(acts)
    if age and provedor is not None and not provedor.acts:
        sem_pode_agir = _assistentes_sem_pode_agir_com(db, provedor.id)
        if sem_pode_agir:
            raise AssistantServiceError(
                409,
                "Estes agentes usam o provedor e estão sem \"Pode agir\": "
                + ", ".join(f'"{n}"' for n in sem_pode_agir)
                + ". Ligue \"Pode agir\" neles (e publique) ou troque o provedor antes de marcar que ele age.",
            )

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
    provedor.model = texto_modelo
    provedor.base_url = texto_endereco if endereco_com_variavel else endereco
    provedor.confirmed_origin = _texto_da_origem(endereco) if endereco_com_variavel else None
    provedor.template = template
    provedor.key_in_url = chave_no_endereco
    provedor.acts = age
    provedor.updated_at = agora
    provedor.updated_by_user_id = actor.id
    db.flush()

    chave = (api_key or "").strip() if key_source != "credential" else ""
    origem_da_chave = _escolher_origem_da_chave(
        db, provedor, key_source, vault_credential_id, vault_field_name, chave
    )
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
        message="Provedor de IA dos Agentes salvo.",
        actor=actor,
        detail=(
            f"{nome} ({tipo}, {provedor.model}); chave {origem_da_chave}"
            + ("; age" if age else "")
        ),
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
    for assistente, snapshot in _versoes_no_ar(db):
        if (snapshot.get("provider") or {}).get("id") == provedor.id:
            raise AssistantServiceError(
                409,
                f'O provedor está em uso na versão publicada do agente "{assistente.name}". '
                "Publique o agente com outro provedor ou despublique antes de excluir.",
            )
    registrar_auditoria(
        db,
        event="provider.delete",
        outcome="changed",
        message="Provedor de IA dos Agentes excluído.",
        actor=actor,
        detail=provedor.name,
    )
    db.delete(provedor)
    db.commit()


def _campo_da_chave(db: Session, provedor: BaboonAiProvider) -> VaultField:
    credencial = db.get(VaultCredential, provedor.vault_credential_id) if provedor.vault_credential_id else None
    if credencial is None or credencial.scope != "automation":
        raise AssistantServiceError(
            409, "A credencial que guardava a chave deste provedor não existe mais. Escolha outra no provedor."
        )
    campo = (
        db.query(VaultField)
        .filter(VaultField.credential_id == credencial.id, VaultField.name == provedor.vault_field_name)
        .order_by(VaultField.id)
        .first()
    )
    if campo is None:
        raise AssistantServiceError(
            409,
            f'A credencial "{credencial.name}" não tem mais o campo "{provedor.vault_field_name}". '
            "Escolha o campo da chave no provedor.",
        )
    return campo


def _chave_da_credencial(db: Session, provedor: BaboonAiProvider) -> str:
    """Lida do Cofre só na hora de usar: trocar a senha lá vale na próxima pergunta."""

    campo = _campo_da_chave(db, provedor)
    valor = campo.value or ""
    if campo.is_secret:
        try:
            valor = descriptografar(valor, associated_data=f"vault_field:{campo.credential_id}")
        except Exception as erro:
            log_event(
                f"Falha ao abrir a credencial do provedor de IA ({type(erro).__name__}).",
                event="provider.credential_failed",
                category="SECURITY",
                component=_COMPONENT,
                status="error",
            )
            raise AssistantServiceError(503, "Não foi possível abrir a credencial do provedor com o Vault deste servidor.") from erro
    valor = valor.strip()
    if not valor or any(ord(c) < 32 for c in valor):
        raise AssistantServiceError(
            409, f'O campo "{campo.name}" da credencial está vazio ou tem quebra de linha. Corrija no Cofre.'
        )
    return valor


def _chave_do_provedor(provedor: BaboonAiProvider) -> str | None:
    """Sem chave (ex.: IA local), os cabeçalhos com {chave} não vão no pedido."""

    if provedor.vault_field_name:
        return _chave_da_credencial(object_session(provedor), provedor)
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


def _assistentes_sem_pode_agir_com(db: Session, provider_id: int) -> list[str]:
    """Rascunhos e versões no ar que usam o provedor sem "Pode agir"."""

    nomes = set()
    for assistente in db.query(BaboonAssistant).filter(BaboonAssistant.provider_id == provider_id).all():
        if not assistente.can_act:
            nomes.add(assistente.name)
    for assistente, copia in _versoes_no_ar(db):
        if (copia.get("provider") or {}).get("id") == provider_id and not copia.get("can_act"):
            nomes.add(assistente.name)
    return sorted(nomes)


def testar_provedor(db: Session, actor: User, provider_id: int) -> None:
    provedor = _obter_provedor(db, provider_id)
    usado = _provedor_com_chave(db, provedor)
    # Molde de sessão: o teste nega todo pedido de agir e fecha a sessão.
    if provider_template.e_sessao(usado.template):
        # Sessão (ChatGPT Agents): roda no provedor, a chamada sai do Lion.
        testar = provider_session.testar_conexao
        extras = {}
    else:
        # A chamada sai da máquina de IA, como numa pergunta.
        testar = ai_provider.testar_conexao
        extras = {"transport": ai_remote.criar_transporte(db)}
    soltar_banco(db)
    try:
        testar(usado.template, usado.api_key, usado.model, usado.base_url, **extras)
    except ai_provider.ProviderError as erro:
        registrar_auditoria(
            db, event="provider.test", outcome="error", message="Teste de provedor falhou.",
            actor=actor, detail=f"{provedor.name}: {erro.code}" + (f" ({erro.detalhe})" if erro.detalhe else ""),
        )
        db.commit()
        raise AssistantServiceError(502, mensagem_do_provedor(erro, para_quem_configura=True)) from erro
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
        "acting_tools": [n for n in (fonte.acting_tools or []) if isinstance(n, str)],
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
    acting_tools: list[str] | None = None,
) -> BaboonSource:
    nome = _nome(name)
    funcoes_que_agem = _funcoes_que_agem(acting_tools)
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
    if funcoes_que_agem is not None:
        fonte.acting_tools = funcoes_que_agem
    elif fonte.acting_tools is None:
        fonte.acting_tools = []
    fonte.updated_at = agora
    db.flush()
    registrar_auditoria(
        db, event=evento, outcome="changed", message="Fonte dos Agentes salva.",
        actor=actor, source_id=fonte.id,
        detail=nome + (f"; agem={','.join(fonte.acting_tools)}" if fonte.acting_tools else ""),
    )
    db.commit()
    db.refresh(fonte)
    return fonte


_NOME_DE_FUNCAO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def _funcoes_que_agem(valor: list[str] | None) -> list[str] | None:
    """None mantém o que está salvo. Nomes de função do fonte.py, sem repetir."""

    if valor is None:
        return None
    if not isinstance(valor, list) or len(valor) > 200:
        raise AssistantServiceError(422, "Lista de funções que agem inválida.")
    nomes: list[str] = []
    for item in valor:
        if not isinstance(item, str) or not _NOME_DE_FUNCAO.match(item):
            raise AssistantServiceError(422, "Nome de função inválido: use letras, números e _ (até 64).")
        if item not in nomes:
            nomes.append(item)
    return nomes


def excluir_fonte(db: Session, actor: User, source_id: int) -> None:
    fonte = _obter_fonte(db, source_id)
    for assistente, snapshot in _versoes_no_ar(db):
        if any(item.get("source_id") == fonte.id for item in snapshot.get("sources") or []):
            raise AssistantServiceError(
                409,
                f'A fonte está em uso na versão publicada do agente "{assistente.name}". '
                "Publique o agente sem ela ou despublique antes de excluir.",
            )
    registrar_auditoria(
        db, event="source.delete", outcome="changed", message="Fonte dos Agentes excluída.",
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
                "Esta versão tem a função responder, mas a fonte está em agente(s) junto com "
                f"outras fontes: {', '.join(conflitos)}. Deixe a fonte sozinha nesses agentes "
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
                    f"Falha ao abrir credencial do Vault para uma fonte dos Agentes ({type(erro).__name__}).",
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
    # Segundos de cada operação (configuração dos Assistentes).
    tempos: dict = field(default_factory=lambda: {
        "ferramenta": sources.SEARCH_TIMEOUT_SECONDS,
        "responder": sources.RESPONDER_TIMEOUT_SECONDS,
        "baixar": sources.DOWNLOAD_TIMEOUT_SECONDS,
    })


_VERSAO_ATUAL = object()


def _preparar_execucao(
    db: Session,
    fonte: BaboonSource,
    executor: sources.Executor | None = None,
    version_id=_VERSAO_ATUAL,
) -> _FontePronta:
    """Sem version_id: a versão mais nova. Com: exatamente aquela (versão publicada do assistente)."""

    if version_id is _VERSAO_ATUAL:
        versao = _versao_atual(db, fonte.id)
    else:
        versao = db.get(BaboonSourceVersion, version_id) if version_id else None
        if versao is not None and versao.source_id != fonte.id:
            versao = None
    credencial = None
    erro = None if versao else "sem_versao"
    configurados = _valores_configurados(db)
    tempos = {
        "ferramenta": configurados["source_tool_timeout_seconds"],
        "responder": configurados["source_answer_timeout_seconds"],
        "baixar": configurados["source_download_timeout_seconds"],
    }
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
        tempos=tempos,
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
        soltar_banco(db)
        try:
            if escolhida == "responder":
                saida = sources.responder(
                    pronta.sha256, pergunta, [], pronta.config, pronta.credencial,
                    timeout=pronta.tempos["responder"], executor=pronta.executor,
                )
                texto = saida.texto
                arquivos = [nome for nome, _ in saida.arquivos]
            else:
                saida = sources.executar_ferramenta(
                    pronta.sha256, escolhida, nomes, pergunta, pronta.config, pronta.credencial,
                    timeout=pronta.tempos["ferramenta"], executor=pronta.executor,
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
        db, event=evento, outcome="changed", message="Pasta de agentes salva.", actor=actor,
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
        raise AssistantServiceError(409, "A pasta não está vazia. Mova ou exclua as subpastas e os agentes antes.")
    caminho = " / ".join(caminho_da_pasta(mapa_pastas(db), pasta.id))
    registrar_auditoria(
        db, event="folder.delete", outcome="changed", message="Pasta de agentes excluída.",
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
        raise AssistantServiceError(404, "Agente não encontrado.")
    return assistente


def _ids_ligados(db: Session, modelo, coluna, assistant_id: int) -> list[int]:
    return sorted(linha[0] for linha in db.query(coluna).filter(modelo.assistant_id == assistant_id).all())


def _maquinas_ligadas(db: Session, assistant_id: int) -> list[str]:
    return sorted(
        linha[0]
        for linha in db.query(BaboonAssistantDevice.agent_id)
        .filter(BaboonAssistantDevice.assistant_id == assistant_id)
        .all()
    )


def _maquinas_de_ia_atuais(db: Session, agent_ids: list[str]) -> list[str]:
    """As que ainda são Device ativo com Função IA ou RPA e IA (online ou não)."""

    if not agent_ids:
        return []
    linhas = (
        db.query(Agent.agent_id)
        .filter(Agent.agent_id.in_(agent_ids), Agent.is_active == 1, Agent.workload_role.in_(AI_ROLES))
        .all()
    )
    return sorted(linha[0] for linha in linhas)


def _maquinas_de_ia_validas(db: Session, agent_ids: list[str]) -> list[str]:
    unicos = sorted({str(i).strip() for i in agent_ids if str(i).strip()})
    validas = set(_maquinas_de_ia_atuais(db, unicos))
    recusadas = [i for i in unicos if i not in validas]
    if recusadas:
        nomes = []
        for agent_id in recusadas:
            agente = db.get(Agent, agent_id)
            nomes.append(agente.name if agente and agente.is_active == 1 and agente.name else agent_id)
        raise AssistantServiceError(
            422,
            f"Estas máquinas não são de IA ou foram excluídas: {', '.join(nomes)}. "
            "Escolha Devices com Função IA ou RPA e IA.",
        )
    return unicos


def _exigir_maquinas(config: "_Config") -> None:
    if config.ai_devices:
        return
    if config.release is None:
        raise AssistantServiceError(409, "Escolha ao menos uma máquina de IA neste agente para testar.")
    raise AssistantServiceError(
        409, "Este agente ainda não tem máquina de IA escolhida. Fale com o administrador."
    )


def opcoes_de_maquinas_ia(db: Session) -> list[dict]:
    """Devices ativos com Função IA ou RPA e IA, para escolher no assistente.

    available: pode receber pedido agora (online e aceitando trabalho).
    Nunca devolve endereço, certificado ou token.
    """

    prontas = {device.agent_id for device in source_remote.listar_devices_ia(db)}
    agentes = (
        db.query(Agent)
        .filter(Agent.is_active == 1, Agent.workload_role.in_(AI_ROLES))
        .order_by(Agent.agent_id)
        .all()
    )
    return [
        {
            "agent_id": agente.agent_id,
            "name": agente.name or agente.agent_id,
            "workload_role": agente.workload_role,
            "available": agente.agent_id in prontas,
        }
        for agente in agentes
    ]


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
    versao = db.get(BaboonAssistantRelease, assistente.published_release_id) if assistente.published_release_id else None
    mudou = bool(versao) and not _mesma_copia(versao.snapshot, _snapshot_do_rascunho(db, assistente))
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
        "ai_device_ids": _maquinas_ligadas(db, assistente.id),
        # Versão no ar sem máquina de IA (publicada antes da escolha de
        # máquinas): não responde até alguém escolher e publicar de novo.
        "live_without_ai_devices": bool(assistente.published and versao)
        and not (versao.snapshot or {}).get("ai_devices"),
        "max_tool_calls": assistente.max_tool_calls,
        "answer_deadline_seconds": assistente.answer_deadline_seconds,
        "effective_max_tool_calls": limites.max_tool_calls,
        "effective_answer_deadline_seconds": limites.answer_deadline_seconds,
        "created_by_user_id": assistente.created_by_user_id,
        "updated_at": assistente.updated_at.isoformat() if assistente.updated_at else None,
        "can_act": bool(assistente.can_act),
        "published_version": versao.version_number if versao else None,
        "draft_changed": mudou,
        # Número que "Publicar" põe no ar: o da versão guardada se o
        # rascunho não mudou (ela é reaproveitada), senão o maior + 1,
        # mesmo depois de "Voltar para esta versão".
        "next_version": versao.version_number if versao and not mudou else (
            db.query(func.max(BaboonAssistantRelease.version_number))
            .filter(BaboonAssistantRelease.assistant_id == assistente.id)
            .scalar()
            or 0
        ) + 1,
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
        raise AssistantServiceError(403, "Você só pode editar agentes criados por você.")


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
    can_act: bool | None = None,
    confirmation: str | None = None,
    ai_device_ids: list[str] | None = None,
    expected_updated_at: datetime | None = None,
) -> BaboonAssistant:
    """can_act None mantém o que está salvo (novo assistente: desligado).
    ai_device_ids None mantém as máquinas salvas (novo assistente: nenhuma).
    expected_updated_at é a versão que a pessoa abriu; se mudou, 409.
    None (cliente antigo) e criação não comparam."""

    nome = _nome(name)
    if _nome_duplicado(db, BaboonAssistant, nome, assistant_id):
        raise AssistantServiceError(409, "Já existe um agente com esse nome.")
    instrucoes = (instructions or "").strip()
    if len(instrucoes) > 8000:
        raise AssistantServiceError(422, "As instruções podem ter no máximo 8000 caracteres.")
    provedor_escolhido = _obter_provedor(db, provider_id) if provider_id else None
    if folder_id and not db.get(BaboonAssistantFolder, folder_id):
        raise AssistantServiceError(422, "Pasta inexistente.")
    papeis = _ids_existentes(db, Role, role_ids, "Perfil")
    fontes = _ids_existentes(db, BaboonSource, source_ids, "Fonte")
    consultas, prazo = _excecoes_do_assistente(db, max_tool_calls, answer_deadline_seconds)
    maquinas = None if ai_device_ids is None else _maquinas_de_ia_validas(db, ai_device_ids)
    if len(fontes) > 1 and any(_fonte_responde_sozinha(db, i) for i in fontes):
        raise AssistantServiceError(
            422,
            "Uma fonte com a função responder precisa ficar sozinha no agente: "
            "o código dela responde sozinho, sem a IA do Lion.",
        )

    agora = _utcnow()
    anterior = None
    if assistant_id and expected_updated_at is not None:
        # Trava a linha até o commit: duas pessoas salvando juntas não
        # passam as duas pela comparação da versão.
        anterior = (
            db.query(BaboonAssistant).filter(BaboonAssistant.id == assistant_id).with_for_update().first()
        )
        if anterior is None:
            raise AssistantServiceError(404, "Agente não encontrado.")
    elif assistant_id:
        anterior = _obter_assistente(db, assistant_id)
    if anterior is not None:
        _exigir_edicao(db, actor, anterior)
        if expected_updated_at is not None and anterior.updated_at != _utc_sem_fuso(expected_updated_at):
            raise AssistantServiceError(
                409,
                "Outra pessoa alterou este agente depois que você abriu (salvou, publicou ou voltou "
                "uma versão). Nada foi sobrescrito: copie o que digitou, feche e abra de novo.",
            )
    ja_age = bool(anterior.can_act) if anterior is not None else False
    pode_agir = ja_age if can_act is None else bool(can_act)
    if pode_agir and not ja_age:
        _exigir_pode_ligar_agir(db, actor)
        if (confirmation or "").strip() != CONFIRMACAO_PODE_AGIR:
            raise AssistantServiceError(
                422,
                f'Para ligar "Pode agir", digite "{CONFIRMACAO_PODE_AGIR}" para confirmar. '
                "O provedor poderá agir em sistemas e as funções que agem das Fontes rodarão "
                "depois de Aprovar no chat.",
            )
    if provedor_escolhido is not None and provedor_escolhido.acts and not pode_agir:
        raise AssistantServiceError(
            422,
            f'O provedor "{provedor_escolhido.name}" age em sistemas. Ligue "Pode agir" neste agente '
            "ou escolha outro provedor.",
        )
    if anterior is not None:
        assistente = anterior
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
    assistente.can_act = pode_agir
    assistente.updated_at = agora
    db.flush()

    db.query(BaboonAssistantRole).filter(BaboonAssistantRole.assistant_id == assistente.id).delete()
    db.query(BaboonAssistantSource).filter(BaboonAssistantSource.assistant_id == assistente.id).delete()
    for role_id in papeis:
        db.add(BaboonAssistantRole(assistant_id=assistente.id, role_id=role_id))
    for source_id in fontes:
        db.add(BaboonAssistantSource(assistant_id=assistente.id, source_id=source_id))
    if maquinas is not None:
        db.query(BaboonAssistantDevice).filter(BaboonAssistantDevice.assistant_id == assistente.id).delete()
        for agent_id in maquinas:
            db.add(BaboonAssistantDevice(assistant_id=assistente.id, agent_id=agent_id))
    db.flush()
    maquinas_salvas = _maquinas_ligadas(db, assistente.id)

    registrar_auditoria(
        db, event=evento, outcome="changed", message="Agente salvo.", actor=actor,
        assistant_id=assistente.id,
        detail=(
            f"{nome}; perfis={papeis}; fontes={fontes}; provedor={provider_id or '-'}; "
            f"pasta={folder_id or '-'}; consultas={consultas or 'padrão'}; tempo={prazo or 'padrão'}; "
            f"maquinas={maquinas_salvas}"
        ),
    )
    if pode_agir != ja_age:
        registrar_auditoria(
            db, event="assistant.can_act", outcome="changed",
            message="Pode agir do agente alterado.", actor=actor, assistant_id=assistente.id,
            detail=f"{nome}; pode agir {'ligado com confirmação' if pode_agir else 'desligado'} (rascunho)",
        )
    db.commit()
    db.refresh(assistente)
    return assistente


def _exigir_pode_ligar_agir(db: Session, usuario: User) -> None:
    if not usuario_tem_permissao(usuario, db, RESOURCE, "act"):
        raise AssistantServiceError(403, 'Só quem tem a permissão "Agir" dos Agentes liga "Pode agir".')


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
    if published:
        if assistente.can_act:
            # Pôr no ar uma versão que age é ligar "Pode agir" para quem conversa.
            _exigir_pode_ligar_agir(db, actor)
        linha = db.get(BaboonAiProvider, assistente.provider_id) if assistente.provider_id else None
        if linha is not None and linha.acts and not assistente.can_act:
            raise AssistantServiceError(
                422, f'O provedor "{linha.name}" age em sistemas. Ligue "Pode agir" antes de publicar.'
            )
        if not _maquinas_de_ia_atuais(db, _maquinas_ligadas(db, assistente.id)):
            raise AssistantServiceError(
                422,
                "Escolha ao menos uma máquina de IA antes de publicar. "
                "Só entram Devices com Função IA ou RPA e IA.",
            )
    detalhe = assistente.name
    if published:
        versao, nova = _congelar_rascunho(db, actor, assistente)
        assistente.published_release_id = versao.id
        detalhe = f"{assistente.name}; versão {versao.version_number}" + ("" if nova else " (sem mudança)")
    # Despublicar guarda a versão: publicar de novo sem mudança a reaproveita.
    assistente.published = bool(published)
    assistente.updated_at = _utcnow()
    registrar_auditoria(
        db, event="assistant.publish" if published else "assistant.unpublish", outcome="changed",
        message="Publicação de agente alterada.", actor=actor, assistant_id=assistente.id,
        detail=detalhe,
    )
    db.commit()
    db.refresh(assistente)
    return assistente


def excluir_assistente(db: Session, actor: User, assistant_id: int) -> None:
    assistente = _obter_assistente(db, assistant_id)
    registrar_auditoria(
        db, event="assistant.delete", outcome="changed", message="Agente excluído.",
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
        .filter(
            BaboonAssistant.published.is_(True),
            BaboonAssistant.published_release_id.isnot(None),
            BaboonAssistantRole.role_id.in_(papeis),
        )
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
    if assistente and assistente.published and assistente.published_release_id:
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
    raise AssistantServiceError(404, "Agente não encontrado.")


def serializar_assistente_publico(
    db: Session,
    assistente: BaboonAssistant,
    mapa: dict[int, tuple[str, int | None]] | None = None,
) -> dict:
    """Sem ids de fontes, perfis ou provedor: só o que a pessoa precisa ver."""

    mapa = mapa_pastas(db) if mapa is None else mapa
    config = _config_publicada(db, assistente)
    responde_sozinha = _responde_sozinha(db, config)
    # A tela espera a pergunta por esse tempo (mais uma folga). Uma
    # fonte que responde sozinha tem o próprio prazo, fora dos limites.
    prazo = (
        sources.RESPONDER_TIMEOUT_SECONDS if responde_sozinha
        else _limites(db, config.max_tool_calls, config.answer_deadline_seconds).answer_deadline_seconds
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
        .filter(
            BaboonConversation.user_id == usuario.id,
            BaboonConversation.assistant_id == assistant_id,
            BaboonConversation.is_draft.is_(False),
        )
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
        "images": _imagens_da_mensagem(mensagem),
        "created_at": mensagem.created_at.isoformat() if mensagem.created_at else None,
    }


def _imagens_da_mensagem(mensagem: BaboonMessage) -> list[str]:
    """Só imagens embutidas (data:image png/jpeg/webp), conferidas de novo ao ler."""

    try:
        imagens = json.loads(mensagem.images_json) if mensagem.images_json else []
    except json.JSONDecodeError:
        return []
    if not isinstance(imagens, list):
        return []
    seguras = [provider_session.imagem_segura(i) for i in imagens[:MAX_IMAGENS_POR_MENSAGEM]]
    return [i for i in seguras if i]


def _acao_pendente(conversa: BaboonConversation) -> dict | None:
    pendente = conversa.pending_action
    if not isinstance(pendente, dict) or not conversa.pending_expires_at:
        return None
    return {
        "kind": "source" if pendente.get("tipo") == "fonte" else "provider",
        "description": str(pendente.get("descricao") or "")[:500] or "O agente quer agir.",
        "name": pendente.get("nome") if isinstance(pendente.get("nome"), str) else None,
        "expires_at": conversa.pending_expires_at.isoformat(),
        "can_approve": pendente.get("pode_aprovar", True) is not False,
    }


def obter_conversa(db: Session, usuario: User, conversation_id: int) -> dict:
    conversa = _conversa_da_pessoa(db, usuario, conversation_id)
    if conversa.is_draft:
        raise AssistantServiceError(404, "Conversa não encontrada.")
    autorizar_assistente(db, usuario, conversa.assistant_id)
    if conversa.pending_expires_at and conversa.pending_expires_at <= _utcnow():
        vencer_aprovacoes(db, conversation_id=conversa.id)
        db.refresh(conversa)
    mensagens = (
        db.query(BaboonMessage)
        .filter(BaboonMessage.conversation_id == conversa.id)
        .order_by(BaboonMessage.id)
        .all()
    )
    return {
        **serializar_conversa_resumo(conversa),
        "messages": [_serializar_mensagem(db, m) for m in mensagens],
        "pending_action": _acao_pendente(conversa),
    }


def excluir_conversa(db: Session, usuario: User, conversation_id: int) -> None:
    conversa = _conversa_da_pessoa(db, usuario, conversation_id)
    estado, pendente = conversa.provider_state, conversa.pending_action
    if estado:
        # Fecha a sessão no provedor (negando o que esperava).
        _cancelar_sessao(db, estado, pendente)
    registrar_auditoria(
        db, event="conversation.delete", outcome="changed", message="Conversa apagada pela pessoa.",
        actor=usuario, assistant_id=conversa.assistant_id,
    )
    db.delete(conversa)
    db.commit()


def renomear_conversa(db: Session, usuario: User, conversation_id: int, title: str) -> BaboonConversation:
    """Só a dona da conversa renomeia. Não mexe em updated_at: a ordem da
    lista e a limpeza por idade seguem a última pergunta."""

    conversa = _conversa_da_pessoa(db, usuario, conversation_id)
    if conversa.is_draft:
        raise AssistantServiceError(404, "Conversa não encontrada.")
    autorizar_assistente(db, usuario, conversa.assistant_id)
    titulo = _nome(title, "Nome da conversa", 120)
    conversa.title = titulo
    # O título não vai para a auditoria: pode ter dado pessoal.
    registrar_auditoria(
        db, event="conversation.rename", outcome="changed", message="Conversa renomeada pela pessoa.",
        actor=usuario, assistant_id=conversa.assistant_id,
    )
    db.commit()
    db.refresh(conversa)
    return conversa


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
        f"Fonte dos Agentes falhou durante uma pergunta ({codigo}).",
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
    is_draft: bool = False,
    imagens: list[str] | None = None,
) -> tuple[BaboonConversation, BaboonMessage]:
    # A resposta demorou e o banco ficou livre: confere de novo o que ainda existe.
    if db.get(BaboonAssistant, assistente.id, populate_existing=True) is None:
        raise AssistantServiceError(409, "O agente foi excluído enquanto respondia.")
    if conversa is not None:
        conversa = db.get(BaboonConversation, conversa.id, populate_existing=True)
        if conversa is None:
            raise AssistantServiceError(409, "Esta conversa foi apagada enquanto o agente respondia.")
    agora = _utcnow()
    if not conversa:
        conversa = BaboonConversation(
            assistant_id=assistente.id, user_id=usuario.id, is_draft=is_draft,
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
        images_json=json.dumps(imagens[:MAX_IMAGENS_POR_MENSAGEM]) if imagens else None,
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
    is_draft: bool = False,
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
        soltar_banco(db)
        try:
            saida = sources.responder(
                pronta.sha256, pergunta, historico, pronta.config, pronta.credencial,
                timeout=pronta.tempos["responder"], executor=pronta.executor,
            )
        except sources.SourceError as falha:
            codigo = falha.code
        except Exception as falha:  # proteção final
            codigo = "execucao"
            log_event(
                f"Fonte dos Agentes falhou no modo responder ({type(falha).__name__}).",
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

    conversa, mensagem = _salvar_resposta(
        db, usuario, assistente, conversa, pergunta, saida.texto.strip(), avisos, is_draft=is_draft
    )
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
    draft: bool = False,
) -> dict:
    """
    Responde uma pergunta usando só as Fontes deste assistente.

    Quem conversa usa a versão publicada. Com draft=True, quem edita
    o assistente testa o rascunho numa conversa separada.
    """

    if draft:
        assistente = _assistente_para_testar_rascunho(db, usuario, assistant_id)
        config = _config_do_rascunho(db, assistente)
    else:
        assistente = autorizar_assistente(db, usuario, assistant_id)
        config = _config_publicada(db, assistente)
    _exigir_maquinas(config)
    pergunta = _pergunta(question)
    _verificar_limite(db, usuario)

    if conversation_id:
        conversa = _conversa_da_pessoa(db, usuario, conversation_id)
        if conversa.assistant_id != assistente.id or bool(conversa.is_draft) != draft:
            raise AssistantServiceError(404, "Conversa não encontrada.")
    else:
        conversa = None

    fontes, prontas = _prontas_da_config(db, config)

    respondedora = next((p for p in prontas if p.capacidades and p.capacidades["responder"]), None)
    if respondedora:
        return _responder_pela_fonte(db, usuario, assistente, conversa, pergunta, respondedora, is_draft=draft)

    if conversa is not None:
        _exigir_sem_acao_pendente(db, conversa)

    provedor = _provedor_da_config(db, config)
    if not provedor:
        raise AssistantServiceError(409, "Este agente está sem provedor de IA. Avise a TI.")

    avisos: list[str] = []
    kit = _Ferramentas.montar(config, prontas, avisos)
    fontes_texto = ", ".join(str(f.id) for f in fontes) or "-"
    if provider_template.e_sessao(provedor.template):
        return _perguntar_na_sessao(
            db, usuario, assistente, conversa, config, provedor, kit, pergunta, avisos, fontes_texto, draft
        )
    ferramentas, executar, usadas = kit.specs, kit.executar_sem_agir, kit.usadas
    historico = _historico_da_conversa(db, conversa)
    limites = _limites(db, config.max_tool_calls, config.answer_deadline_seconds)
    # A chamada à IA sai da máquina de IA (Cheetah), não do Lion.
    transporte = ai_remote.criar_transporte(db, limites, config.ai_devices)
    soltar_banco(db)

    try:
        resposta = ai_provider.responder(
            template=provedor.template,
            api_key=provedor.api_key,
            model=provedor.model,
            base_url=provedor.base_url,
            instructions=config.instructions,
            history=historico,
            question=pergunta,
            tools=ferramentas,
            executar=executar,
            limites=limites,
            transport=transporte,
        )
    except ai_provider.ProviderError as erro:
        registrar_auditoria(
            db, event="chat.ask", outcome="error", message="Pergunta sem resposta do provedor.",
            actor=usuario, assistant_id=assistente.id,
            detail=f"modo=ferramentas; provedor={erro.code}; fontes={fontes_texto}; chamadas={len(usadas)}",
        )
        db.commit()
        raise AssistantServiceError(502, mensagem_do_provedor(erro, para_quem_configura=draft)) from erro

    texto = resposta.text
    if resposta.refused:
        texto = "O agente não pode responder a esta pergunta."
    elif resposta.truncated:
        avisos.append("A resposta foi cortada por ser longa demais.")
    conversa, mensagem = _salvar_resposta(db, usuario, assistente, conversa, pergunta, texto, avisos, is_draft=draft)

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
        db, event="chat.ask", outcome="allowed", message="Pergunta respondida pelo agente.",
        actor=usuario, assistant_id=assistente.id,
        # Sem o texto da pergunta (ver modo responder acima).
        detail=(
            f"modo=ferramentas; fontes={fontes_texto}; chamadas={resposta.tool_calls}"
            f" ({','.join(usadas) or '-'}); trechos={len(resposta.excerpts)}; citados={len(citados)}; "
            f"modelo={ai_provider.sem_valores_escondidos(resposta.model or '')}{'; recusada' if resposta.refused else ''}"
        )[:2000],
    )
    db.commit()
    db.refresh(mensagem)
    return {
        "conversation": serializar_conversa_resumo(conversa),
        "message": _serializar_mensagem(db, mensagem),
        "status": "answered",
        "pending_action": None,
    }


# ============================================================
# ASSISTENTES QUE AGEM (provedor de sessão, Aprovar/Negar)
# ============================================================


def _prontas_da_config(db: Session, config: _Config) -> tuple[list[BaboonSource], list[_FontePronta]]:
    # Só as Fontes desta versão do assistente, cada uma na versão fixada.
    pares = _fontes_da_config(db, config)
    # Um executor por pergunta: todas as chamadas dela ficam no mesmo
    # Device, entre as máquinas escolhidas nesta versão do assistente.
    executor = source_remote.ExecutorRemoto(db, permitidos=config.ai_devices)
    prontas = [_preparar_execucao(db, fonte, executor, version_id) for fonte, version_id in pares]
    return [fonte for fonte, _ in pares], prontas


@dataclass
class _Ferramentas:
    """As funções das Fontes como a IA as vê, e quais delas agem."""

    mapa: dict
    specs: list
    agem: set
    usadas: list
    avisos: list

    @classmethod
    def montar(cls, config: _Config, prontas: list[_FontePronta], avisos: list[str]) -> "_Ferramentas":
        usaveis = []
        for pronta in prontas:
            if pronta.erro:
                _avisar_falha_fonte(pronta.fonte, pronta.erro, avisos)
            else:
                usaveis.append(pronta)
        mapa = _nomes_das_ferramentas(usaveis)
        specs = [
            ai_provider.ToolSpec(
                name=nome,
                description=(
                    f"Fonte \"{pronta.fonte.name}\", função {funcao}. "
                    + next(t["description"] for t in pronta.capacidades["tools"] if t["name"] == funcao)
                ).strip()[:1100],
            )
            for nome, (pronta, funcao) in mapa.items()
        ]
        # "Age" vale se estava marcada na versão publicada OU está marcada hoje.
        na_versao = {
            item.get("source_id"): set(item.get("acting_tools") or [])
            for item in config.sources
            if isinstance(item, dict)
        }
        agem = {
            nome
            for nome, (pronta, funcao) in mapa.items()
            if funcao in na_versao.get(pronta.fonte.id, set()) or funcao in (pronta.fonte.acting_tools or [])
        }
        return cls(mapa=mapa, specs=specs, agem=agem, usadas=[], avisos=avisos)

    def precisa_aprovar(self, nome: str) -> bool:
        return nome in self.agem

    def executar(self, nome: str, texto: str) -> ai_provider.ToolOutcome:
        pronta, funcao = self.mapa[nome]
        self.usadas.append(nome)
        permitidas = [t["name"] for t in pronta.capacidades["tools"]]
        try:
            saida = sources.executar_ferramenta(
                pronta.sha256, funcao, permitidas, texto, pronta.config, pronta.credencial,
                timeout=pronta.tempos["ferramenta"], executor=pronta.executor,
            )
        except sources.SourceError as falha:
            _avisar_falha_fonte(pronta.fonte, falha.code, self.avisos)
            return ai_provider.ToolOutcome(error=f"A função falhou: {_mensagem_fonte(falha.code)}")
        except Exception as falha:  # proteção final
            _avisar_falha_fonte(pronta.fonte, "execucao", self.avisos)
            log_event(
                f"Ferramenta dos Agentes falhou ({type(falha).__name__}).",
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

    def executar_sem_agir(self, nome: str, texto: str) -> ai_provider.ToolOutcome:
        """Modo clássico: não há como aprovar, então função que age nunca roda."""

        if nome in self.agem:
            self.usadas.append(nome)
            return ai_provider.ToolOutcome(
                error="Esta função age em sistemas e só roda com aprovação, num provedor que age."
            )
        return self.executar(nome, texto)


_VINCULO = "vinculo"


def _vinculo(config: _Config, provedor: _ProvedorEmUso) -> dict:
    """A sessão vale só para este provedor nesta versão (ou no rascunho)."""

    return {"provider_id": provedor.linha.id, "release": config.release.id if config.release else "draft"}


def _estado_do_provedor(estado) -> dict | None:
    """O que o motor recebe: o estado sem o vínculo do Lion."""

    if not isinstance(estado, dict):
        return None
    limpo = {k: v for k, v in estado.items() if k != _VINCULO}
    return limpo or None


def _guardar_estado(conversa: BaboonConversation, estado, vinculo: dict) -> None:
    conversa.provider_state = {**estado, _VINCULO: vinculo} if isinstance(estado, dict) and estado else None


def _exigir_sem_acao_pendente(db: Session, conversa: BaboonConversation) -> None:
    if conversa.pending_expires_at and conversa.pending_expires_at <= _utcnow():
        vencer_aprovacoes(db, conversation_id=conversa.id)
        db.refresh(conversa)
    if isinstance(conversa.pending_action, dict):
        raise AssistantServiceError(409, "Há uma ação esperando sua decisão. Aprove ou negue antes de continuar.")


def _provedor_da_sessao(db: Session, estado) -> _ProvedorEmUso | None:
    """O provedor com que a sessão foi aberta (para negar e fechar)."""

    vinculo = estado.get(_VINCULO) if isinstance(estado, dict) else None
    if not isinstance(vinculo, dict):
        return None
    linha = db.get(BaboonAiProvider, vinculo.get("provider_id"))
    if not linha:
        return None
    release = vinculo.get("release")
    if isinstance(release, int):
        versao = db.get(BaboonAssistantRelease, release)
        if versao is not None:
            try:
                provedor = _provedor_da_config(db, _config_de(versao.snapshot or {}, versao))
            except AssistantServiceError:
                provedor = None
            if provedor is not None and provedor.linha.id == linha.id:
                return provedor
    return _provedor_com_chave(db, linha)


def _cancelar_sessao(db: Session, estado, pendente) -> None:
    """Nega o que esperava (se houver) e fecha a sessão. Nunca lança."""

    try:
        provedor = _provedor_da_sessao(db, estado)
        if provedor is None:
            return
    except Exception as falha:
        _registrar_falha_ao_fechar(falha)
        return
    _fechar_no_provedor(db, provedor, _estado_do_provedor(estado), pendente)


def _fechar_no_provedor(db: Session, provedor: _ProvedorEmUso, estado: dict | None, pendente: dict | None) -> None:
    """Fecha a sessão, negando antes o que esperava. Melhor esforço: nunca lança."""

    try:
        chave = provedor.api_key
        soltar_banco(db)
        if isinstance(pendente, dict):
            provider_session.cancelar(
                template=provedor.template, api_key=chave, base_url=provedor.base_url,
                estado=estado, aprovacao=pendente,
            )
        else:
            provider_session.encerrar(
                template=provedor.template, api_key=chave, base_url=provedor.base_url, estado=estado,
            )
    except Exception as falha:
        _registrar_falha_ao_fechar(falha)


def _registrar_falha_ao_fechar(falha: Exception) -> None:
    log_event(
        f"Não foi possível fechar a sessão do provedor ({type(falha).__name__}).",
        event="chat.session_close_failed", category="APPLICATION", component=_COMPONENT, status="error",
    )


def _texto_da_acao(pendente: dict) -> str:
    descricao = str(pendente.get("descricao") or "").strip()
    if not descricao and pendente.get("nome"):
        descricao = f"função {pendente.get('nome')}"
    return (descricao or "ação do agente")[:300]


def _concluir_rodada(
    db: Session,
    usuario: User,
    assistente: BaboonAssistant,
    conversa: BaboonConversation | None,
    config: _Config,
    provedor: _ProvedorEmUso,
    kit: _Ferramentas,
    texto_da_pessoa: str,
    rodada: "provider_session.Rodada",
    vinculo: dict,
    fontes_texto: str,
    draft: bool,
    negada: bool = False,
) -> dict:
    """Depois de uma volta do provedor: nega sozinho sem "Pode agir", espera a pessoa ou salva a resposta."""

    chave = provedor.api_key
    limites = _limites(db, config.max_tool_calls, config.answer_deadline_seconds)
    imagens: list[str] = []

    def juntar_imagens(volta) -> None:
        for imagem in list(volta.imagens or []) + ([volta.aprovacao.imagem] if volta.aprovacao else []):
            segura = provider_session.imagem_segura(imagem)
            if segura and segura not in imagens:
                imagens.append(segura)

    juntar_imagens(rodada)
    negacoes = 0
    while rodada.aprovacao is not None and not config.can_act:
        negacoes += 1
        if negacoes > MAX_NEGACOES_AUTOMATICAS:
            soltar_banco(db)
            provider_session.encerrar(
                template=provedor.template, api_key=chave, base_url=provedor.base_url, estado=rodada.estado,
            )
            raise provider_session.ProviderError("negacoes_demais")
        registrar_auditoria(
            db, event="chat.action", outcome="denied_auto",
            message="Pedido de agir negado: o agente está sem \"Pode agir\".",
            actor=usuario, assistant_id=assistente.id,
            detail=f"tipo={rodada.aprovacao.tipo}; nome={rodada.aprovacao.nome or '-'}",
        )
        negada = True
        # Grava a negação agora: ela vale mesmo se o provedor cair em seguida.
        soltar_banco(db)
        rodada = provider_session.decidir(
            template=provedor.template, api_key=chave, model=provedor.model, base_url=provedor.base_url,
            estado=rodada.estado, aprovacao=rodada.aprovacao.para_guardar(), aprovar=False,
            tools=kit.specs, executar=kit.executar, precisa_aprovar=kit.precisa_aprovar, limites=limites,
        )
        juntar_imagens(rodada)

    pendente = rodada.aprovacao
    texto = (rodada.text or "").strip()
    if not texto:
        if pendente is not None:
            texto = f"O agente quer agir e espera sua decisão: {_texto_da_acao(pendente.para_guardar())}"
        elif negada:
            texto = "A ação foi negada. O agente parou sem fazê-la."
        else:
            texto = "O agente terminou sem mandar texto."
    try:
        conversa, mensagem = _salvar_resposta(
            db, usuario, assistente, conversa, texto_da_pessoa, texto, kit.avisos, is_draft=draft,
            imagens=imagens[-MAX_IMAGENS_POR_MENSAGEM:],
        )
    except AssistantServiceError:
        # Não sobrou conversa para guardar a sessão: nega o pedido e fecha.
        _fechar_no_provedor(db, provedor, rodada.estado, pendente.para_guardar() if pendente else None)
        raise
    _guardar_estado(conversa, rodada.estado, vinculo)
    if pendente is not None:
        conversa.pending_action = pendente.para_guardar()
        conversa.pending_expires_at = _utcnow() + timedelta(
            minutes=provider_template.prazo_da_aprovacao_minutos(provedor.template)
        )
    else:
        conversa.pending_action = None
        conversa.pending_expires_at = None
    registrar_auditoria(
        db, event="chat.ask", outcome="allowed", message="Pergunta respondida pelo agente.",
        actor=usuario, assistant_id=assistente.id,
        detail=(
            f"ia=Lion (provedor de sessão); modo=sessao; fontes={fontes_texto}; chamadas={rodada.tool_calls}"
            f" ({','.join(kit.usadas) or '-'}); imagens={len(imagens)}; modelo={ai_provider.sem_valores_escondidos(rodada.model or provedor.model)}"
            f"{'; esperando aprovação' if pendente is not None else ''}"
        )[:2000],
    )
    db.commit()
    db.refresh(mensagem)
    db.refresh(conversa)
    return {
        "conversation": serializar_conversa_resumo(conversa),
        "message": _serializar_mensagem(db, mensagem),
        "status": "awaiting_approval" if pendente is not None else "answered",
        "pending_action": _acao_pendente(conversa),
    }


def _falha_na_sessao(
    db: Session, usuario: User, assistente: BaboonAssistant, conversa: BaboonConversation | None,
    erro: "ai_provider.ProviderError", fontes_texto: str, evento: str = "chat.ask", draft: bool = False,
) -> AssistantServiceError:
    db.rollback()
    if conversa is not None:
        linha = db.get(BaboonConversation, conversa.id, populate_existing=True)
        if linha is not None:
            linha.provider_state = None
            linha.pending_action = None
            linha.pending_expires_at = None
    registrar_auditoria(
        db, event=evento, outcome="error", message="Pergunta sem resposta do provedor.",
        actor=usuario, assistant_id=assistente.id, detail=f"ia=Lion (provedor de sessão); modo=sessao; provedor={erro.code}; fontes={fontes_texto}",
    )
    db.commit()
    if erro.code == "negacoes_demais":
        return AssistantServiceError(
            502,
            f"O provedor pediu para agir mais de {MAX_NEGACOES_AUTOMATICAS} vezes e o agente está sem "
            "\"Pode agir\". A sessão foi encerrada.",
        )
    return AssistantServiceError(502, mensagem_do_provedor(erro, para_quem_configura=draft))


def _perguntar_na_sessao(
    db: Session,
    usuario: User,
    assistente: BaboonAssistant,
    conversa: BaboonConversation | None,
    config: _Config,
    provedor: _ProvedorEmUso,
    kit: _Ferramentas,
    pergunta: str,
    avisos: list[str],
    fontes_texto: str,
    draft: bool,
) -> dict:
    vinculo = _vinculo(config, provedor)
    estado = None
    if conversa is not None and isinstance(conversa.provider_state, dict):
        # Versão, rascunho ou provedor mudou: começa uma sessão nova.
        if conversa.provider_state.get(_VINCULO) == vinculo:
            estado = _estado_do_provedor(conversa.provider_state)
    limites = _limites(db, config.max_tool_calls, config.answer_deadline_seconds)
    soltar_banco(db)
    try:
        rodada = provider_session.perguntar(
            template=provedor.template, api_key=provedor.api_key, model=provedor.model,
            base_url=provedor.base_url, instructions=config.instructions, question=pergunta,
            tools=kit.specs, executar=kit.executar, precisa_aprovar=kit.precisa_aprovar, estado=estado,
            limites=limites,
        )
        return _concluir_rodada(
            db, usuario, assistente, conversa, config, provedor, kit, pergunta, rodada, vinculo, fontes_texto, draft
        )
    except ai_provider.ProviderError as erro:
        raise _falha_na_sessao(db, usuario, assistente, conversa, erro, fontes_texto, draft=draft) from erro


def decidir_acao(
    db: Session, usuario: User, conversation_id: int, approve: bool, draft: bool | None = None
) -> dict:
    """
    Aprovar ou Negar a ação que a conversa espera. Só quem conversa, uma vez.

    draft: True só conversa de teste do rascunho; False só conversa normal; None qualquer.
    """

    conversa = _conversa_da_pessoa(db, usuario, conversation_id)
    if draft is not None and bool(conversa.is_draft) != draft:
        raise AssistantServiceError(404, "Conversa não encontrada.")
    if conversa.is_draft:
        assistente = _assistente_para_testar_rascunho(db, usuario, conversa.assistant_id)
        config = _config_do_rascunho(db, assistente)
    else:
        assistente = autorizar_assistente(db, usuario, conversa.assistant_id)
        config = _config_publicada(db, assistente)

    # Trava a linha: dois cliques (ou duas abas) não decidem duas vezes.
    conversa = (
        db.query(BaboonConversation).filter(BaboonConversation.id == conversa.id).with_for_update().one()
    )
    db.refresh(conversa)
    pendente = conversa.pending_action
    if not isinstance(pendente, dict) or not conversa.pending_expires_at:
        db.rollback()
        raise AssistantServiceError(409, "Não há ação esperando decisão nesta conversa.")
    if conversa.pending_expires_at <= _utcnow():
        db.rollback()
        raise AssistantServiceError(409, "A ação venceu sem resposta e foi negada.")
    if approve and pendente.get("pode_aprovar", True) is False:
        # Antes de gastar a decisão: Negar continua valendo.
        db.rollback()
        raise AssistantServiceError(409, PROVIDER_ERROR_MESSAGES["aprovacao_invalida"])
    pendente = dict(pendente)
    e_rascunho = bool(conversa.is_draft)
    estado = conversa.provider_state
    conversa.pending_action = None
    conversa.pending_expires_at = None
    db.commit()

    texto_da_pessoa = f"{'Aprovei' if approve else 'Neguei'} a ação: {_texto_da_acao(pendente)}"
    try:
        provedor = _provedor_da_config(db, config)
    except AssistantServiceError:
        provedor = None
    vinculo = _vinculo(config, provedor) if provedor else None
    ligado = isinstance(estado, dict) and vinculo is not None and estado.get(_VINCULO) == vinculo
    if not ligado or not config.can_act:
        # A versão mudou ou "Pode agir" foi desligado: nada é aprovado.
        _cancelar_sessao(db, estado, pendente)
        conversa = db.get(BaboonConversation, conversa.id)
        conversa.provider_state = None
        _, mensagem = _salvar_resposta(
            db, usuario, assistente, conversa, texto_da_pessoa,
            "O agente mudou enquanto a ação esperava. A ação foi negada e a sessão foi encerrada.",
            [], is_draft=bool(conversa.is_draft),
        )
        registrar_auditoria(
            db, event="chat.action", outcome="canceled", message="Ação negada: o agente mudou durante a espera.",
            actor=usuario, assistant_id=assistente.id,
            detail=f"tipo={pendente.get('tipo')}; nome={pendente.get('nome') or '-'}",
        )
        db.commit()
        db.refresh(mensagem)
        return {
            "conversation": serializar_conversa_resumo(conversa),
            "message": _serializar_mensagem(db, mensagem),
            "status": "answered",
            "pending_action": None,
        }

    fontes, prontas = _prontas_da_config(db, config)
    fontes_texto = ", ".join(str(f.id) for f in fontes) or "-"
    kit = _Ferramentas.montar(config, prontas, [])
    limites = _limites(db, config.max_tool_calls, config.answer_deadline_seconds)
    registrar_auditoria(
        db, event="chat.action", outcome="approved" if approve else "denied",
        message="Ação aprovada por quem conversa." if approve else "Ação negada por quem conversa.",
        actor=usuario, assistant_id=assistente.id,
        detail=f"tipo={pendente.get('tipo')}; nome={pendente.get('nome') or '-'}",
    )
    soltar_banco(db)
    try:
        rodada = provider_session.decidir(
            template=provedor.template, api_key=provedor.api_key, model=provedor.model,
            base_url=provedor.base_url, estado=_estado_do_provedor(estado), aprovacao=pendente, aprovar=approve,
            tools=kit.specs, executar=kit.executar, precisa_aprovar=kit.precisa_aprovar,
            limites=limites,
        )
        return _concluir_rodada(
            db, usuario, assistente, conversa, config, provedor, kit, texto_da_pessoa, rodada, vinculo,
            fontes_texto, bool(conversa.is_draft), negada=not approve,
        )
    except ai_provider.ProviderError as erro:
        raise _falha_na_sessao(
            db, usuario, assistente, conversa, erro, fontes_texto, evento="chat.action", draft=e_rascunho,
        ) from erro


def vencer_aprovacoes(db: Session, conversation_id: int | None = None) -> int:
    """
    Nega as ações que passaram do prazo e fecha as sessões. Roda no
    monitor e também quando alguém abre a conversa. Nunca lança.
    """

    consulta = db.query(BaboonConversation.id).filter(
        BaboonConversation.pending_expires_at.isnot(None), BaboonConversation.pending_expires_at <= _utcnow()
    )
    if conversation_id is not None:
        consulta = consulta.filter(BaboonConversation.id == conversation_id)
    vencidas = 0
    for (ident,) in consulta.all():
        try:
            conversa = (
                db.query(BaboonConversation).filter(BaboonConversation.id == ident).with_for_update().one_or_none()
            )
            if conversa is None:
                db.rollback()
                continue
            db.refresh(conversa)
            pendente = conversa.pending_action
            if not conversa.pending_expires_at or conversa.pending_expires_at > _utcnow():
                db.rollback()
                continue
            estado = conversa.provider_state
            conversa.pending_action = None
            conversa.pending_expires_at = None
            conversa.provider_state = None
            conversa.updated_at = _utcnow()
            db.add(BaboonMessage(
                conversation_id=conversa.id, role="assistant",
                content="A ação venceu sem resposta e foi negada. A sessão com o provedor foi encerrada.",
                created_at=_utcnow(),
            ))
            dona = db.get(User, conversa.user_id)
            registrar_auditoria(
                db, event="chat.action", outcome="expired", message="Ação venceu sem resposta e foi negada.",
                actor=dona, assistant_id=conversa.assistant_id,
                detail=(
                    f"tipo={pendente.get('tipo')}; nome={pendente.get('nome') or '-'}"
                    if isinstance(pendente, dict) else "sem pedido"
                ),
            )
            db.commit()
        except Exception as falha:  # o monitor continua com as outras
            db.rollback()
            log_event(
                f"Não foi possível vencer uma ação dos Agentes ({type(falha).__name__}).",
                event="chat.action_expire_failed", category="APPLICATION", component=_COMPONENT, status="error",
            )
            continue
        vencidas += 1
        _cancelar_sessao(db, estado, pendente)
    return vencidas


def baixar_referencia(db: Session, usuario: User, reference_id: int) -> tuple[str, bytes]:
    """
    Baixa um arquivo citado. Só a dona da conversa, só com acesso
    atual ao assistente, e só referências devolvidas nessa conversa.
    """

    referencia = db.get(BaboonMessageReference, reference_id)
    if not referencia:
        raise AssistantServiceError(404, "Arquivo não encontrado.")
    conversa = _conversa_da_pessoa(db, usuario, referencia.conversation_id)
    if conversa.is_draft:
        assistente = _assistente_para_testar_rascunho(db, usuario, conversa.assistant_id)
        config = _config_do_rascunho(db, assistente)
    else:
        assistente = autorizar_assistente(db, usuario, conversa.assistant_id)
        config = _config_publicada(db, assistente)
    _exigir_maquinas(config)

    ligada = next((item for item in config.sources if item.get("source_id") == referencia.source_id), None)
    if not ligada:
        raise AssistantServiceError(404, "Arquivo não encontrado.")

    fonte = _obter_fonte(db, referencia.source_id)
    executor = source_remote.ExecutorRemoto(db, permitidos=config.ai_devices)
    pronta = _preparar_execucao(db, fonte, executor, ligada.get("version_id"))
    try:
        if pronta.erro:
            raise sources.SourceError(pronta.erro)
        if not pronta.capacidades["baixar"]:
            raise sources.SourceError("sem_baixar")
        soltar_banco(db)
        nome, conteudo = sources.baixar(
            pronta.sha256, referencia.reference, pronta.config, pronta.credencial,
            timeout=pronta.tempos["baixar"], executor=pronta.executor,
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


# ============================================================
# RASCUNHO E VERSÕES PUBLICADAS
# ============================================================
#
# Editar um assistente muda só o rascunho. Publicar congela uma cópia
# numerada (v1, v2...) com instruções, limites, "pode agir", o molde,
# modelo e endereço do provedor e a versão exata de cada Fonte. Quem
# conversa usa essa cópia: um ZIP novo de Fonte ou uma mudança no
# molde só valem depois de publicar de novo. A chave de API e os
# perfis valem na hora (a chave nunca entra na cópia).

SNAPSHOT_FORMAT = 1


def _normalizar(valor):
    """Mesma forma do que volta do banco (JSON), para comparar cópias."""

    return json.loads(json.dumps(valor, ensure_ascii=False, sort_keys=True))


def _snapshot_do_rascunho(db: Session, assistente: BaboonAssistant) -> dict:
    """Mesma forma da migração e1a7c3f9b254 (versão 1 dos já publicados)."""

    provedor = None
    linha = db.get(BaboonAiProvider, assistente.provider_id) if assistente.provider_id else None
    if linha:
        provedor = {
            "id": linha.id,
            "name": linha.name,
            "kind": linha.kind,
            "model": linha.model,
            "base_url": linha.base_url,
            "template": copy.deepcopy(linha.template),
            "key_in_url": bool(linha.key_in_url),
            "acts": bool(linha.acts),
        }
    itens = []
    for source_id in sorted(_ids_ligados(db, BaboonAssistantSource, BaboonAssistantSource.source_id, assistente.id)):
        fonte = db.get(BaboonSource, source_id)
        versao = _versao_atual(db, source_id)
        itens.append(
            {
                "source_id": source_id,
                "version_id": versao.id if versao else None,
                "acting_tools": list((fonte.acting_tools if fonte else None) or []),
            }
        )
    return _normalizar(
        {
            "format": SNAPSHOT_FORMAT,
            "instructions": assistente.instructions or "",
            "max_tool_calls": assistente.max_tool_calls,
            "answer_deadline_seconds": assistente.answer_deadline_seconds,
            "can_act": bool(assistente.can_act),
            "provider": provedor,
            "sources": itens,
            "ai_devices": _maquinas_ligadas(db, assistente.id),
        }
    )


def _mesma_copia(salva: dict | None, rascunho: dict) -> bool:
    """Versão de antes da escolha de máquinas não tem "ai_devices": vale []."""

    salva = _normalizar(salva or {})
    salva.setdefault("ai_devices", [])
    return salva == rascunho


@dataclass
class _Config:
    """O que uma pergunta usa: o rascunho ou uma versão publicada."""

    instructions: str
    max_tool_calls: int | None
    answer_deadline_seconds: int | None
    can_act: bool
    provider: dict | None
    sources: list[dict]
    # None = rascunho.
    release: BaboonAssistantRelease | None = None
    # Máquinas de IA escolhidas (agent_id). Vazio: o assistente não roda.
    ai_devices: list[str] = field(default_factory=list)


def _config_de(snapshot: dict, release: BaboonAssistantRelease | None) -> _Config:
    return _Config(
        instructions=snapshot.get("instructions") or "",
        max_tool_calls=snapshot.get("max_tool_calls"),
        answer_deadline_seconds=snapshot.get("answer_deadline_seconds"),
        can_act=bool(snapshot.get("can_act")),
        provider=snapshot.get("provider"),
        sources=list(snapshot.get("sources") or []),
        release=release,
        ai_devices=[str(i) for i in snapshot.get("ai_devices") or []],
    )


def _config_do_rascunho(db: Session, assistente: BaboonAssistant) -> _Config:
    return _config_de(_snapshot_do_rascunho(db, assistente), None)


def _config_publicada(db: Session, assistente: BaboonAssistant) -> _Config:
    versao = db.get(BaboonAssistantRelease, assistente.published_release_id) if assistente.published_release_id else None
    if not versao or versao.assistant_id != assistente.id:
        raise AssistantServiceError(404, "Agente não encontrado.")
    return _config_de(versao.snapshot or {}, versao)


def _fontes_da_config(db: Session, config: _Config) -> list[tuple[BaboonSource, int | None]]:
    """(fonte, versão fixada), na ordem do id. Fonte excluída fica de fora."""

    pares = []
    for item in sorted(config.sources, key=lambda i: i.get("source_id") or 0):
        fonte = db.get(BaboonSource, item.get("source_id"))
        if fonte:
            pares.append((fonte, item.get("version_id")))
    return pares


def _responde_sozinha(db: Session, config: _Config) -> bool:
    for fonte, version_id in _fontes_da_config(db, config):
        versao = db.get(BaboonSourceVersion, version_id) if version_id else None
        capacidades = _capacidades(versao) if versao and versao.source_id == fonte.id else None
        if capacidades and capacidades["responder"]:
            return True
    return False


@dataclass
class _ProvedorEmUso:
    """O que vai no pedido, já com as Variáveis globais trocadas."""

    linha: BaboonAiProvider
    template: dict
    model: str
    base_url: str
    api_key: str | None = field(default=None, repr=False)


def _origem(endereco: str | None) -> tuple[str, str]:
    partes = urlsplit(endereco or "")
    return (partes.scheme.lower(), partes.netloc.lower())


def _texto_da_origem(endereco: str) -> str:
    return "://".join(_origem(endereco))


class _ServidorMudou(AssistantServiceError):
    pass


def _resolver_provedor(db: Session, linha: BaboonAiProvider, copia: dict | None = None) -> _ProvedorEmUso:
    """
    Único lugar que lê modelo, endereço e molde para usar (do provedor
    ou da cópia de uma versão). Lê as Variáveis globais de hoje.

    Com variável no endereço, quem edita a variável não precisa poder
    mexer no provedor. Por isso o servidor precisa ser o mesmo de quando
    o provedor foi salvo: senão a chave iria para onde ninguém confirmou.
    """

    endereco_da_linha = _endereco(_trocar_variaveis(db, linha.base_url, "Endereço base"))
    if provider_values.usa_variavel(linha.base_url) and linha.confirmed_origin != _texto_da_origem(endereco_da_linha):
        raise _ServidorMudou(
            409,
            "O endereço deste provedor vem de uma variável global que agora aponta para outro servidor. "
            "Se estiver certo, abra o provedor e salve de novo para confirmar.",
        )
    dados = copia or {
        "model": linha.model, "base_url": linha.base_url, "template": linha.template,
        "key_in_url": linha.key_in_url,
    }
    endereco = _endereco(_trocar_variaveis(db, dados.get("base_url"), "Endereço base"))
    if _origem(endereco) != _origem(endereco_da_linha):
        raise _ServidorMudou(
            409,
            "O endereço do provedor de IA mudou depois da publicação. "
            "Avise a TI para publicar o agente de novo.",
        )
    template = _trocar_variaveis(db, dados.get("template"), "Molde")
    if copia or template is not dados.get("template"):
        _molde_conferido(template, chave_no_endereco=bool(dados.get("key_in_url")) and bool(linha.key_in_url))
    modelo = dados.get("model")
    if provider_values.usa_variavel(modelo):
        modelo = _modelo(_trocar_variaveis(db, modelo, "Modelo"), None)
    return _ProvedorEmUso(linha=linha, template=template, model=modelo, base_url=endereco)


def _provedor_com_chave(db: Session, linha: BaboonAiProvider, copia: dict | None = None) -> _ProvedorEmUso:
    usado = _resolver_provedor(db, linha, copia)
    usado.api_key = _chave_do_provedor(linha)
    return usado


def _provedor_da_config(db: Session, config: _Config) -> _ProvedorEmUso | None:
    """
    Molde, modelo e endereço vêm da versão (com as Variáveis globais de
    hoje, se usarem); a chave vem do provedor de hoje. Se o endereço do provedor mudou de servidor, ou se a chave no
    endereço foi desligada, nenhum pedido sai: a chave nunca vai para
    um servidor que não é o de agora. É preciso publicar de novo.
    """

    copia = config.provider
    if not copia:
        return None
    linha = db.get(BaboonAiProvider, copia.get("id"))
    if not linha:
        raise AssistantServiceError(
            409, "O provedor de IA desta versão do agente foi excluído. Avise a TI para publicar de novo."
        )
    try:
        return _provedor_com_chave(db, linha, copia)
    except AssistantServiceError as erro:
        # Quem testa o rascunho configura: vê o nome da variável ou da
        # credencial. Quem só conversa recebe um aviso sem esses nomes.
        if config.release is None or erro.status_code == 503:
            raise
        texto = (
            "O endereço do provedor de IA mudou depois da publicação. "
            "Avise a TI para conferir o provedor e publicar o agente de novo."
            if isinstance(erro, _ServidorMudou)
            else "A configuração do provedor de IA deste agente precisa de ajuste. "
            "Avise a TI para conferir o provedor e publicar o agente de novo."
        )
        raise AssistantServiceError(409, texto) from erro


def _versoes_no_ar(db: Session) -> list[tuple[BaboonAssistant, dict]]:
    """Assistentes publicados e a cópia que quem conversa usa agora."""

    pares = []
    publicados = (
        db.query(BaboonAssistant)
        .filter(BaboonAssistant.published.is_(True), BaboonAssistant.published_release_id.isnot(None))
        .all()
    )
    for assistente in publicados:
        versao = db.get(BaboonAssistantRelease, assistente.published_release_id)
        if versao:
            pares.append((assistente, versao.snapshot or {}))
    return pares


def _congelar_rascunho(db: Session, actor: User, assistente: BaboonAssistant) -> tuple[BaboonAssistantRelease, bool]:
    """Nova versão numerada; se nada mudou desde a atual, reaproveita a atual."""

    copia = _snapshot_do_rascunho(db, assistente)
    atual = db.get(BaboonAssistantRelease, assistente.published_release_id) if assistente.published_release_id else None
    if atual and atual.assistant_id == assistente.id and _mesma_copia(atual.snapshot, copia):
        return atual, False
    ultimo = (
        db.query(func.max(BaboonAssistantRelease.version_number))
        .filter(BaboonAssistantRelease.assistant_id == assistente.id)
        .scalar()
    )
    versao = BaboonAssistantRelease(
        assistant_id=assistente.id,
        version_number=(ultimo or 0) + 1,
        snapshot=copia,
        published_by_user_id=actor.id,
        published_at=_utcnow(),
    )
    db.add(versao)
    db.flush()
    return versao, True


def _assistente_para_testar_rascunho(db: Session, usuario: User, assistant_id: int) -> BaboonAssistant:
    """Só quem edita o assistente testa o rascunho."""

    if not (usuario_tem_permissao(usuario, db, RESOURCE, "create") or pode_gerenciar(db, usuario)):
        raise AssistantServiceError(403, "Permissão insuficiente")
    assistente = _obter_assistente(db, assistant_id)
    _exigir_edicao(db, usuario, assistente)
    return assistente


def listar_versoes_do_assistente(db: Session, usuario: User, assistant_id: int) -> list[dict]:
    assistente = _assistente_para_testar_rascunho(db, usuario, assistant_id)
    versoes = (
        db.query(BaboonAssistantRelease)
        .filter(BaboonAssistantRelease.assistant_id == assistente.id)
        .order_by(BaboonAssistantRelease.version_number.desc())
        .all()
    )
    nomes = {}
    for versao in versoes:
        if versao.published_by_user_id and versao.published_by_user_id not in nomes:
            pessoa = db.get(User, versao.published_by_user_id)
            nomes[versao.published_by_user_id] = pessoa.username if pessoa else None
    itens = []
    for versao in versoes:
        copia = versao.snapshot or {}
        provedor = copia.get("provider") or {}
        itens.append(
            {
                "id": versao.id,
                "version_number": versao.version_number,
                "published_at": versao.published_at.isoformat() if versao.published_at else None,
                "published_by_username": nomes.get(versao.published_by_user_id),
                "live": bool(assistente.published) and assistente.published_release_id == versao.id,
                "provider_name": provedor.get("name"),
                "model": provedor.get("model"),
                "instructions": copia.get("instructions") or "",
            }
        )
    return itens


def voltar_para_versao(db: Session, actor: User, assistant_id: int, release_id: int) -> BaboonAssistant:
    """
    Quem conversa passa a usar uma versão anterior. O rascunho não muda.
    Recusa se o provedor, a Fonte ou a versão da Fonte daquela cópia
    já foram excluídos.
    """

    if not pode_gerenciar(db, actor):
        raise AssistantServiceError(403, "Só quem gerencia os agentes publica versões.")
    assistente = _obter_assistente(db, assistant_id)
    versao = db.get(BaboonAssistantRelease, release_id)
    if not versao or versao.assistant_id != assistente.id:
        raise AssistantServiceError(404, "Versão não encontrada.")
    copia = versao.snapshot or {}
    provedor = copia.get("provider")
    linha = db.get(BaboonAiProvider, provedor.get("id")) if provedor else None
    if provedor and not linha:
        raise AssistantServiceError(409, "O provedor de IA desta versão foi excluído. Não dá para voltar para ela.")
    if copia.get("can_act"):
        _exigir_pode_ligar_agir(db, actor)
    elif linha is not None and linha.acts:
        raise AssistantServiceError(
            409,
            f'O provedor "{linha.name}" agora age em sistemas e esta versão está sem "Pode agir". '
            "Não dá para voltar para ela.",
        )
    for item in copia.get("sources") or []:
        fonte = db.get(BaboonSource, item.get("source_id"))
        fixada = db.get(BaboonSourceVersion, item.get("version_id")) if item.get("version_id") else None
        if not fonte or not fixada or fixada.source_id != fonte.id:
            raise AssistantServiceError(
                409, "Uma fonte (ou a versão dela) usada nesta versão foi excluída. Não dá para voltar para ela."
            )
    if not _maquinas_de_ia_atuais(db, [str(i) for i in copia.get("ai_devices") or []]):
        raise AssistantServiceError(
            409,
            "Esta versão não tem máquina de IA que ainda seja de IA. Não dá para voltar para ela: "
            "escolha as máquinas no agente e publique.",
        )
    assistente.published_release_id = versao.id
    assistente.published = True
    assistente.updated_at = _utcnow()
    registrar_auditoria(
        db, event="assistant.restore", outcome="changed", message="Agente voltou para uma versão anterior.",
        actor=actor, assistant_id=assistente.id, detail=f"{assistente.name}; versão {versao.version_number}",
    )
    db.commit()
    db.refresh(assistente)
    return assistente
