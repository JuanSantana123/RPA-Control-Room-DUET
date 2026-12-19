"""
Máquinas de IA de cada versão publicada do agente.

A versão congela instruções, provedor e Fontes; a lista de máquinas não:
dá para pôr ou tirar máquina sem publicar de novo. Cada linha diz se os
pacotes e as bibliotecas da versão já estão naquela máquina:

    pendente    espera a vez (ou a máquina voltar);
    instalando  o Lion está preparando agora;
    pronta      pode atender;
    falhou      parou até alguém pedir "Tentar de novo".

Só funções de banco, sem commit. Quem prepara é release_devices_worker.
Versão publicada antes desta tabela não tem linhas: vale a lista da cópia.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from agents.workload import AI_ROLES
from baboon import source_remote
from models import Agent, BaboonAssistant, BaboonAssistantRelease, BaboonAssistantReleaseDevice

PENDENTE = "pendente"
INSTALANDO = "instalando"
PRONTA = "pronta"
FALHOU = "falhou"

ESPERAR_TODAS = "all"
LIBERAR_NAS_PRONTAS = "any"


def _agora() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def linhas(db: Session, release_id: int) -> list[BaboonAssistantReleaseDevice]:
    return (
        db.query(BaboonAssistantReleaseDevice)
        .filter(BaboonAssistantReleaseDevice.release_id == release_id)
        .order_by(BaboonAssistantReleaseDevice.agent_id)
        .all()
    )


def lista_da_versao(db: Session, versao: BaboonAssistantRelease) -> list[str]:
    """As máquinas da versão hoje, prontas ou não."""

    atuais = [linha.agent_id for linha in linhas(db, versao.id)]
    return atuais or sorted(str(i) for i in (versao.snapshot or {}).get("ai_devices") or [])


def definir_lista(db: Session, versao: BaboonAssistantRelease, agent_ids: list[str]) -> None:
    """Deixa as linhas iguais à lista. Quem já estava mantém o estado."""

    existentes = {
        agent_id for (agent_id,) in db.query(Agent.agent_id).filter(Agent.agent_id.in_(agent_ids or [""]))
    }
    atuais = {linha.agent_id: linha for linha in linhas(db, versao.id)}
    for agent_id, linha in atuais.items():
        if agent_id not in existentes:
            db.delete(linha)
    for agent_id in sorted(existentes - set(atuais)):
        db.add(
            BaboonAssistantReleaseDevice(
                release_id=versao.id, agent_id=agent_id, status=PENDENTE, attempts=0, updated_at=_agora()
            )
        )
    db.flush()


def voltar_para_a_fila(linha: BaboonAssistantReleaseDevice) -> None:
    linha.status = PENDENTE
    linha.error_code = None
    linha.next_attempt_at = None
    linha.updated_at = _agora()


def _linhas_de_maquinas_de_ia(db: Session, release_id: int) -> list[tuple[BaboonAssistantReleaseDevice, Agent]]:
    """Sem as máquinas excluídas ou que deixaram de ser de IA."""

    return (
        db.query(BaboonAssistantReleaseDevice, Agent)
        .join(Agent, Agent.agent_id == BaboonAssistantReleaseDevice.agent_id)
        .filter(
            BaboonAssistantReleaseDevice.release_id == release_id,
            Agent.is_active == 1,
            Agent.workload_role.in_(AI_ROLES),
        )
        .order_by(BaboonAssistantReleaseDevice.agent_id)
        .all()
    )


def esta_pronta(linha: BaboonAssistantReleaseDevice, agent: Agent) -> bool:
    """Cada modo de execução tem o próprio ambiente: trocar o modo pede outro preparo."""

    return linha.status == PRONTA and linha.run_mode == source_remote.modo_do_device(agent)


def prontas(db: Session, release_id: int) -> list[str]:
    return [a.agent_id for linha, a in _linhas_de_maquinas_de_ia(db, release_id) if esta_pronta(linha, a)]


def maquinas_que_atendem(db: Session, versao: BaboonAssistantRelease) -> list[str]:
    """Só as prontas. Sem nenhuma pronta valem todas: a primeira pergunta
    prepara a máquina, como antes de existir o preparo."""

    return prontas(db, versao.id) or lista_da_versao(db, versao)


def pode_entrar_no_ar(db: Session, release_id: int, modo: str) -> bool:
    estados = [esta_pronta(linha, a) for linha, a in _linhas_de_maquinas_de_ia(db, release_id)]
    if modo == LIBERAR_NAS_PRONTAS:
        return any(estados)
    return bool(estados) and all(estados)


def em_uso():
    """Condição: linha de versão no ar ou esperando para entrar no ar."""

    return or_(
        BaboonAssistant.pending_release_id == BaboonAssistantReleaseDevice.release_id,
        and_(
            BaboonAssistant.published.is_(True),
            BaboonAssistant.published_release_id == BaboonAssistantReleaseDevice.release_id,
        ),
    )


def pacotes_da_versao(db: Session, copia: dict) -> tuple[list[str], list[str]]:
    """(obrigatórios, opcionais): SHA-256 dos pacotes que a máquina precisa ter.

    Os pacotes de leitura (documentos, sites e PDF) são opcionais: se a
    biblioteca não instala, o agente ainda conversa.
    """

    from baboon import (
        ai_remote,
        assistants_service,
        document_remote,
        document_wait,
        mcp_bridge,
        mcp_service,
        pdf_remote,
    )
    from models import BaboonAiProvider, BaboonPdfReaderPackage, BaboonSourceVersion

    obrigatorios = []
    if copia.get("provider"):
        obrigatorios.append(ai_remote.garantir_pacote())
    for item in copia.get("sources") or []:
        versao = db.get(BaboonSourceVersion, item.get("version_id")) if item.get("version_id") else None
        if versao is not None:
            obrigatorios.append(versao.sha256)
    # Servidor MCP com máquinas próprias não passa pelas do agente.
    if any(not mcp_service.maquinas_do_servidor(db, i.get("server_id")) for i in copia.get("mcp_servers") or []):
        obrigatorios.append(mcp_bridge.sha256_da_ponte())
    opcionais = []
    config = assistants_service._valores_configurados(db)  # noqa: SLF001
    leitor = config["pdf_reader"]
    if config["pdf_reader_location"] == "cheetah":
        opcionais.append(ai_remote.garantir_pacote(document_remote.pacote()))
        if leitor == assistants_service.LEITOR_PDF_PROPRIO:
            proprio = db.get(BaboonPdfReaderPackage, config["pdf_reader_package_id"] or 0)
            if proprio is not None:
                opcionais.append(proprio.sha256)
        elif leitor == assistants_service.LEITOR_PDF_EXTERNO:
            externo = db.get(BaboonAiProvider, config["pdf_reader_provider_id"] or 0)
            if externo is not None and (externo.template or {}).get("espera"):
                opcionais.append(ai_remote.garantir_pacote(document_wait.pacote()))
        else:
            opcionais.append(ai_remote.garantir_pacote(pdf_remote.pacote(leitor)))
    return list(dict.fromkeys(obrigatorios)), opcionais
