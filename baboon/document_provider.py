"""
Leitura de PDF por um provedor externo, pelo molde (baboon.document_template).

O chamador decide de onde o pedido sai: transport=None sai deste servidor
e o transporte de ai_remote sai de uma máquina de IA.
"""

from __future__ import annotations

import json

import httpx2

from baboon import ai_provider, document_wait, knowledge_extract
from baboon import document_template as molde_doc
from baboon.ai_provider import ProviderError

# Um serviço de leitura pode levar bem mais que uma pergunta curta.
TIMEOUT_SECONDS = 180
TEXTO_DE_TESTE = "Teste de leitura do SAVANNAZ."


_DETALHES_DA_ESPERA = {"espera_sem_status": "espera.status"}


def _pelo_lion(transport):
    """Envio de document_wait saindo deste servidor."""

    def enviar(metodo, url, cabecalhos, corpo, tempo, limite):
        try:
            with httpx2.Client(
                timeout=httpx2.Timeout(tempo, connect=10.0), follow_redirects=False, transport=transport,
            ) as cliente, cliente.stream(metodo, url, headers=cabecalhos, content=corpo) as resposta:
                dados = bytearray()
                for parte in resposta.iter_bytes():
                    dados += parte
                    if len(dados) > limite:
                        raise document_wait.Falha("grande")
                return resposta.status_code, {k.lower(): v for k, v in resposta.headers.items()}, bytes(dados)
        except httpx2.TimeoutException:
            raise document_wait.Falha("tempo") from None
        except (httpx2.HTTPError, httpx2.InvalidURL):
            raise document_wait.Falha("rede") from None

    return enviar


def _erro_da_espera(template: dict, api_key: str | None, falha: str, corpo: bytes) -> ProviderError:
    if falha in ("rede", "tempo", "grande"):
        return ProviderError({"rede": "sem_conexao", "tempo": "tempo_ia", "grande": "resposta_grande"}[falha])
    detalhe = _DETALHES_DA_ESPERA.get(falha)
    if falha == "espera_sem_endereco":
        espera = template["espera"]
        detalhe = "espera." + next(c for c in ("cabecalho", "campo", "id") if c in espera)
    erro = ProviderError(falha, detalhe)
    if corpo:
        erro.mensagem = _motivo(template, api_key, 200, corpo)
    return erro


def _motivo(template: dict, api_key: str | None, status: int, corpo: bytes) -> str:
    return ai_provider._registrar_erro(
        template, status, httpx2.Response(status, content=corpo), ai_provider._segredos_da_chave(api_key))


def _enviar_e_esperar(template, base_url, api_key, corpo, espera, transport) -> dict:
    """Envia, acompanha e devolve a resposta final do serviço."""

    secao = template["espera"]
    pedido = {
        "url": ai_provider._url(template, base_url, api_key),
        "cabecalhos": ai_provider._cabecalhos(template, api_key),
    }
    for campo, nome in (("caminho", "url_status"), ("resultado", "url_resultado")):
        if campo in secao:
            pedido[nome] = ai_provider._url(template, base_url, api_key, caminho=secao[campo])
    na_maquina = getattr(transport, "enviar_e_esperar", None)
    try:
        if na_maquina is not None:
            cabecalho, conteudo = na_maquina(pedido, corpo, espera)
        else:
            cabecalho, conteudo = document_wait.executar(
                _pelo_lion(transport), pedido, json.dumps(corpo).encode("utf-8"), espera,
                document_wait.MAX_RESULTADO_BYTES)
    except document_wait.Falha as falha:
        raise _erro_da_espera(template, api_key, falha.tipo, falha.corpo) from None
    status = cabecalho["status"]
    if not 200 <= status < 300:
        mensagem = _motivo(template, api_key, status, conteudo)
        erro = ai_provider._erro_http(status, mensagem)
        if cabecalho.get("consulta") and status not in (401, 402, 403, 429) and status < 500:
            erro = ProviderError("espera_recusada")
        erro.mensagem = mensagem
        raise erro
    try:
        dados = json.loads(conteudo)
    except ValueError:
        dados = None
    if not isinstance(dados, dict):
        raise ProviderError("provedor_indisponivel")
    return dados


def ler_pdf(
    template: dict,
    api_key: str | None,
    model: str,
    base_url: str,
    conteudo: bytes,
    *,
    transport=None,
    timeout: float = TIMEOUT_SECONDS,
    limite_bytes: int | None = None,
) -> knowledge_extract.Extraido:
    """Texto do PDF, por página quando o serviço separa.

    limite_bytes: maior corpo que o caminho escolhido aceita. Acima dele
    nada é enviado."""

    corpo = molde_doc.montar_corpo(template, modelo=model, conteudo=conteudo)
    if limite_bytes is not None and len(json.dumps(corpo)) > limite_bytes:
        raise ProviderError("documento_grande_ia")
    espera = molde_doc.plano_da_espera(template)
    if espera:
        dados = _enviar_e_esperar(template, base_url, api_key, corpo, espera, transport)
    else:
        dados = ai_provider._enviar(template, base_url, api_key, corpo, timeout, transport, [])
    try:
        textos = molde_doc.ler_textos(template, dados)
    except ValueError:
        raise ProviderError("documento_sem_texto", "resposta.texto") from None
    return knowledge_extract._paginas(textos)


def _pdf_de_teste() -> bytes:
    """PDF de uma página com uma linha de texto."""

    linha = f"BT /F1 18 Tf 72 720 Td ({TEXTO_DE_TESTE}) Tj ET".encode("ascii")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n%b\nendstream" % (len(linha), linha),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    saida = bytearray(b"%PDF-1.4\n")
    posicoes = []
    for numero, objeto in enumerate(objetos, start=1):
        posicoes.append(len(saida))
        saida += b"%d 0 obj\n%b\nendobj\n" % (numero, objeto)
    inicio = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    for posicao in posicoes:
        saida += b"%010d 00000 n \n" % posicao
    saida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, inicio)
    return bytes(saida)


def testar_conexao(template: dict, api_key: str | None, model: str, base_url: str, transport=None) -> int:
    """Lê um PDF pequeno de verdade. Devolve quantas páginas vieram com texto."""

    lido = ler_pdf(template, api_key, model, base_url, _pdf_de_teste(), transport=transport)
    if not lido.unidades:
        raise ProviderError("documento_sem_texto", "resposta.texto")
    return len(lido.unidades)
