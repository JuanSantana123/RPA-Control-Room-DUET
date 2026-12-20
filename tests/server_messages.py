"""Acha, no código do servidor, os textos em português que podem chegar à tela.

Usado por test_server_messages_i18n.py. O servidor fala português; o navegador
troca pelo inglês de frontend/src/i18n/en/server.ts.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Pastas que não respondem à interface: instalador, agente, ferramentas e banco.
FORA = re.compile(
    r"^(tests|installer_tooling|alembic|migrations|scripts|frontend|tools|docs|packaging|"
    r"releases|developer_bridge|agent|models)/|^migracao_"
)
ERRO = re.compile(r"(Error|Exception|Invalid[oa]|Falha|Denied|Recusad[oa]|Indisponivel|Mudou)$")
ERRO_INTERNO = {"RuntimeError", "ValueError", "TypeError", "KeyError", "AssertionError", "SystemExit", "NotImplementedError"}
CAMPO = re.compile(r"^(detail|message|mensagem|detalhe|error|error_message|erro|aviso|avisos|warnings?|notices?)$")
LISTA = re.compile(r"^(avisos|erros|problemas|warnings|errors|notices)\.(append|insert)$")
# Textos que não vão para a tela: log, documentação da API, SQL e cabeçalho.
IGNORA_CHAMADA = re.compile(
    r"(^|\.)(debug|info|warning|error|exception|critical|print|text|getLogger|log_event|APIRouter|FastAPI|"
    r"CheckConstraint|Column|compile|Index|add_argument|close|send_mail|get_logger)$"
)
IGNORA_ARGUMENTO = {"summary", "description", "response_description", "tags", "title", "examples", "reason"}
PORTUGUES = re.compile(
    r"[áàâãéêíóôõúç]|\b(foi|para|sem|uma?|dos?|das?|com|informe|escolha|erro|falha|use|deve)\b", re.I
)


def _texto(no: ast.AST) -> str | None:
    """O texto do literal, com {0}, {1}… no lugar das partes variáveis."""
    partes: list[str] = []
    contador = 0

    def junta(item: ast.AST) -> bool:
        nonlocal contador
        if isinstance(item, ast.Constant) and isinstance(item.value, str):
            partes.append(item.value)
            return True
        if isinstance(item, ast.JoinedStr):
            for valor in item.values:
                if isinstance(valor, ast.Constant):
                    partes.append(str(valor.value))
                else:
                    partes.append(f"{{{contador}}}")
                    contador += 1
            return True
        if isinstance(item, ast.BinOp) and isinstance(item.op, ast.Add):
            return junta(item.left) and junta(item.right)
        return False

    return "".join(partes) if junta(no) else None


class _Leitor:
    def __init__(self, arquivo: str) -> None:
        self.arquivo = arquivo
        self.achados: dict[str, str] = {}

    def anda(self, no: ast.AST, destino: bool = False) -> None:
        if isinstance(no, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            corpo = no.body
            if corpo and isinstance(corpo[0], ast.Expr) and isinstance(corpo[0].value, ast.Constant):
                corpo = corpo[1:]
            for item in corpo:
                self.anda(item)
            return
        texto = _texto(no)
        if texto is not None:
            limpo = texto.strip()
            visivel = re.sub(r"\{\d+\}", "", limpo)
            if " " in limpo and re.search(r"[A-Za-zÀ-ú]{3}", visivel) and (destino or PORTUGUES.search(visivel)):
                self.achados.setdefault(texto, f"{self.arquivo}:{no.lineno}")
            if isinstance(no, ast.JoinedStr):
                for valor in no.values:
                    if isinstance(valor, ast.FormattedValue):
                        self.anda(valor.value)
            return
        if isinstance(no, ast.Call):
            nome = ast.unparse(no.func)
            if IGNORA_CHAMADA.search(nome) and not LISTA.match(nome):
                return
            curto = nome.rsplit(".", 1)[-1]
            alvo = bool(ERRO.search(curto)) and curto not in ERRO_INTERNO or bool(LISTA.match(nome))
            for item in no.args:
                self.anda(item, alvo)
            for chave in no.keywords:
                if chave.arg not in IGNORA_ARGUMENTO:
                    self.anda(chave.value, bool(chave.arg and CAMPO.match(chave.arg)))
            self.anda(no.func)
            return
        if isinstance(no, ast.Dict):
            for chave, valor in zip(no.keys, no.values):
                nome = chave.value if isinstance(chave, ast.Constant) else ""
                self.anda(valor, isinstance(nome, str) and bool(CAMPO.match(nome)))
            return
        for filho in ast.iter_child_nodes(no):
            # Num if/else ou "a or b", os dois lados vão para o mesmo destino.
            self.anda(filho, destino and isinstance(no, (ast.IfExp, ast.BoolOp)) and filho is not getattr(no, "test", None))


def arquivos_do_servidor() -> list[str]:
    """O código que main.py alcança pelos imports, inclusive os feitos dentro de função.

    Seguir os imports dispensa o git e nunca abre pastas de dados ou de robôs.
    """
    vistos: set[str] = set()
    fila = ["main.py", "baboon/mcp_bridge_fonte.py"]  # a ponte MCP é enviada como texto, não importada
    while fila:
        arquivo = fila.pop()
        if arquivo in vistos:
            continue
        vistos.add(arquivo)
        pacote = arquivo.split("/")[:-1]
        for no in ast.walk(ast.parse((ROOT / arquivo).read_text(encoding="utf-8-sig"))):
            if isinstance(no, ast.Import):
                modulos = [nome.name for nome in no.names]
            elif isinstance(no, ast.ImportFrom):
                base = pacote[: len(pacote) - no.level + 1] if no.level else []
                base = ".".join([*base, *([no.module] if no.module else [])])
                modulos = [base, *(f"{base}.{nome.name}" for nome in no.names)]
            else:
                continue
            for modulo in modulos:
                caminho = modulo.replace(".", "/")
                fila += [c for c in (f"{caminho}.py", f"{caminho}/__init__.py") if caminho and (ROOT / c).is_file()]
    return sorted(vistos)


def textos_do_servidor() -> dict[str, str]:
    """{texto: "arquivo:linha"} de tudo que o servidor pode mandar à tela."""
    achados: dict[str, str] = {}
    for arquivo in arquivos_do_servidor():
        if FORA.search(arquivo):
            continue
        leitor = _Leitor(arquivo)
        leitor.anda(ast.parse((ROOT / arquivo).read_text(encoding="utf-8-sig")))
        for texto, onde in leitor.achados.items():
            achados.setdefault(texto, onde)
    return achados
