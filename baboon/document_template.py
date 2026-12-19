"""
Molde de um provedor de documentos (JSON livre, editável na tela).

Diz como enviar um PDF a um serviço que devolve o texto e onde ler a
resposta. Nenhum serviço fica fixo no código.

    {
      "pedido": {
        "metodo": "POST",
        "caminho": "/ocr",
        "cabecalhos": {"Authorization": "Bearer {chave}"},
        "corpo": {"model": "{{modelo}}", "file": "{{documento}}"}
      },
      "resposta": {"texto": "pages[*].markdown", "erro_mensagem": "error.message"},
      "modelos": {...}                # opcional, como no molde de conversa
    }

Variáveis de pedido.corpo:
    {{modelo}}
    {{documento}}           o PDF em base64
    {{documento_data_url}}  o mesmo, como data:application/pdf;base64,...
    {{tipo_mime}}           application/pdf
resposta.texto aponta um texto único ou uma lista com um texto por página.
A {chave} só vai nos cabeçalhos ou depois do ? no caminho.

O serviço precisa devolver o texto na própria resposta.
"""

from __future__ import annotations

import base64
import json

from baboon import provider_template as pt
from baboon.provider_template import MoldeInvalido

TIPO_MIME = "application/pdf"

_CHAVES = {
    "": {"pedido", "resposta", "modelos"},
    "pedido": {"metodo", "caminho", "cabecalhos", "corpo"},
    "resposta": {"texto", "erro_mensagem"},
}
_DO_DOCUMENTO = {"documento", "documento_data_url"}
_VARIAVEIS = {"modelo", "tipo_mime"} | _DO_DOCUMENTO


def _chaves(objeto: dict, lugar: str) -> None:
    for chave in objeto:
        if chave not in _CHAVES[lugar]:
            onde = f"{lugar}.{chave}" if lugar else chave
            raise MoldeInvalido(f"O campo {onde} não existe no molde de documentos.")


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
    nomes = set()
    for nome, argumento in pt._variaveis(pedido["corpo"]):
        if nome not in _VARIAVEIS or argumento is not None:
            raise MoldeInvalido(f"A variável {{{{{nome}}}}} não é aceita em pedido.corpo.")
        nomes.add(nome)
    if not nomes & _DO_DOCUMENTO:
        raise MoldeInvalido("pedido.corpo precisa usar {{documento}} ou {{documento_data_url}}.")
    if any("{chave}" in t for t in pt._textos(pedido["corpo"])):
        raise MoldeInvalido(
            "A variável {chave} só pode ser usada em pedido.cabecalhos ou depois do ? em pedido.caminho."
        )

    resposta = molde.get("resposta")
    if not isinstance(resposta, dict):
        raise MoldeInvalido("Falta o campo resposta no molde.")
    _chaves(resposta, "resposta")
    if "texto" not in resposta:
        raise MoldeInvalido("Falta o campo resposta.texto no molde.")
    for campo in resposta:
        try:
            pt.analisar_caminho(resposta[campo])
        except ValueError:
            raise MoldeInvalido(f"resposta.{campo} tem um caminho inválido.") from None
    for lugar in ("resposta", "modelos"):
        if any("{{" in t for t in pt._textos(molde.get(lugar))):
            raise MoldeInvalido(f"{lugar} não aceita variáveis.")
    if "modelos" in molde:
        pt._conferir_modelos(molde["modelos"], chave_no_endereco)
    return molde


def montar_corpo(molde: dict, *, modelo: str, conteudo: bytes) -> dict:
    em_base64 = base64.b64encode(conteudo).decode("ascii")
    return pt.preencher(molde["pedido"]["corpo"], {
        "modelo": modelo,
        "documento": em_base64,
        "documento_data_url": f"data:{TIPO_MIME};base64,{em_base64}",
        "tipo_mime": TIPO_MIME,
    }) or {}


def ler_textos(molde: dict, resposta) -> list[str]:
    """Um texto por página (ou um só). ValueError se não veio texto no lugar."""

    valor = pt.ler(resposta, molde["resposta"]["texto"])
    textos = [valor] if isinstance(valor, str) else valor
    if not isinstance(textos, list) or not textos or not all(isinstance(t, str) for t in textos):
        raise ValueError("resposta.texto")
    return textos
