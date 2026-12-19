# ============================================================
# SAVANNAZ CORE - EXECUTIONS - SERVIÇO DE EXECUÇÃO
# ============================================================
#
# Responsável pela lógica interna utilizada para executar
# Robots publicados e AutomationProjects em Desenvolvimento.
#
# Este módulo:
# - resolve Agent e origem da execução;
# - resolve Robot ou AutomationProject;
# - monta/reutiliza pacotes de Desenvolvimento;
# - reaproveita Executions existentes da fila;
# - valida arquivo executável;
# - valida comunicação e disponibilidade do Agent;
# - valida a sessão Windows;
# - realiza deploy do pacote;
# - cria ou atualiza o registro de Execution;
# - solicita a execução ao Agent;
# - preserva logs e transições de status existentes.
#
# Este módulo NÃO:
# - registra endpoints FastAPI;
# - autentica usuários HTTP;
# - controla o loop do Worker da fila;
# - contém schemas Pydantic;
# - inicia threads.
#
# IMPORTANTE:
# A função _executar_robot() abaixo deve ser copiada
# integralmente do api/executions.py atual.
#
# Nenhuma regra de execução, retorno, transação, timeout,
# status ou comunicação com o Agent deve ser alterada durante
# esta modularização.
# ============================================================

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from datetime import datetime

import requests

from core.agent_transport import agent_get, agent_post
import uuid
# Utilizado para adquirir um advisory lock transacional no PostgreSQL.
#
# O lock serializa, por Agent, as decisões que podem criar ou promover
# uma Execution para "running". Assim dois processos/Workers diferentes
# não conseguem reservar simultaneamente o mesmo Agent.
from sqlalchemy import text
from database import SessionLocal
from core.timezone import local_now_naive

from models import (
    Agent,
    Robot,
    RobotVersion,
    Execution,
    AutomationProject,
)
from variables.declarations import read_zip_sources, resolve_declared_variables
from variables.rules import VariableRuleError
from packaging.project_packager import (
    build_project_package,
    BUILD_REPOSITORY,
)

from schemas.executions import ExecutionRequest

from executions.dispatch_tracking import acompanhar_despacho
from executions.logging_context import (
    obter_contexto_execucao_log,
)

from executions.queue_observability import (
    registrar_falha_criacao_fila_execucao,
)

from executions.deploy_upload import (
    MultipartFileStream,
    pacote_compativel_cheetah,
    deploy_timeout,
)
from executions.deploy_observability import (
    registrar_falha_comunicacao_deploy,
    registrar_deploy_recusado,
    registrar_json_invalido_deploy,
)

from executions.windows_session_observability import (
    registrar_falha_preparacao_sessao_windows,
    registrar_sessao_windows_indisponivel,
)

from executions.start_observability import (
    registrar_timeout_inicio_execucao,
    registrar_falha_comunicacao_inicio_execucao,
    registrar_comando_execucao_recusado,
    registrar_json_invalido_inicio_execucao,
    registrar_execucao_iniciada_sem_pid,
    registrar_falha_inicio_execucao,
)

# Recupera a credencial original do Agent somente em memória
# durante as chamadas Control Room -> Agent.
from agents.token_security import descriptografar_agent_token
from agents.workload import ROBOT_ROLE_REJECTED_MESSAGE, aceita_robo
# ============================================================
# GARANTIA DA SESSÃO WINDOWS DO AGENT
# ============================================================
#
# Centraliza:
#
# - validação da identidade Windows configurada;
# - consulta da sessão atual;
# - autenticação quando necessária;
# - revalidação da identidade após autenticação.
#
# O service de execução não manipula diretamente a senha.
# ============================================================

from executions.windows_session_service import (
    garantir_sessao_windows_agent,
)

from executions.preflight_observability import (
    registrar_falha_build_pacote_desenvolvimento,
    registrar_artefato_execucao_nao_encontrado,
    registrar_falha_health_agent,
    registrar_erro_http_health_agent,
    registrar_json_invalido_health_agent,
    registrar_agent_nao_online_execucao,
    registrar_falha_consulta_status_agent,
    registrar_erro_http_status_agent,
    registrar_json_invalido_status_agent,
)

from executions.reconciliation_observability import (
    registrar_reconciliacao_unknown,
    registrar_reconciliacao_estado_agent,
)

# ============================================================
# FUNÇÕES EXTRAÍDAS (REEXPORTADAS PARA COMPATIBILIDADE)
# ============================================================
# Reserva, resolução de versão e reconciliação vivem em módulos
# próprios. Os nomes continuam disponíveis em executions.service.
from executions.reservation import (  # noqa: E402,F401
    _reservar_execucao_direta,
    _finalizar_reserva_execucao,
    _claim_execucao_queued,
    _devolver_execucao_para_fila,
)
from executions.version_resolution import (  # noqa: E402,F401
    _resolver_robot_version_execucao,
)
from executions.reconciliation import (  # noqa: E402,F401
    reconciliar_execucao_running,
    encerrar_execucao_nao_rastreada,
)

# ============================================================
# FINALIZA RESERVA QUE NÃO CHEGOU À EXECUÇÃO
# ============================================================

_MENSAGENS_RECUSA_DEPLOY_PREFIXOS = (
    "ZIP ",
    "Pacote ",
    "Arquivo enviado ",
    "Nome do ",
    "Formato de robô ",
    "Erro interno ao processar ",
)


def _mensagem_recusa_deploy_segura(
    deploy_response,
) -> str:
    """
    Devolve somente mensagens de validação conhecidas do
    Cheetah. Qualquer outro conteúdo do Agent é tratado como
    resposta externa e substituído por um texto controlado,
    sem caminhos ou detalhes técnicos.
    """

    mensagem = (
        deploy_response.get("message")
        if isinstance(deploy_response, dict)
        else None
    )

    if (
        isinstance(mensagem, str)
        and len(mensagem) <= 160
        and mensagem.startswith(_MENSAGENS_RECUSA_DEPLOY_PREFIXOS)
        and not any(
            caractere in mensagem
            for caractere in ("/", "\\", ":", "\n", "\r")
        )
    ):
        return mensagem

    return "Consulte o log do Device para detalhes."


# Início ainda sem resultado: o Cheetah continua preparando ou já
# recebeu uma parada e enviará o estado final pelo callback.
INICIO_SEM_RESULTADO = frozenset({"preparing", "stopped"})

# Cheetah até 1.0.13 informa "error" neste caso, mas segue preparando.
MENSAGEM_INICIO_DEMORADO_LEGADA = (
    "O processo do Robot não disponibilizou um PID dentro do tempo esperado."
)


def _inicio_sem_resultado(execution_response: dict) -> bool:
    return (
        execution_response.get("execution_status") in INICIO_SEM_RESULTADO
        or execution_response.get("message") == MENSAGEM_INICIO_DEMORADO_LEGADA
    )


def _executar_robot(
    agent_id: str,
    request: ExecutionRequest
):
    # ========================================================
    # FUNÇÃO INTERNA DE EXECUÇÃO
    # ========================================================
    #
    # Esta função contém a lógica real de execução do Robot.
    #
    # Ela NÃO possui Depends().
    #
    # Isso é importante porque ela pode ser chamada tanto:
    #
    # 1. pelo endpoint HTTP, após autenticar o usuário;
    # 2. pelo Worker da fila, que já possui uma Execution
    #    criada no banco.
    #
    # Dessa forma evitamos passar um objeto Depends para
    # dentro da lógica do Worker.
    # ========================================================

    contexto = _ContextoDespacho(
        agent_id=agent_id,
        request=request,
    )

    with acompanhar_despacho() as marcar_despacho:
        marcar_despacho(request.execution_id)

        for fase in (
            _carregar_contexto_execucao,
            _validar_artefato_execucao,
            _validar_device_execucao,
            _reservar_device_execucao,
            _enviar_pacote_device,
        ):
            resultado = fase(contexto)
            if resultado is not None:
                return resultado
            marcar_despacho(contexto.execution_id)

        return _iniciar_execucao_device(contexto)


@dataclass
class _ContextoDespacho:
    """Dados que uma fase do despacho entrega às fases seguintes."""

    agent_id: str
    request: ExecutionRequest
    agent: Any = None
    execution_credential_id: Any = None
    source_type: Any = None
    robot_id: Any = None
    project_id: Any = None
    robot_version: Any = None
    robot_name: Any = None
    robot_filename: Any = None
    robot_file_path: Any = None
    execution_id: Any = None
    robot_path: Any = None
    # Fora do repr: o token do Device nunca deve aparecer em log.
    agent_token: Any = field(default=None, repr=False)
    # Development: nomes lidos no código (os.getenv). Robot: None (a
    # RobotVersion já guarda os nomes desde a publicação).
    declared_variables: Any = None
    deploy_response: Any = None


def _variaveis_declaradas_pacote(db, package_path) -> list[str]:
    """Mesma checagem da publicação, para não haver surpresa em produção."""

    return resolve_declared_variables(
        db,
        read_zip_sources(package_path),
        purpose="executar",
    )


def _carregar_contexto_execucao(contexto: _ContextoDespacho):
    """Fase 1: carrega Agent, origem (Robot ou Desenvolvimento) e,
    na fila, faz o claim atômico da Execution."""

    agent_id = contexto.agent_id
    request = contexto.request
    declared_variables = None

        # ========================================================
    # 1. ABRE BANCO
    # ========================================================

    db = SessionLocal()

    try:

        # ========================================================
        # 2. BUSCA O AGENT
        # ========================================================

        agent = (
            db.query(Agent)
            .filter(
                Agent.agent_id == agent_id
            )
            .first()
        )

        if not agent:

            return {
                "status": "error",
                "message": "Agent não encontrado",
                "agent_id": agent_id
            }


        # ========================================================
        # CREDENCIAL WINDOWS DE EXECUÇÃO DO AGENT
        # ========================================================
        #
        # Guardamos somente o ID antes de fechar a sessão SQLAlchemy.
        #
        # A senha NÃO é carregada aqui.
        #
        # Posteriormente windows_session_service decidirá se precisa
        # ou não resolver o segredo.
        # ========================================================

        # Device removido (soft delete) não recebe novas execuções.
        # Na fila, a execução continua queued, como na reserva.
        if agent.is_active != 1:
            return {
                "status": "queued" if request.execution_id is not None else "error",
                "message": "O Device foi removido e não aceita novas execuções.",
                "agent_id": agent_id,
                "agent_unavailable": True,
                "reason": "agent_removed",
            }

        if not aceita_robo(agent.workload_role):
            return {
                "status": "queued" if request.execution_id is not None else "error",
                "message": ROBOT_ROLE_REJECTED_MESSAGE,
                "agent_id": agent_id,
                "agent_unavailable": True,
                "reason": "agent_workload_role",
            }

        if not agent.accepting_work:
            return {
                "status": "queued" if request.execution_id is not None else "error",
                "message": "O Device está em manutenção e não aceita novas execuções.",
                "agent_id": agent_id,
                "agent_unavailable": True,
                "reason": "agent_maintenance",
            }

        execution_credential_id = (
            agent.execution_credential_id
        )

        # ========================================================
        # 3. RESOLVE A ORIGEM DA EXECUÇÃO
        # ========================================================

        source_type = (
            request.source_type or "robot"
        ).strip().lower()

        if source_type not in {
            "robot",
            "development"
        }:

            return {
                "status": "error",
                "message": "Origem de execução inválida",
                "source_type": source_type
            }

        robot_id = None
        project_id = None
        robot_version = None

        # --------------------------------------------------------
        # ROBOT PUBLICADO
        # --------------------------------------------------------
        if source_type == "robot":

            robot_id = request.robot_id

            if robot_id is None:

                return {
                    "status": "error",
                    "message": "robot_id é obrigatório para execução de Robot",
                    "agent_id": agent_id
                }

            robot = (
                db.query(Robot)
                .filter(
                    Robot.id == robot_id
                )
                .first()
            )

            if not robot:

                return {
                    "status": "error",
                    "message": "Robot não encontrado",
                    "robot_id": robot_id,
                    "agent_id": agent_id
                }

            # ------------------------------------------------
            # ====================================================
            # DEFINE A ROBOTVERSION EXATA DA EXECUÇÃO
            # ====================================================
            #
            # Execução direta:
            #     utiliza Robot.version, ou seja, a versão
            #     publicada atualmente.
            #
            # Execução que já está na Queue:
            #     utiliza Execution.robot_version, congelada no
            #     momento em que a Execution foi criada.
            #
            # Dessa forma uma publicação posterior não altera o
            # código de uma Execution que já estava aguardando.
            # ====================================================

            versao_para_execucao = robot.version

            if request.execution_id is not None:

                execucao_origem = (
                    db.query(Execution)
                    .filter(
                        Execution.id == request.execution_id,
                        Execution.agent_id == agent_id,
                        Execution.source_type == "robot",
                        Execution.robot_id == robot_id,
                    )
                    .first()
                )

                if not execucao_origem:

                    return {
                        "status": "error",
                        "message": (
                            "Execução de Robot da fila "
                            "não encontrada."
                        ),
                        "execution_id": request.execution_id,
                        "robot_id": robot_id,
                        "agent_id": agent_id,
                    }

                # Executions antigas, criadas antes do controle
                # explícito de versão, podem possuir NULL.
                #
                # Não utilizamos silenciosamente a versão atual,
                # pois isso quebraria a garantia de proveniência.
                if execucao_origem.robot_version is None:

                    return {
                        "status": "error",
                        "message": (
                            "Execução da fila não possui "
                            "RobotVersion congelada."
                        ),
                        "execution_id": request.execution_id,
                        "robot_id": robot_id,
                        "agent_id": agent_id,
                    }

                versao_para_execucao = (
                    execucao_origem.robot_version
                )

            # ----------------------------------------------------
            # RESOLVE E VALIDA O ARTEFATO IMUTÁVEL
            # ----------------------------------------------------

            (
                robot_version_obj,
                robot_version_path,
            ) = _resolver_robot_version_execucao(
                db=db,
                robot=robot,
                version=versao_para_execucao,
            )

            robot_name = robot.name

            robot_filename = (
                robot_version_obj.filename
            )

            robot_file_path = str(
                robot_version_path
            )

            robot_version = (
                robot_version_obj.version
            )

        # --------------------------------------------------------
        # AUTOMATIONPROJECT
        # --------------------------------------------------------
        else:

            project_id = request.project_id

            if project_id is None:

                return {
                    "status": "error",
                    "message": "project_id é obrigatório para execução de Desenvolvimento",
                    "agent_id": agent_id
                }

            project = (
                db.query(AutomationProject)
                .filter(
                    AutomationProject.id == project_id,
                    AutomationProject.is_active == 1
                )
                .first()
            )

            if not project:

                return {
                    "status": "error",
                    "message": "AutomationProject ativo não encontrado",
                    "project_id": project_id,
                    "agent_id": agent_id
                }

            robot_name = project.name
            robot_version = None

            # ----------------------------------------------------
            # EXECUÇÃO DE DESENVOLVIMENTO JÁ NA FILA
            # ----------------------------------------------------
            # O pacote foi congelado quando a execução entrou na
            # fila. O Worker deve reutilizar exatamente o mesmo ZIP.
            # ----------------------------------------------------
            if request.execution_id is not None:

                execucao_origem = (
                    db.query(Execution)
                    .filter(
                        Execution.id == request.execution_id,
                        Execution.agent_id == agent_id,
                        Execution.source_type == "development",
                        Execution.project_id == project_id
                    )
                    .first()
                )

                if not execucao_origem:

                    return {
                        "status": "error",
                        "message": "Execução de Desenvolvimento da fila não encontrada",
                        "execution_id": request.execution_id,
                        "project_id": project_id,
                        "agent_id": agent_id
                    }

                robot_filename = execucao_origem.robot_filename
                robot_file_path = str(
                    (
                        BUILD_REPOSITORY /
                        "executions" /
                        robot_filename
                    ).resolve()
                )

            # ----------------------------------------------------
            # NOVA EXECUÇÃO DE DESENVOLVIMENTO
            # ----------------------------------------------------
            else:

                robot_filename = (
                    f"development_project_{project_id}_"
                    f"{uuid.uuid4().hex}.zip"
                )

                robot_path_build = (
                    BUILD_REPOSITORY /
                    "executions" /
                    robot_filename
                )

                try:

                    build_result = build_project_package(
                        db=db,
                        project_id=project_id,
                        output_path=robot_path_build
                    )

                except Exception as error:

                    registrar_falha_build_pacote_desenvolvimento(
                        project_id=project_id,
                        agent_id=agent_id,
                        user_id=request.user_id,
                        error=error,
                    )

                    return {
                        "status": "error",
                        "message": "Não foi possível montar o pacote do projeto",
                        "project_id": project_id,
                        "agent_id": agent_id
                    }

                robot_file_path = str(
                    build_result.package_path
                )

                # Toda variável declarada precisa existir, como na
                # publicação. Falha aqui não cria Execution nem
                # deixa o ZIP desta tentativa para trás.
                try:

                    declared_variables = _variaveis_declaradas_pacote(
                        db,
                        build_result.package_path,
                    )

                except VariableRuleError as error:

                    Path(build_result.package_path).unlink(missing_ok=True)

                    return {
                        "status": "error",
                        "message": str(error),
                        "project_id": project_id,
                        "agent_id": agent_id
                    }

        # ========================================================
        # VERIFICA SE É EXECUÇÃO DA FILA
        # ========================================================

        if request.execution_id is not None:

            query_execucao = db.query(Execution).filter(
                Execution.id == request.execution_id,
                Execution.agent_id == agent_id,
                Execution.source_type == source_type
            )

            if source_type == "development":
                query_execucao = query_execucao.filter(
                    Execution.project_id == project_id
                )
            else:
                query_execucao = query_execucao.filter(
                    Execution.robot_id == robot_id
                )

            execucao = query_execucao.first()

            # ----------------------------------------------------
            # EXECUÇÃO DA FILA NÃO ENCONTRADA
            # ----------------------------------------------------

            if not execucao:

                return {
                    "status": "error",
                    "message": "Execução da fila não encontrada",
                    "execution_id": request.execution_id,
                    "agent_id": agent_id,
                    "robot_id": robot_id,
                    "project_id": project_id,
                    "source_type": source_type
                }

            if request.user_id is None:
                request.user_id = execucao.user_id

            # ----------------------------------------------------
            # CONFIRMA QUE ESTÁ NA FILA
            # ----------------------------------------------------
            # ----------------------------------------------------
            # CLAIM ATÔMICO DA EXECUÇÃO DA FILA
            # ----------------------------------------------------
            #
            # Não fazemos:
            #
            #     SELECT queued
            #     depois UPDATE running
            #
            # como duas decisões independentes.
            #
            # O próprio UPDATE exige status="queued".
            # Assim, se outro Worker já reivindicou a Execution,
            # rowcount será 0 e este Worker não poderá dispará-la.
            # ----------------------------------------------------

            execution_id = execucao.id

            # ------------------------------------------------
            # CLAIM DA EXECUTION + RESERVA DO AGENT
            # ------------------------------------------------
            #
            # A decisão é feita por uma transação própria,
            # serializada no PostgreSQL por advisory lock.
            #
            # Isso impede que duas Executions diferentes
            # reservem simultaneamente o mesmo Agent.
            # ------------------------------------------------

            # Esta sessão já realizou SELECTs anteriormente.
            # Encerramos sua transação atual antes de executar
            # o claim dedicado em sua própria sessão/transação.
            db.rollback()

            resultado_claim = (
                _claim_execucao_queued(
                    execution_id=execution_id,
                    agent_id=agent_id,
                )
            )

            if (
                resultado_claim["status"]
                == "claim_lost"
            ):

                return {
                    "status": "error",
                    "message": (
                        "Execução já foi retirada da fila "
                        "por outro Worker."
                    ),
                    "execution_id": execution_id,
                    "agent_id": agent_id,
                    "robot_id": robot_id,
                    "claim_lost": True,
                }

            if (
                resultado_claim["status"]
                == "agent_busy"
            ):

                return {
                    "status": "queued",
                    "message": (
                        "Agent já possui outra execução "
                        "em andamento."
                    ),
                    "execution_id": execution_id,
                    "agent_id": agent_id,
                    "robot_id": robot_id,
                    "agent_busy": True,
                }

            if resultado_claim["status"] == "agent_unavailable":
                if resultado_claim.get("reason") == "agent_workload_role":
                    return {
                        "status": "queued",
                        "message": (
                            f"{ROBOT_ROLE_REJECTED_MESSAGE} Execução mantida na fila."
                        ),
                        "execution_id": execution_id,
                        "agent_id": agent_id,
                        "robot_id": robot_id,
                        "agent_unavailable": True,
                        "reason": "agent_workload_role",
                    }
                return {
                    "status": "queued",
                    "message": "Device em manutenção; execução mantida na fila.",
                    "execution_id": execution_id,
                    "agent_id": agent_id,
                    "robot_id": robot_id,
                    "agent_unavailable": True,
                }


            # ========================================================
            # MANTÉM OS DADOS DO AGENT CARREGADOS APÓS O COMMIT
            # ========================================================
            #
            # O SQLAlchemy pode expirar os atributos dos objetos ORM
            # após um commit.
            #
            # Como esta sessão será fechada logo abaixo e o fluxo ainda
            # utiliza os dados do Agent posteriormente, acessamos os
            # atributos necessários enquanto ele ainda está associado
            # à sessão.
            #
            # Isso evita DetachedInstanceError após o db.close().
            # ========================================================

            agent.name
            agent.host
            agent.port
            agent.agent_token_encrypted

        # EXECUÇÃO NORMAL
        # ========================================================
        #
        # IMPORTANTE:
        #
        # Neste momento NÃO criamos a Execution.
        #
        # Primeiro precisamos validar:
        #
        # - Agent
        # - sessão Windows
        # - status de execução
        # - deploy do Robot
        #
        # A Execution será criada somente depois
        # que o deploy for concluído com sucesso.
        #
        # ========================================================

        else:

            execution_id = None

    finally:

        db.close()

    contexto.agent = agent
    contexto.execution_credential_id = execution_credential_id
    contexto.source_type = source_type
    contexto.robot_id = robot_id
    contexto.project_id = project_id
    contexto.robot_version = robot_version
    contexto.robot_name = robot_name
    contexto.robot_filename = robot_filename
    contexto.robot_file_path = robot_file_path
    contexto.execution_id = execution_id
    contexto.declared_variables = declared_variables

    return None


def _validar_artefato_execucao(contexto: _ContextoDespacho):
    """Fase 2: confirma que o pacote existe no Lion e é .zip."""

    agent_id = contexto.agent_id
    request = contexto.request
    robot_id = contexto.robot_id
    robot_name = contexto.robot_name
    robot_filename = contexto.robot_filename
    robot_file_path = contexto.robot_file_path
    execution_id = contexto.execution_id

    # ========================================================
    # 4. VALIDA ARQUIVO DO ROBÔ
    # ========================================================

    if not robot_file_path:

        return {
            "status": "error",
            "message": "Robot não possui file_path cadastrado",
            "robot_id": robot_id
        }


    robot_path = Path(robot_file_path)

    if not robot_path.exists():

        # O caminho físico pertence à infraestrutura interna do
        # Control Room e não deve ser devolvido ao frontend.
        #
        # O nome lógico do arquivo é suficiente para identificar
        # qual artefato apresentou problema.
        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id,
        )

        registrar_artefato_execucao_nao_encontrado(
            contexto_log=contexto_log,
            robot_name=robot_name,
            robot_filename=robot_filename,
        )

        return {
            "status": "error",
            "message": "Arquivo do Robot não encontrado no Control Room",
            "robot_id": robot_id,
            "robot_name": robot_name,
            "filename": robot_filename
        }

    # ========================================================
    # 4.1 VALIDA FORMATO PARA EXECUÇÃO
    # ========================================================

    extensao_robot = robot_path.suffix.lower()

    if extensao_robot != ".zip":

        return {
            "status": "error",
            "message": "Formato de Robot não suportado para execução",
            "robot_id": robot_id,
            "robot_name": robot_name,
            "filename": robot_filename,
            "extensao": extensao_robot,
            "formato_permitido": ".zip"
        }

    contexto.robot_path = robot_path

    return None


def _validar_device_execucao(contexto: _ContextoDespacho):
    """Fase 3: valida /health, sessão Windows e /execution/status do
    Device. Device ocupado mantém a solicitação na fila."""

    agent_id = contexto.agent_id
    request = contexto.request
    agent = contexto.agent
    execution_credential_id = contexto.execution_credential_id
    source_type = contexto.source_type
    robot_id = contexto.robot_id
    project_id = contexto.project_id
    robot_version = contexto.robot_version
    robot_name = contexto.robot_name
    robot_filename = contexto.robot_filename
    execution_id = contexto.execution_id

    # ========================================================
    # 5. VALIDA CONEXÃO REAL COM O AGENT
    # ========================================================

    health_url = (
        f"https://{agent.host}:{agent.port}"
        "/health"
    )
        # ========================================================
    # TOKEN DO AGENT PARA COMUNICAÇÃO
    # ========================================================
    #
    # O banco armazena o token criptografado.
    #
    # Neste ponto recuperamos o token original somente em
    # memória porque ele será enviado no Authorization Bearer
    # das chamadas HTTP feitas pelo Control Room ao Agent.
    #
    # Nenhum token plaintext é persistido novamente no banco.
    # ========================================================

    agent_token = descriptografar_agent_token(
        agent.agent_token_encrypted
    )
    contexto_log_agent = obter_contexto_execucao_log(
        execution_id=execution_id,
        robot_id=robot_id,
        agent_id=agent_id,
        user_id=request.user_id,
    )

    try:

        health_response = agent_get(
            health_url,
            fingerprint=agent.tls_cert_sha256,
            headers={
                "Authorization": f"Bearer {agent_token}"
            },
            timeout=5
        )

    except requests.RequestException as error:

        # ====================================================
        # AGENT NÃO ESTÁ ACESSÍVEL
        # ====================================================

        db = SessionLocal()

        try:

            agent_db = db.query(Agent).filter(
                Agent.agent_id == agent_id
            ).first()

            if agent_db:
                agent_db.status = "offline"
                db.commit()

        finally:

            db.close()

        registrar_falha_health_agent(
            contexto_log=contexto_log_agent,
            agent_name=agent.name,
            error=error,
        )

        return {
            "status": "error",
            "message": "Agent está offline ou indisponível",
            "agent_id": agent_id,
        }


    # ========================================================
    # 5.1 VALIDA RESPOSTA DO HEALTH
    # ========================================================

    if health_response.status_code != 200:

        db = SessionLocal()

        try:

            agent_db = db.query(Agent).filter(
                Agent.agent_id == agent_id
            ).first()

            if agent_db:
                agent_db.status = "offline"
                db.commit()

        finally:

            db.close()

        registrar_erro_http_health_agent(
            contexto_log=contexto_log_agent,
            agent_name=agent.name,
            http_status=health_response.status_code,
        )

        return {
            "status": "error",
            "message": "Agent respondeu com erro no /health",
            "agent_id": agent_id,
            "http_status": health_response.status_code
        }


    # ========================================================
    # 5.2 LÊ RESPOSTA DO HEALTH
    # ========================================================

    try:

        health = health_response.json()

    except ValueError:

        registrar_json_invalido_health_agent(
            contexto_log=contexto_log_agent,
            agent_name=agent.name,
        )

        return {
            "status": "error",
            "message": "Agent retornou JSON inválido no /health",
            "agent_id": agent_id
        }


    # ========================================================
    # 5.3 CONFIRMA QUE O AGENT ESTÁ ONLINE
    # ========================================================

    if health.get("status") != "online":

        db = SessionLocal()

        try:

            agent_db = db.query(Agent).filter(
                Agent.agent_id == agent_id
            ).first()

            if agent_db:
                agent_db.status = "offline"
                db.commit()

        finally:

            db.close()

        registrar_agent_nao_online_execucao(
            contexto_log=contexto_log_agent,
            agent_name=agent.name,
            health_status=health.get("status"),
        )
        return {
            "status": "error",
            "message": "Agent não está online",
            "agent_id": agent_id,
            "health": health
        }


    # ========================================================
    # ========================================================
    # 5.5 GARANTE A SESSÃO WINDOWS DE EXECUÇÃO
    # ========================================================
    #
    # O fluxo de sessão agora fica centralizado em:
    #
    #     executions/windows_session_service.py
    #
    # Esse serviço:
    #
    # 1. identifica a conta Windows configurada no Vault;
    # 2. consulta a sessão atual do Agent;
    # 3. se a sessão já estiver correta, NÃO abre a senha;
    # 4. caso necessário, resolve a senha somente em memória;
    # 5. chama /session/authenticate;
    # 6. revalida a identidade Windows observada.
    #
    # O antigo bypass de sessão "disconnected" deixa de existir.
    # A execução somente continua se a identidade correta estiver
    # efetivamente pronta.
    # ========================================================

    try:

        windows_session_result = (
            garantir_sessao_windows_agent(
                agent_host=agent.host,
                agent_port=agent.port,
                agent_tls_cert_sha256=agent.tls_cert_sha256,
                agent_token=agent_token,
                execution_credential_id=(
                    execution_credential_id
                ),
                execution_id=execution_id,
            )
        )

    except Exception as error:

        # ====================================================
        # FALHA INESPERADA NA CAMADA DE SESSÃO
        # ====================================================
        #
        # Não registramos conteúdo de credencial ou password.
        # ====================================================

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id,
        )

        registrar_falha_preparacao_sessao_windows(
            contexto_log=contexto_log,
            error=error,
        )

        return {
            "status": "error",
            "message": (
                "Não foi possível preparar a sessão "
                "Windows do Agent."
            ),
            "agent_id": agent_id,
        }


    # ========================================================
    # VALIDA RESULTADO DA PREPARAÇÃO
    # ========================================================

    if not windows_session_result.get(
        "success"
    ):

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id,
        )

        registrar_sessao_windows_indisponivel(
            contexto_log=contexto_log,
            session_status=windows_session_result.get(
                "status"
            ),
        )

        return {
            "status": "error",
            "message": (
                windows_session_result.get(
                    "message"
                )
                or
                "Sessão Windows do Agent não está "
                "pronta para execução."
            ),
            "agent_id": agent_id,
            "session_status": (
                windows_session_result.get(
                    "status"
                )
            ),
        }

    # ========================================================
    # 5.5 AGORA CONSULTA STATUS DE EXECUÇÃO
    # ========================================================

    status_url = (
        f"https://{agent.host}:{agent.port}"
        "/execution/status"
    )

    try:

        response = agent_get(
            status_url,
            fingerprint=agent.tls_cert_sha256,
            headers={
                # Utiliza o token que já foi descriptografado em memória
                # antes da primeira comunicação HTTP com o Agent.
                "Authorization": f"Bearer {agent_token}"
            },
            timeout=5
        )

    except requests.RequestException as error:

        registrar_falha_consulta_status_agent(
            contexto_log=contexto_log_agent,
            agent_name=agent.name,
            error=error,
        )

        return {
            "status": "error",
            "message": "Não foi possível consultar o status de execução do Agent",
            "agent_id": agent_id
        }
    # ========================================================
    # 6. VALIDA STATUS HTTP
    # ========================================================

    if response.status_code != 200:
        registrar_erro_http_status_agent(
            contexto_log=contexto_log_agent,
            agent_name=agent.name,
            http_status=response.status_code,
        )
        return {
            "status": "error",
            "message": "Agent respondeu com erro ao consultar status",
            "agent_id": agent_id,
            "http_status": response.status_code
        }


    # ========================================================
    # 7. LÊ STATUS
    # ========================================================

    try:

        status_response = response.json()

    except ValueError:

        registrar_json_invalido_status_agent(
            contexto_log=contexto_log_agent,
            agent_name=agent.name,
        )

        return {
            "status": "error",
            "message": "Agent retornou JSON inválido",
            "agent_id": agent_id
        }


    execution_status = status_response.get(
        "execution_status"
    )


    # ========================================================
    # 8. VERIFICA SE AGENT ESTÁ LIVRE
    # ========================================================

        # ========================================================
    # 8. VERIFICA SE AGENT ESTÁ LIVRE
    # ========================================================
    #
    # Se o Agent estiver ocupado, NÃO retornamos erro.
    #
    # A solicitação será registrada como "queued"
    # e posteriormente será processada pela fila.
    #
    # ========================================================

    if execution_status != "idle":

        # ====================================================
        # EXECUÇÃO DA FILA JÁ REIVINDICADA
        # ====================================================
        #
        # Com execution_id, esta Execution já saiu de queued
        # pelo claim. Criar outra Execution duplicaria a
        # solicitação e deixaria esta presa em running sem PID.
        #
        # A própria Execution volta para a fila, preservando
        # queued_at, e o Worker aguarda o Device liberar.
        # ====================================================

        if execution_id is not None:
            _devolver_execucao_para_fila(
                execution_id=execution_id,
                agent_id=agent_id,
            )

            return {
                "status": "queued",
                "message": (
                    "Agent está ocupado. "
                    "Execução mantida na fila."
                ),
                "execution_id": execution_id,
                "agent_id": agent_id,
                "robot_id": robot_id,
                "agent_busy": True,
                "execution_status": execution_status,
            }

        # ====================================================
        # CRIA NOVA EXECUÇÃO NA FILA
        # ====================================================
        #
        # Cada solicitação recebida representa uma execução
        # independente.
        #
        # Portanto, mesmo que já existam outras execuções
        # "queued" para o mesmo Agent e Robot, esta execução
        # também deve entrar na fila.
        #
        # Exemplo:
        #
        # 206 -> running
        # 207 -> queued
        # 208 -> queued
        # 209 -> queued
        #
        # O Worker será responsável por executar uma por vez.
        # ====================================================

        db = SessionLocal()

        try:

            # ----------------------------------------------------
            # CRIA A EXECUTION QUE REPRESENTA A RESERVA DO AGENT
            # ----------------------------------------------------
            #
            # Para Robots publicados, robot_version registra
            # exatamente a versão que será executada.
            #
            # Para Development, robot_version permanece None.
            # ----------------------------------------------------

            execucao = Execution(
                source_type=source_type,
                robot_id=robot_id,
                robot_version=robot_version,
                project_id=project_id,
                robot_name=robot_name,
                robot_filename=robot_filename,
                agent_id=agent_id,
                declared_variables=contexto.declared_variables,

                # Mantém o usuário responsável mesmo enquanto
                # a execução estiver aguardando na fila.
                user_id=request.user_id,

                status="queued",
                priority="normal",
                queued_at=local_now_naive(),
                started_at=None
            )

            db.add(execucao)

            db.commit()

            db.refresh(execucao)

            execution_id = execucao.id


        except Exception as error:
            registrar_falha_criacao_fila_execucao(
                robot_id=robot_id,
                robot_name=robot_name,
                robot_filename=robot_filename,
                robot_version=robot_version,
                agent_id=agent_id,
                agent_name=agent.name,
                user_id=request.user_id,
                error=error,
            )
            raise

        finally:
            db.close()

        return {
            "status": "queued",
            "message": "Agent está ocupado. Execução adicionada à fila.",
            "execution_id": execution_id,
            "agent_id": agent_id,
            "source_type": source_type,
            "robot_id": robot_id,
            "project_id": project_id,
            "robot_name": robot_name,
            "execution_status": execution_status
        }

    contexto.execution_id = execution_id
    contexto.agent_token = agent_token

    return None


def _reservar_device_execucao(contexto: _ContextoDespacho):
    """Fase 4: reserva atômica do Device para execução direta."""

    agent_id = contexto.agent_id
    request = contexto.request
    source_type = contexto.source_type
    robot_id = contexto.robot_id
    project_id = contexto.project_id
    robot_version = contexto.robot_version
    robot_name = contexto.robot_name
    robot_filename = contexto.robot_filename
    execution_id = contexto.execution_id

    # ========================================================
    # RESERVA ATÔMICA DA EXECUÇÃO DIRETA
    # ========================================================
    #
    # A Queue já possui sua própria Execution e seu próprio
    # claim atômico.
    #
    # Para execução direta ainda não existe Execution neste
    # ponto. Portanto reservamos o Agent antes do deploy.
    # ========================================================

    if execution_id is None:

        reserva = _reservar_execucao_direta(
            agent_id=agent_id,
            source_type=source_type,
            robot_id=robot_id,
            robot_version=robot_version,
            project_id=project_id,
            robot_name=robot_name,
            robot_filename=robot_filename,
            user_id=request.user_id,
            declared_variables=contexto.declared_variables,
        )

        if reserva["status"] == "busy":

            # Outro fluxo conseguiu reservar o Agent depois
            # da nossa consulta HTTP de /execution/status.
            #
            # Não enviamos o Robot. Esta solicitação entra na
            # fila normalmente.
            db = SessionLocal()

            try:

                execucao = Execution(
                    source_type=source_type,
                    robot_id=robot_id,
                    project_id=project_id,
                     robot_version=robot_version,
                    robot_name=robot_name,
                    robot_filename=robot_filename,
                    agent_id=agent_id,
                    declared_variables=contexto.declared_variables,
                    user_id=request.user_id,
                    status="queued",
                    priority="normal",
                    queued_at=local_now_naive(),
                    started_at=None,
                )

                db.add(execucao)
                db.commit()
                db.refresh(execucao)

                execution_id_fila = execucao.id

            except Exception:

                db.rollback()
                raise

            finally:

                db.close()

            return {
                "status": "queued",
                "message": (
                    "Agent foi reservado por outra execução. "
                    "Execução adicionada à fila."
                ),
                "execution_id": execution_id_fila,
                "agent_id": agent_id,
                "source_type": source_type,
                "robot_id": robot_id,
                "project_id": project_id,
                "robot_name": robot_name,
                "execution_status": "running",
            }

        if reserva["status"] == "unavailable":
            return {
                "status": "error",
                "message": (
                    ROBOT_ROLE_REJECTED_MESSAGE
                    if reserva.get("reason") == "agent_workload_role"
                    else "O Device entrou em manutenção antes da reserva."
                ),
                "agent_id": agent_id,
            }

        execution_id = reserva["execution_id"]

    contexto.execution_id = execution_id

    return None


def _enviar_pacote_device(contexto: _ContextoDespacho):
    """Fase 5: envia o pacote ao Device e valida o deploy."""

    agent_id = contexto.agent_id
    request = contexto.request
    agent = contexto.agent
    robot_id = contexto.robot_id
    robot_version = contexto.robot_version
    robot_name = contexto.robot_name
    robot_filename = contexto.robot_filename
    execution_id = contexto.execution_id
    robot_path = contexto.robot_path
    agent_token = contexto.agent_token

    # ========================================================
    # 9. DEPLOY DO ROBÔ NO AGENT
    # ========================================================
    #
    # O arquivo está no:
    #
    # Control Room:
    # repository/TESTE/teste.zip
    #
    # Agora enviamos esse arquivo para o Agent.
    #

    deploy_url = (
    f"https://{agent.host}:{agent.port}"
    "/robots/upload"
)

    contexto_log_deploy = {
        **obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id,
        ),
        "robot_name": robot_name,
        "robot_filename": robot_filename,
        "robot_version": robot_version,
        "agent_name": agent.name,
    }

    try:

        # O corpo multipart é transmitido em partes: pacotes de
        # alguns GB não são carregados inteiros na memória.
        with pacote_compativel_cheetah(robot_path) as pacote_envio, MultipartFileStream(
            path=pacote_envio,
            field_name="file",
            filename=robot_filename,
            content_type="application/zip",
        ) as corpo_deploy:

            deploy_response_http = agent_post(
                deploy_url,
                fingerprint=agent.tls_cert_sha256,

                data=corpo_deploy,

                headers={
                    # Utiliza o token que já foi descriptografado em memória
                    # antes da primeira comunicação HTTP com o Agent.
                    "Authorization": f"Bearer {agent_token}",
                    "Content-Type": corpo_deploy.content_type,
                },

                timeout=deploy_timeout(
                    corpo_deploy.file_size
                ),
            )

    except requests.RequestException as error:
        # O Agent foi reservado antes do deploy.
        #
        # Como o upload não foi concluído, sabemos que esta
        # execução não chegou ao /execution/run.
        _finalizar_reserva_execucao(
            execution_id=execution_id,
            message=(
                "Não foi possível fazer upload do Robot "
                "para o Agent."
            ),
        )
        registrar_falha_comunicacao_deploy(
            contexto_log=contexto_log_deploy,
            error=error,
        )

        return {
            "status": "error",
            "message": "Não foi possível fazer upload do Robot para o Agent",
            "agent_id": agent_id,
            "robot_id": robot_id
        }


    # ========================================================
    # 10. VALIDA DEPLOY

    if deploy_response_http.status_code != 200:

        # O Agent recusou o pacote antes de /execution/run.
        #
        # Portanto a reserva "running" criada no Control Room
        # precisa ser encerrada como erro.
        _finalizar_reserva_execucao(
            execution_id=execution_id,
            message=(
                "Agent recusou o deploy do Robot. "
                f"HTTP {deploy_response_http.status_code}."
            ),
        )

        registrar_deploy_recusado(
            contexto_log=contexto_log_deploy,
            http_status=deploy_response_http.status_code,
        )

        return {
            "status": "error",
            "message": "Agent recusou o deploy do Robot",
            "agent_id": agent_id,
            "robot_id": robot_id,
            "http_status": deploy_response_http.status_code
        }


    try:

        deploy_response = deploy_response_http.json()

    except ValueError:
        _finalizar_reserva_execucao(
            execution_id=execution_id,
            message=(
                "Agent retornou resposta inválida "
                "durante o deploy do Robot."
            ),
        )
        registrar_json_invalido_deploy(
            contexto_log=contexto_log_deploy,
        )
        return {
            "status": "error",
            "message": "Agent retornou JSON inválido no deploy",
            "agent_id": agent_id,
            "robot_id": robot_id
        }
    # ========================================================

        # ========================================================
        #
        # IMPORTANTE:
        #
        # O Agent recebe robot_name.
        #
        # Não enviamos robot_id para ele.
        #

    # O Cheetah recusa pacotes inválidos com HTTP 200 e
    # status "error". Sem esta verificação o Control Room
    # seguia para /execution/run e a falha real aparecia
    # como "Robot não encontrado".
    if (
        not isinstance(deploy_response, dict)
        or deploy_response.get("status") != "success"
    ):
        mensagem_agent = _mensagem_recusa_deploy_segura(
            deploy_response
        )

        _finalizar_reserva_execucao(
            execution_id=execution_id,
            message=(
                "Agent recusou o pacote do Robot. "
                f"{mensagem_agent}"
            ),
        )

        registrar_deploy_recusado(
            contexto_log=contexto_log_deploy,
            http_status=deploy_response_http.status_code,
            agent_message=mensagem_agent,
        )

        return {
            "status": "error",
            "message": (
                "Agent recusou o pacote do Robot. "
                f"{mensagem_agent}"
            ),
            "agent_id": agent_id,
            "robot_id": robot_id
        }

    contexto.deploy_response = deploy_response

    return None


def _iniciar_execucao_device(contexto: _ContextoDespacho):
    """Fase 6: inicia a execução no Device e confirma o PID."""

    agent_id = contexto.agent_id
    request = contexto.request
    agent = contexto.agent
    source_type = contexto.source_type
    robot_id = contexto.robot_id
    project_id = contexto.project_id
    robot_version = contexto.robot_version
    robot_name = contexto.robot_name
    robot_filename = contexto.robot_filename
    execution_id = contexto.execution_id
    agent_token = contexto.agent_token
    deploy_response = contexto.deploy_response

    execution_url = (
        f"https://{agent.host}:{agent.port}"
        "/execution/run"
    )

    try:

        response = agent_post(
        execution_url,
        fingerprint=agent.tls_cert_sha256,
        json={
            "robot_name": robot_filename,
            "execution_id": execution_id
        },
        headers={
            # Utiliza o token que já foi descriptografado em memória
            # antes da primeira comunicação HTTP com o Agent.
            "Authorization": f"Bearer {agent_token}"
        },
        timeout=25
            )
    except requests.Timeout as error:

        # ========================================================
        # TIMEOUT COM RESULTADO INDETERMINADO
        # ========================================================
        #
        # Um timeout não prova que o Agent deixou de receber o
        # comando. O processo pode ter sido iniciado enquanto a
        # resposta HTTP se perdeu ou demorou além do limite.
        #
        # Portanto NÃO finalizamos a Execution como error.
        #
        # Ela permanece running e será posteriormente reconciliada
        # através de /execution/status pelo mecanismo já existente.
        # ========================================================

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id
        )

        registrar_timeout_inicio_execucao(
            contexto_log=contexto_log,
            error=error,
        )

        return {
            "status": "running",
            "message": (
                "Confirmação do Agent não foi recebida no prazo. "
                "A execução será reconciliada automaticamente."
            ),
            "agent_id": agent_id,
            "robot_id": robot_id,
            "execution_id": execution_id,
            "confirmation_pending": True
        }

    except requests.RequestException as error:

        # ========================================================
        # FALHA DE COMUNICAÇÃO COM RESULTADO INDETERMINADO
        # ========================================================
        #
        # Depois que o POST /execution/run foi enviado, uma falha
        # de transporte não permite afirmar com segurança que o
        # Agent deixou de iniciar o Robot.
        #
        # Mantemos a Execution em running e deixamos a confirmação
        # para o reconciliador.
        # ========================================================

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id
        )

        registrar_falha_comunicacao_inicio_execucao(
            contexto_log=contexto_log,
            error=error,
        )

        return {
            "status": "running",
            "message": (
                "Não foi possível confirmar imediatamente "
                "o início da execução no Agent. "
                "A execução será reconciliada automaticamente."
            ),
            "agent_id": agent_id,
            "robot_id": robot_id,
            "execution_id": execution_id,
            "confirmation_pending": True
        }
    # ========================================================
    # 12. VALIDA EXECUÇÃO
    # ========================================================

    if response.status_code != 200:

        # ========================================================
        # AGENT RECUSOU A EXECUÇÃO
        # ========================================================
        # A execução já foi criada no banco como "running".
        # Como o Agent recusou o comando, precisamos finalizar
        # essa execução como "error".
        # ========================================================

        db = SessionLocal()

        try:

            execucao = db.query(Execution).filter(
                Execution.id == execution_id
            ).first()

            if execucao:
                execucao.status = "error"
                execucao.finished_at = datetime.now()
                execucao.error_message = (
                    "Agent recusou o comando de execução. "
                    f"HTTP {response.status_code}."
                )

                db.commit()

        finally:
            db.close()

        # ========================================================
        # LOG TÉCNICO - AGENT RECUSOU A EXECUÇÃO
        # ========================================================

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id
        )

        registrar_comando_execucao_recusado(
            contexto_log=contexto_log,
            http_status=response.status_code,
        )

        return {
            "status": "error",
            "message": "Agent recusou o comando de execução",
            "agent_id": agent_id,
            "robot_id": robot_id,
            "execution_id": execution_id,
            "http_status": response.status_code
        }


    try:

        execution_response = response.json()

    except ValueError:

        # ========================================================
        # AGENT RETORNOU JSON INVÁLIDO
        # ========================================================
        # A execução já foi criada como "running".
        # Como não conseguimos interpretar a resposta do Agent,
        # finalizamos a execução como "error".
        # ========================================================

        db = SessionLocal()

        try:

            execucao = db.query(Execution).filter(
                Execution.id == execution_id
            ).first()

            if execucao:
                execucao.status = "error"
                execucao.finished_at = datetime.now()
                execucao.error_message = (
                    "Agent retornou uma resposta inválida "
                    "ao iniciar a execução."
                )

                db.commit()

        finally:
            db.close()


        # ========================================================
        # LOG TÉCNICO - RESPOSTA INVÁLIDA DO AGENT
        # ========================================================

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id
        )

        registrar_json_invalido_inicio_execucao(
            contexto_log=contexto_log,
        )

        return {
            "status": "error",
            "message": "Agent retornou JSON inválido na execução",
            "agent_id": agent_id,
            "robot_id": robot_id,
            "execution_id": execution_id
        }


    # ========================================================
    # 12.0 BUSCA O PID REAL DA EXECUÇÃO
    # ========================================================

    pid = execution_response.get("pid")


    # ========================================================
    # 12.0.1 VALIDA PID DA EXECUÇÃO
    # ========================================================
    #
    # Uma resposta "success" do Agent só representa uma
    # execução realmente iniciada quando existe um PID.
    #
    # Isso impede manter a Execution em running quando a
    # thread do Agent falhou antes do subprocess.Popen().
    # ========================================================

    if (
        execution_response.get("status") == "success"
        and pid is None
    ):

        db = SessionLocal()

        try:

            execucao = db.query(Execution).filter(
                Execution.id == execution_id
            ).first()

            if execucao and execucao.status == "running":

                execucao.status = "error"
                execucao.finished_at = datetime.now()
                execucao.error_message = (
                    "Agent informou início da execução "
                    "sem disponibilizar o PID do processo."
                )

                db.commit()

        finally:

            db.close()

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id,
        )

        registrar_execucao_iniciada_sem_pid(
            contexto_log=contexto_log,
        )

        return {
            "status": "error",
            "message": (
                "Agent não confirmou a criação "
                "do processo do Robot."
            ),
            "agent_id": agent_id,
            "robot_id": robot_id,
            "execution_id": execution_id
        }
    # ========================================================
    # 12.1 SALVA O PID NO BANCO
    # ========================================================

    if pid is not None:

        db = SessionLocal()

        try:
            execucao = db.query(Execution).filter(
                Execution.id == execution_id
            ).first()

            if execucao:
                execucao.pid = pid
                db.commit()

        finally:
            db.close()
    # ========================================================
    # 12.1 VALIDA STATUS DA EXECUÇÃO
    # ========================================================

    if (
        execution_response.get("status") != "success"
        and _inicio_sem_resultado(execution_response)
    ):
        return {
            "status": "running",
            "message": (
                "O Robot ainda está sendo preparado na máquina. "
                "A execução será atualizada automaticamente."
            ),
            "agent_id": agent_id,
            "robot_id": robot_id,
            "execution_id": execution_id,
            "confirmation_pending": True
        }

    if execution_response.get("status") != "success":

        # ========================================================
        # AGENT NÃO CONSEGUIU INICIAR O ROBÔ
        # ========================================================
        # A execução já foi criada como "running".
        # Como o Agent informou que não conseguiu iniciar,
        # finalizamos a execução como "error".
        # ========================================================

        db = SessionLocal()

        try:

            execucao = db.query(Execution).filter(
                Execution.id == execution_id
            ).first()

            if execucao:
                execucao.status = "error"
                execucao.finished_at = datetime.now()

                execucao.error_message = execution_response.get(
                    "message",
                    "Agent recusou a execução do Robot"
                )

                db.commit()

        finally:
            db.close()


        # ========================================================
        # LOG TÉCNICO - AGENT NÃO CONSEGUIU INICIAR
        # ========================================================

        contexto_log = obter_contexto_execucao_log(
            execution_id=execution_id,
            robot_id=robot_id,
            agent_id=agent_id,
            user_id=request.user_id
        )

        registrar_falha_inicio_execucao(
            contexto_log=contexto_log,
            error_message=execution_response.get(
                "message",
                "Agent recusou a execução do Robot",
            ),
        )

        # ========================================================
        # DEVOLVE AO FRONTEND A CAUSA REAL INFORMADA PELO AGENT
        # ========================================================
        #
        # O Agent já devolve em "message" a causa específica da
        # falha ocorrida antes da criação do processo do Robot.
        #
        # Antes, o Control Room descartava essa informação neste
        # retorno e sempre enviava a mensagem genérica:
        #
        #     "Agent recusou a execução do Robot"
        #
        # Isso escondia erros importantes, como falha de sessão,
        # token Windows, runtime Python ou CreateProcessAsUser.
        #
        # Mantemos uma mensagem fallback apenas para o caso de
        # algum Agent antigo não fornecer o campo "message".
        # ========================================================

        mensagem_erro_agent = execution_response.get(
            "message",
            "Agent recusou a execução do Robot"
        )

        return {

            "status": "error",

            # Propaga para o frontend a causa real devolvida
            # pelo Agent.
            "message": mensagem_erro_agent,

            "agent_id": agent_id,

            "robot_id": robot_id,

            "execution_id": execution_id,

            "robot_name": robot_name,

            "filename": robot_filename,

            "deploy": deploy_response,

            # Preserva também a resposta completa do Agent
            # para diagnóstico e compatibilidade.
            "execution": execution_response

        }


    # ========================================================
    # 13. RETORNO FINAL
    # ========================================================

    return {

        "status": "success",

        "message": "Robot enviado para o Agent e execução iniciada",

        "agent_id": agent_id,

        "source_type": source_type,

        "robot_id": robot_id,

        "project_id": project_id,

        "robot_name": robot_name,

        "filename": robot_filename,

        "version": robot_version,

        # Campo adicional: permite a quem pediu (ex.: MCP do Baboon)
        # acompanhar a execução criada. Os demais campos não mudaram.
        "execution_id": execution_id,

        "deploy": deploy_response,

        "execution": execution_response

    }
# ============================================================

# ============================================================
# RECONCILIA EXECUÇÃO RUNNING COM O ESTADO REAL DO AGENT
# ============================================================


# ============================================================
# PARADA DE EXECUÇÃO NÃO RASTREADA PELO AGENT
# ============================================================
