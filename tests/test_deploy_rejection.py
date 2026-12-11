"""
O Cheetah recusa pacotes inválidos com HTTP 200 e status "error".
O Control Room deve encerrar a execução com o motivo real, sem
seguir para /execution/run e sem repassar conteúdo arbitrário.
"""

from pathlib import Path

from executions.service import _mensagem_recusa_deploy_segura


def test_known_cheetah_validation_message_is_preserved():
    assert (
        _mensagem_recusa_deploy_segura(
            {"status": "error", "message": "ZIP possui taxa de compressão suspeita."}
        )
        == "ZIP possui taxa de compressão suspeita."
    )


def test_unknown_or_unsafe_agent_content_is_replaced():
    controlado = "Consulte o log do Device para detalhes."
    for resposta in (
        {"status": "error", "message": "Traceback (most recent call last)"},
        {"status": "error", "message": "Pacote em C:\\ProgramData\\x.zip"},
        {"status": "error"},
        ["status", "error"],
        None,
    ):
        assert _mensagem_recusa_deploy_segura(resposta) == controlado


def test_dispatch_checks_deploy_status_before_running():
    fonte = Path("executions/service.py").read_text(encoding="utf-8")
    verificacao = fonte.index('deploy_response.get("status") != "success"')
    execucao = fonte.index('"/execution/run"', verificacao - 2000)
    assert verificacao < execucao
