"""Contrato da comparação de identidade da sessão Windows do Device."""

import pytest

from executions.windows_session_service import _sessao_corresponde_identidade


def _sessao(username="robo", domain="DESKTOP-4U9HIEG", status="ready"):
    return {"status": status, "username": username, "domain": domain}


@pytest.mark.parametrize("expected_domain", ["", "  ", None])
def test_conta_local_aceita_nome_do_computador_como_dominio(expected_domain):
    assert _sessao_corresponde_identidade(
        session_data=_sessao(),
        expected_domain=expected_domain,
        expected_username="ROBO",
    )


def test_dominio_explicito_continua_exigindo_correspondencia():
    assert _sessao_corresponde_identidade(
        session_data=_sessao(domain="desktop-4u9hieg"),
        expected_domain="DESKTOP-4U9HIEG",
        expected_username="robo",
    )
    assert not _sessao_corresponde_identidade(
        session_data=_sessao(domain="OUTRA-MAQUINA"),
        expected_domain="EMPRESA",
        expected_username="robo",
    )


def test_usuario_diferente_ou_sessao_nao_pronta_e_recusada():
    assert not _sessao_corresponde_identidade(
        session_data=_sessao(username="outro"),
        expected_domain="",
        expected_username="robo",
    )
    assert not _sessao_corresponde_identidade(
        session_data=_sessao(username=""),
        expected_domain="",
        expected_username="",
    )
    assert not _sessao_corresponde_identidade(
        session_data=_sessao(status="locked"),
        expected_domain="",
        expected_username="robo",
    )
