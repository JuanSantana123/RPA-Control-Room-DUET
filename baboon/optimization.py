"""Otimização de tokens do agente: cortes que nascem desligados.

Funções puras. Limite None = desligado: nada muda. Todo corte avisa a
IA de que falta conteúdo, para ela não tratar o pedaço como o todo.
"""

from __future__ import annotations

# Caracteres. O mínimo evita um limite que só deixa passar o aviso.
FAIXA_DO_RESULTADO = (500, 1_000_000)


def cortar_resultado(texto: str, limite: int | None) -> tuple[str, int]:
    """(texto para a IA, quantos caracteres do original ficaram)."""

    if not limite or len(texto) <= limite:
        return texto, len(texto)
    aviso = (
        f"[Resultado cortado pelo Lion: só os primeiros {limite} de {len(texto)} caracteres estão aqui. "
        "O resto não foi lido. Se a resposta depende do resto, diga isso ou faça uma consulta mais específica.]"
    )
    return f"{texto[:limite]}\n\n{aviso}", limite


def estrategia(config) -> str | None:
    """Rótulo do que estava ligado na pergunta (None = nada), para o uso."""

    ligadas = []
    if getattr(config, "tool_result_max_chars", None):
        ligadas.append(f"resultado={config.tool_result_max_chars}")
    return ";".join(ligadas) or None
