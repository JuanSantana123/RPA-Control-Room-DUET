"""Regra única para o requirements.txt de robôs e fontes de IA.

Cada pacote precisa de versão fixa (`nome==versão`). Assim o Cheetah
instala exatamente o que o time testou, e uma versão nova publicada
no índice de pacotes não entra sem alguém mudar o arquivo.

Aceito:
- `nome==versão` e `nome[extra1,extra2]==versão`;
- `--hash=sha256:...` (também sha384 e sha512) depois da versão;
- comentários (`# ...`), linhas em branco e continuação com `\\`.

Recusado:
- versão solta (`>=`, `~=`, `<`, `!=`, `===`, `*`) ou sem versão;
- opções de índice (`--index-url`, `--extra-index-url`, `-f` ...):
  o endereço dos pacotes é configurado no Cheetah;
- `-r`, `-c`, `-e` e qualquer outra opção;
- URL, caminho local, `git+` e `nome @ url`.

O mesmo texto de erro existe no Cheetah (RPA-Agent,
environment_manager/requirements_policy.py). Mantenha os dois iguais.

Endereços nunca são repetidos na mensagem: um `--index-url` pode
carregar usuário e senha.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

REQUIREMENTS_FILENAME = "requirements.txt"

# Limites de leitura: um requirements real tem poucos KB.
MAX_REQUIREMENTS_BYTES = 256 * 1024
_MAX_ECHO = 80

_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_EXTRAS = rf"\[\s*{_NAME}(?:\s*,\s*{_NAME})*\s*\]"
_VERSION = r"[0-9][A-Za-z0-9.+!_-]*"
_HASH = r"--hash[=\s]\s*(?:sha256:[0-9a-fA-F]{64}|sha384:[0-9a-fA-F]{96}|sha512:[0-9a-fA-F]{128})"

_PINNED_RE = re.compile(
    rf"^(?P<name>{_NAME})\s*(?:{_EXTRAS})?\s*==\s*(?P<version>{_VERSION})"
    rf"(?:\s+{_HASH})*$"
)
_NAME_ONLY_RE = re.compile(rf"^(?P<name>{_NAME})\s*(?:{_EXTRAS})?$")
_SPEC_RE = re.compile(rf"^(?P<name>{_NAME})\s*(?:{_EXTRAS})?\s*(?:[<>=!~]=?|===)")
_COMMENT_RE = re.compile(r"(^|\s)#.*$")

_INDEX_OPTIONS = {
    "-i",
    "--index-url",
    "--extra-index-url",
    "--no-index",
    "-f",
    "--find-links",
    "--trusted-host",
}

# Exemplos com versões reais para os pacotes mais comuns.
_KNOWN_EXAMPLES = {
    "pandas": "2.2.3",
    "requests": "2.32.3",
    "openpyxl": "3.1.5",
    "selenium": "4.27.1",
    "pywin32": "308",
}


class RequirementsPolicyError(ValueError):
    """requirements.txt fora da regra de versão fixa."""


@dataclass(frozen=True)
class _Line:
    number: int
    text: str


def _example(name: str) -> str:
    version = _KNOWN_EXAMPLES.get(name.lower())
    if version:
        return f"Exemplo: `{name}=={version}`."
    return f"Exemplo: `{name}==1.2.3` (use a versão que você testou)."


def _echo(text: str) -> str:
    text = " ".join(text.split())
    if len(text) > _MAX_ECHO:
        return text[: _MAX_ECHO - 3] + "..."
    return text


def _logical_lines(text: str) -> list[_Line]:
    """Junta continuações `\\` e remove comentários, guardando a linha de início."""
    lines: list[_Line] = []
    buffer: list[str] = []
    start = 0
    for number, raw in enumerate(text.splitlines(), start=1):
        if not buffer:
            start = number
        stripped = raw.rstrip()
        if stripped.endswith("\\"):
            buffer.append(stripped[:-1])
            continue
        buffer.append(stripped)
        joined = _COMMENT_RE.sub("", " ".join(buffer)).strip()
        buffer = []
        if joined:
            lines.append(_Line(start, joined))
    if buffer:
        joined = _COMMENT_RE.sub("", " ".join(buffer)).strip()
        if joined:
            lines.append(_Line(start, joined))
    return lines


def _check_line(label: str, line: _Line) -> None:
    prefix = f"{label}, linha {line.number}:"
    text = line.text

    if text.startswith("-"):
        option = re.split(r"[\s=]", text, maxsplit=1)[0]
        if option in _INDEX_OPTIONS:
            raise RequirementsPolicyError(
                f"{prefix} `{option}` não é aceito. "
                "O endereço dos pacotes é configurado no Cheetah."
            )
        if option in {"-r", "--requirement", "-c", "--constraint"}:
            raise RequirementsPolicyError(
                f"{prefix} `{option}` não é aceito. "
                "Liste os pacotes neste arquivo, cada um com versão fixa."
            )
        if option in {"-e", "--editable"}:
            raise RequirementsPolicyError(
                f"{prefix} `{option}` não é aceito. "
                "Use um pacote do índice com versão fixa. Exemplo: `requests==2.32.3`."
            )
        raise RequirementsPolicyError(
            f"{prefix} a opção `{_echo(option)}` não é aceita. "
            "Use só `nome==versão`, um pacote por linha."
        )

    if "://" in text or "@" in text or text.startswith("git+"):
        raise RequirementsPolicyError(
            f"{prefix} endereço ou repositório não é aceito. "
            "Use um pacote do índice com versão fixa. Exemplo: `requests==2.32.3`."
        )

    if "/" in text or "\\" in text or text.startswith("."):
        raise RequirementsPolicyError(
            f"{prefix} caminho de arquivo não é aceito. "
            "Use um pacote do índice com versão fixa. Exemplo: `requests==2.32.3`."
        )

    if ";" in text:
        raise RequirementsPolicyError(
            f"{prefix} `{_echo(text)}` não é aceito. "
            "Condições depois de `;` não são aceitas. Use só `nome==versão`."
        )

    if _PINNED_RE.match(text):
        return

    only_name = _NAME_ONLY_RE.match(text)
    if only_name:
        name = only_name.group("name")
        raise RequirementsPolicyError(
            f"{prefix} `{name}` precisa de versão fixa. {_example(name)}"
        )

    spec = _SPEC_RE.match(text)
    if spec:
        name = spec.group("name")
        raise RequirementsPolicyError(
            f"{prefix} `{_echo(text)}` não é aceito. Use versão fixa. {_example(name)}"
        )

    raise RequirementsPolicyError(
        f"{prefix} `{_echo(text)}` não é aceito. "
        "Use só `nome==versão`, um pacote por linha. Exemplo: `requests==2.32.3`."
    )


def validate_requirements_text(text: str, label: str = REQUIREMENTS_FILENAME) -> None:
    """Recusa a primeira linha fora da regra, com número e exemplo de correção."""
    if text.startswith("\ufeff"):
        text = text[1:]
    for line in _logical_lines(text):
        _check_line(label, line)


def validate_requirements_bytes(data: bytes, label: str = REQUIREMENTS_FILENAME) -> None:
    if len(data) > MAX_REQUIREMENTS_BYTES:
        raise RequirementsPolicyError(
            f"{label} é grande demais. O limite é {MAX_REQUIREMENTS_BYTES // 1024} KB."
        )
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise RequirementsPolicyError(
            f"{label} precisa estar salvo em UTF-8."
        ) from error
    validate_requirements_text(text, label)


def is_requirements_path(name: str) -> bool:
    """Qualquer requirements.txt do pacote, sem diferença de maiúsculas (Windows)."""
    return PurePosixPath(name.replace("\\", "/")).name.casefold() == REQUIREMENTS_FILENAME


def validate_package_requirements(contents: dict[str, bytes]) -> None:
    """Valida todo requirements.txt do pacote.

    O Cheetah usa o arquivo ao lado do entrypoint ou o da raiz, e o
    entrypoint pode vir do manifesto ou do primeiro main.py. Validar
    todos garante que o arquivo escolhido lá já passou por aqui.
    """
    for name in sorted(contents):
        if is_requirements_path(name):
            validate_requirements_bytes(contents[name], name)


def validate_zip_requirements(zip_path) -> None:
    """Mesma regra para um ZIP já aprovado por security.artifacts.validar_zip.

    Lê só os requirements.txt; o restante do pacote não é carregado.
    """
    with zipfile.ZipFile(zip_path, "r") as archive:
        members = sorted(
            (info for info in archive.infolist()
             if not info.is_dir() and is_requirements_path(info.filename)),
            key=lambda info: info.filename,
        )
        for info in members:
            label = info.filename.replace("\\", "/")
            if info.file_size > MAX_REQUIREMENTS_BYTES:
                raise RequirementsPolicyError(
                    f"{label} é grande demais. O limite é {MAX_REQUIREMENTS_BYTES // 1024} KB."
                )
            validate_requirements_bytes(archive.read(info), label)
