"""Preços dos modelos de IA e custo de cada chamada.

Preço por milhão de tokens, por provedor e modelo. Editar cria uma
versão nova: o custo é calculado e gravado na hora da chamada, então
mudar o preço nunca altera o custo já gravado.

Custo vazio (None), nunca 0, quando falta o preço de alguma parte que
foi usada ou quando os números da chamada são desconhecidos.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from baboon import usage
from models import BaboonAiPrice, BaboonAiProvider, User


MILHAO = Decimal(1_000_000)
CASAS = Decimal("0.00000001")
MAX_PRECO = Decimal("1000000")
_MOEDA = re.compile(r"^[A-Z]{3}$")
CAMPOS_DE_PRECO = ("input_per_million", "output_per_million", "cache_read_per_million", "cache_write_per_million")


def _partes(uso: usage.Uso, preco) -> list[tuple[int | None, Decimal | None]]:
    return [
        (uso.entrada_sem_cache, preco.input_per_million),
        (uso.cache_lido, preco.cache_read_per_million),
        (uso.cache_gravado, preco.cache_write_per_million),
        (uso.saida, preco.output_per_million),
    ]


def calcular(uso: usage.Uso, preco) -> tuple[Decimal | None, str | None]:
    """
    (custo, None) ou (None, motivo). Soma cada parte pelo seu preço; o
    raciocínio já está na saída. Motivos: models.AI_USAGE_NO_COST_REASONS.
    """

    if uso.conhecido and preco is None:
        return None, "modelo_sem_preco"
    if uso.entrada_sem_cache is None or uso.saida is None:
        return None, "tokens_desconhecidos"
    total = Decimal(0)
    for tokens, valor in _partes(uso, preco):
        if not tokens:
            continue
        if valor is None:
            return None, "parte_sem_preco"
        total += Decimal(tokens) * Decimal(valor)
    return (total / MILHAO).quantize(CASAS), None


def custo(uso: usage.Uso, preco) -> Decimal | None:
    return calcular(uso, preco)[0]


def preco_vigente(db: Session, provider_id: int | None, modelo: str | None, quando: datetime | None = None):
    if provider_id is None or not modelo:
        return None
    quando = quando or datetime.utcnow()
    return (
        db.query(BaboonAiPrice)
        .filter(
            BaboonAiPrice.provider_id == provider_id,
            BaboonAiPrice.model == modelo,
            BaboonAiPrice.valid_from <= quando,
        )
        .order_by(BaboonAiPrice.valid_from.desc(), BaboonAiPrice.version.desc())
        .first()
    )


def _valor(campo: str, bruto) -> Decimal | None:
    from baboon.assistants_service import AssistantServiceError

    if bruto is None or (isinstance(bruto, str) and not bruto.strip()):
        return None
    if isinstance(bruto, bool):
        raise AssistantServiceError(422, f"{campo}: informe um número.")
    try:
        valor = Decimal(str(bruto).strip().replace(",", "."))
    except InvalidOperation:
        raise AssistantServiceError(422, f"{campo}: informe um número.") from None
    if not valor.is_finite() or valor < 0 or valor > MAX_PRECO:
        raise AssistantServiceError(422, f"{campo}: use um valor entre 0 e 1000000.")
    return valor


def criar_preco(
    db: Session, actor: User, *, provider_id: int, model: str, input_per_million=None, output_per_million=None,
    cache_read_per_million=None, cache_write_per_million=None, currency: str, valid_from: datetime | None = None,
) -> BaboonAiPrice:
    """Nova versão do preço deste provedor e modelo. As anteriores ficam."""

    from baboon.assistants_service import AssistantServiceError, registrar_auditoria

    provedor = db.get(BaboonAiProvider, provider_id) if isinstance(provider_id, int) else None
    if provedor is None:
        raise AssistantServiceError(404, "Provedor não encontrado.")
    modelo = str(model or "").strip()
    if not modelo or len(modelo) > 80:
        raise AssistantServiceError(422, "Informe o modelo (até 80 caracteres).")
    moeda = str(currency or "").strip().upper()
    if not _MOEDA.match(moeda):
        raise AssistantServiceError(422, "Moeda: use o código de 3 letras, como BRL ou USD.")
    valores = {
        "input_per_million": _valor("Entrada", input_per_million),
        "output_per_million": _valor("Saída", output_per_million),
        "cache_read_per_million": _valor("Cache lido", cache_read_per_million),
        "cache_write_per_million": _valor("Cache gravado", cache_write_per_million),
    }
    if all(v is None for v in valores.values()):
        raise AssistantServiceError(422, "Informe ao menos um preço.")
    ultima = (
        db.query(BaboonAiPrice.version)
        .filter(BaboonAiPrice.provider_id == provedor.id, BaboonAiPrice.model == modelo)
        .order_by(BaboonAiPrice.version.desc())
        .first()
    )
    agora = datetime.utcnow()
    if valid_from is not None and valid_from.tzinfo is not None:
        # O banco guarda UTC sem fuso; uma data com fuso vira o mesmo instante em UTC.
        valid_from = valid_from.astimezone(timezone.utc).replace(tzinfo=None)
    preco = BaboonAiPrice(
        provider_id=provedor.id, model=modelo, version=(ultima[0] if ultima else 0) + 1, currency=moeda,
        valid_from=valid_from or agora, created_by_user_id=getattr(actor, "id", None), created_at=agora, **valores,
    )
    db.add(preco)
    db.flush()
    registrar_auditoria(
        db, event="ai_price.create", outcome="allowed", message="Preço de modelo de IA criado.", actor=actor,
        detail=(
            f"provedor={provedor.name}; modelo={modelo}; versao={preco.version}; moeda={moeda}; "
            + "; ".join(f"{k}={'' if v is None else v}" for k, v in valores.items())
        )[:2000],
    )
    db.commit()
    db.refresh(preco)
    return preco


def listar_precos(db: Session, provider_id: int | None = None) -> list[dict]:
    """Todas as versões; por provedor e modelo, a vigente primeiro."""

    consulta = db.query(BaboonAiPrice, BaboonAiProvider.name).join(
        BaboonAiProvider, BaboonAiProvider.id == BaboonAiPrice.provider_id
    )
    if provider_id is not None:
        consulta = consulta.filter(BaboonAiPrice.provider_id == provider_id)
    linhas = consulta.order_by(
        BaboonAiProvider.name, BaboonAiPrice.model, BaboonAiPrice.valid_from.desc(), BaboonAiPrice.version.desc(),
    ).all()
    agora = datetime.utcnow()
    vigentes: set[tuple[int, str]] = set()
    saida = []
    for preco, nome in linhas:
        chave = (preco.provider_id, preco.model)
        atual = chave not in vigentes and preco.valid_from <= agora
        if atual:
            vigentes.add(chave)
        saida.append({
            "id": preco.id, "provider_id": preco.provider_id, "provider_name": nome, "model": preco.model,
            "version": preco.version, "currency": preco.currency, "valid_from": preco.valid_from,
            "created_at": preco.created_at, "current": atual,
            **{campo: getattr(preco, campo) for campo in CAMPOS_DE_PRECO},
        })
    return saida
