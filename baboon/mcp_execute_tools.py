"""Ferramentas de execução do MCP do SAVANNAZ Baboon.

executar_robo
    Usa o mesmo despacho do botão "Executar" do Lion
    (executions.service._executar_robot). Não existe um caminho
    paralelo: fila, reserva do Device, manutenção, sessão Windows e
    reconciliação seguem as regras de sempre.

    A IA escolhe só o robô e o Device. O usuário responsável é sempre
    o dono do token, e execution_id nunca vem da entrada: um valor ali
    faria o despacho tratar o pedido como um item já reivindicado da
    fila.

    A resposta do despacho é traduzida por uma lista fechada de
    campos. Mensagens de erro só chegam à IA quando são textos
    conhecidos, escritos pelo próprio Lion, e mesmo assim reescritos
    na linguagem do MCP. Qualquer outro texto (do Device, da sessão
    Windows ou de uma exceção) vira uma mensagem genérica: ele pode
    citar usuário Windows, host ou caminho.

    Aceitar o pedido não é o resultado final do robô. A resposta diz
    só se o robô foi iniciado, ficou aguardando confirmação ou entrou
    na fila, e orienta a acompanhar por listar_execucoes.

cancelar_execucao
    Cancela só execuções ainda na fila, com UPDATE condicional
    (executions.cancellation). Se o Worker já despachou, nada muda.

A autorização (token, escopo, Role, RBAC e limites) é feita antes,
em baboon.mcp_server.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from sqlalchemy.orm import Session

from baboon.mcp_read_tools import McpToolImpl, McpToolInputError, _Entrada, _Saida
from executions.cancellation import cancelar_execucao_na_fila
from executions.service import _executar_robot
from models import Agent, Robot, User
from schemas.executions import ExecutionRequest


_ACOMPANHAR = "Acompanhe o resultado com listar_execucoes."

_MENSAGEM_FALHA_GENERICA = (
    "O Lion não conseguiu iniciar a execução. Consulte o log do Lion."
)


# Erros do despacho escritos pelo Lion (executions.service) e o texto
# equivalente devolvido à IA. Comparação exata: um texto que mude no
# despacho cai na mensagem genérica, nunca vaza.
_ERROS_CONHECIDOS = {
    "Agent não encontrado": "Device não encontrado.",
    "Robot não encontrado": "Robô não encontrado.",
    "Robot não possui file_path cadastrado": "O robô não tem pacote publicado.",
    "Arquivo do Robot não encontrado no Control Room": "O pacote do robô não foi encontrado no Lion.",
    "Formato de Robot não suportado para execução": "O formato do pacote do robô não é suportado.",
    "O Device está em manutenção e não aceita novas execuções.": (
        "O Device está em manutenção e não aceita novas execuções."
    ),
    "O Device entrou em manutenção antes da reserva.": "O Device entrou em manutenção antes da reserva.",
    "Agent está offline ou indisponível": "O Device está offline ou indisponível.",
    "Agent não está online": "O Device não está online.",
    "Agent respondeu com erro no /health": "O Device respondeu com erro. Consulte o log do Lion.",
    "Agent retornou JSON inválido no /health": "O Device respondeu com erro. Consulte o log do Lion.",
    "Não foi possível preparar a sessão Windows do Agent.": (
        "Não foi possível preparar a sessão Windows do Device."
    ),
    "Sessão Windows do Agent não está pronta para execução.": (
        "A sessão Windows do Device não está pronta para execução."
    ),
    "Não foi possível fazer upload do Robot para o Agent": "Não foi possível enviar o robô ao Device.",
    "Agent recusou o deploy do Robot": "O Device recusou o pacote do robô. Consulte o log do Device.",
}

# Este erro vem com um complemento do Device depois do prefixo.
# Só o prefixo é reconhecido; o complemento nunca é repassado.
_PREFIXO_RECUSA_PACOTE = "Agent recusou o pacote do Robot."


def _mensagem_segura(valor) -> str:
    """Traduz um erro conhecido do despacho. O resto vira texto controlado."""

    if not isinstance(valor, str):
        return _MENSAGEM_FALHA_GENERICA
    if valor in _ERROS_CONHECIDOS:
        return _ERROS_CONHECIDOS[valor]
    if valor.startswith(_PREFIXO_RECUSA_PACOTE):
        return "O Device recusou o pacote do robô. Consulte o log do Device."
    return _MENSAGEM_FALHA_GENERICA


# ============================================================
# executar_robo
# ============================================================

class ExecutarRoboEntrada(_Entrada):
    robo_id: int = Field(ge=1, description="ID do robô, como devolvido por listar_robos.")
    device_id: str = Field(
        min_length=1,
        max_length=128,
        description="ID do Device, como devolvido por listar_devices.",
    )


class ExecutarRoboSaida(_Saida):
    execucao_id: int | None
    situacao: Literal["iniciada", "aguardando_confirmacao", "na_fila"] = Field(
        description=(
            "iniciada: o Device confirmou o início, o robô ainda está rodando. "
            "aguardando_confirmacao: o pedido chegou, o Lion vai confirmar sozinho. "
            "na_fila: o Device está ocupado e a execução espera a vez."
        )
    )
    mensagem: str


def executar_robo(db: Session, usuario: User, entrada: ExecutarRoboEntrada) -> ExecutarRoboSaida:
    if not db.get(Robot, entrada.robo_id):
        raise McpToolInputError("Robô não encontrado.")

    # O despacho não filtra Devices removidos. Pelo MCP, um Device
    # removido é tratado como inexistente.
    device = (
        db.query(Agent.agent_id)
        .filter(
            Agent.agent_id == entrada.device_id,
            Agent.is_active == 1,
        )
        .first()
    )
    if not device:
        raise McpToolInputError("Device não encontrado.")

    # O despacho abre as próprias sessões e conversa com o Device por
    # HTTP. Encerrar a transação de leitura evita deixar uma conexão
    # parada no meio de uma transação durante essa espera.
    db.rollback()

    resposta = _executar_robot(
        agent_id=entrada.device_id,
        request=ExecutionRequest(
            source_type="robot",
            robot_id=entrada.robo_id,
            user_id=usuario.id,
        ),
    )
    if not isinstance(resposta, dict):
        raise RuntimeError("Resposta inesperada do despacho.")

    status = resposta.get("status")
    execucao_id = resposta.get("execution_id")
    if not isinstance(execucao_id, int):
        execucao_id = None

    if status == "success":
        return ExecutarRoboSaida(
            execucao_id=execucao_id,
            situacao="iniciada",
            mensagem="O Device confirmou o início do robô. A execução ainda não terminou. " + _ACOMPANHAR,
        )
    if status == "running":
        return ExecutarRoboSaida(
            execucao_id=execucao_id,
            situacao="aguardando_confirmacao",
            mensagem=(
                "O pedido chegou ao Device, mas o início ainda não foi confirmado. "
                "O Lion vai confirmar sozinho. " + _ACOMPANHAR
            ),
        )
    if status == "queued":
        return ExecutarRoboSaida(
            execucao_id=execucao_id,
            situacao="na_fila",
            mensagem="O Device está ocupado. A execução entrou na fila. " + _ACOMPANHAR,
        )
    if status == "error":
        raise McpToolInputError(_mensagem_segura(resposta.get("message")))

    raise RuntimeError("Status desconhecido no despacho.")


# ============================================================
# cancelar_execucao
# ============================================================

class CancelarExecucaoEntrada(_Entrada):
    execucao_id: int = Field(ge=1, description="ID da execução, como devolvido por listar_execucoes.")


class CancelarExecucaoSaida(_Saida):
    execucao_id: int
    situacao: Literal["cancelada"]
    mensagem: str


def cancelar_execucao(
    db: Session,
    usuario: User,
    entrada: CancelarExecucaoEntrada,
) -> CancelarExecucaoSaida:
    resultado = cancelar_execucao_na_fila(
        db,
        execution_id=entrada.execucao_id,
        error_message="Execução cancelada pelo usuário via MCP.",
    )

    if resultado.resultado == "not_found":
        raise McpToolInputError("Execução não encontrada.")
    if resultado.resultado == "not_queued":
        status_atual = (resultado.status_atual or "")[:20]
        raise McpToolInputError(
            "Só dá para cancelar uma execução que ainda está na fila. "
            f"Situação atual {status_atual}."
        )

    return CancelarExecucaoSaida(
        execucao_id=entrada.execucao_id,
        situacao="cancelada",
        mensagem="Execução retirada da fila. Ela não vai rodar.",
    )


# ============================================================
# REGISTRO
# ============================================================

MCP_EXECUTE_TOOLS: dict[str, McpToolImpl] = {
    # Dispara um robô num Device real: não é idempotente (repetir cria
    # outra execução) e age fora do Lion.
    "executar_robo": McpToolImpl(
        ExecutarRoboEntrada,
        ExecutarRoboSaida,
        executar_robo,
        somente_leitura=False,
        destrutiva=True,
        idempotente=False,
        mundo_aberto=True,
    ),
    # Cancelar não tem volta. Repetir não muda nada além da primeira vez.
    "cancelar_execucao": McpToolImpl(
        CancelarExecucaoEntrada,
        CancelarExecucaoSaida,
        cancelar_execucao,
        somente_leitura=False,
        destrutiva=True,
        idempotente=True,
        mundo_aberto=False,
    ),
}
