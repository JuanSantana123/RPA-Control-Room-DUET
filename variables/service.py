"""Regras de negócio das variáveis globais.

Cada criação, edição, exclusão e revelação grava um ``GlobalVariableEvent``
na mesma transação. Os valores nunca vão para log: só nomes e identificadores.

Variável escondida: o valor e os valores do histórico ficam criptografados
com a chave mestra do Vault, presos ao nome da variável. Lista, respostas
de criar/editar e histórico nunca devolvem esse valor.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import EmailSettings, Execution, GlobalVariable, GlobalVariableEvent, Robot, RobotVersion, User
from vault.crypto import criptografar, descriptografar
from schemas.variables import GlobalVariableCreateRequest, GlobalVariableUpdateRequest
from variables.rules import (
    VariableRuleError,
    normalize_name,
    validate_comment,
    validate_name,
    validate_value,
)

logger = logging.getLogger("control_room")

DUPLICATE_NAME = "Já existe uma variável com esse nome."
IN_USE_BY_EMAIL = "Esta variável é usada em Administração > Configurações > E-mail. Troque lá antes de excluir."
NOT_FOUND = "Variável não encontrada."
UNHIDE_FORBIDDEN = "Só quem pode revelar valores pode mostrar esta variável de novo."
PROTECTION_UNAVAILABLE = (
    "Não foi possível proteger ou ler o valor escondido agora. "
    "Confira o Vault do Control Room e tente novamente."
)


def utc_now_naive() -> datetime:
    """Mesmo formato das colunas (UTC sem fuso), sem o aviso de utcnow()."""

    return datetime.now(UTC).replace(tzinfo=None)


def _rule(call, *args):
    try:
        return call(*args)
    except VariableRuleError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


# ------------------------------------------------------------
# Valor escondido
# ------------------------------------------------------------


def _associated_data(name_normalized: str) -> str:
    """Prende o texto criptografado ao nome: não vale em outra variável."""

    return f"global_variable:{name_normalized}"


def _encrypt(name_normalized: str, value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return criptografar(value, associated_data=_associated_data(name_normalized))
    except Exception:
        logger.exception("Variável global: falha ao criptografar. name=%s", name_normalized)
        raise HTTPException(status_code=503, detail=PROTECTION_UNAVAILABLE) from None


def _decrypt(name_normalized: str, stored: str | None) -> str | None:
    if stored is None:
        return None
    if stored == "":
        return ""
    try:
        return descriptografar(stored, associated_data=_associated_data(name_normalized))
    except Exception:
        logger.exception("Variável global: falha ao descriptografar. name=%s", name_normalized)
        raise HTTPException(status_code=503, detail=PROTECTION_UNAVAILABLE) from None


def _plain_value(variable: GlobalVariable) -> str:
    if variable.hidden:
        return _decrypt(variable.name_normalized, variable.value)
    return variable.value


@dataclass(frozen=True)
class PlainVariable:
    name: str
    value: str = field(repr=False)
    hidden: bool


def read_values(db: Session, names_normalized: set[str]) -> dict[str, PlainVariable]:
    """Valores para uso interno do servidor, pelo nome normalizado.

    Quem chama nunca devolve um valor ``hidden`` para a tela ou o log.
    """

    rows = db.query(GlobalVariable).filter(GlobalVariable.name_normalized.in_(names_normalized)).all()
    return {
        row.name_normalized: PlainVariable(name=row.name, value=_plain_value(row), hidden=bool(row.hidden))
        for row in rows
    }


def _event(variable: GlobalVariable, *, hidden: bool, old_value=None, new_value=None, **fields) -> GlobalVariableEvent:
    """Evento com valores em texto puro: criptografa quando ``hidden``."""

    if hidden:
        old_value = _encrypt(variable.name_normalized, old_value)
        new_value = _encrypt(variable.name_normalized, new_value)
    return GlobalVariableEvent(
        variable_name=variable.name,
        hidden=hidden,
        old_value=old_value,
        new_value=new_value,
        **fields,
    )


def _hide_past_events(db: Session, variable: GlobalVariable) -> None:
    """Ao esconder, o histórico antigo em texto puro também é criptografado."""

    events = (
        db.query(GlobalVariableEvent)
        .filter(
            func.lower(GlobalVariableEvent.variable_name) == variable.name_normalized,
            GlobalVariableEvent.hidden.is_(False),
        )
        .all()
    )
    for event in events:
        event.old_value = _encrypt(variable.name_normalized, event.old_value)
        event.new_value = _encrypt(variable.name_normalized, event.new_value)
        event.hidden = True


def _usernames(db: Session, ids: set[int]) -> dict[int, str]:
    ids = {user_id for user_id in ids if user_id is not None}
    if not ids:
        return {}
    return dict(db.query(User.id, User.username).filter(User.id.in_(ids)).all())


def _usage(db: Session) -> dict[str, list[dict]]:
    """Mapa nome normalizado → Robots e versões que o declaram."""

    rows = (
        db.query(RobotVersion.robot_id, Robot.name, RobotVersion.version, RobotVersion.declared_variables)
        .join(Robot, Robot.id == RobotVersion.robot_id)
        .order_by(Robot.name, Robot.id, RobotVersion.version)
        .all()
    )
    usage: dict[str, dict[int, dict]] = {}
    for robot_id, robot_name, version, declared in rows:
        for name in declared or []:
            if not isinstance(name, str):
                continue
            robots = usage.setdefault(normalize_name(name), {})
            entry = robots.setdefault(robot_id, {"robot_id": robot_id, "robot_name": robot_name, "versions": []})
            if version not in entry["versions"]:
                entry["versions"].append(version)
    return {name: list(robots.values()) for name, robots in usage.items()}


def _serialize(variable: GlobalVariable, usernames: dict[int, str], usage: dict[str, list[dict]]) -> dict:
    return {
        "id": variable.id,
        "name": variable.name,
        "value": None if variable.hidden else variable.value,
        "hidden": bool(variable.hidden),
        "comment": variable.comment or "",
        "created_at": variable.created_at,
        "created_by_username": usernames.get(variable.created_by),
        "updated_at": variable.updated_at,
        "updated_by_username": usernames.get(variable.updated_by),
        "used_by": usage.get(variable.name_normalized, []),
    }


def _serialize_one(db: Session, variable: GlobalVariable) -> dict:
    return _serialize(
        variable,
        _usernames(db, {variable.created_by, variable.updated_by}),
        _usage(db),
    )


def _get(db: Session, variable_id: int) -> GlobalVariable:
    variable = db.get(GlobalVariable, variable_id)
    if variable is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return variable


def list_variables(db: Session) -> list[dict]:
    variables = db.query(GlobalVariable).order_by(GlobalVariable.name_normalized).all()
    usernames = _usernames(
        db,
        {v.created_by for v in variables} | {v.updated_by for v in variables},
    )
    usage = _usage(db)
    return [_serialize(variable, usernames, usage) for variable in variables]


def create_variable(db: Session, request: GlobalVariableCreateRequest, user_id: int | None) -> dict:
    name = _rule(validate_name, request.name)
    value = _rule(validate_value, request.value)
    comment = _rule(validate_comment, request.comment)
    normalized = normalize_name(name)
    if db.query(GlobalVariable.id).filter(GlobalVariable.name_normalized == normalized).first():
        raise HTTPException(status_code=409, detail=DUPLICATE_NAME)

    now = utc_now_naive()
    hidden = request.hidden
    variable = GlobalVariable(
        name=name,
        name_normalized=normalized,
        value=_encrypt(normalized, value) if hidden else value,
        hidden=hidden,
        comment=comment,
        created_at=now,
        created_by=user_id,
        updated_at=now,
        updated_by=user_id,
    )
    db.add(variable)
    if hidden:
        # Um histórico antigo com o mesmo nome (variável excluída) passa a
        # valer para esta: fica escondido junto.
        _hide_past_events(db, variable)
    db.add(
        _event(
            variable,
            hidden=hidden,
            action="created",
            new_value=value,
            new_comment=comment,
            user_id=user_id,
            created_at=now,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        # Dois pedidos ao mesmo tempo com o mesmo nome: a trava única decide.
        db.rollback()
        raise HTTPException(status_code=409, detail=DUPLICATE_NAME) from None
    db.refresh(variable)
    logger.info("Variável global criada: name=%s user_id=%s", name, user_id)
    return _serialize_one(db, variable)


def update_variable(
    db: Session,
    variable_id: int,
    request: GlobalVariableUpdateRequest,
    user_id: int | None,
    *,
    can_reveal: bool = False,
) -> dict:
    """Altera valor, comentário e se o valor fica escondido.

    Sem ``value`` o valor gravado fica. Mostrar de novo uma variável
    escondida exige ``can_reveal`` ('Variables:reveal'): sem isso, quem
    só edita veria o valor na lista logo depois.
    """

    variable = _get(db, variable_id)
    was_hidden = bool(variable.hidden)
    hidden = was_hidden if request.hidden is None else request.hidden
    if was_hidden and not hidden and not can_reveal:
        raise HTTPException(status_code=403, detail=UNHIDE_FORBIDDEN)
    comment = _rule(validate_comment, request.comment)
    old_value = _plain_value(variable)
    value = old_value if request.value is None else _rule(validate_value, request.value)
    now = utc_now_naive()
    if hidden and not was_hidden:
        _hide_past_events(db, variable)
    db.add(
        _event(
            variable,
            hidden=was_hidden or hidden,
            action="updated",
            old_value=old_value,
            new_value=value,
            old_comment=variable.comment,
            new_comment=comment,
            user_id=user_id,
            created_at=now,
        )
    )
    variable.value = _encrypt(variable.name_normalized, value) if hidden else value
    variable.hidden = hidden
    variable.comment = comment
    variable.updated_at = now
    variable.updated_by = user_id
    db.commit()
    db.refresh(variable)
    logger.info("Variável global alterada: name=%s user_id=%s", variable.name, user_id)
    return _serialize_one(db, variable)


def delete_variable(db: Session, variable_id: int, confirm_name: str, user_id: int | None) -> str:
    variable = _get(db, variable_id)
    if confirm_name != variable.name:
        raise HTTPException(
            status_code=400,
            detail="Digite o nome exato da variável para confirmar a exclusão.",
        )
    name = variable.name
    if db.query(EmailSettings.id).filter(or_(
        EmailSettings.secret_variable == name, EmailSettings.username_variable == name,
    )).first():
        raise HTTPException(status_code=409, detail=IN_USE_BY_EMAIL)
    db.add(
        _event(
            variable,
            hidden=bool(variable.hidden),
            action="deleted",
            old_value=_plain_value(variable),
            old_comment=variable.comment,
            user_id=user_id,
            created_at=utc_now_naive(),
        )
    )
    db.delete(variable)
    db.commit()
    logger.info("Variável global excluída: name=%s user_id=%s", name, user_id)
    return name


def variable_history(db: Session, variable_id: int) -> list[dict]:
    variable = _get(db, variable_id)
    events = (
        db.query(GlobalVariableEvent)
        .filter(func.lower(GlobalVariableEvent.variable_name) == variable.name_normalized)
        .order_by(GlobalVariableEvent.created_at.desc(), GlobalVariableEvent.id.desc())
        .all()
    )
    usernames = _usernames(db, {event.user_id for event in events})
    return [
        {
            "action": event.action,
            "hidden": bool(event.hidden),
            "old_value": None if event.hidden else event.old_value,
            "new_value": None if event.hidden else event.new_value,
            "old_comment": event.old_comment,
            "new_comment": event.new_comment,
            "username": usernames.get(event.user_id),
            "created_at": event.created_at,
        }
        for event in events
    ]


def reveal_variable(db: Session, variable_id: int, user_id: int | None) -> dict:
    """Devolve o valor a quem tem 'Variables:reveal' e registra quem viu."""

    variable = _get(db, variable_id)
    value = _plain_value(variable)
    if variable.hidden:
        db.add(
            _event(
                variable,
                hidden=True,
                action="revealed",
                user_id=user_id,
                created_at=utc_now_naive(),
            )
        )
        db.commit()
        logger.info("Variável global revelada: name=%s user_id=%s", variable.name, user_id)
    return {"name": variable.name, "value": value}


# ============================================================
# ENTREGA AO CHEETAH
# ============================================================
#
# O Cheetah só recebe os nomes que o código do Robot lê: a lista
# gravada na RobotVersion (Robot publicado) ou na própria
# Execution (Development). Sem nomes no pedido, recebe a lista toda.
# A conferência é a mesma nos dois casos, para o Development
# se comportar como produção. Logs levam só nomes, nunca valores.
# ============================================================

EXECUTION_RUNNING = "running"


def _declared_for_execution(db: Session, execution: Execution) -> list[str]:
    if execution.source_type == "robot":
        version = (
            db.query(RobotVersion)
            .filter(
                RobotVersion.robot_id == execution.robot_id,
                RobotVersion.version == execution.robot_version,
            )
            .first()
        )
        return list(version.declared_variables or []) if version else []
    return list(execution.declared_variables or [])


def resolve_variables_for_execution(
    db: Session,
    agent,
    execution_id: int,
    names: list[str] | None,
) -> dict[str, str]:
    agent_id = getattr(agent, "agent_id", None)
    execution = db.query(Execution).filter(Execution.id == execution_id).first()
    if execution is None:
        raise HTTPException(404, "Execução não encontrada.")
    if execution.agent_id != agent_id:
        logger.warning(
            "Variáveis globais recusadas: execução de outro Device. execution_id=%s agent_id=%s",
            execution_id,
            agent_id,
        )
        raise HTTPException(403, "A execução não pertence a este Agent.")

    recorded = _declared_for_execution(db, execution)
    if names is None:
        # O Cheetah pergunta em toda execução. Um Robot que não lê
        # variáveis recebe {} sem depender do status da execução.
        if not recorded:
            return {}
        names = recorded
    if execution.status != EXECUTION_RUNNING:
        raise HTTPException(409, "A execução não está em andamento.")
    declared = {normalize_name(name) for name in recorded}
    undeclared = [name for name in names if normalize_name(name) not in declared]
    if undeclared:
        logger.warning(
            "Variáveis globais recusadas: não declaradas. execution_id=%s agent_id=%s names=%s",
            execution_id,
            agent_id,
            ", ".join(undeclared),
        )
        raise HTTPException(403, "O Robot pediu variáveis que não declarou.")

    wanted = {normalize_name(name) for name in names}
    values = {
        row.name_normalized: _plain_value(row)
        for row in db.query(GlobalVariable).filter(GlobalVariable.name_normalized.in_(wanted)).all()
    }
    missing = [name for name in names if normalize_name(name) not in values]
    if missing:
        logger.warning(
            "Variáveis globais não encontradas. execution_id=%s agent_id=%s names=%s",
            execution_id,
            agent_id,
            ", ".join(missing),
        )
        raise HTTPException(409, "Variáveis não encontradas: " + ", ".join(missing))

    logger.info(
        "Variáveis globais entregues. execution_id=%s agent_id=%s names=%s",
        execution_id,
        agent_id,
        ", ".join(names),
    )
    return {name: values[normalize_name(name)] for name in names}
