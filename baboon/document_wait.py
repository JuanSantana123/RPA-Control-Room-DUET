"""
Enviar, esperar e buscar o resultado (seção "espera" do molde de documentos).

Alguns serviços de leitura não devolvem o texto na hora: aceitam o PDF e
dizem onde acompanhar. Este arquivo faz o caminho inteiro e roda nos dois
lugares: no Lion (com o envio recebido de fora) e, sozinho, como fonte.py
de um pacote na máquina de IA, numa execução só. Por isso só usa a
biblioteca padrão e não importa nada do Lion.

O pedido leva a chave do provedor: o acompanhamento só vai ao mesmo
esquema, host e porta do primeiro envio e nunca segue redirecionamento.
Falhas voltam só com o tipo, nunca com o endereço.
"""

from __future__ import annotations

import functools
import gzip
import hashlib
import io
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

# Enviar o PDF (todas as tentativas) e cada consulta.
TEMPO_DO_ENVIO_SEGUNDOS = 180
TEMPO_DA_CONSULTA_SEGUNDOS = 60
INTERVALO_PADRAO_SEGUNDOS = 3
TEMPO_MAXIMO_PADRAO_SEGUNDOS = 600
TENTATIVAS_DO_ENVIO = 3
# Falhas seguidas (rede ou serviço fora do ar) antes de desistir.
MAX_FALHAS_SEGUIDAS = 5
# O resultado pode trazer bem mais que o texto. O Cheetah devolve até 50 MB.
MAX_RESULTADO_BYTES = 40_000_000
# Além do envio e da espera: a última consulta e a busca do resultado.
FOLGA_DA_EXECUCAO_SEGUNDOS = 4 * TEMPO_DA_CONSULTA_SEGUNDOS

FALHAS_DA_ESPERA = (
    "espera_sem_endereco", "espera_outro_endereco", "espera_sem_status", "espera_falhou", "espera_tempo",
)
_PASSAGEIROS = (429, 500, 502, 503, 504)
_PORTAS = {"http": 80, "https": 443}


class Falha(Exception):
    """tipo: rede, tempo, tls, grande ou um dos códigos espera_*."""

    def __init__(self, tipo, corpo=b""):
        super().__init__(tipo)
        self.tipo = tipo
        self.corpo = corpo


# ------------------------------------------------------------
# O CAMINHO INTEIRO
# ------------------------------------------------------------

def _json(corpo):
    try:
        return json.loads(corpo)
    except ValueError:
        return None


def _pegar(dados, passos):
    """Passos prontos do molde: [["campo", nome], ["indice", n]]."""

    for tipo, valor in passos:
        if tipo == "campo" and isinstance(dados, dict):
            dados = dados.get(valor)
        elif tipo == "indice" and isinstance(dados, list) and valor < len(dados):
            dados = dados[valor]
        else:
            return None
    return dados


def _origem(url):
    partes = urlsplit(url)
    if partes.scheme not in _PORTAS or not partes.hostname or "@" in partes.netloc:
        raise ValueError("endereco")
    return partes.scheme, partes.hostname.lower(), partes.port or _PORTAS[partes.scheme]


def _no_mesmo_endereco(url, recebido):
    if not isinstance(recebido, str) or not recebido.strip():
        raise Falha("espera_sem_endereco")
    try:
        final = urljoin(url, recebido.strip())
        igual = _origem(final) == _origem(url)
    except ValueError:
        igual = False
    if not igual or re.search(r"[\x00-\x20\x7f]", final):
        raise Falha("espera_outro_endereco")
    return final


def _id(valor):
    if isinstance(valor, bool) or not isinstance(valor, (str, int)):
        raise Falha("espera_sem_endereco")
    texto = str(valor).strip()
    if not texto or len(texto) > 500 or texto in (".", ".."):
        raise Falha("espera_sem_endereco")
    return quote(texto, safe="")


def _retry_after(cabecalhos):
    valor = (cabecalhos.get("retry-after") or "").strip()
    return int(valor) if re.fullmatch(r"[0-9]{1,6}", valor) else 0


def _postar(enviar, pedido, corpo, limite, relogio, dormir):
    prazo = relogio() + TEMPO_DO_ENVIO_SEGUNDOS
    for tentativa in range(1, TENTATIVAS_DO_ENVIO + 1):
        # Sem repetir em falha de rede: o serviço pode ter aceitado o PDF.
        resposta = enviar("POST", pedido["url"], pedido["cabecalhos"], corpo, max(1.0, prazo - relogio()), limite)
        if resposta[0] not in _PASSAGEIROS or tentativa == TENTATIVAS_DO_ENVIO:
            return resposta
        pausa = max(0.5 * tentativa, _retry_after(resposta[1]))
        if relogio() + pausa >= prazo:
            return resposta
        dormir(pausa)
    return resposta


def executar(enviar, pedido, corpo, espera, limite, relogio=time.monotonic, dormir=time.sleep):
    """Devolve (cabecalho, corpo) com o status HTTP e a resposta final.

    enviar(metodo, url, cabecalhos, corpo, tempo, limite) devolve (status,
    cabeçalhos em minúsculas, bytes) ou lança Falha. pedido: url,
    cabecalhos e, com id, url_status e url_resultado (com {id}).
    """

    status, cabecalhos, conteudo = _postar(enviar, pedido, corpo, limite, relogio, dormir)
    if not 200 <= status < 300:
        return {"status": status}, conteudo
    identificador = None
    if espera.get("cabecalho"):
        acompanhar = _no_mesmo_endereco(pedido["url"], cabecalhos.get(espera["cabecalho"].lower()))
    elif espera.get("campo"):
        acompanhar = _no_mesmo_endereco(pedido["url"], _pegar(_json(conteudo), espera["campo"]))
    else:
        identificador = _id(_pegar(_json(conteudo), espera["id"]))
        acompanhar = pedido["url_status"].replace("{id}", identificador)

    # O GET não tem corpo: sem o tipo do conteúdo enviado.
    dos_gets = {k: v for k, v in pedido["cabecalhos"].items() if k.lower() != "content-type"}
    intervalo = float(espera["intervalo"])
    prazo = relogio() + float(espera["tempo_maximo"])
    pausa = max(intervalo, _retry_after(cabecalhos))
    pronto = False
    falhas = 0
    while True:
        restante = prazo - relogio()
        if restante <= 0:
            raise Falha("espera_tempo")
        dormir(min(pausa, restante))
        pausa = intervalo
        try:
            status, cabecalhos, conteudo = enviar(
                "GET", acompanhar, dos_gets, None, TEMPO_DA_CONSULTA_SEGUNDOS, limite)
        except Falha as erro:
            falhas += 1
            if erro.tipo not in ("rede", "tempo") or falhas >= MAX_FALHAS_SEGUIDAS:
                raise
            continue
        pausa = max(intervalo, _retry_after(cabecalhos))
        if status in _PASSAGEIROS:
            # 429 é só pressa: espera até o tempo máximo.
            falhas += status != 429
            if falhas >= MAX_FALHAS_SEGUIDAS:
                return {"status": status, "consulta": True}, conteudo
            continue
        falhas = 0
        if pronto and status == 200:
            return {"status": 200}, conteudo
        if not 200 <= status < 300:
            return {"status": status, "consulta": True}, conteudo
        if pronto:
            continue
        estado = _pegar(_json(conteudo), espera["status"])
        if isinstance(estado, (str, int, bool)):
            estado = str(estado).lower()
        else:
            if status == 202:
                continue
            raise Falha("espera_sem_status")
        if estado in espera["falhou"]:
            raise Falha("espera_falhou", conteudo)
        if estado in espera["pronto"]:
            if not pedido.get("url_resultado"):
                return {"status": 200}, conteudo
            acompanhar = pedido["url_resultado"].replace("{id}", identificador)
            pronto = True
            pausa = 0
            # Já está pronto: buscar o resultado tem o próprio tempo.
            prazo = max(prazo, relogio() + TEMPO_DA_CONSULTA_SEGUNDOS)


# ------------------------------------------------------------
# NA MÁQUINA DE IA
# ------------------------------------------------------------

class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _tipo_da_falha(erro):
    if isinstance(erro, ssl.SSLCertVerificationError):
        return "tls"
    if isinstance(erro, (TimeoutError, socket.timeout)):
        return "tempo"
    return "rede"


def _ler(resposta, limite):
    dados = resposta.read(limite + 1)
    if len(dados) <= limite and (resposta.headers.get("Content-Encoding") or "").strip().lower() == "gzip":
        with gzip.GzipFile(fileobj=io.BytesIO(dados)) as arquivo:
            dados = arquivo.read(limite + 1)
    if len(dados) > limite:
        raise Falha("grande")
    return dados


def _enviar_da_maquina(metodo, url, cabecalhos, corpo, tempo, limite):
    pedido = urllib.request.Request(url, data=corpo, headers=dict(cabecalhos), method=metodo)
    abridor = urllib.request.build_opener(_SemRedirecionar())
    try:
        try:
            resposta = abridor.open(pedido, timeout=tempo)
        except urllib.error.HTTPError as erro:
            resposta = erro
        with resposta:
            return int(resposta.code), {k.lower(): v for k, v in resposta.headers.items()}, _ler(resposta, limite)
    except Falha:
        raise
    except urllib.error.URLError as erro:
        raise Falha(_tipo_da_falha(erro.reason)) from None
    except Exception as erro:
        raise Falha(_tipo_da_falha(erro)) from None


def baixar(referencia, contexto):
    """Função do pacote (a mesma das Fontes)."""

    config, pedido = contexto["config"], contexto["credencial"]
    corpo = json.dumps(config["corpo"], ensure_ascii=False).encode("utf-8")
    try:
        cabecalho, saida = executar(_enviar_da_maquina, pedido, corpo, config["espera"], int(config["limite"]))
    except Falha as erro:
        cabecalho, saida = {"falha": erro.tipo}, erro.corpo
    return "ia.bin", json.dumps(cabecalho).encode("utf-8") + b"\n" + saida


# ------------------------------------------------------------
# NO LION
# ------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def pacote():
    """ZIP sempre igual para o mesmo código: (SHA-256, bytes)."""

    # Sem \r: o SHA-256 não pode mudar com o fim de linha do Windows.
    codigo = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    info = zipfile.ZipInfo("fonte.py", date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as arquivo:
        arquivo.writestr(info, codigo)
    conteudo = buffer.getvalue()
    return hashlib.sha256(conteudo).hexdigest(), conteudo


def tempo_da_execucao(espera):
    """Tempo da execução inteira na máquina de IA."""

    return TEMPO_DO_ENVIO_SEGUNDOS + float(espera["tempo_maximo"]) + FOLGA_DA_EXECUCAO_SEGUNDOS
