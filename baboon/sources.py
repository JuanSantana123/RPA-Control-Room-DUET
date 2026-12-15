"""Pacotes e execução isolada das Fontes dos Assistentes.

Uma Fonte é um ZIP com `fonte.py` na raiz, escrito pela TI. O Lion
lê o fonte.py na publicação (sem executar) e descobre o modo:

    Modo ferramentas (a IA do Lion responde):
        cada função pública (nome sem "_" no início) vira uma
        ferramenta que a IA configurada no assistente pode chamar:

            nome(texto[, contexto]) -> lista de até 10 dicionários
                {"texto": "...", "arquivo": "nome exibido",
                 "referencia": "..."}
              ou um texto simples.

        A docstring da função explica à IA quando usá-la.

    Modo responder (o código responde sozinho):
        responder(pergunta[, contexto]) -> texto, ou
            {"texto": "...", "arquivos": [{"nome", "referencia"}]}

        A IA do Lion não é chamada: quem responde é o código (que
        pode chamar a própria IA, com a chave vinda do Vault).

    Nos dois modos, opcional:
        baixar(referencia[, contexto]) -> bytes ou (nome, bytes)

`contexto` traz {"config": {...}, "credencial": {...} | None} e, no
responder, também "historico": [{"papel", "texto"}].

Regras de segurança:

    - o ZIP é validado na publicação (sem caminho absoluto, sem "..",
      sem link, tamanho e quantidade de arquivos limitados) e fica
      gravado com o SHA-256 como nome; o caminho nunca é exibido;
    - antes de cada execução o SHA-256 do ZIP é conferido de novo;
    - cada chamada roda em outro processo Python (`-I`), com variáveis
      de ambiente mínimas: a Fonte não vê DATABASE_URL, a chave mestra
      nem os tokens do Lion;
    - só funções descobertas na publicação podem ser chamadas;
    - a credencial do Vault vai pela entrada padrão, nunca pela linha
      de comando, e nada da entrada é registrado em log;
    - tempo limite e tamanho máximo de saída são aplicados pelo Lion.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


BASE_DIRECTORY = Path(os.path.abspath(__file__)).parent.parent

RUNNER_PATH = Path(os.path.abspath(__file__)).parent / "source_runner.py"

ENTRY_FILE = "fonte.py"

MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_ZIP_MEMBERS = 2000
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024

SEARCH_TIMEOUT_SECONDS = 20
RESPONDER_TIMEOUT_SECONDS = 150
DOWNLOAD_TIMEOUT_SECONDS = 60
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024

# Resposta de uma função: 10 trechos de 4000 caracteres cabem com folga.
MAX_SEARCH_OUTPUT_BYTES = 2 * 1024 * 1024

# Funções que viram ferramentas e textos que vão para a IA.
MAX_TOOLS = 10
MAX_TOOL_DESCRIPTION = 1000
MAX_TOOL_TEXT = 20000
MAX_RESPONDER_TEXT = 20000
MAX_RESPONDER_FILES = 10
TOOL_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")

# Funções com papel fixo: não viram ferramenta.
FUNCOES_ESPECIAIS = ("baixar", "responder")

# Versões publicadas antes da leitura das funções: só buscar + baixar.
CAPACIDADES_LEGADAS = {
    "tools": [{"name": "buscar", "description": ""}],
    "responder": False,
    "baixar": True,
}

# Variáveis de ambiente que o processo da Fonte recebe do Lion.
# Qualquer outra (DATABASE_URL, chaves, tokens) fica de fora.
_ENV_PERMITIDAS = ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMPUTERNAME", "USERDOMAIN", "USERNAME")


class SourceError(Exception):
    """Falha controlada de uma Fonte. `code` é seguro para exibir."""

    def __init__(self, code: str, detail: str | None = None):
        super().__init__(code)
        self.code = code
        # Tipo do erro e linha dentro da Fonte; nunca a mensagem.
        self.detail = detail


@dataclass(frozen=True)
class SourcePackage:
    sha256: str
    size_bytes: int
    capabilities: dict


def storage_root() -> Path:
    configurado = os.getenv("SAVANNAZ_ASSISTANTS_STORAGE_DIR", "").strip()
    if configurado:
        return Path(configurado)
    return BASE_DIRECTORY / "storage" / "baboon_sources"


def _pacotes_dir() -> Path:
    return storage_root() / "packages"


def _extraidos_dir() -> Path:
    return storage_root() / "extracted"


def _caminho_pacote(sha256: str) -> Path:
    if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
        raise SourceError("pacote_invalido")
    return _pacotes_dir() / f"{sha256}.zip"


def caminho_pacote(sha256: str) -> Path:
    """Caminho do ZIP publicado. Uso interno: nunca exibir."""

    return _caminho_pacote(sha256)


# ============================================================
# VALIDAÇÃO E GRAVAÇÃO DO PACOTE
# ============================================================

def _nome_membro_seguro(nome: str) -> bool:
    normalizado = nome.replace("\\", "/")
    if not normalizado or normalizado.startswith("/") or ":" in normalizado:
        return False
    partes = [p for p in normalizado.split("/") if p]
    return all(p not in ("..", ".") for p in partes)


def validar_pacote(conteudo: bytes) -> dict:
    """
    Valida o ZIP sem executar nada e devolve as capacidades do
    fonte.py. Lança SourceError com código.
    """

    if not conteudo:
        raise SourceError("pacote_vazio")
    if len(conteudo) > MAX_ZIP_BYTES:
        raise SourceError("pacote_grande")

    try:
        arquivo_zip = zipfile.ZipFile(io.BytesIO(conteudo))
    except zipfile.BadZipFile as erro:
        raise SourceError("pacote_nao_zip") from erro

    with arquivo_zip:
        membros = arquivo_zip.infolist()
        if len(membros) > MAX_ZIP_MEMBERS:
            raise SourceError("pacote_muitos_arquivos")

        total = 0
        tem_entrada = False
        for membro in membros:
            if not _nome_membro_seguro(membro.filename):
                raise SourceError("pacote_caminho_invalido")
            # Bits de tipo Unix: recusa links simbólicos.
            if (membro.external_attr >> 16) & 0o170000 == 0o120000:
                raise SourceError("pacote_caminho_invalido")
            total += membro.file_size
            if total > MAX_UNCOMPRESSED_BYTES:
                raise SourceError("pacote_grande")
            if membro.filename.replace("\\", "/") == ENTRY_FILE:
                tem_entrada = True

        if not tem_entrada:
            raise SourceError("pacote_sem_fonte")

        try:
            codigo = arquivo_zip.read(ENTRY_FILE).decode("utf-8-sig")
            arvore = ast.parse(codigo, filename=ENTRY_FILE)
        except (UnicodeDecodeError, SyntaxError, ValueError) as erro:
            raise SourceError("fonte_sintaxe") from erro

    return analisar_fonte(arvore)


def _assinatura_valida(no: ast.FunctionDef) -> bool:
    """Aceita f(x) ou f(x, contexto); parâmetros extras só com padrão."""

    argumentos = no.args
    posicionais = list(argumentos.posonlyargs) + list(argumentos.args)
    obrigatorios = len(posicionais) - len(argumentos.defaults)
    if obrigatorios > 2:
        return False
    if not posicionais and not argumentos.vararg:
        return False
    # Parâmetros só por nome precisam ter valor padrão.
    return all(padrao is not None for padrao in argumentos.kw_defaults)


def analisar_fonte(arvore: ast.Module) -> dict:
    """
    Lê as funções de nível superior do fonte.py.

    Funções com nome começando por "_" são internas e ignoradas.
    O resto vira ferramenta, exceto baixar e responder.
    """

    ferramentas: list[dict] = []
    tem_responder = False
    tem_baixar = False
    vistas: set[str] = set()

    for no in arvore.body:
        if not isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        nome = no.name
        if nome.startswith("_"):
            continue
        if nome in vistas:
            # Redefinição: vale a última, como no Python.
            ferramentas = [f for f in ferramentas if f["name"] != nome]
        vistas.add(nome)
        if not TOOL_NAME_PATTERN.match(nome):
            raise SourceError("fonte_nome_funcao", nome[:64])
        if isinstance(no, ast.AsyncFunctionDef) or not _assinatura_valida(no):
            raise SourceError("fonte_assinatura", nome)

        if nome == "responder":
            tem_responder = True
            continue
        if nome == "baixar":
            tem_baixar = True
            continue

        descricao = (ast.get_docstring(no) or "").strip()
        ferramentas.append({"name": nome, "description": descricao[:MAX_TOOL_DESCRIPTION]})

    if len(ferramentas) > MAX_TOOLS:
        raise SourceError("fonte_muitas_funcoes")
    if not tem_responder and not ferramentas:
        raise SourceError("fonte_sem_funcoes")
    return {"tools": ferramentas, "responder": tem_responder, "baixar": tem_baixar}


def capacidades(capabilities_json: str | None) -> dict:
    """Capacidades gravadas na versão; NULL vale como versão antiga."""

    if not capabilities_json:
        return json.loads(json.dumps(CAPACIDADES_LEGADAS))
    try:
        dados = json.loads(capabilities_json)
    except json.JSONDecodeError:
        return json.loads(json.dumps(CAPACIDADES_LEGADAS))
    ferramentas = []
    for item in dados.get("tools") or []:
        if isinstance(item, dict) and isinstance(item.get("name"), str) and TOOL_NAME_PATTERN.match(item["name"]):
            ferramentas.append({"name": item["name"], "description": str(item.get("description") or "")})
    return {
        "tools": ferramentas[:MAX_TOOLS],
        "responder": bool(dados.get("responder")),
        "baixar": bool(dados.get("baixar")),
    }


def gravar_pacote(conteudo: bytes) -> SourcePackage:
    """Valida e grava o ZIP. O mesmo conteúdo reaproveita o arquivo."""

    capacidades_lidas = validar_pacote(conteudo)
    sha256 = hashlib.sha256(conteudo).hexdigest()
    destino = _caminho_pacote(sha256)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.exists():
        temporario = destino.with_suffix(".tmp")
        temporario.write_bytes(conteudo)
        os.replace(temporario, destino)
    return SourcePackage(sha256=sha256, size_bytes=len(conteudo), capabilities=capacidades_lidas)


def _sha256_arquivo(caminho: Path) -> str:
    resumo = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


_extracao_lock = threading.Lock()


def preparar_pasta(sha256: str) -> Path:
    """
    Confere o SHA-256 do ZIP e devolve a pasta extraída.

    A extração acontece uma vez por versão; o ZIP é conferido
    em toda execução.
    """

    pacote = _caminho_pacote(sha256)
    if not pacote.is_file():
        raise SourceError("pacote_ausente")
    if _sha256_arquivo(pacote) != sha256:
        raise SourceError("pacote_alterado")

    pasta = _extraidos_dir() / sha256
    marcador = pasta / ".savannaz-ok"
    if marcador.is_file():
        return pasta

    with _extracao_lock:
        if marcador.is_file():
            return pasta
        temporaria = _extraidos_dir() / f"{sha256}.tmp"
        shutil.rmtree(temporaria, ignore_errors=True)
        temporaria.mkdir(parents=True)
        raiz = temporaria.resolve()
        with zipfile.ZipFile(pacote) as arquivo_zip:
            for membro in arquivo_zip.infolist():
                if not _nome_membro_seguro(membro.filename):
                    raise SourceError("pacote_caminho_invalido")
                alvo = (temporaria / membro.filename).resolve()
                if alvo != raiz and raiz not in alvo.parents:
                    raise SourceError("pacote_caminho_invalido")
            arquivo_zip.extractall(temporaria)
        (temporaria / ".savannaz-ok").write_text(sha256, encoding="ascii")
        shutil.rmtree(pasta, ignore_errors=True)
        os.replace(temporaria, pasta)
    return pasta


# ============================================================
# EXECUÇÃO ISOLADA
# ============================================================

def ambiente_isolado() -> dict[str, str]:
    """Variáveis mínimas para o processo da Fonte."""

    ambiente = {}
    for nome in _ENV_PERMITIDAS:
        valor = os.environ.get(nome)
        if valor:
            ambiente[nome] = valor
    raiz_sistema = ambiente.get("SYSTEMROOT")
    if raiz_sistema:
        ambiente["PATH"] = os.pathsep.join(
            [os.path.join(raiz_sistema, "System32"), raiz_sistema]
        )
    ambiente["PYTHONIOENCODING"] = "utf-8"
    ambiente["PYTHONUTF8"] = "1"
    ambiente["PYTHONDONTWRITEBYTECODE"] = "1"
    return ambiente


def _executar(pedido: dict, timeout: float, limite_saida: int) -> bytes:
    """Roda o runner e devolve a saída padrão, sem registrar a entrada."""

    entrada = json.dumps(pedido, ensure_ascii=False).encode("utf-8")
    pasta_trabalho = storage_root() / "work"
    pasta_trabalho.mkdir(parents=True, exist_ok=True)

    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    processo = subprocess.Popen(
        [sys.executable, "-I", "-B", str(RUNNER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd=str(pasta_trabalho),
        env=ambiente_isolado(),
        creationflags=flags,
    )

    estourou = threading.Event()
    excedeu = threading.Event()

    def encerrar_por_tempo():
        estourou.set()
        processo.kill()

    relogio = threading.Timer(timeout, encerrar_por_tempo)
    relogio.daemon = True
    relogio.start()

    def escrever_entrada():
        try:
            processo.stdin.write(entrada)
        except OSError:
            pass
        finally:
            try:
                processo.stdin.close()
            except OSError:
                pass

    escritor = threading.Thread(target=escrever_entrada, daemon=True)
    escritor.start()

    partes: list[bytes] = []
    total = 0
    try:
        while True:
            bloco = processo.stdout.read(64 * 1024)
            if not bloco:
                break
            total += len(bloco)
            if total > limite_saida:
                excedeu.set()
                processo.kill()
                break
            partes.append(bloco)
        processo.wait()
    finally:
        relogio.cancel()
        processo.stdout.close()

    if estourou.is_set():
        raise SourceError("tempo_esgotado")
    if excedeu.is_set():
        raise SourceError("arquivo_grande")
    return b"".join(partes)


# Executa um pedido: (sha256, pedido, timeout, limite_saida) -> saída.
# O executor remoto (source_remote.ExecutorRemoto) roda no Device de IA.
Executor = Callable[[str, dict, float, int], bytes]


def _rodar(sha256: str, pedido: dict, timeout: float, limite_saida: int, executor: Executor | None) -> bytes:
    if executor is not None:
        return executor(sha256, pedido, timeout, limite_saida)
    pasta = preparar_pasta(sha256)
    return _executar({**pedido, "pasta_fonte": str(pasta)}, timeout=timeout, limite_saida=limite_saida)


def _ler_cabecalho(saida: bytes) -> tuple[dict, bytes]:
    linha, _, resto = saida.partition(b"\n")
    try:
        cabecalho = json.loads(linha.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise SourceError("resposta_invalida") from erro
    if not isinstance(cabecalho, dict):
        raise SourceError("resposta_invalida")
    if not cabecalho.get("ok"):
        codigo = str(cabecalho.get("erro") or "execucao")
        detalhe = None
        if cabecalho.get("tipo"):
            detalhe = str(cabecalho.get("tipo"))[:80]
            if cabecalho.get("local"):
                detalhe += f" em {str(cabecalho.get('local'))[:160]}"
        raise SourceError(codigo, detalhe)
    return cabecalho, resto


@dataclass(frozen=True)
class SearchResult:
    texto: str
    arquivo: str
    referencia: str


@dataclass(frozen=True)
class ToolOutput:
    """Resultado de uma função: trechos com arquivo e/ou texto simples."""

    resultados: list[SearchResult]
    texto: str | None = None


def _converter_resultados(resultados) -> list[SearchResult]:
    if not isinstance(resultados, list):
        raise SourceError("resposta_invalida")
    convertidos = []
    for item in resultados[:10]:
        if not isinstance(item, dict):
            raise SourceError("resposta_invalida")
        texto, arquivo, referencia = item.get("texto"), item.get("arquivo"), item.get("referencia")
        if not all(isinstance(v, str) for v in (texto, arquivo, referencia)) or not arquivo or not referencia:
            raise SourceError("resposta_invalida")
        convertidos.append(SearchResult(texto=texto, arquivo=arquivo, referencia=referencia))
    return convertidos


def executar_ferramenta(
    sha256: str,
    nome: str,
    permitidas: list[str],
    texto: str,
    config: dict,
    credencial: dict | None,
    timeout: float = SEARCH_TIMEOUT_SECONDS,
    executor: Executor | None = None,
) -> ToolOutput:
    """Chama uma função do fonte.py descoberta na publicação."""

    if nome not in permitidas or not TOOL_NAME_PATTERN.match(nome) or nome in FUNCOES_ESPECIAIS:
        raise SourceError("operacao_invalida")
    saida = _rodar(
        sha256,
        {
            "operacao": "ferramenta",
            "funcao": nome,
            "permitidas": list(permitidas),
            "pergunta": texto,
            "config": config,
            "credencial": credencial,
        },
        timeout,
        MAX_SEARCH_OUTPUT_BYTES,
        executor,
    )
    cabecalho, _ = _ler_cabecalho(saida)
    texto_livre = cabecalho.get("texto")
    if texto_livre is not None and not isinstance(texto_livre, str):
        raise SourceError("resposta_invalida")
    return ToolOutput(
        resultados=_converter_resultados(cabecalho.get("resultados") or []),
        texto=texto_livre[:MAX_TOOL_TEXT] if texto_livre is not None else None,
    )


def buscar(
    sha256: str,
    pergunta: str,
    config: dict,
    credencial: dict | None,
    timeout: float = SEARCH_TIMEOUT_SECONDS,
    executor: Executor | None = None,
) -> list[SearchResult]:
    """Atalho para a função buscar (versões antigas e testes)."""

    return executar_ferramenta(
        sha256, "buscar", ["buscar"], pergunta, config, credencial, timeout, executor=executor
    ).resultados


@dataclass(frozen=True)
class ResponderOutput:
    texto: str
    # (nome exibido, referência para baixar)
    arquivos: list[tuple[str, str]]


def responder(
    sha256: str,
    pergunta: str,
    historico: list[dict],
    config: dict,
    credencial: dict | None,
    timeout: float = RESPONDER_TIMEOUT_SECONDS,
    executor: Executor | None = None,
) -> ResponderOutput:
    """O código da Fonte responde sozinho (modo responder)."""

    saida = _rodar(
        sha256,
        {
            "operacao": "responder",
            "pergunta": pergunta,
            "historico": historico,
            "config": config,
            "credencial": credencial,
        },
        timeout,
        MAX_SEARCH_OUTPUT_BYTES,
        executor,
    )
    cabecalho, _ = _ler_cabecalho(saida)
    texto = cabecalho.get("texto")
    arquivos = cabecalho.get("arquivos") or []
    if not isinstance(texto, str) or not isinstance(arquivos, list):
        raise SourceError("resposta_invalida")
    convertidos = []
    for item in arquivos[:MAX_RESPONDER_FILES]:
        if not isinstance(item, dict):
            raise SourceError("resposta_invalida")
        nome, referencia = item.get("nome"), item.get("referencia")
        if not isinstance(nome, str) or not isinstance(referencia, str) or not nome.strip() or not referencia:
            raise SourceError("resposta_invalida")
        convertidos.append((nome.strip()[:255], referencia))
    return ResponderOutput(texto=texto[:MAX_RESPONDER_TEXT], arquivos=convertidos)


def baixar(
    sha256: str,
    referencia: str,
    config: dict,
    credencial: dict | None,
    timeout: float = DOWNLOAD_TIMEOUT_SECONDS,
    limite_bytes: int = MAX_DOWNLOAD_BYTES,
    executor: Executor | None = None,
) -> tuple[str, bytes]:
    saida = _rodar(
        sha256,
        {
            "operacao": "baixar",
            "referencia": referencia,
            "limite_bytes": limite_bytes,
            "config": config,
            "credencial": credencial,
        },
        timeout,
        # Cabeçalho JSON + bytes do arquivo.
        limite_bytes + 64 * 1024,
        executor,
    )
    cabecalho, conteudo = _ler_cabecalho(saida)
    tamanho = cabecalho.get("tamanho")
    if not isinstance(tamanho, int) or tamanho != len(conteudo):
        raise SourceError("resposta_invalida")
    if len(conteudo) > limite_bytes:
        raise SourceError("arquivo_grande")
    nome = cabecalho.get("nome")
    if not isinstance(nome, str) or not nome.strip():
        raise SourceError("resposta_invalida")
    return nome.strip()[:255], conteudo
