"""
Ponte MCP: servidores MCP de fora rodam nas máquinas de IA (Cheetah).

O Lion não fala MCP direto. Ele gera um pacote de Fonte fixo
(mcp_bridge_fonte.py vira o fonte.py) e o executa pelo mesmo caminho
das Fontes: usuário próprio, tempo limite e limpeza de processos do
Cheetah. O Cheetah não muda.
"""

from __future__ import annotations

import io
import json
import zipfile
from functools import lru_cache
from pathlib import Path

from baboon import sources

REFERENCIA = "mcp"
# Até 4 imagens de 2 MB em base64 + texto (a ponte corta imagens acima de 10 MB).
LIMITE_RESPOSTA_BYTES = 12 * 1024 * 1024
_DATA_FIXA = (1980, 1, 1, 0, 0, 0)


def fonte_da_ponte() -> str:
    """Código do fonte.py da ponte (só biblioteca padrão)."""

    return Path(__file__).with_name("mcp_bridge_fonte.py").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def pacote_da_ponte() -> bytes:
    """ZIP determinístico: o mesmo código dá sempre o mesmo SHA-256."""

    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", compression=zipfile.ZIP_DEFLATED) as arquivo:
        membro = zipfile.ZipInfo(sources.ENTRY_FILE, date_time=_DATA_FIXA)
        membro.compress_type = zipfile.ZIP_DEFLATED
        membro.external_attr = 0o644 << 16
        arquivo.writestr(membro, fonte_da_ponte().encode("utf-8"))
    return saida.getvalue()


def sha256_da_ponte() -> str:
    """Grava o pacote (se faltar) e devolve o SHA-256 dele."""

    return sources.gravar_pacote(pacote_da_ponte()).sha256


def rodar(
    config: dict,
    credencial: dict | None,
    *,
    executor: sources.Executor | None,
    timeout: float,
    age: bool = False,
    funcao: str = "mcp",
) -> dict:
    """
    Executa uma operação da ponte numa máquina de IA e devolve o JSON dela.

    `funcao` só dá nome à etapa (servidor/ferramenta). Com `age`, uma queda
    no meio vira "acao_incerta" no executor remoto, como nas Fontes.
    Lança SourceError quando a máquina não responde.
    """

    pedido = {
        "operacao": "baixar",
        "referencia": REFERENCIA,
        "limite_bytes": LIMITE_RESPOSTA_BYTES,
        "config": config,
        "credencial": credencial or {},
        "funcao": funcao[:200],
    }
    saida = sources._rodar(  # noqa: SLF001 - mesmo caminho das Fontes
        sha256_da_ponte(), pedido, timeout, LIMITE_RESPOSTA_BYTES + 64 * 1024, executor, age=age
    )
    cabecalho, conteudo = sources._ler_cabecalho(saida)  # noqa: SLF001
    if cabecalho.get("tamanho") != len(conteudo):
        raise sources.SourceError("resposta_invalida")
    try:
        dados = json.loads(conteudo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise sources.SourceError("resposta_invalida") from erro
    if not isinstance(dados, dict) or not isinstance(dados.get("ok"), bool):
        raise sources.SourceError("resposta_invalida")
    return dados
