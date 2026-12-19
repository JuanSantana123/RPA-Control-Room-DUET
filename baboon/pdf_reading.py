"""Leitura de arquivos das bases e dos anexos, com o leitor de PDF
escolhido em Configurações › Conhecimento.

Duas escolhas independentes:
- onde: "lion" (este servidor) ou "cheetah" (uma máquina de IA);
- qual leitor: pypdf, pdfminer, pypdfium2 ou "externo" (provedor de
  documentos, molde livre).

Só o PDF passa pela escolha; os outros tipos são lidos aqui, como
sempre. Se o leitor escolhido falhar, a falha aparece: nunca troca
sozinho para outro leitor ou outro lugar.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from baboon import ai_provider, ai_remote, document_provider, knowledge_extract, pdf_remote
from baboon.pdf_remote import LeitorIndisponivel
from core.db_wait import soltar_banco


def configuracao(db: Session) -> dict:
    from baboon import assistants_service as service

    valores = service._valores_configurados(db)
    return {campo: valores[campo] for campo in service.CAMPOS_DO_LEITOR_PDF}


def _transporte_do_lion():
    """None: o pedido sai direto deste servidor."""

    return None


def transporte(db: Session):
    """De onde sai o pedido ao leitor externo, conforme Configurações."""

    if configuracao(db)["pdf_reader_location"] == "cheetah":
        return ai_remote.criar_transporte(db, limite_pedido=ai_remote.MAX_PEDIDO_DOCUMENTO_BYTES)
    return _transporte_do_lion()


def _pelo_provedor(db: Session, config: dict, conteudo: bytes) -> knowledge_extract.Extraido:
    from baboon import assistants_service as service
    from models import BaboonAiProvider

    linha = db.get(BaboonAiProvider, config["pdf_reader_provider_id"]) if config["pdf_reader_provider_id"] else None
    if linha is None:
        raise LeitorIndisponivel("Leitor de PDF: escolha o provedor de documentos em Configurações.")
    try:
        usado = service._provedor_com_chave(db, linha)
        saida = transporte(db)
        soltar_banco(db)
        return document_provider.ler_pdf(
            usado.template, usado.api_key, usado.model, usado.base_url, conteudo, transport=saida,
            limite_bytes=ai_remote.MAX_PEDIDO_DOCUMENTO_BYTES if config["pdf_reader_location"] == "cheetah" else None,
        )
    except ai_provider.ProviderError as erro:
        if erro.code == "pedido_grande_ia":
            # Recusa da máquina (Cheetah antigo): a mensagem fala do PDF.
            erro = ai_provider.ProviderError("documento_grande_ia")
        # Sem o que o provedor disse: quem lê isto pode não configurar.
        raise LeitorIndisponivel(f"Leitor de PDF: {service.mensagem_do_provedor(erro)}") from erro
    except service.AssistantServiceError as erro:
        raise LeitorIndisponivel(
            "Leitor de PDF: a configuração do provedor de documentos precisa de ajuste. Avise a TI."
        ) from erro


def extrair(db: Session, tipo: str, conteudo: bytes) -> knowledge_extract.Extraido:
    if tipo != "pdf":
        return knowledge_extract.extrair(tipo, conteudo)
    config = configuracao(db)
    leitor = config["pdf_reader"]
    if config["pdf_reader_location"] == "lion" and leitor in knowledge_extract.LEITORES_PDF:
        return knowledge_extract.extrair(tipo, conteudo, leitor_pdf=leitor)
    if leitor == "externo":
        return _pelo_provedor(db, config, conteudo)
    executor = pdf_remote.criar_executor(db)
    soltar_banco(db)
    return pdf_remote.ler_pdf(executor, leitor, conteudo)
