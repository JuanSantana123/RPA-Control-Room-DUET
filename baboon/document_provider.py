"""
Leitura de PDF por um provedor externo, pelo molde (baboon.document_template).

O chamador decide de onde o pedido sai: transport=None sai deste servidor
e o transporte de ai_remote sai de uma máquina de IA.
"""

from __future__ import annotations

import json

from baboon import ai_provider, knowledge_extract
from baboon import document_template as molde_doc
from baboon.ai_provider import ProviderError

# Um serviço de leitura pode levar bem mais que uma pergunta curta.
TIMEOUT_SECONDS = 180
TEXTO_DE_TESTE = "Teste de leitura do SAVANNAZ."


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
