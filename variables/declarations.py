"""Confere a declaração de variáveis de um pacote contra o cadastro.

Usado por todo caminho que cria uma RobotVersion (Release, importação,
upload de ZIP) e pela execução de Development, para que um Robot nunca
chegue ao Device pedindo uma variável que não existe.
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterable, Mapping
from pathlib import Path

from models import GlobalVariable
from variables.rules import DECLARATION_FILE, VariableRuleError, normalize_name, read_declaration

# A declaração é uma lista curta de nomes; nada legítimo chega perto disso.
MAX_DECLARATION_BYTES = 64 * 1024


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
    """Nomes declarados, na ordem do arquivo; ``[]`` sem declaração.

    Levanta ``VariableRuleError`` para declaração inválida ou para o
    primeiro nome que não existe em Variáveis.
    """

    names = read_declaration(contents)
    if not names:
        return []
    existing = _existing_names(db, {normalize_name(name) for name in names})
    for name in names:
        if normalize_name(name) not in existing:
            raise VariableRuleError(
                f"A variável `{name}` não existe. Crie em Variáveis antes de {purpose}."
            )
    return names


def read_zip_declaration(zip_path: Path | str) -> dict[str, bytes]:
    """Lê só ``savannaz-variables.json`` da raiz de um ZIP já validado."""

    with zipfile.ZipFile(zip_path, "r") as archive:
        try:
            info = archive.getinfo(DECLARATION_FILE)
        except KeyError:
            return {}
        if info.file_size > MAX_DECLARATION_BYTES:
            raise VariableRuleError(
                f"{DECLARATION_FILE} é grande demais. O limite é {MAX_DECLARATION_BYTES // 1024} KB."
            )
        return {DECLARATION_FILE: archive.read(info)}
