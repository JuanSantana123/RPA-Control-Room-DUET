"""
Orçamento de IA: limite de tokens ou de dinheiro por dia ou por mês,
para um agente, uma pasta (com as subpastas) ou a empresa toda.

Regras:
- sem orçamento cadastrado, nada muda;
- a conferência é uma só, antes de cada pergunta: a pergunta que já
  começou termina, e perguntas ao mesmo tempo podem passar um pouco do
  limite. Não é um teto exato;
- dinheiro soma só as chamadas com custo na mesma moeda. Modelo sem
  preço não entra na conta: para ele, só o limite em tokens vale;
- a pasta vale pela pasta de hoje do agente: ao mudar de pasta, o
  agente leva junto o que já gastou no período;
- a empresa soma tudo, até teste de conexão e vetores.
"""

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from core.timezone import get_control_room_timezone
from models import (
    AI_BUDGET_ACTIONS, AI_BUDGET_PERIODS, AI_BUDGET_SCOPES, AI_BUDGET_UNITS, BaboonAiBudget, BaboonAiUsage,
    BaboonAssistant, BaboonAssistantFolder, User,
)

MAX_LIMITE = Decimal(10**12)
_MOEDA = re.compile(r"^[A-Z]{3}$")


def _erro(status: int, mensagem: str):
    from baboon.assistants_service import AssistantServiceError

    return AssistantServiceError(status, mensagem)


def inicio_do_periodo(period: str, agora: datetime | None = None) -> datetime:
    """Começo do dia ou do mês no fuso do Control Room, em UTC sem fuso."""

    agora = (agora or datetime.utcnow()).replace(tzinfo=timezone.utc)
    local = agora.astimezone(get_control_room_timezone()).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "month":
        local = local.replace(day=1)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def _pasta_e_subpastas(pais: dict[int, int | None], folder_id: int) -> set[int]:
    achadas = {folder_id}
    novas = True
    while novas:
        novas = {pasta for pasta, pai in pais.items() if pai in achadas and pasta not in achadas}
        achadas |= novas
    return achadas


def _pais(db: Session) -> dict[int, int | None]:
    return dict(db.query(BaboonAssistantFolder.id, BaboonAssistantFolder.parent_id).all())


def _gasto(db: Session, orcamento: BaboonAiBudget, pais: dict, agora: datetime | None) -> tuple[Decimal, int]:
    """O que já foi gasto no período e quantas chamadas ficaram fora da conta."""

    if orcamento.unit == "money":
        conta = and_(BaboonAiUsage.cost.isnot(None), BaboonAiUsage.currency == orcamento.currency)
        valor = BaboonAiUsage.cost
    else:
        conta = or_(BaboonAiUsage.input_tokens.isnot(None), BaboonAiUsage.output_tokens.isnot(None))
        valor = func.coalesce(BaboonAiUsage.input_tokens, 0) + func.coalesce(BaboonAiUsage.output_tokens, 0)
    consulta = db.query(
        func.sum(valor).filter(conta), func.count(BaboonAiUsage.id), func.count(BaboonAiUsage.id).filter(conta),
    ).filter(BaboonAiUsage.created_at >= inicio_do_periodo(orcamento.period, agora))
    if orcamento.scope == "agent":
        consulta = consulta.filter(BaboonAiUsage.assistant_id == orcamento.assistant_id)
    elif orcamento.scope == "folder":
        pastas = _pasta_e_subpastas(pais, orcamento.folder_id)
        consulta = consulta.filter(BaboonAiUsage.assistant_id.in_(
            db.query(BaboonAssistant.id).filter(BaboonAssistant.folder_id.in_(pastas))
        ))
    soma, todas, contadas = consulta.one()
    return Decimal(str(soma or 0)), todas - contadas


def _que_valem_para(db: Session, assistente: BaboonAssistant, pais: dict) -> list[BaboonAiBudget]:
    acima: list[int] = []
    atual = assistente.folder_id
    while atual is not None and atual not in acima:
        acima.append(atual)
        atual = pais.get(atual)
    return (
        db.query(BaboonAiBudget)
        .filter(or_(
            BaboonAiBudget.scope == "global",
            and_(BaboonAiBudget.scope == "agent", BaboonAiBudget.assistant_id == assistente.id),
            and_(BaboonAiBudget.scope == "folder", BaboonAiBudget.folder_id.in_(acima)),
        ))
        .order_by(BaboonAiBudget.id)
        .all()
    )


def _aviso(scope: str) -> str:
    if scope == "agent":
        return "O orçamento de IA deste agente chegou ao limite."
    if scope == "folder":
        return "O orçamento de IA da pasta deste agente chegou ao limite."
    return "O orçamento de IA da empresa chegou ao limite."


def _bloqueio(scope: str) -> str:
    if scope == "agent":
        return "O orçamento de IA deste agente chegou ao limite. Avise quem cuida dos agentes."
    if scope == "folder":
        return "O orçamento de IA da pasta deste agente chegou ao limite. Avise quem cuida dos agentes."
    return "O orçamento de IA da empresa chegou ao limite. Avise quem cuida dos agentes."


def conferir(db: Session, actor: User, assistente: BaboonAssistant) -> list[str]:
    """
    Avisos para esta pergunta, ou erro se um orçamento que bloqueia
    chegou ao limite. Quem pergunta não vê os valores.
    """

    from baboon.assistants_service import registrar_auditoria

    pais = _pais(db)
    avisos: list[str] = []
    for orcamento in _que_valem_para(db, assistente, pais):
        gasto, _ = _gasto(db, orcamento, pais, None)
        if gasto < orcamento.limit_value:
            continue
        if orcamento.action == "block":
            mensagem = _bloqueio(orcamento.scope)
            registrar_auditoria(
                db, event="ai_budget.block", outcome="denied", message="Pergunta parada pelo orçamento de IA.",
                actor=actor, assistant_id=assistente.id, detail=f"orcamento={orcamento.id}; escopo={orcamento.scope}",
            )
            db.commit()
            raise _erro(409, mensagem)
        aviso = _aviso(orcamento.scope)
        if aviso not in avisos:
            avisos.append(aviso)
    return avisos


# ============================================================
# CADASTRO
# ============================================================

def _limite(unit: str, bruto) -> Decimal:
    try:
        valor = Decimal(str(bruto).strip().replace(",", "."))
    except InvalidOperation:
        raise _erro(422, "Limite: informe um número.") from None
    if not valor.is_finite() or valor <= 0 or valor > MAX_LIMITE:
        raise _erro(422, "Limite: use um valor maior que 0 e até 1000000000000.")
    if unit == "tokens" and valor != valor.to_integral_value():
        raise _erro(422, "Limite em tokens: use um número inteiro.")
    if valor != valor.quantize(Decimal("0.000001")):
        raise _erro(422, "Limite: use até 6 casas decimais.")
    return valor


def _obter(db: Session, budget_id: int) -> BaboonAiBudget:
    orcamento = db.get(BaboonAiBudget, budget_id)
    if orcamento is None:
        raise _erro(404, "Orçamento não encontrado.")
    return orcamento


def _detalhe(orcamento: BaboonAiBudget) -> str:
    return (
        f"orcamento={orcamento.id}; escopo={orcamento.scope}; agente={orcamento.assistant_id or '-'}; "
        f"pasta={orcamento.folder_id or '-'}; periodo={orcamento.period}; unidade={orcamento.unit}; "
        f"moeda={orcamento.currency or '-'}; limite={orcamento.limit_value}; acao={orcamento.action}"
    )


def salvar(
    db: Session, actor: User, *, budget_id: int | None, scope: str, assistant_id: int | None = None,
    folder_id: int | None = None, period: str, unit: str, currency: str | None = None, limit_value, action: str,
) -> BaboonAiBudget:
    from baboon.assistants_service import registrar_auditoria

    if (
        scope not in AI_BUDGET_SCOPES or period not in AI_BUDGET_PERIODS
        or unit not in AI_BUDGET_UNITS or action not in AI_BUDGET_ACTIONS
    ):
        raise _erro(422, "Orçamento inválido: confira onde vale, o período, a unidade e o que fazer no limite.")
    # O que não vale para a escolha feita fica vazio.
    assistant_id = assistant_id if scope == "agent" else None
    folder_id = folder_id if scope == "folder" else None
    if scope == "agent" and (assistant_id is None or db.get(BaboonAssistant, assistant_id) is None):
        raise _erro(422, "Escolha o agente do orçamento.")
    if scope == "folder" and (folder_id is None or db.get(BaboonAssistantFolder, folder_id) is None):
        raise _erro(422, "Escolha a pasta do orçamento.")
    moeda = None
    if unit == "money":
        moeda = str(currency or "").strip().upper()
        if not _MOEDA.match(moeda):
            raise _erro(422, "Moeda: use o código de 3 letras, como BRL ou USD.")
    limite = _limite(unit, limit_value)

    orcamento = _obter(db, budget_id) if budget_id is not None else BaboonAiBudget()
    repetido = db.query(BaboonAiBudget.id).filter(
        BaboonAiBudget.scope == scope, BaboonAiBudget.assistant_id.is_not_distinct_from(assistant_id),
        BaboonAiBudget.folder_id.is_not_distinct_from(folder_id), BaboonAiBudget.period == period,
        BaboonAiBudget.unit == unit, BaboonAiBudget.currency.is_not_distinct_from(moeda),
        BaboonAiBudget.action == action,
    )
    if budget_id is not None:
        repetido = repetido.filter(BaboonAiBudget.id != budget_id)
    if repetido.first():
        raise _erro(409, "Já existe um orçamento igual a este. Edite o que existe.")

    orcamento.scope, orcamento.assistant_id, orcamento.folder_id = scope, assistant_id, folder_id
    orcamento.period, orcamento.unit, orcamento.currency = period, unit, moeda
    orcamento.limit_value, orcamento.action = limite, action
    orcamento.updated_at = datetime.utcnow()
    db.add(orcamento)
    db.flush()
    novo = budget_id is None
    registrar_auditoria(
        db, event="ai_budget.create" if novo else "ai_budget.update", outcome="changed",
        message="Orçamento de IA criado." if novo else "Orçamento de IA alterado.",
        actor=actor, assistant_id=assistant_id, detail=_detalhe(orcamento),
    )
    db.commit()
    db.refresh(orcamento)
    return orcamento


def excluir(db: Session, actor: User, budget_id: int) -> None:
    from baboon.assistants_service import registrar_auditoria

    orcamento = _obter(db, budget_id)
    registrar_auditoria(
        db, event="ai_budget.delete", outcome="changed", message="Orçamento de IA excluído.",
        actor=actor, assistant_id=orcamento.assistant_id, detail=_detalhe(orcamento),
    )
    db.delete(orcamento)
    db.commit()


def listar(db: Session) -> list[dict]:
    """Todos os orçamentos, com o que já foi gasto no período de agora."""

    from baboon.assistants_service import caminho_da_pasta, mapa_pastas

    mapa = mapa_pastas(db)
    pais = {pasta: pai for pasta, (_, pai) in mapa.items()}
    linhas = (
        db.query(BaboonAiBudget, BaboonAssistant.name)
        .outerjoin(BaboonAssistant, BaboonAssistant.id == BaboonAiBudget.assistant_id)
        .order_by(BaboonAiBudget.id)
        .all()
    )
    itens = []
    for orcamento, agente in linhas:
        gasto, fora = _gasto(db, orcamento, pais, None)
        alvo = agente if orcamento.scope == "agent" else None
        if orcamento.scope == "folder":
            alvo = " / ".join(caminho_da_pasta(mapa, orcamento.folder_id)) or None
        itens.append({
            "id": orcamento.id, "scope": orcamento.scope, "assistant_id": orcamento.assistant_id,
            "folder_id": orcamento.folder_id, "target_name": alvo, "period": orcamento.period,
            "unit": orcamento.unit, "currency": orcamento.currency, "limit_value": orcamento.limit_value,
            "action": orcamento.action, "spent": gasto, "uncounted_calls": fora,
            "reached": gasto >= orcamento.limit_value,
        })
    return itens


def alvos(db: Session) -> dict:
    """Agentes e pastas para escolher no cadastro: só número e nome."""

    from baboon.assistants_service import caminho_da_pasta, mapa_pastas

    mapa = mapa_pastas(db)
    pastas = [{"id": pasta, "name": " / ".join(caminho_da_pasta(mapa, pasta))} for pasta in mapa]
    agentes = db.query(BaboonAssistant.id, BaboonAssistant.name).order_by(func.lower(BaboonAssistant.name)).all()
    return {
        "agents": [{"id": numero, "name": nome} for numero, nome in agentes],
        "folders": sorted(pastas, key=lambda p: p["name"].lower()),
    }
