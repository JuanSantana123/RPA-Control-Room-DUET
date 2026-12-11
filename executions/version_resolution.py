"""Resolve a RobotVersion imutável usada por uma execução.

Extraído de executions/service.py sem mudança de comportamento;
executions.service continua reexportando estas funções.
"""

from pathlib import Path
from models import (
    Robot,
    RobotVersion,
)


# ============================================================
# RESOLVE ROBOTVERSION IMUTÁVEL PARA EXECUÇÃO
# ============================================================
def _resolver_robot_version_execucao(
    db,
    robot: Robot,
    version: int | None = None,
):
    """
    Resolve e valida o artefato imutável de uma RobotVersion.

    Parâmetros:
        db:
            sessão SQLAlchemy utilizada para consultar a versão.

        robot:
            Robot lógico ao qual a versão pertence.

        version:
            versão específica que deve ser executada.

            - None:
                utiliza a versão atualmente publicada em Robot.version.

            - número informado:
                utiliza exatamente essa RobotVersion.

    Esse parâmetro é importante para a Queue:
    uma Execution que entrou na fila com a versão 7 deve continuar
    executando a versão 7 mesmo que o Robot já esteja na versão 8.
    """

    # --------------------------------------------------------
    # DEFINE QUAL VERSÃO DEVE SER RESOLVIDA
    # --------------------------------------------------------

    versao_resolvida = (
        version
        if version is not None
        else robot.version
    )

    if versao_resolvida is None:

        raise RuntimeError(
            "Robot não possui versão publicada definida."
        )

    # --------------------------------------------------------
    # LOCALIZA A ROBOTVERSION EXATA
    # --------------------------------------------------------

    robot_version = (
        db.query(RobotVersion)
        .filter(
            RobotVersion.robot_id == robot.id,
            RobotVersion.version == versao_resolvida,
        )
        .first()
    )

    if not robot_version:

        raise RuntimeError(
            "RobotVersion correspondente à versão solicitada "
            "não foi encontrada."
        )

    # --------------------------------------------------------
    # RESOLVE O ARTEFATO FÍSICO
    # --------------------------------------------------------

    artifact_path = Path(
        robot_version.artifact_path
    )

    # RobotVersion normalmente persiste caminho relativo à raiz
    # do Control Room.
    #
    # Caminhos absolutos continuam suportados para registros
    # existentes.
    if not artifact_path.is_absolute():

        artifact_path = (
            Path(__file__).resolve().parent.parent
            / artifact_path
        )

    artifact_path = artifact_path.resolve()

    if not artifact_path.is_file():

        raise RuntimeError(
            "Artefato da RobotVersion não foi encontrado."
        )

    # --------------------------------------------------------
    # VALIDA INTEGRIDADE DO ARTEFATO
    # --------------------------------------------------------

    import hashlib

    sha256 = hashlib.sha256()

    with artifact_path.open("rb") as arquivo:

        while True:

            chunk = arquivo.read(
                1024 * 1024
            )

            if not chunk:
                break

            sha256.update(chunk)

    actual_hash = sha256.hexdigest()

    if actual_hash != robot_version.file_hash:

        raise RuntimeError(
            "Artefato da RobotVersion falhou na validação "
            "de integridade."
        )

    return (
        robot_version,
        artifact_path,
    )
