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

Sem a seção "espera", o serviço precisa devolver o texto na própria
resposta. Com ela, o Lion (ou a máquina de IA) envia, espera e busca o
resultado (baboon.document_wait); resposta.texto vale para a resposta final:

    "espera": {
      "cabecalho": "Operation-Location",   # onde veio o endereço de acompanhamento
                                           # ou "campo": "urls.get" (no JSON)
                                           # ou "caminho": "/jobs/{id}" com "id": "job.id"
      "resultado": "/jobs/{id}/result",    # opcional, só com "caminho"
      "status": "status",
      "pronto": ["succeeded"],
      "falhou": ["failed"],
      "intervalo_segundos": 3,             # opcional
      "tempo_maximo_segundos": 600         # opcional
    }
"""

from __future__ import annotations

import base64
import json

from baboon import document_wait
from baboon import provider_template as pt
from baboon.provider_template import MoldeInvalido

TIPO_MIME = "application/pdf"

_CHAVES = {
    "": {"pedido", "resposta", "modelos", "espera"},
    "pedido": {"metodo", "caminho", "cabecalhos", "corpo"},
    "resposta": {"texto", "erro_mensagem"},
    "espera": {
        "cabecalho", "campo", "caminho", "id", "resultado", "status", "pronto", "falhou",
        "intervalo_segundos", "tempo_maximo_segundos",
    },
}
# Uma destas formas diz onde acompanhar.
_FORMAS_DE_ACOMPANHAR = ("cabecalho", "campo", "caminho")
FAIXA_INTERVALO = (1, 300)
FAIXA_TEMPO_MAXIMO = (10, 1800)
_DO_DOCUMENTO = {"documento", "documento_data_url"}
_VARIAVEIS = {"modelo", "tipo_mime"} | _DO_DOCUMENTO


def _chaves(objeto: dict, lugar: str) -> None:
    for chave in objeto:
        if chave not in _CHAVES[lugar]:
            onde = f"{lugar}.{chave}" if lugar else chave
            raise MoldeInvalido(f"O campo {onde} não existe no molde de documentos.")


def _passos(caminho, lugar: str) -> list[tuple]:
    """Caminho simples (campos e posições): aponta um valor só."""

    try:
        passos = pt.analisar_caminho(caminho)
    except ValueError:
        passos = []
    if not passos or any(p[0] not in ("campo", "indice") for p in passos):
        raise MoldeInvalido(f"{lugar} tem um caminho inválido. Use campos, como job.status.")
    return passos


def _conferir_caminho_com_id(caminho, lugar: str, chave_no_endereco: bool) -> None:
    try:
        if not isinstance(caminho, str) or "{id}" not in caminho:
            raise MoldeInvalido("sem id")
        pt._conferir_caminho_do_pedido(caminho.replace("{id}", "id"), chave_no_endereco)
    except MoldeInvalido:
        raise MoldeInvalido(
            f"{lugar} precisa começar com /, ter {{id}} e, fora isso, seguir as regras de pedido.caminho."
        ) from None


def _conferir_espera(espera, chave_no_endereco: bool) -> None:
    if not isinstance(espera, dict):
        raise MoldeInvalido("espera precisa ser um objeto.")
    _chaves(espera, "espera")
    formas = [f for f in _FORMAS_DE_ACOMPANHAR if f in espera]
    if len(formas) != 1:
        raise MoldeInvalido("espera precisa de um destes campos, e só um: cabecalho, campo ou caminho.")
    forma = formas[0]
    if forma == "cabecalho":
        nome = espera["cabecalho"]
        if not isinstance(nome, str) or not pt._CABECALHO_NOME.match(nome):
            raise MoldeInvalido("espera.cabecalho precisa ser o nome de um cabeçalho da resposta.")
    elif forma == "campo":
        _passos(espera["campo"], "espera.campo")
    else:
        _conferir_caminho_com_id(espera["caminho"], "espera.caminho", chave_no_endereco)
        _passos(espera.get("id"), "espera.id")
    for campo in ("id", "resultado"):
        if campo in espera and forma != "caminho":
            raise MoldeInvalido(f"espera.{campo} só vale junto com espera.caminho.")
    if "resultado" in espera:
        _conferir_caminho_com_id(espera["resultado"], "espera.resultado", chave_no_endereco)
    _passos(espera.get("status"), "espera.status")
    for campo in ("pronto", "falhou"):
        valores = espera.get(campo)
        if (not isinstance(valores, list) or not 1 <= len(valores) <= 20
                or not all(isinstance(v, str) and v.strip() and len(v) <= 100 for v in valores)):
            raise MoldeInvalido(f"espera.{campo} precisa ser uma lista de textos, como no status do provedor.")
    if {v.lower() for v in espera["pronto"]} & {v.lower() for v in espera["falhou"]}:
        raise MoldeInvalido("espera.falhou repete um valor de espera.pronto.")
    for campo, (menor, maior) in (
        ("intervalo_segundos", FAIXA_INTERVALO), ("tempo_maximo_segundos", FAIXA_TEMPO_MAXIMO),
    ):
        valor = espera.get(campo, menor)
        if isinstance(valor, bool) or not isinstance(valor, int) or not menor <= valor <= maior:
            raise MoldeInvalido(f"espera.{campo} precisa ser um número inteiro de {menor} a {maior}.")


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
    if "espera" in molde:
        _conferir_espera(molde["espera"], chave_no_endereco)
    for lugar in ("resposta", "modelos", "espera"):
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


def plano_da_espera(molde: dict) -> dict | None:
    """A seção "espera" pronta para document_wait, ou None."""

    espera = molde.get("espera")
    if not espera:
        return None
    plano = {
        "status": pt.analisar_caminho(espera["status"]),
        "pronto": [v.strip().lower() for v in espera["pronto"]],
        "falhou": [v.strip().lower() for v in espera["falhou"]],
        "intervalo": espera.get("intervalo_segundos", document_wait.INTERVALO_PADRAO_SEGUNDOS),
        "tempo_maximo": espera.get("tempo_maximo_segundos", document_wait.TEMPO_MAXIMO_PADRAO_SEGUNDOS),
    }
    if "cabecalho" in espera:
        plano["cabecalho"] = espera["cabecalho"]
    for campo in ("campo", "id"):
        if campo in espera:
            plano[campo] = pt.analisar_caminho(espera[campo])
    return plano


def ler_textos(molde: dict, resposta) -> list[str]:
    """Um texto por página (ou um só). ValueError se não veio texto no lugar."""

    valor = pt.ler(resposta, molde["resposta"]["texto"])
    textos = [valor] if isinstance(valor, str) else valor
    if not isinstance(textos, list) or not textos or not all(isinstance(t, str) for t in textos):
        raise ValueError("resposta.texto")
    return textos
