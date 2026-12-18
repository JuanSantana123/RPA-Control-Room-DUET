"""
Molde de um banco de vetores por HTTP (JSON livre, editável na tela).

Diz como falar com qualquer serviço de vetores (Qdrant, Pinecone,
Weaviate, Milvus, Chroma ou outro): nenhum fica fixo no código.

    {
      "cabecalhos": {"api-key": "{chave}"},
      "resposta": {"erro_mensagem": "status.error"},      # opcional
      "operacoes": {
        "testar":           {"metodo": "GET", "caminho": "/collections"},
        "criar_colecao":    {...},                         # opcional
        "gravar":           {..., "ponto": {...}, "lote_maximo": 100},
        "buscar":           {..., "resultado": {"lista": "result", "id": "id"}},
        "apagar_documento": {...},
        "apagar_colecao":   {...}                          # opcional
      }
    }

Cada operação: metodo (GET, POST, PUT, PATCH, DELETE), caminho, corpo
(opcional) e status_ok (opcional: outros códigos HTTP que contam como
sucesso, ex.: 409 em "criar coleção que já existe").

Variáveis (cada uma ocupa o valor inteiro do campo):
    caminho (em qualquer operação): {{colecao}}; em apagar_documento
        também {{documento_id}}. Vão codificadas no endereço.
    criar_colecao.corpo: {{colecao}} {{dimensoes}}
    gravar.corpo: {{colecao}} {{pontos}}  (a lista de pontos preenchidos)
    gravar.ponto: {{id}} {{id_texto}} {{vetor}} {{documento_id}}
        {{documento_id_texto}} {{base_id}} {{colecao}}
    buscar.corpo: {{colecao}} {{vetor}} {{limite}}
    apagar_documento.corpo: {{colecao}} {{documento_id}} {{documento_id_texto}}
    apagar_colecao.corpo: {{colecao}}

O banco guarda só o id do trecho, o id do documento e o vetor. A busca
lê só os ids, na ordem devolvida: o texto vem do banco principal.
A {chave} só vai nos cabeçalhos ou depois do ? no caminho.
"""

from __future__ import annotations

import copy
import json
from urllib.parse import quote

from baboon import provider_template as pt
from baboon.provider_template import MoldeInvalido

METODOS = ("GET", "POST", "PUT", "PATCH", "DELETE")
LOTE_PADRAO = 100
LOTE_MAXIMO = 1000

OBRIGATORIAS = ("testar", "gravar", "buscar", "apagar_documento")
OPCIONAIS = ("criar_colecao", "apagar_colecao")

_CHAVES_DO_MOLDE = {"cabecalhos", "resposta", "operacoes"}
_CHAVES_DA_OPERACAO = {"metodo", "caminho", "corpo", "status_ok"}
_EXTRAS = {"gravar": {"ponto", "lote_maximo"}, "buscar": {"resultado"}}

_VARIAVEIS_DO_CORPO = {
    "testar": set(),
    "criar_colecao": {"colecao", "dimensoes"},
    "gravar": {"colecao", "pontos"},
    "buscar": {"colecao", "vetor", "limite"},
    "apagar_documento": {"colecao", "documento_id", "documento_id_texto"},
    "apagar_colecao": {"colecao"},
}
_VARIAVEIS_DO_PONTO = {"id", "id_texto", "vetor", "documento_id", "documento_id_texto", "base_id", "colecao"}
_VARIAVEIS_DO_CAMINHO = {"colecao"}
_EXEMPLOS_DO_CAMINHO = {"{{colecao}}": "colecao", "{{documento_id}}": "1"}


def _variaveis_em(valor, aceitas: set[str], lugar: str) -> set[str]:
    nomes = set()
    for nome, argumento in pt._variaveis(valor):
        if nome not in aceitas or argumento is not None:
            raise MoldeInvalido(f"A variável {{{{{nome}}}}} não é aceita em {lugar}.")
        nomes.add(nome)
    return nomes


def _conferir_caminho(caminho, nome: str, chave_no_endereco: bool) -> None:
    lugar = f"operacoes.{nome}.caminho"
    if not isinstance(caminho, str):
        raise MoldeInvalido(f"{lugar} precisa ser um texto.")
    aceitas = {"{{colecao}}"} | ({"{{documento_id}}"} if nome == "apagar_documento" else set())
    exemplo = caminho
    for variavel in aceitas:
        exemplo = exemplo.replace(variavel, _EXEMPLOS_DO_CAMINHO[variavel])
    if "{{" in exemplo or "}}" in exemplo:
        permitidas = " e ".join(sorted(aceitas))
        raise MoldeInvalido(f"{lugar} só aceita {permitidas}.")
    try:
        pt._conferir_caminho_do_pedido(exemplo, chave_no_endereco)
    except MoldeInvalido as erro:
        raise MoldeInvalido(str(erro).replace("pedido.caminho", lugar)) from None


def _conferir_operacao(nome: str, operacao, chave_no_endereco: bool) -> None:
    lugar = f"operacoes.{nome}"
    if not isinstance(operacao, dict):
        raise MoldeInvalido(f"{lugar} precisa ser um objeto.")
    for chave in operacao:
        if chave not in _CHAVES_DA_OPERACAO | _EXTRAS.get(nome, set()):
            raise MoldeInvalido(f"O campo {lugar}.{chave} não existe no molde do banco de vetores.")
    if operacao.get("metodo") not in METODOS:
        raise MoldeInvalido(f"{lugar}.metodo precisa ser {', '.join(METODOS)}.")
    _conferir_caminho(operacao.get("caminho"), nome, chave_no_endereco)
    if "corpo" in operacao:
        if operacao["metodo"] == "GET":
            raise MoldeInvalido(f"{lugar}: GET não leva corpo.")
        if not isinstance(operacao["corpo"], (dict, list)):
            raise MoldeInvalido(f"{lugar}.corpo precisa ser um objeto ou uma lista.")
        usadas = _variaveis_em(operacao["corpo"], _VARIAVEIS_DO_CORPO[nome], f"{lugar}.corpo")
        if nome == "gravar" and "pontos" not in usadas:
            raise MoldeInvalido("operacoes.gravar.corpo precisa usar {{pontos}}.")
        if nome == "buscar" and "vetor" not in usadas:
            raise MoldeInvalido("operacoes.buscar.corpo precisa usar {{vetor}}.")
    elif nome in ("gravar", "buscar"):
        raise MoldeInvalido(f"Falta o campo {lugar}.corpo no molde.")
    status_ok = operacao.get("status_ok", [])
    if not isinstance(status_ok, list) or not all(
        isinstance(c, int) and not isinstance(c, bool) and 200 <= c <= 599 for c in status_ok
    ):
        raise MoldeInvalido(f"{lugar}.status_ok precisa ser uma lista de códigos HTTP.")
    if any("{chave}" in t for t in pt._textos(operacao.get("corpo"))):
        raise MoldeInvalido("A variável {chave} só pode ser usada nos cabeçalhos ou depois do ? no caminho.")

    if nome == "gravar":
        ponto = operacao.get("ponto")
        if not isinstance(ponto, dict):
            raise MoldeInvalido("Falta o campo operacoes.gravar.ponto no molde.")
        usadas = _variaveis_em(ponto, _VARIAVEIS_DO_PONTO, "operacoes.gravar.ponto")
        if "vetor" not in usadas or not usadas & {"id", "id_texto"}:
            raise MoldeInvalido("operacoes.gravar.ponto precisa usar {{vetor}} e {{id}} (ou {{id_texto}}).")
        lote = operacao.get("lote_maximo", LOTE_PADRAO)
        if isinstance(lote, bool) or not isinstance(lote, int) or not 1 <= lote <= LOTE_MAXIMO:
            raise MoldeInvalido(f"operacoes.gravar.lote_maximo precisa ser um número de 1 a {LOTE_MAXIMO}.")
    if nome == "buscar":
        resultado = operacao.get("resultado")
        if not isinstance(resultado, dict) or set(resultado) != {"lista", "id"}:
            raise MoldeInvalido('operacoes.buscar.resultado precisa de "lista" e "id".')
        for campo in ("lista", "id"):
            valor = resultado[campo]
            if not isinstance(valor, str) or (campo == "lista" and not valor):
                raise MoldeInvalido(f"operacoes.buscar.resultado.{campo} precisa ser um caminho.")
            if valor:
                try:
                    pt.analisar_caminho(valor)
                except ValueError:
                    raise MoldeInvalido(f"operacoes.buscar.resultado.{campo} tem um caminho inválido.") from None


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
    for chave in molde:
        if chave not in _CHAVES_DO_MOLDE:
            raise MoldeInvalido(f"O campo {chave} não existe no molde do banco de vetores.")
    pt._conferir_cabecalhos(molde.get("cabecalhos", {}), "cabecalhos")
    resposta = molde.get("resposta", {})
    if not isinstance(resposta, dict) or set(resposta) - {"erro_mensagem"}:
        raise MoldeInvalido('resposta só aceita "erro_mensagem".')
    if "erro_mensagem" in resposta:
        try:
            pt.analisar_caminho(resposta["erro_mensagem"])
        except (TypeError, ValueError):
            raise MoldeInvalido("resposta.erro_mensagem tem um caminho inválido.") from None
    operacoes = molde.get("operacoes")
    if not isinstance(operacoes, dict):
        raise MoldeInvalido("Falta o campo operacoes no molde.")
    for nome in operacoes:
        if nome not in OBRIGATORIAS + OPCIONAIS:
            raise MoldeInvalido(f"A operação {nome} não existe no molde do banco de vetores.")
    for nome in OBRIGATORIAS:
        if nome not in operacoes:
            raise MoldeInvalido(f"Falta a operação {nome} no molde.")
    for nome, operacao in operacoes.items():
        _conferir_operacao(nome, operacao, chave_no_endereco)
    return molde


def tem_operacao(molde: dict, nome: str) -> bool:
    return nome in (molde.get("operacoes") or {})


def lote_de_gravacao(molde: dict) -> int:
    return molde["operacoes"]["gravar"].get("lote_maximo", LOTE_PADRAO)


def status_aceitos(molde: dict, nome: str) -> tuple[int, ...]:
    return tuple(molde["operacoes"][nome].get("status_ok", []))


def montar(molde: dict, nome: str, variaveis: dict) -> tuple[str, str, dict | list | None]:
    """(método, caminho preenchido, corpo preenchido ou None)."""

    operacao = molde["operacoes"][nome]
    caminho = operacao["caminho"]
    for variavel in ("colecao", "documento_id"):
        if variavel in variaveis:
            caminho = caminho.replace("{{" + variavel + "}}", quote(str(variaveis[variavel]), safe=""))
    corpo = None
    if "corpo" in operacao:
        corpo = pt.preencher(copy.deepcopy(operacao["corpo"]), variaveis)
        if corpo is None:
            corpo = {} if isinstance(operacao["corpo"], dict) else []
    return operacao["metodo"], caminho, corpo


def montar_ponto(molde: dict, variaveis: dict) -> dict:
    return pt.preencher(copy.deepcopy(molde["operacoes"]["gravar"]["ponto"]), variaveis) or {}


def _como_id(valor) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if valor > 0 else None
    if isinstance(valor, str) and valor.isdigit() and len(valor) <= 19:
        numero = int(valor)
        return numero if numero > 0 else None
    return None


def ler_ids(molde: dict, resposta) -> list[int]:
    """Ids de trecho na ordem da resposta. Ids que não são números somem."""

    resultado = molde["operacoes"]["buscar"]["resultado"]
    lista = pt.ler(resposta, resultado["lista"])
    if not isinstance(lista, list):
        return []
    ids: list[int] = []
    for item in lista:
        valor = pt.ler(item, resultado["id"]) if resultado["id"] else item
        numero = _como_id(valor)
        if numero is not None and numero not in ids:
            ids.append(numero)
    return ids


# Moldes prontos entram aqui só depois de conferidos na documentação
# oficial de cada serviço. Cada um: {"name", "base_url", "template"}.
# São pontos de partida editáveis na tela; nenhum fica fixo.
MOLDES_PRONTOS: dict[str, dict] = {}


def molde_pronto(nome: str) -> dict:
    return copy.deepcopy(MOLDES_PRONTOS[nome]["template"])
