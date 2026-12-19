"""
Chamada à IA feita pela máquina de IA (Cheetah), não pelo Lion.

O Lion continua montando o pedido com o molde (corpo, cabeçalhos,
tentativas, leitura da resposta e erros em ai_provider). Só o envio
muda: o TransporteNaMaquina entrega o pedido pronto a um Device de IA,
que roda um pacote interno (fonte.py só com a biblioteca padrão) e
devolve o status e o corpo da resposta do provedor.

- A chave de API vai para o Device na conexão protegida do Cheetah,
  nunca em disco no Lion nem em log.
- Sem Device de IA disponível, a pergunta falha com mensagem clara:
  o Lion não chama a IA sozinho.
- Devices cheios: a pergunta espera na fila até o tempo total dela.
- O tempo de cada chamada vem da configuração dos Assistentes.
- Moldes de sessão (ChatGPT Agents) não passam por aqui.
"""

from __future__ import annotations

import functools
import hashlib
import io
import json
import os
import random
import tempfile
import time
import zipfile

import httpx2
from sqlalchemy.orm import Session

from baboon import ai_provider, assistant_runs, document_wait, source_remote, sources
from baboon.ai_provider import ProviderError
from baboon.sources import SourceError, caminho_pacote

# Referência fixa da chamada: o pacote só tem a função baixar.
REFERENCIA = "ia"

# O Cheetah aceita até 2 MB no corpo do /run: folga para o envelope.
MAX_PEDIDO_BYTES = 1_900_000
# Um PDF para o leitor externo: o Cheetah 1.0.14 aceita 96 MB no /run.
MAX_PEDIDO_DOCUMENTO_BYTES = 90_000_000

# A fonte desiste um pouco antes do corte do Cheetah, para devolver
# "tempo" em vez de ser encerrada.
FOLGA_DA_FONTE_SEGUNDOS = 5

# Menos que isso de prazo não vale começar uma chamada.
MIN_PRAZO_SEGUNDOS = 1.0

# Espera na fila quando os Devices estão cheios: base + sorteio.
ESPERA_BASE_SEGUNDOS = 0.5
ESPERA_SORTEIO_SEGUNDOS = 1.0

# Cabeçalho da saída (status e tipo) além do corpo da resposta.
FOLGA_DO_CABECALHO_BYTES = 4096

# Cabeçalhos do envio do httpx2 que o urllib da máquina refaz sozinho.
# accept-encoding sai: a máquina pede a resposta sem compressão.
_CABECALHOS_DO_ENVIO = frozenset({
    "host", "content-length", "accept-encoding", "connection", "transfer-encoding",
})


FONTE_IA = '''"""
Chamada à IA feita na máquina de IA pelo SAVANNAZ.

Pacote interno do Lion: só biblioteca padrão. Recebe o pedido pronto
(endereço, cabeçalhos e corpo) e devolve o status e o corpo da
resposta. Nunca segue redirecionamento. Falhas de rede voltam só com
o tipo (rede, tempo, tls), nunca com o endereço.
"""

import gzip
import io
import json
import socket
import ssl
import urllib.error
import urllib.request


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _resultado(cabecalho, corpo=b""):
    return "ia.bin", json.dumps(cabecalho).encode("utf-8") + b"\\n" + corpo


def _tipo_da_falha(erro):
    if isinstance(erro, ssl.SSLCertVerificationError):
        return "tls"
    if isinstance(erro, (TimeoutError, socket.timeout)):
        return "tempo"
    return "rede"


def _ler(resposta, limite):
    dados = resposta.read(limite + 1)
    if len(dados) > limite:
        return None
    if (resposta.headers.get("Content-Encoding") or "").strip().lower() == "gzip":
        with gzip.GzipFile(fileobj=io.BytesIO(dados)) as arquivo:
            dados = arquivo.read(limite + 1)
        if len(dados) > limite:
            return None
    return dados


def baixar(referencia, contexto):
    config = contexto.get("config") or {}
    credencial = contexto.get("credencial") or {}
    limite = int(config.get("limite") or 0)
    metodo = config.get("metodo") or "POST"
    corpo = None
    if metodo == "POST" or (metodo != "GET" and config.get("corpo") is not None):
        corpo = json.dumps(config.get("corpo"), ensure_ascii=False).encode("utf-8")
    pedido = urllib.request.Request(
        credencial["url"],
        data=corpo,
        headers=dict(credencial.get("cabecalhos") or {}),
        method=metodo,
    )
    abridor = urllib.request.build_opener(_SemRedirecionar())
    try:
        resposta = abridor.open(pedido, timeout=float(config.get("tempo") or 60))
    except urllib.error.HTTPError as erro:
        resposta = erro
    except urllib.error.URLError as erro:
        return _resultado({"falha": _tipo_da_falha(erro.reason)})
    except Exception as erro:
        return _resultado({"falha": _tipo_da_falha(erro)})
    try:
        with resposta:
            status = int(resposta.code)
            tipo = resposta.headers.get("Content-Type")
            dados = _ler(resposta, limite)
    except Exception as erro:
        return _resultado({"falha": _tipo_da_falha(erro)})
    if dados is None:
        return _resultado({"falha": "grande"})
    return _resultado({"status": status, "tipo": tipo}, dados)
'''


@functools.lru_cache(maxsize=1)
def pacote_da_ia() -> tuple[str, bytes]:
    """ZIP sempre igual (data, atributos e ordem fixos): SHA-256 estável."""

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as arquivo:
        info = zipfile.ZipInfo("fonte.py", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_STORED
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        arquivo.writestr(info, FONTE_IA.encode("utf-8"))
    conteudo = buffer.getvalue()
    return hashlib.sha256(conteudo).hexdigest(), conteudo


def garantir_pacote(pacote: tuple[str, bytes] | None = None) -> str:
    """Grava o pacote interno (por padrão o da IA) junto dos pacotes das
    Fontes, se faltar."""

    sha256, conteudo = pacote or pacote_da_ia()
    destino = caminho_pacote(sha256)
    try:
        if hashlib.sha256(destino.read_bytes()).hexdigest() == sha256:
            return sha256
    except OSError:
        pass
    destino.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(dir=destino.parent, suffix=".tmp")
    try:
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(conteudo)
        os.replace(temporario, destino)
    except BaseException:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise
    return sha256


class TransporteNaMaquina(httpx2.BaseTransport):
    """Entrega o pedido pronto do httpx2 a um Device de IA."""

    def __init__(
        self,
        executor,
        *,
        prazo_final: float,
        limite_resposta: int,
        limite_pedido: int = MAX_PEDIDO_BYTES,
        relogio=time.monotonic,
        dormir=time.sleep,
        aleatorio=random.random,
    ):
        self.executor = executor
        self.prazo_final = prazo_final
        self.limite_resposta = limite_resposta
        self.limite_pedido = limite_pedido
        self._relogio = relogio
        self._dormir = dormir
        self._aleatorio = aleatorio

    def close(self) -> None:
        # O httpx2 fecha o transporte a cada tentativa; este vale pela
        # pergunta inteira e não guarda conexão aberta.
        return None

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        conteudo = request.read()
        url = str(request.url)
        cabecalhos = {
            nome: valor for nome, valor in request.headers.items()
            if nome.lower() not in _CABECALHOS_DO_ENVIO
        }
        tamanho = len(conteudo) + len(url) + sum(len(k) + len(v) for k, v in cabecalhos.items())
        if tamanho > self.limite_pedido:
            raise ProviderError("pedido_grande_ia")
        try:
            corpo = json.loads(conteudo) if conteudo else None
        except ValueError:
            raise ProviderError("maquina_ia_falhou") from None
        tempo_do_pedido = (request.extensions.get("timeout") or {}).get("read")
        config = {"corpo": corpo, "limite": self.limite_resposta}
        if request.method != "POST":
            config["metodo"] = request.method
        cabecalho, corpo_resposta = self._na_maquina(
            garantir_pacote(), config, {"url": url, "cabecalhos": cabecalhos}, tempo_do_pedido)
        tipo = cabecalho.get("tipo")
        headers = {"content-type": tipo} if isinstance(tipo, str) and tipo else {}
        return httpx2.Response(cabecalho["status"], headers=headers, content=corpo_resposta, request=request)

    def enviar_e_esperar(self, pedido: dict, corpo: dict, espera: dict) -> tuple[dict, bytes]:
        """Envio com espera (document_wait) numa execução só. O prazo da
        pergunta limita só a fila: a espera tem o próprio tempo máximo."""

        config = {"corpo": corpo, "espera": espera, "limite": document_wait.MAX_RESULTADO_BYTES}
        if len(json.dumps([config, pedido])) > self.limite_pedido:
            raise ProviderError("pedido_grande_ia")
        return self._na_maquina(
            garantir_pacote(document_wait.pacote()), config, pedido, None,
            execucao=document_wait.tempo_da_execucao(espera))

    def _na_maquina(
        self, sha256: str, config: dict, credencial: dict, tempo_do_pedido, *, execucao: float | None = None,
    ) -> tuple[dict, bytes]:
        """Roda o pacote quando houver vaga. Devolve o cabeçalho (status) e
        o corpo, ou lança ProviderError (Falha, no envio com espera)."""

        limite = config["limite"]
        esperou_na_fila = False
        falhas_de_rede = 0
        while True:
            restante = self.prazo_final - self._relogio()
            if restante < MIN_PRAZO_SEGUNDOS:
                raise ProviderError("maquinas_ia_ocupadas" if esperou_na_fila else "tempo_ia")
            assistant_runs.verificar_cancelamento(getattr(self.executor, "db", None))
            if self.executor.todos_cheios():
                esperou_na_fila = True
                self._marcar_na_fila(True)
                self._esperar(restante)
                continue
            self._marcar_na_fila(False)
            tempo = execucao or (min(float(tempo_do_pedido), restante) if tempo_do_pedido else restante)
            config["tempo"] = max(1.0, tempo - FOLGA_DA_FONTE_SEGUNDOS)
            try:
                _, saida = sources.baixar(
                    sha256, REFERENCIA, config, credencial,
                    timeout=tempo,
                    limite_bytes=limite + FOLGA_DO_CABECALHO_BYTES,
                    executor=self.executor,
                )
            except SourceError as erro:
                if erro.code == "device_ocupado":
                    esperou_na_fila = True
                    self._marcar_na_fila(True)
                    self._esperar(restante)
                    continue
                raise _erro_do_device(erro.code) from None

            cabecalho, corpo_resposta = _ler_saida(saida)
            falha = cabecalho.get("falha")
            if falha == "rede":
                falhas_de_rede += 1
                # Com espera não repete: o serviço pode ter aceitado o PDF.
                if falhas_de_rede < 2 and execucao is None:
                    continue
                raise ProviderError("sem_conexao_maquina")
            if falha == "tempo":
                raise ProviderError("tempo_ia")
            if falha == "tls":
                raise ProviderError("certificado_maquina")
            if falha == "grande":
                raise ProviderError("resposta_grande")
            if execucao is not None and falha in document_wait.FALHAS_DA_ESPERA:
                raise document_wait.Falha(falha, corpo_resposta)
            status = cabecalho.get("status")
            if falha is not None or not isinstance(status, int) or not 100 <= status <= 599:
                raise ProviderError("maquina_ia_falhou")
            return cabecalho, corpo_resposta

    def _marcar_na_fila(self, na_fila: bool) -> None:
        """A execução mostra que espera vaga (e em quais máquinas)."""

        db = getattr(self.executor, "db", None)
        if db is None or assistant_runs.atual() is None:
            return
        devices = [d.agent_id for d in self.executor._candidatos()] if na_fila else None
        assistant_runs.marcar_na_fila(db, na_fila, devices)

    def _esperar(self, restante: float) -> None:
        pausa = ESPERA_BASE_SEGUNDOS + self._aleatorio() * ESPERA_SORTEIO_SEGUNDOS
        self._dormir(max(0.0, min(pausa, restante)))


def _ler_saida(saida: bytes) -> tuple[dict, bytes]:
    linha, _, corpo = saida.partition(b"\n")
    try:
        cabecalho = json.loads(linha.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ProviderError("maquina_ia_falhou") from None
    if not isinstance(cabecalho, dict):
        raise ProviderError("maquina_ia_falhou")
    return cabecalho, corpo


def _erro_do_device(codigo: str) -> ProviderError:
    erro = _traduzir_erro_do_device(codigo)
    erro.codigo_da_maquina = codigo
    return erro


def _traduzir_erro_do_device(codigo: str) -> ProviderError:
    if codigo == "sem_maquina_ia":
        return ProviderError("sem_maquina_ia")
    if codigo == "tempo_esgotado":
        return ProviderError("tempo_ia")
    if codigo == "arquivo_grande":
        return ProviderError("resposta_grande")
    if codigo == "pedido_grande":
        return ProviderError("pedido_grande_ia")
    if codigo in source_remote.CODIGOS_DA_CONTA:
        return ProviderError("maquina_ia_conta", mensagem=f"Código da máquina de IA: {codigo}.")
    return ProviderError("maquina_ia_falhou", mensagem=f"Código da máquina de IA: {codigo}.")


def criar_transporte(
    db: Session,
    limites: ai_provider.Limites | None = None,
    permitidos: list[str] | None = None,
    *,
    limite_pedido: int = MAX_PEDIDO_BYTES,
) -> TransporteNaMaquina:
    """Transporte de uma pergunta. Os Devices de IA são lidos na primeira
    chamada e o banco é solto logo depois (ExecutorRemoto).

    permitidos: as máquinas escolhidas no assistente (None = qualquer uma)."""

    limites = limites or ai_provider.Limites()
    executor = source_remote.ExecutorRemoto(db, permitidos=permitidos, papel="ia")
    return TransporteNaMaquina(
        executor,
        prazo_final=time.monotonic() + limites.answer_deadline_seconds,
        limite_resposta=limites.max_response_bytes,
        limite_pedido=limite_pedido,
    )


__all__ = [
    "FONTE_IA",
    "MAX_PEDIDO_BYTES",
    "MAX_PEDIDO_DOCUMENTO_BYTES",
    "TransporteNaMaquina",
    "criar_transporte",
    "garantir_pacote",
    "pacote_da_ia",
]
