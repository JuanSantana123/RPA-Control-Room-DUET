"""Nomes de variáveis que o código Python do Robot lê.

O Robot não declara nada à parte: o Lion lê os arquivos ``.py`` do pacote
e reconhece três formas, com o nome escrito entre aspas:

    os.getenv("financeiro_email")
    os.environ["financeiro_email"]
    os.environ.get("financeiro_email")

Também valem ``import os as x`` e ``from os import getenv, environ``.
Escrita (``os.environ["x"] = ...``), ``del``, teste ``"x" in os.environ``
e nome calculado (``os.getenv(nome)``) não contam: não são leitura de um
nome conhecido. Quem decide se o nome pode ser usado é o cadastro de
Variáveis; aqui só se extraem os nomes.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping

from variables.rules import VariableRuleError, normalize_name

# Pastas de ambiente virtual, bibliotecas instaladas e cache: código de
# terceiros que o Robot não escreveu e que lê variáveis do próprio Windows.
IGNORED_DIRECTORIES = frozenset(
    {"venv", ".venv", "site-packages", "__pycache__", ".git"}
)

MAX_SCAN_FILE_BYTES = 5 * 1024 * 1024


def is_python_source(path: str) -> bool:
    parts = [part for part in path.replace("\\", "/").split("/") if part]
    if not parts or not parts[-1].lower().endswith(".py"):
        return False
    return not any(part.lower() in IGNORED_DIRECTORIES for part in parts[:-1])


def _literal_name(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


class _ReadCollector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.os_names: set[str] = set()
        self.getenv_names: set[str] = set()
        self.environ_names: set[str] = set()
        self.found: list[tuple[int, int, str]] = []

    def collect_imports(self, tree: ast.AST) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "os":
                        self.os_names.add(alias.asname or "os")
            elif isinstance(node, ast.ImportFrom) and node.module == "os" and not node.level:
                for alias in node.names:
                    if alias.name == "getenv":
                        self.getenv_names.add(alias.asname or "getenv")
                    elif alias.name == "environ":
                        self.environ_names.add(alias.asname or "environ")

    def _is_os(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Name) and node.id in self.os_names

    def _is_environ(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return node.id in self.environ_names
        return isinstance(node, ast.Attribute) and node.attr == "environ" and self._is_os(node.value)

    def _is_getenv(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return node.id in self.getenv_names
        if isinstance(node, ast.Attribute):
            if node.attr == "getenv":
                return self._is_os(node.value)
            if node.attr == "get":
                return self._is_environ(node.value)
        return False

    def _add(self, node: ast.AST, name: str | None) -> None:
        if name is not None:
            self.found.append((node.lineno, node.col_offset, name))

    def visit_Call(self, node: ast.Call) -> None:
        if node.args and self._is_getenv(node.func):
            self._add(node, _literal_name(node.args[0]))
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if isinstance(node.ctx, ast.Load) and self._is_environ(node.value):
            self._add(node, _literal_name(node.slice))
        self.generic_visit(node)


def _scan_source(path: str, body: bytes) -> list[str]:
    if len(body) > MAX_SCAN_FILE_BYTES:
        raise VariableRuleError(
            f"O arquivo {path} é grande demais para conferir as variáveis. "
            f"O limite é {MAX_SCAN_FILE_BYTES // (1024 * 1024)} MB."
        )
    try:
        source = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise VariableRuleError(
            f"Não foi possível ler {path}: o arquivo não está em UTF-8."
        ) from None
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as error:
        raise VariableRuleError(
            f"Não foi possível ler {path}: erro de sintaxe na linha {error.lineno}."
        ) from None
    except ValueError:
        raise VariableRuleError(
            f"Não foi possível ler {path}: o arquivo tem caracteres inválidos."
        ) from None

    collector = _ReadCollector()
    collector.collect_imports(tree)
    if not (collector.os_names or collector.getenv_names or collector.environ_names):
        return []
    collector.visit(tree)
    return [name for _line, _column, name in sorted(collector.found)]


def scan_variable_reads(contents: Mapping[str, bytes]) -> list[str]:
    """Nomes lidos pelo código, na ordem dos arquivos e das linhas.

    Repetições saem sem diferenciar maiúsculas (vale a primeira grafia).
    Levanta ``VariableRuleError`` quando um ``.py`` não pode ser lido.
    """

    names: list[str] = []
    seen: set[str] = set()
    for path in sorted(contents, key=lambda item: item.replace("\\", "/")):
        if not is_python_source(path):
            continue
        display = path.replace("\\", "/")
        for name in _scan_source(display, contents[path]):
            normalized = normalize_name(name)
            if normalized not in seen:
                seen.add(normalized)
                names.append(name)
    return names
