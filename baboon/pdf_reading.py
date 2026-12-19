"""Leitura dos arquivos das bases e dos anexos, e dos sites das bases,
conforme Configurações › Conhecimento.

Duas escolhas independentes:
- onde: "cheetah" (uma máquina de IA) ou "lion" (este servidor), para
  todo tipo de arquivo e para os sites;
- qual leitor de PDF: pypdf, pdfminer, pypdfium2 ou "externo"
  (provedor de documentos, molde livre).

Se a leitura falhar, a falha aparece: nunca troca sozinha para outro
leitor ou outro lugar.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from baboon import (
    ai_provider,
    ai_remote,
    document_provider,
    document_remote,
    document_template,
    document_wait,
    knowledge_extract,
    pdf_custom,
    pdf_remote,
)
from baboon.pdf_remote import LeitorIndisponivel, MaquinaNaoRespondeu, SemMaquinaDeIA
from core.db_wait import soltar_banco


def configuracao(db: Session) -> dict:
    from baboon import assistants_service as service

    valores = service._valores_configurados(db)
    return {campo: valores[campo] for campo in service.CAMPOS_DO_LEITOR_PDF}


def tetos() -> list[dict]:
    """O maior arquivo e a maior página que cada opção lê, em MB.

    None: a opção não tem teto próprio, vale só o campo de Configurações."""

    from baboon import assistants_service as service

    def teto(onde: str, bytes_: int) -> int | None:
        return bytes_ // (1024 * 1024) if onde == "cheetah" else None

    return [
        {
            "location": onde,
            "reader": leitor,
            "file_max_mb": teto(onde, pdf_remote.MAX_PDF_BYTES),
            "site_max_mb": teto(onde, pdf_remote.MAX_TEXTO_BYTES),
        }
        for onde in service.LUGARES_DO_LEITOR_PDF
        for leitor in service.LEITORES_PDF
        if (onde, leitor) != ("lion", service.LEITOR_PDF_PROPRIO)
    ]


def na_maquina_de_ia(db: Session) -> bool:
    return configuracao(db)["pdf_reader_location"] == "cheetah"


def tempo_de_leitura(db: Session) -> float:
    """O maior tempo que a leitura de um PDF pode levar, sem contar a fila."""

    from models import BaboonAiProvider

    config = configuracao(db)
    tempo = config["pdf_reader_timeout_seconds"]
    if config["pdf_reader"] == "externo" and config["pdf_reader_provider_id"]:
        linha = db.get(BaboonAiProvider, config["pdf_reader_provider_id"])
        espera = document_template.plano_da_espera(linha.template or {}) if linha is not None else None
        if espera:
            tempo = max(tempo, document_wait.tempo_da_execucao(espera))
    return tempo


def _transporte_do_lion():
    """None: o pedido sai direto deste servidor."""

    return None


def transporte(db: Session):
    """De onde sai o pedido ao leitor externo, conforme Configurações."""

    if na_maquina_de_ia(db):
        return ai_remote.criar_transporte(db, limite_pedido=ai_remote.MAX_PEDIDO_DOCUMENTO_BYTES)
    return _transporte_do_lion()


def _indisponivel(erro: ai_provider.ProviderError) -> LeitorIndisponivel:
    from baboon import assistants_service as service

    classe = LeitorIndisponivel
    if erro.code in ("sem_maquina_ia", "maquinas_ia_ocupadas"):
        classe = SemMaquinaDeIA
    elif getattr(erro, "codigo_da_maquina", None) == "device_indisponivel":
        classe = MaquinaNaoRespondeu
    if erro.code == "pedido_grande_ia":
        # Recusa da máquina (Cheetah antigo): a mensagem fala do PDF.
        erro = ai_provider.ProviderError("documento_grande_ia")
    # Sem o que o provedor disse: quem lê isto pode não configurar.
    return classe(f"Leitor de PDF: {service.mensagem_do_provedor(erro)}")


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
        raise _indisponivel(erro) from erro
    except service.AssistantServiceError as erro:
        raise LeitorIndisponivel(
            "Leitor de PDF: a configuração do provedor de documentos precisa de ajuste. Avise a TI."
        ) from erro


def _executor(db: Session):
    executor = pdf_remote.criar_executor(db)
    soltar_banco(db)
    return executor


def extrair(
    db: Session, tipo: str, conteudo: bytes, *, fila_segundos: float | None = None,
) -> knowledge_extract.Extraido:
    """Lê um arquivo. fila_segundos: quanto esperar por uma máquina ocupada."""

    config = configuracao(db)
    no_lion = config["pdf_reader_location"] == "lion"
    if tipo != "pdf":
        if no_lion:
            return knowledge_extract.extrair(tipo, conteudo)
        return document_remote.ler_arquivo(_executor(db), tipo, conteudo, fila_segundos=fila_segundos)
    leitor = config["pdf_reader"]
    if no_lion and leitor in knowledge_extract.LEITORES_PDF:
        return knowledge_extract.extrair(tipo, conteudo, leitor_pdf=leitor)
    if leitor == "externo":
        if not no_lion:
            pdf_remote.conferir_tamanho(conteudo)
        return _pelo_provedor(db, config, conteudo)
    tempo = config["pdf_reader_timeout_seconds"]
    if leitor == "proprio":
        if no_lion:
            raise LeitorIndisponivel(
                "Leitor de PDF: o leitor próprio só roda na máquina de IA. Mude onde ler em Configurações.")
        return pdf_custom.ler_pdf(
            db, config["pdf_reader_package_id"], conteudo, timeout=tempo, fila_segundos=fila_segundos)
    return pdf_remote.ler_pdf(_executor(db), leitor, conteudo, timeout=tempo, fila_segundos=fila_segundos)


def ler_site(
    db: Session, url: str, *, max_bytes: int, timeout: float, max_redirects: int,
    fila_segundos: float | None = None,
) -> document_remote.SiteLido:
    """Baixa e lê a página na máquina de IA."""

    lido = document_remote.ler_site(
        _executor(db), url, max_bytes=max_bytes, timeout=timeout, max_redirects=max_redirects,
        fila_segundos=fila_segundos,
    )
    if lido.pdf is not None:
        lido.extraido = extrair(db, "pdf", lido.pdf, fila_segundos=fila_segundos)
    return lido
