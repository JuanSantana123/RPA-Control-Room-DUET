"""Confere as variáveis que o código do pacote lê contra o cadastro.

Usado por todo caminho que cria uma RobotVersion (Release, importação,
upload de ZIP) e pela execução de Development, para que um Robot nunca
chegue ao Device lendo uma variável que não existe em Variáveis.
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterable, Mapping
from pathlib import Path

from models import GlobalVariable
from variables.code_scan import MAX_SCAN_FILE_BYTES, is_python_source, scan_variable_reads
from variables.rules import VariableRuleError, normalize_name

# Soma dos .py lidos de um ZIP. Código de Robot fica muito abaixo disso;
# o limite só impede que um pacote enorme seja todo descompactado.
MAX_SCAN_TOTAL_BYTES = 50 * 1024 * 1024


def _existing_names(db, normalized: Iterable[str]) -> set[str]:
    rows = (
        db.query(GlobalVariable.name_normalized)
        .filter(GlobalVariable.name_normalized.in_(list(normalized)))
        .all()
    )
    return {row[0] for row in rows}


def resolve_declared_variables(
    db,
    contents: Mapping[str, bytes],
    *,
    purpose: str = "publicar",
) -> list[str]:
    """Nomes que o código lê, na ordem do código; ``[]`` sem leitura.

    Levanta ``VariableRuleError`` para código que não pode ser lido ou
    para o primeiro nome que não existe em Variáveis.
    """

    names = scan_variable_reads(contents)
    if not names:
        return []
    existing = _existing_names(db, {normalize_name(name) for name in names})
    for name in names:
        if normalize_name(name) not in existing:
            raise VariableRuleError(
                f"A variável `{name}` não existe. Crie em Variáveis antes de {purpose}."
            )
    return names


def read_zip_sources(zip_path: Path | str) -> dict[str, bytes]:
    """Lê só os arquivos ``.py`` do Robot de um ZIP já validado."""

    sources: dict[str, bytes] = {}
    total = 0
    with zipfile.ZipFile(zip_path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir() or not is_python_source(info.filename):
                continue
            if info.file_size > MAX_SCAN_FILE_BYTES:
                raise VariableRuleError(
                    f"O arquivo {info.filename} é grande demais para conferir as variáveis. "
                    f"O limite é {MAX_SCAN_FILE_BYTES // (1024 * 1024)} MB."
                )
            total += info.file_size
            if total > MAX_SCAN_TOTAL_BYTES:
                raise VariableRuleError(
                    "O código Python do pacote é grande demais para conferir as variáveis. "
                    f"O limite é {MAX_SCAN_TOTAL_BYTES // (1024 * 1024)} MB."
                )
            sources[info.filename] = archive.read(info)
    return sources
