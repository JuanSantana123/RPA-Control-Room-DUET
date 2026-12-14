# ============================================================
# LOGS - SERVICE
# ============================================================
#
# Responsável pela regra de negócio relacionada à consulta dos
# logs estruturados do Control Room.
#
# Este módulo:
#
# - localiza o arquivo de log;
# - lê somente a quantidade solicitada de linhas;
# - interpreta cada linha como JSON;
# - ignora registros antigos ou inválidos;
# - permite filtrar os registros por nível;
# - retorna os registros mais recentes primeiro.
#
# A camada HTTP permanece em:
#
#     api/logs.py
#
# Dessa forma, o service não conhece FastAPI, Query, Depends
# ou autenticação de usuário.
# ============================================================

from collections import deque
from datetime import date, datetime, timedelta, timezone
import logging
from pathlib import Path
import json


# ============================================================
# ARQUIVO DE LOG
# ============================================================
#
# Mantemos exatamente o mesmo caminho utilizado pelo router
# original para não alterar o comportamento existente.
# ============================================================

LOG_FILE = Path("logs") / "control_room.log"
logger = logging.getLogger("control_room")


def _texto_seguro(valor, *, padrao: str = "", limite: int = 4000) -> str:
    if not isinstance(valor, str) or not valor:
        return padrao

    return valor[:limite]


def _serializar_log(log_data: dict) -> dict:
    """Expõe somente metadados operacionais aprovados para a interface."""

    return {
        "timestamp": _texto_seguro(log_data.get("timestamp"), limite=80),
        "level": _texto_seguro(log_data.get("level"), padrao="INFO", limite=20),
        "message": _texto_seguro(log_data.get("message"), limite=4000),
        "event": _texto_seguro(log_data.get("event"), limite=120) or None,
        "request_id": _texto_seguro(log_data.get("request_id"), limite=128) or None,
        "service": _texto_seguro(log_data.get("service"), limite=120) or None,
        "category": _texto_seguro(
            log_data.get("category"),
            padrao="SYSTEM",
            limite=40,
        ) or None,

        "component": _texto_seguro(
            log_data.get("component"),
            limite=120,
        ) or None,

        "status": _texto_seguro(
            log_data.get("status"),
            limite=80,
        ) or None,

        "actor_user_id": (
            log_data.get("actor_user_id")
            if isinstance(log_data.get("actor_user_id"), int)
            else None
        ),

        "actor_username": _texto_seguro(
            log_data.get("actor_username"),
            limite=180,
        ) or None,

        "action": _texto_seguro(
            log_data.get("action"),
            limite=120,
        ) or None,

        "resource_type": _texto_seguro(
            log_data.get("resource_type"),
            limite=120,
        ) or None,

        "resource_id": (
            log_data.get("resource_id")
            if isinstance(
                log_data.get("resource_id"),
                (str, int),
            )
            else None
        ),

        "resource_name": _texto_seguro(
            log_data.get("resource_name"),
            limite=300,
        ) or None,

        "client_ip": _texto_seguro(
            log_data.get("client_ip"),
            limite=80,
        ) or None,

        "http_method": _texto_seguro(
            log_data.get("http_method"),
            limite=20,
        ) or None,

        "endpoint": _texto_seguro(
            log_data.get("endpoint"),
            limite=1000,
        ) or None,

        "http_status": (
            log_data.get("http_status")
            if isinstance(log_data.get("http_status"), int)
            else None
        ),

        "duration_ms": (
            log_data.get("duration_ms")
            if isinstance(
                log_data.get("duration_ms"),
                (int, float),
            )
            else None
        ),

        "error_type": _texto_seguro(
            log_data.get("error_type"),
            limite=180,
        ) or None,

        "error_message": _texto_seguro(
            log_data.get("error_message"),
            limite=2000,
        ) or None,

        "trace_id": _texto_seguro(
            log_data.get("trace_id"),
            limite=128,
        ) or None,

        "span_id": _texto_seguro(
            log_data.get("span_id"),
            limite=128,
        ) or None,
    }


def _arquivos_de_log() -> list[Path]:
    """Arquivo ativo seguido dos rotacionados, do mais novo ao mais antigo."""

    rotacionados = sorted(
        (
            caminho
            for caminho in LOG_FILE.parent.glob(f"{LOG_FILE.name}.*")
            if caminho.is_file()
        ),
        key=lambda caminho: caminho.name,
        reverse=True,
    )
    return [LOG_FILE, *rotacionados]


def normalizar_instante_log(valor: datetime | None) -> datetime | None:
    """Converte o limite do período para UTC; sem fuso, assume UTC."""

    if valor is None:
        return None
    if valor.tzinfo is None:
        return valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(timezone.utc)


def _instante_do_registro(valor) -> datetime | None:
    """Interpreta o timestamp ISO 8601 gravado pelo formatter JSON."""

    if not isinstance(valor, str) or not valor:
        return None
    try:
        instante = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except ValueError:
        return None
    return normalizar_instante_log(instante)


def _data_do_arquivo_rotacionado(caminho: Path) -> date | None:
    """Data UTC do sufixo ``control_room.log.AAAA-MM-DD``, quando houver."""

    sufixo = caminho.name[len(LOG_FILE.name) + 1:]
    try:
        return date.fromisoformat(sufixo)
    except ValueError:
        return None


def _arquivo_pode_ter_periodo(
    caminho: Path,
    inicio: datetime | None,
    fim: datetime | None,
) -> bool:
    """
    Descarta pelo nome os arquivos rotacionados fora do período.

    Um dia de folga em cada lado cobre a rotação no primeiro registro após
    a meia-noite. O filtro por linha continua sendo a regra definitiva.
    """

    if caminho == LOG_FILE:
        return True
    dia = _data_do_arquivo_rotacionado(caminho)
    if dia is None:
        return True
    folga = timedelta(days=1)
    if inicio is not None and dia + folga < inicio.date():
        return False
    if fim is not None and dia - folga > fim.date():
        return False
    return True


def _ler_arquivo_de_log(
    caminho: Path,
    *,
    level: str | None,
    limite: int,
    inicio: datetime | None = None,
    fim: datetime | None = None,
    execution_id: int | None = None,
) -> tuple[deque, int]:
    """
    Lê um arquivo em streaming e devolve os ``limite`` registros
    visíveis mais recentes, em ordem cronológica, e quantos registros
    visíveis existem no arquivo.
    """

    logs = deque(maxlen=limite)
    total = 0

    try:
        arquivo = open(caminho, "r", encoding="utf-8")
    except FileNotFoundError:
        # O arquivo pode ter sido rotacionado entre a listagem e a leitura.
        return logs, 0

    with arquivo:

        # O arquivo é percorrido em streaming: a memória permanece
        # limitada à página solicitada mesmo quando o log cresce.
        for linha in arquivo:

            linha = linha.strip()

            if not linha:
                continue

            try:

                log_data = json.loads(linha)

            except (json.JSONDecodeError, TypeError):
                continue

            if not isinstance(log_data, dict):
                continue
            # Alguns eventos permanecem no arquivo técnico
            # para observabilidade externa, mas não devem
            # aparecer na página "Logs do sistema".
            if log_data.get("ui_visible") is False:
                continue

            nivel = _texto_seguro(
                log_data.get("level"),
                padrao="INFO",
                limite=20,
            ).upper()

            if level and nivel != level.upper():
                continue

            # Filtro por execução: compara como texto porque o
            # registro pode ter gravado o ID como número ou string.
            if execution_id is not None and str(
                log_data.get("execution_id")
            ) != str(execution_id):
                continue

            # Com período ativo, registros sem horário legível não
            # podem ser atribuídos ao intervalo e ficam de fora.
            if inicio is not None or fim is not None:
                instante = _instante_do_registro(log_data.get("timestamp"))
                if instante is None:
                    continue
                if inicio is not None and instante < inicio:
                    continue
                if fim is not None and instante > fim:
                    continue

            log_data["level"] = nivel
            total += 1
            logs.append(_serializar_log(log_data))

    return logs, total


# ============================================================
# LISTAR LOGS
# ============================================================

def listar_logs_service(
    limit: int = 200,
    level: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    execution_id: int | None = None,
):
    """
    Consulta os logs estruturados registrados pelo Control Room.

    Parâmetros
    ----------
    limit:
        Quantidade máxima de registros visíveis mais recentes
        devolvidos. Os filtros são aplicados antes do limite e,
        quando o arquivo do dia não basta, os arquivos rotacionados
        dos dias anteriores também são lidos.

    level:
        Filtro opcional pelo nível do log, por exemplo:
        INFO, WARNING ou ERROR.

    start, end:
        Período opcional, inclusivo. Horários sem fuso são tratados
        como UTC, o mesmo fuso gravado no arquivo. O período é aplicado
        antes do limite.

    execution_id:
        Filtro opcional por execução, usado pelo MCP do Baboon.
        Também é aplicado antes do limite. O GET /logs não usa.

    Retorno
    -------
    dict
        Estrutura utilizada pela API contendo o status da
        operação e a lista de logs encontrados.

    Observação
    ----------
    Linhas que não possam ser interpretadas como JSON são
    ignoradas, preservando o comportamento do router original.
    """

    # ========================================================
    # ARQUIVO AINDA NÃO EXISTE
    # ========================================================

    if not LOG_FILE.exists():

        return {
            "status": "success",
            "logs": [],
            "total": 0,
            "truncated": False,
        }

    try:

        # ====================================================
        # LEITURA DOS ARQUIVOS
        # ====================================================
        #
        # O arquivo ativo é rotacionado à meia-noite (UTC). Quando
        # ele não tem registros suficientes para a página, os dias
        # anteriores são lidos do mais recente para o mais antigo,
        # até completar o limite solicitado.
        # ====================================================

        registros: list[dict] = []
        total = 0
        inicio = normalizar_instante_log(start)
        fim = normalizar_instante_log(end)
        arquivos = [
            caminho
            for caminho in _arquivos_de_log()
            if _arquivo_pode_ter_periodo(caminho, inicio, fim)
        ]

        for indice, caminho in enumerate(arquivos):

            restante = limit - len(registros)
            if restante <= 0:
                # Ainda existem arquivos mais antigos não lidos.
                return {
                    "status": "success",
                    "logs": registros,
                    "total": total,
                    "truncated": True,
                }

            logs_arquivo, total_arquivo = _ler_arquivo_de_log(
                caminho,
                level=level,
                limite=restante,
                inicio=inicio,
                fim=fim,
                execution_id=execution_id,
            )
            total += total_arquivo
            registros.extend(reversed(logs_arquivo))

        return {
            "status": "success",
            "logs": registros,
            "total": total,
            "truncated": total > len(registros),
        }

    except Exception as error:

        logger.exception(
            "Falha ao consultar arquivo de logs",
            extra={
                "event": "system_logs_read_failed",
                "error_type": type(error).__name__,
            },
        )

        return {
            "status": "error",
            "message": "Não foi possível carregar os logs.",
        }
