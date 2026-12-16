"""Variáveis globais com valor escondido.

Uma variável escondida guarda o valor criptografado (AES-256-GCM, chave
mestra do Vault). A lista, as respostas de criar/editar e o histórico
nunca mandam o valor; só quem tem 'Variables:reveal' vê, pela rota
própria, e a revelação fica no histórico. O Cheetah recebe o valor
normal, já descriptografado.
"""

import os

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from api import variables as variables_api
from schemas import variables as variable_schemas
from tests.test_global_variables_api import RUN_DATABASE_TESTS, _permission, _route, db  # noqa: F401

SECRET = "financeiro@empresa.com"


# ------------------------------------------------------------
# Sem banco: permissão e contratos
# ------------------------------------------------------------


def test_revelar_exige_a_permissao_propria():
    route = _route("/variables/{variable_id}/reveal", "POST")
    assert _permission(route) == ("Variables", "reveal")
    assert route.response_model is variable_schemas.GlobalVariableRevealResponse


def test_permissao_revelar_e_criada_na_instalacao():
    from permissions import PERMISSOES_INICIAIS

    assert ("Variables", "reveal") in PERMISSOES_INICIAIS


def test_contratos_aceitam_esconder_e_editar_sem_valor():
    criar = variable_schemas.GlobalVariableCreateRequest(name="a", value="b")
    assert criar.hidden is False
    assert variable_schemas.GlobalVariableCreateRequest(name="a", value="b", hidden=True).hidden is True

    # Sem valor e sem "hidden": mantém o que está gravado.
    editar = variable_schemas.GlobalVariableUpdateRequest(comment="só o comentário")
    assert editar.value is None
    assert editar.hidden is None
    with pytest.raises(ValidationError):
        variable_schemas.GlobalVariableUpdateRequest(value="x", hidden="sim")


def test_item_e_historico_dizem_quando_o_valor_esta_escondido():
    item = variable_schemas.GlobalVariableItem.model_fields
    assert item["value"].annotation == (str | None)
    assert "hidden" in item
    evento = variable_schemas.GlobalVariableEventItem.model_fields
    assert "hidden" in evento
    variable_schemas.GlobalVariableEventItem(
        action="revealed", hidden=True, old_value=None, new_value=None,
        old_comment=None, new_comment=None, username="ana", created_at="2026-12-16T10:00:00",
    )


# ------------------------------------------------------------
# Banco descartável
# ------------------------------------------------------------

database = pytest.mark.skipif(
    not RUN_DATABASE_TESTS,
    reason="Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)


def _user(db, username="ana"):
    from models import User

    user = User(username=username, password_hash="x", name=username, is_active=1)
    db.add(user)
    db.commit()
    return user


def _create(db, user, *, name="financeiro_email", value=SECRET, hidden=True):
    from variables.service import create_variable

    return create_variable(
        db,
        variable_schemas.GlobalVariableCreateRequest(name=name, value=value, comment="c", hidden=hidden),
        user_id=user.id,
    )


def _update(db, user, variable_id, *, can_reveal=False, **fields):
    from variables.service import update_variable

    return update_variable(
        db,
        variable_id,
        variable_schemas.GlobalVariableUpdateRequest(**fields),
        user_id=user.id,
        can_reveal=can_reveal,
    )


def _no_plaintext_anywhere(db, text):
    """Nenhuma coluna de valor do banco guarda o texto puro."""

    from models import GlobalVariable, GlobalVariableEvent

    for row in db.query(GlobalVariable).all():
        assert text not in row.value
    for event in db.query(GlobalVariableEvent).all():
        assert text not in (event.old_value or "")
        assert text not in (event.new_value or "")


@database
def test_escondida_nao_aparece_na_lista_e_fica_criptografada(db):
    from variables.service import list_variables

    user = _user(db)
    criada = _create(db, user)
    assert criada["value"] is None
    assert criada["hidden"] is True
    item = list_variables(db)[0]
    assert item["value"] is None
    assert item["hidden"] is True
    variable_schemas.GlobalVariablesResponse(status="success", variables=[item])
    _no_plaintext_anywhere(db, SECRET)


@database
def test_visivel_continua_como_antes(db):
    from variables.service import list_variables

    user = _user(db)
    _create(db, user, hidden=False)
    item = list_variables(db)[0]
    assert item["value"] == SECRET
    assert item["hidden"] is False


@database
def test_revelar_devolve_o_valor_e_fica_no_historico(db):
    from variables.service import reveal_variable, variable_history

    user = _user(db)
    criada = _create(db, user)
    assert reveal_variable(db, criada["id"], user_id=user.id) == {"name": "financeiro_email", "value": SECRET}
    eventos = variable_history(db, criada["id"])
    assert [evento["action"] for evento in eventos] == ["revealed", "created"]
    assert eventos[0]["username"] == "ana"
    for evento in eventos:
        assert evento["hidden"] is True
        assert evento["old_value"] is None
        assert evento["new_value"] is None
    variable_schemas.GlobalVariableHistoryResponse(status="success", events=eventos)


@database
def test_editar_sem_valor_mantem_o_valor_escondido(db):
    from variables.service import reveal_variable

    user = _user(db)
    criada = _create(db, user)
    editada = _update(db, user, criada["id"], comment="novo comentário")
    assert editada["value"] is None
    assert editada["comment"] == "novo comentário"
    assert reveal_variable(db, criada["id"], user_id=user.id)["value"] == SECRET

    _update(db, user, criada["id"], value="novo@empresa.com", comment="x")
    assert reveal_variable(db, criada["id"], user_id=user.id)["value"] == "novo@empresa.com"
    _no_plaintext_anywhere(db, "novo@empresa.com")


@database
def test_esconder_depois_criptografa_o_historico_antigo(db):
    from variables.service import variable_history

    user = _user(db)
    criada = _create(db, user, hidden=False)
    _update(db, user, criada["id"], value="segundo@empresa.com", comment="c")
    escondida = _update(db, user, criada["id"], comment="c", hidden=True)
    assert escondida["hidden"] is True
    assert escondida["value"] is None
    _no_plaintext_anywhere(db, SECRET)
    _no_plaintext_anywhere(db, "segundo@empresa.com")
    for evento in variable_history(db, criada["id"]):
        assert evento["hidden"] is True
        assert evento["old_value"] is None and evento["new_value"] is None


@database
def test_mostrar_de_novo_exige_poder_revelar(db):
    from variables.service import list_variables

    user = _user(db)
    criada = _create(db, user)
    with pytest.raises(HTTPException) as erro:
        _update(db, user, criada["id"], comment="c", hidden=False)
    assert erro.value.status_code == 403
    assert list_variables(db)[0]["hidden"] is True

    visivel = _update(db, user, criada["id"], comment="c", hidden=False, can_reveal=True)
    assert visivel["hidden"] is False
    assert visivel["value"] == SECRET


@database
def test_cheetah_recebe_o_valor_descriptografado(db):
    from models import Agent, Execution, Robot, RobotVersion
    from variables.service import resolve_variables_for_execution

    user = _user(db)
    _create(db, user)
    db.add(Agent(agent_id="device-01", agent_token_hash="h1", agent_token_encrypted="e1", rpa_directory="C:/rpa",
                 name="VM", host="10.0.0.9", port=8765, status="online", accepting_work=True, is_active=1))
    robot = Robot(name="Conciliação", filename="c.zip", version=1, file_hash="h", file_path="p")
    db.add(robot)
    db.flush()
    db.add(RobotVersion(robot_id=robot.id, version=1, filename="c.zip", artifact_path="p",
                        file_hash="h", declared_variables=["financeiro_email"]))
    run = Execution(source_type="robot", robot_id=robot.id, robot_version=1, robot_name="Conciliação",
                    robot_filename="c.zip", agent_id="device-01", user_id=user.id, status="running")
    db.add(run)
    db.commit()

    agent = type("AgentRef", (), {"agent_id": "device-01"})()
    assert resolve_variables_for_execution(db, agent, run.id, None) == {"financeiro_email": SECRET}


@database
def test_excluida_e_recriada_visivel_nao_expoe_o_historico_antigo(db):
    from variables.service import delete_variable, variable_history

    user = _user(db)
    criada = _create(db, user)
    delete_variable(db, criada["id"], confirm_name="financeiro_email", user_id=user.id)
    _no_plaintext_anywhere(db, SECRET)
    nova = _create(db, user, value="publico@empresa.com", hidden=False)
    eventos = variable_history(db, nova["id"])
    assert [evento["action"] for evento in eventos] == ["created", "deleted", "created"]
    assert eventos[0]["hidden"] is False and eventos[0]["new_value"] == "publico@empresa.com"
    for evento in eventos[1:]:
        assert evento["hidden"] is True
        assert evento["old_value"] is None and evento["new_value"] is None


@database
def test_administrador_recebe_revelar_e_outros_perfis_nao(db):
    from models import Permission, Role, RolePermission
    from permissions import criar_permissoes_iniciais, sincronizar_permissoes_administrador

    criar_permissoes_iniciais()
    admin = Role(name="Administrador")
    leitor = Role(name="Leitor")
    db.add_all([admin, leitor])
    db.commit()
    sincronizar_permissoes_administrador()

    reveal = db.query(Permission).filter_by(resource="Variables", action="reveal").one()
    papeis = {
        role_id for (role_id,) in db.query(RolePermission.role_id).filter_by(permission_id=reveal.id)
    }
    assert papeis == {admin.id}


@pytest.fixture(autouse=True)
def _scratch_programdata():
    """A chave mestra dos testes nunca vai para o C:\\ProgramData real."""

    programdata = os.environ.get("PROGRAMDATA", "")
    if RUN_DATABASE_TESTS and "scratchpad" not in programdata and "tmp" not in programdata.lower():
        pytest.skip("Aponte PROGRAMDATA para uma pasta temporária antes de rodar estes testes.")
    yield
