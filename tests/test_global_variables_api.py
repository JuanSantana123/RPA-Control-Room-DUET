"""Variáveis globais: rotas administrativas, contratos e serviço.

Sem banco: permissões exatas de cada rota, contratos Pydantic e a
convivência da página /variables com a API /variables. Em PostgreSQL
descartável: criar, listar, editar, excluir, histórico e "Usada por".
"""

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from api import variables as variables_api
from schemas import variables as variable_schemas

RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"


def _route(path: str, method: str):
    return next(
        route
        for route in variables_api.router.routes
        if route.path == path and method in route.methods
    )


def _permission(route) -> tuple[str, str]:
    calls = [
        dependency.call
        for dependency in route.dependant.dependencies
        if getattr(dependency.call, "__name__", "") == "verificar_permissao"
    ]
    assert len(calls) == 1, route.path
    with patch("auth.permissions.usuario_tem_permissao", return_value=True) as check:
        calls[0](SimpleNamespace(id=1), object())
    return check.call_args.kwargs["resource"], check.call_args.kwargs["action"]


@pytest.mark.parametrize(
    ("path", "method", "permission", "response_model"),
    [
        ("/variables", "GET", ("Variables", "view"), variable_schemas.GlobalVariablesResponse),
        ("/variables", "POST", ("Variables", "create"), variable_schemas.GlobalVariableMutationResponse),
        ("/variables/{variable_id}", "PUT", ("Variables", "edit"), variable_schemas.GlobalVariableMutationResponse),
        ("/variables/{variable_id}", "DELETE", ("Variables", "delete"), variable_schemas.GlobalVariableDeleteResponse),
        ("/variables/{variable_id}/history", "GET", ("Variables", "view"), variable_schemas.GlobalVariableHistoryResponse),
    ],
)
def test_cada_rota_exige_a_permissao_exata(path, method, permission, response_model):
    route = _route(path, method)
    assert _permission(route) == permission
    assert route.response_model is response_model


def test_edicao_nao_aceita_trocar_o_nome():
    with pytest.raises(ValidationError):
        variable_schemas.GlobalVariableUpdateRequest(name="outro", value="x", comment="")
    pedido = variable_schemas.GlobalVariableUpdateRequest(value="x", comment="")
    assert pedido.value == "x"


def test_pedidos_rejeitam_campos_desconhecidos_e_tipos_errados():
    with pytest.raises(ValidationError):
        variable_schemas.GlobalVariableCreateRequest(name="a", value="b", extra=1)
    with pytest.raises(ValidationError):
        variable_schemas.GlobalVariableCreateRequest(name="a", value=1)
    with pytest.raises(ValidationError):
        variable_schemas.GlobalVariableDeleteRequest()


def test_pagina_e_api_dividem_o_caminho_variables(tmp_path: Path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from core.frontend_assets import mount_packaged_frontend

    dist = tmp_path / "web"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<main>SAVANNAZ</main>", encoding="utf-8")
    monkeypatch.setenv("SAVANNAZ_FRONTEND_DIST", str(dist))

    app = FastAPI()
    app.include_router(variables_api.router)
    mount_packaged_frontend(app)
    client = TestClient(app)

    pagina = client.get("/variables", headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
    assert "SAVANNAZ" in pagina.text
    # Pedido da tela (JSON) chega na API, que exige login.
    api = client.get("/variables", headers={"Accept": "application/json, text/plain, */*"})
    assert api.status_code == 401
    assert "SAVANNAZ" not in api.text


# ------------------------------------------------------------
# Banco descartável
# ------------------------------------------------------------

database = pytest.mark.skipif(
    not RUN_DATABASE_TESTS,
    reason="Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)


@pytest.fixture
def db():
    if "savannaz_test" not in os.environ["DATABASE_URL"]:
        pytest.fail("Os testes de banco exigem um banco descartável chamado savannaz_test.")
    from sqlalchemy import text

    import models  # noqa: F401
    from database import SessionLocal, criar_banco, engine

    def reset():
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))

    reset()
    criar_banco()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        reset()


def _user(db, username="ana"):
    from models import User

    user = User(username=username, password_hash="x", name=username, is_active=1)
    db.add(user)
    db.commit()
    return user


def _create(db, user, name="financeiro_email", value="financeiro@empresa.com", comment="Email do financeiro"):
    from variables.service import create_variable

    return create_variable(
        db,
        variable_schemas.GlobalVariableCreateRequest(name=name, value=value, comment=comment),
        user_id=user.id,
    )


@database
def test_cria_e_lista(db):
    from variables.service import list_variables

    user = _user(db)
    criada = _create(db, user)
    assert criada["name"] == "financeiro_email"
    itens = list_variables(db)
    assert [item["name"] for item in itens] == ["financeiro_email"]
    item = itens[0]
    assert item["value"] == "financeiro@empresa.com"
    assert item["comment"] == "Email do financeiro"
    assert item["created_by_username"] == "ana"
    assert item["used_by"] == []
    variable_schemas.GlobalVariablesResponse(status="success", variables=itens)


@database
def test_nome_repetido_sem_diferenciar_maiusculas_e_409(db):
    user = _user(db)
    _create(db, user)
    with pytest.raises(HTTPException) as erro:
        _create(db, user, name="Financeiro_Email")
    assert erro.value.status_code == 409
    assert erro.value.detail == "Já existe uma variável com esse nome."


@database
def test_regra_violada_e_400_com_mensagem(db):
    user = _user(db)
    with pytest.raises(HTTPException) as erro:
        _create(db, user, name="RPA_X")
    assert erro.value.status_code == 400
    assert "reservado" in erro.value.detail


@database
def test_editar_grava_historico(db):
    from variables.service import update_variable, variable_history

    user = _user(db)
    criada = _create(db, user)
    update_variable(
        db,
        criada["id"],
        variable_schemas.GlobalVariableUpdateRequest(value="novo@empresa.com", comment="Novo"),
        user_id=user.id,
    )
    eventos = variable_history(db, criada["id"])
    assert [evento["action"] for evento in eventos] == ["updated", "created"]
    assert eventos[0]["old_value"] == "financeiro@empresa.com"
    assert eventos[0]["new_value"] == "novo@empresa.com"
    assert eventos[0]["old_comment"] == "Email do financeiro"
    assert eventos[0]["new_comment"] == "Novo"
    assert eventos[0]["username"] == "ana"


@database
def test_excluir_exige_nome_digitado_e_preserva_historico(db):
    from models import GlobalVariableEvent
    from variables.service import delete_variable, list_variables

    user = _user(db)
    criada = _create(db, user)
    with pytest.raises(HTTPException) as erro:
        delete_variable(db, criada["id"], confirm_name="outro", user_id=user.id)
    assert erro.value.status_code == 400
    delete_variable(db, criada["id"], confirm_name="financeiro_email", user_id=user.id)
    assert list_variables(db) == []
    acoes = [evento.action for evento in db.query(GlobalVariableEvent).order_by(GlobalVariableEvent.id)]
    assert acoes == ["created", "deleted"]


@database
def test_variavel_inexistente_e_404(db):
    from variables.service import delete_variable, update_variable, variable_history

    user = _user(db)
    for chamada in (
        lambda: update_variable(db, 999, variable_schemas.GlobalVariableUpdateRequest(value="x", comment=""), user_id=user.id),
        lambda: delete_variable(db, 999, confirm_name="x", user_id=user.id),
        lambda: variable_history(db, 999),
    ):
        with pytest.raises(HTTPException) as erro:
            chamada()
        assert erro.value.status_code == 404


@database
def test_usada_por_vem_das_versoes_publicadas(db):
    from models import Robot, RobotVersion
    from variables.service import list_variables

    user = _user(db)
    _create(db, user)
    robot = Robot(name="Conciliação", filename="c.zip", version=2, file_hash="h", file_path="p")
    db.add(robot)
    db.flush()
    for numero, declaradas in ((1, []), (2, ["Financeiro_Email"])):
        db.add(
            RobotVersion(
                robot_id=robot.id,
                version=numero,
                filename="c.zip",
                artifact_path="p",
                file_hash="h",
                declared_variables=declaradas,
            )
        )
    db.commit()
    item = list_variables(db)[0]
    assert item["used_by"] == [{"robot_id": robot.id, "robot_name": "Conciliação", "versions": [2]}]
