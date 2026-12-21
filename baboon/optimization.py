"""Otimização de tokens do agente: cortes que nascem desligados.

Funções puras. Limite None = desligado: nada muda. Todo corte avisa a
IA de que falta conteúdo, para ela não tratar o pedaço como o todo.
"""

from __future__ import annotations

# Caracteres. O mínimo evita um limite que só deixa passar o aviso.
FAIXA_DO_RESULTADO = (500, 1_000_000)
FAIXA_DO_HISTORICO = (1000, 1_000_000)

MARCA_DE_CORTE = "\n[... mensagem cortada pelo Lion aqui ...]"


def cortar_resultado(texto: str, limite: int | None) -> tuple[str, int]:
    """(texto para a IA, quantos caracteres do original ficaram)."""

    if not limite or len(texto) <= limite:
        return texto, len(texto)
    aviso = (
        f"[Resultado cortado pelo Lion: só os primeiros {limite} de {len(texto)} caracteres estão aqui. "
        "O resto não foi lido. Se a resposta depende do resto, diga isso ou faça uma consulta mais específica.]"
    )
    return f"{texto[:limite]}\n\n{aviso}", limite


def encaixar_historico(
    mensagens: list[tuple[int, str, str]], limite: int | None,
) -> list[tuple[int, str, str]]:
    """As mensagens (id, papel, texto) mais novas que cabem no limite.

    Sai sempre a troca mais antiga inteira. Se nem a última troca cabe,
    ela vai cortada: sem ela a IA não entenderia "e isso?".
    """

    if not limite or sum(len(m[2]) for m in mensagens) <= limite:
        return mensagens
    inicio, usado = len(mensagens), 0
    while inicio > 0 and usado + len(mensagens[inicio - 1][2]) <= limite:
        inicio -= 1
        usado += len(mensagens[inicio][2])
    while inicio < len(mensagens) and mensagens[inicio][1] != "user":
        inicio += 1
    if inicio < len(mensagens):
        return mensagens[inicio:]
    perguntas = [i for i, m in enumerate(mensagens) if m[1] == "user"]
    if not perguntas:
        return []
    # As menores primeiro: o que elas não usam sobra para as maiores.
    ultima = mensagens[perguntas[-1]:]
    cortadas, resta = {}, limite
    for feitas, (id_, papel, texto) in enumerate(sorted(ultima, key=lambda m: len(m[2]))):
        parte = resta // (len(ultima) - feitas)
        cortadas[id_] = (id_, papel, texto if len(texto) <= parte else texto[:parte] + MARCA_DE_CORTE)
        resta -= min(len(texto), parte)
    return [cortadas[m[0]] for m in ultima]


def estrategia(config) -> str | None:
    """Rótulo do que estava ligado na pergunta (None = nada), para o uso."""

    ligadas = []
    if getattr(config, "tool_result_max_chars", None):
        ligadas.append(f"resultado={config.tool_result_max_chars}")
    if getattr(config, "history_max_chars", None):
        ligadas.append(f"historico={config.history_max_chars}")
    return ";".join(ligadas) or None
