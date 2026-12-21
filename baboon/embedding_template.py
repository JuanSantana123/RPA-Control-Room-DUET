"""
Molde de um provedor de embeddings (JSON livre, editável na tela).

Diz como pedir os vetores de uma lista de textos e onde ler a resposta.
Nenhum provedor fica fixo no código: OpenAI, Voyage, Gemini, Ollama ou
qualquer outro entra por um molde.

    {
      "pedido": {
        "metodo": "POST",
        "caminho": "/embeddings",
        "cabecalhos": {"Authorization": "Bearer {chave}"},
        "corpo": {"model": "{{modelo}}", "input": "{{textos}}"},
        "item": {...}                 # opcional: um objeto por texto
      },
      "resposta": {"vetores": "data[*].embedding", "uso": {"entrada": "usage.prompt_tokens"},
                   "erro_mensagem": "error.message"},
      "lote_maximo": 100,             # textos por pedido
      "tipos": {"documento": "...", "pergunta": "..."},   # opcional
      "modelos": {...}                # opcional, como no molde de conversa
    }

Variáveis:
    pedido.corpo: {{modelo}} {{textos}} {{tipo}} {{dimensoes}}
    pedido.item:  {{texto}} {{tipo}} {{modelo}} {{dimensoes}}
Com "item", {{textos}} vira a lista de itens preenchidos (um por texto).
{{tipo}} vale tipos.documento ao preparar trechos e tipos.pergunta ao
buscar. Uma variável vazia faz o campo sumir (ex.: sem dimensões).
A {chave} só vai nos cabeçalhos ou depois do ? no caminho.
"""

from __future__ import annotations

import json
import math

from baboon import provider_template as pt
from baboon.provider_template import MoldeInvalido

LOTE_MAXIMO = 2048
MAX_DIMENSOES = 16000

_CHAVES = {
    "": {"pedido", "resposta", "lote_maximo", "tipos", "modelos"},
    "pedido": {"metodo", "caminho", "cabecalhos", "corpo", "item"},
    "resposta": {"vetores", "erro_mensagem", "uso"},
    "tipos": {"documento", "pergunta"},
}

_VARIAVEIS = {
    "pedido.corpo": {"modelo", "textos", "tipo", "dimensoes"},
    "pedido.item": {"texto", "tipo", "modelo", "dimensoes"},
}


def _chaves(objeto: dict, lugar: str) -> None:
    for chave in objeto:
        if chave not in _CHAVES[lugar]:
            onde = f"{lugar}.{chave}" if lugar else chave
            raise MoldeInvalido(f"O campo {onde} não existe no molde de embeddings.")


def _variaveis_em(valor, lugar: str) -> set[str]:
    nomes = set()
    for nome, argumento in pt._variaveis(valor):
        if nome not in _VARIAVEIS[lugar] or argumento is not None:
            raise MoldeInvalido(f"A variável {{{{{nome}}}}} não é aceita em {lugar}.")
        nomes.add(nome)
    return nomes


def validar_molde(molde, *, chave_no_endereco: bool = False) -> dict:
    """Confere o molde inteiro. Devolve o próprio molde ou lança MoldeInvalido."""

    if not isinstance(molde, dict):
        raise MoldeInvalido("O molde precisa ser um objeto JSON.")
    try:
        tamanho = len(json.dumps(molde, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):
        raise MoldeInvalido("O molde precisa ser um objeto JSON.") from None
    if tamanho > pt.MAX_TEMPLATE_BYTES:
        raise MoldeInvalido("O molde passa de 256 KB.")
    _chaves(molde, "")

    pedido = molde.get("pedido")
    if not isinstance(pedido, dict):
        raise MoldeInvalido("Falta o campo pedido no molde.")
    _chaves(pedido, "pedido")
    if pedido.get("metodo", "POST") != "POST":
        raise MoldeInvalido("pedido.metodo precisa ser POST.")
    pt._conferir_caminho_do_pedido(pedido.get("caminho"), chave_no_endereco)
    pt._conferir_cabecalhos(pedido.get("cabecalhos", {}))
    if not isinstance(pedido.get("corpo"), dict):
        raise MoldeInvalido("Falta o campo pedido.corpo no molde.")
    if "textos" not in _variaveis_em(pedido["corpo"], "pedido.corpo"):
        raise MoldeInvalido("pedido.corpo precisa usar {{textos}}.")
    if "item" in pedido:
        if not isinstance(pedido["item"], dict):
            raise MoldeInvalido("pedido.item precisa ser um objeto.")
        if "texto" not in _variaveis_em(pedido["item"], "pedido.item"):
            raise MoldeInvalido("pedido.item precisa usar {{texto}}.")
    for lugar, valor in (("pedido.corpo", pedido["corpo"]), ("pedido.item", pedido.get("item"))):
        if any("{chave}" in t for t in pt._textos(valor)):
            raise MoldeInvalido(
                "A variável {chave} só pode ser usada em pedido.cabecalhos ou depois do ? em pedido.caminho."
            )

    resposta = molde.get("resposta")
    if not isinstance(resposta, dict):
        raise MoldeInvalido("Falta o campo resposta no molde.")
    _chaves(resposta, "resposta")
    if "vetores" not in resposta:
        raise MoldeInvalido("Falta o campo resposta.vetores no molde.")
    for campo in ("vetores", "erro_mensagem"):
        if campo in resposta:
            try:
                pt.analisar_caminho(resposta[campo])
            except ValueError:
                raise MoldeInvalido(f"resposta.{campo} tem um caminho inválido.") from None
    # Tokens de cada lote, nos mesmos campos do molde de conversa.
    pt._conferir_uso(resposta.get("uso"))

    lote = molde.get("lote_maximo")
    if isinstance(lote, bool) or not isinstance(lote, int) or not 1 <= lote <= LOTE_MAXIMO:
        raise MoldeInvalido(f"lote_maximo precisa ser um número de 1 a {LOTE_MAXIMO}.")

    tipos = molde.get("tipos")
    if tipos is not None:
        if not isinstance(tipos, dict):
            raise MoldeInvalido("tipos precisa ser um objeto.")
        _chaves(tipos, "tipos")
        if not all(isinstance(v, str) and 0 < len(v) <= 80 for v in tipos.values()):
            raise MoldeInvalido("tipos.documento e tipos.pergunta precisam ser textos curtos.")

    for lugar in ("resposta", "tipos", "modelos"):
        if any("{{" in t for t in pt._textos(molde.get(lugar))):
            raise MoldeInvalido(f"{lugar} não aceita variáveis.")
    if "modelos" in molde:
        pt._conferir_modelos(molde["modelos"], chave_no_endereco)
    return molde


def e_molde_de_embeddings(molde) -> bool:
    return isinstance(molde, dict) and "lote_maximo" in molde and "mensagens" not in molde


def montar_corpo(molde: dict, *, modelo: str, textos: list[str], tipo: str, dimensoes: int | None) -> dict:
    """Corpo do pedido para um lote. tipo: "documento" ou "pergunta"."""

    pedido = molde["pedido"]
    valor_tipo = (molde.get("tipos") or {}).get(tipo)
    comuns = {"modelo": modelo, "tipo": valor_tipo, "dimensoes": dimensoes}
    if "item" in pedido:
        lista = [pt.preencher(pedido["item"], {**comuns, "texto": t}) for t in textos]
    else:
        lista = list(textos)
    return pt.preencher(pedido["corpo"], {**comuns, "textos": lista}) or {}


def ler_vetores(molde: dict, resposta, *, esperados: int) -> list[list[float]]:
    """
    Lista de vetores na ordem dos textos. Recusa (ValueError) quantidade
    diferente, número inválido ou vetores de tamanhos diferentes.
    """

    vetores = pt.ler(resposta, molde["resposta"]["vetores"])
    if not isinstance(vetores, list) or len(vetores) != esperados:
        quantos = len(vetores) if isinstance(vetores, list) else 0
        raise ValueError(f"O provedor devolveu {quantos} vetores para {esperados} textos.")
    tamanho = None
    saida = []
    for vetor in vetores:
        if (
            not isinstance(vetor, list)
            or not 1 <= len(vetor) <= MAX_DIMENSOES
            or not all(isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) for n in vetor)
        ):
            raise ValueError("O provedor devolveu um vetor inválido.")
        if tamanho is None:
            tamanho = len(vetor)
        elif len(vetor) != tamanho:
            raise ValueError("O provedor devolveu vetores de tamanhos diferentes.")
        saida.append([float(n) for n in vetor])
    return saida
