"""Execução das Fontes dos Assistentes numa máquina de IA (Cheetah).

O Lion não roda o código das Fontes. Cada pergunta vai para um
Device com a Função IA ou "RPA e IA":

    1. escolhe o Device menos ocupado entre os disponíveis
       (ativo, liberado, saudável pelo heartbeat, com HTTPS fixado);
    2. confere se a Fonte está pronta nele ("pronto"/"pendente");
       sem o pacote, envia o ZIP; com bibliotecas pendentes, pede a
       instalação mandando a conta de execução do Device;
    3. executa mandando a conta (senha só nesta chamada) e a
       credencial do Vault da Fonte;
    4. falha que depende da máquina (ocupada, sem direito de logon,
       sem conexão...) passa para o próximo Device; falha da Fonte
       ou da conta para na hora.

Uma pergunta tenta um Device por vez e, depois do primeiro sucesso,
continua no mesmo Device em todas as chamadas dela.

"Menos ocupado" é contado neste processo do Lion (o serviço roda um
processo só). Se a conta divergir, o Cheetah responde
`device_ocupado` e a pergunta segue para outro Device.

Segurança:
    - só HTTPS com o certificado fixado do Device;
    - senha e credencial nunca vão para log, auditoria ou resposta;
    - a mensagem e o corpo de erro do Cheetah nunca são repassados:
      só o código, validado, vira texto do próprio Lion.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from collections.abc import Callable, Iterable
from contextvars import ContextVar
from dataclasses import dataclass

import requests
from sqlalchemy.orm import Session

from agents.token_security import AgentTokenSecurityError, descriptografar_agent_token
from agents.workload import (
    AI_ROLES,
    AI_RUN_MODES,
    DEFAULT_AI_MAX_CONCURRENT,
    DEFAULT_AI_RUN_MODE,
    MAX_AI_MAX_CONCURRENT,
    MIN_AI_MAX_CONCURRENT,
)
from baboon import assistant_runs
from baboon.sources import SourceError, caminho_pacote
from core.agent_health import describe_agent_health
from core.tls_pinning import TlsPinningError
from core.agent_transport import AgentTlsNotConfiguredError, agent_post, agent_put, agent_url
from core.db_wait import soltar_banco
from core.event_logger import log_event
from core.request_context import get_request_id
from models import Agent
from vault.device_credentials_runtime import (
    DeviceExecutionCredentialError,
    resolver_credencial_windows_device,
)


logger = logging.getLogger("control_room")

_COMPONENT = "BABOON_ASSISTANTS"

MODO_SEM_TELA = "sem_tela"

# Quantos Devices uma única chamada tenta antes de desistir.
MAX_DEVICES_POR_CHAMADA = 3

CONNECT_TIMEOUT_SECONDS = 5
PROBE_TIMEOUT_SECONDS = 30
UPLOAD_TIMEOUT_SECONDS = 180
# Instalação de bibliotecas no Cheetah: uv (até 900 s) + venv,
# validação e logon. Margem para o Cheetah responder primeiro.
INSTALL_TIMEOUT_SECONDS = 1260
# Margem sobre o tempo da Fonte: logon do Windows e transporte.
RUN_MARGIN_SECONDS = 60

_CODIGO_VALIDO = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
# O que o Cheetah aceita como id do pedido; fora disso ele cria outro.
_ID_DO_PEDIDO = re.compile(r"[A-Za-z0-9_.\-]{1,64}")

# Falhas desta máquina: outra máquina pode dar certo.
CODIGOS_DE_MAQUINA = frozenset({
    "device_sem_funcao_ia",
    "pasta_desprotegida",
    "sem_permissao_lote",
    "sem_servidor_logon",
    "conta_restrita",
    "fora_do_horario",
    "logon_falhou",
    "device_ocupado",
    "instalacao_em_andamento",
    "ambiente_falhou",
    "python_indisponivel",
    "processo_nao_criado",
    "python_nao_abriu",
    "conta_execucao_desconhecida",
    "conta_diferente",
    "sem_sessao_aberta",
    "sessao_indisponivel",
    "modo_invalido",
    "pacote_alterado",
    # Códigos do próprio Lion para a conversa com o Device.
    "device_indisponivel",
    "device_recusou",
    "device_sem_conta",
})

# A conta foi recusada pelo Windows: não tentar a mesma conta em outro
# Device (evita bloquear a conta por tentativas repetidas).
CODIGOS_DA_CONTA = frozenset({
    "senha_incorreta",
    "senha_expirada",
    "conta_desativada",
    "conta_bloqueada",
    "senha_precisa_trocar",
})


# ============================================================
# OCUPAÇÃO DOS DEVICES (NESTE PROCESSO)
# ============================================================

_ocupacao_lock = threading.Lock()
_em_andamento: dict[str, int] = {}

# (agent_id, sha256, modo) já confirmados como prontos. Se o Device
# perder o pacote ou o ambiente, a execução avisa e a marca sai.
_prontos: set[tuple[str, str, str]] = set()


def _ocupar(agent_id: str) -> None:
    with _ocupacao_lock:
        _em_andamento[agent_id] = _em_andamento.get(agent_id, 0) + 1


def _liberar(agent_id: str) -> None:
    with _ocupacao_lock:
        restante = _em_andamento.get(agent_id, 0) - 1
        if restante > 0:
            _em_andamento[agent_id] = restante
        else:
            _em_andamento.pop(agent_id, None)


def ocupacao(agent_id: str) -> int:
    with _ocupacao_lock:
        return _em_andamento.get(agent_id, 0)


def _marcar_pronto(chave: tuple[str, str, str], pronto: bool) -> None:
    with _ocupacao_lock:
        if pronto:
            _prontos.add(chave)
        else:
            _prontos.discard(chave)


def _esta_pronto(chave: tuple[str, str, str]) -> bool:
    with _ocupacao_lock:
        return chave in _prontos


def limpar_estado() -> None:
    """Só para testes."""

    with _ocupacao_lock:
        _em_andamento.clear()
        _prontos.clear()
    _MAQUINAS_USADAS.set(None)


# ============================================================
# MÁQUINAS USADAS (para a Auditoria)
# ============================================================

# Cada pedido HTTP roda numa cópia do contexto: a lista é só dele.
# registrar_auditoria tira a lista a cada evento, então cada evento
# mostra as máquinas usadas desde o evento anterior do mesmo pedido.
_MAQUINAS_USADAS: ContextVar[list[tuple[str, str, str, bool]] | None] = ContextVar(
    "baboon_maquinas_usadas", default=None
)

# Nomes longos ou listas grandes não podem empurrar o resto do detalhe
# para fora do limite da Auditoria.
MAX_NOME_NA_AUDITORIA = 60
MAX_MAQUINAS_POR_LISTA = 3
# O detalhe da Auditoria guarda 500 caracteres: metade para as máquinas.
MAX_TEXTO_DAS_MAQUINAS = 250


def _anotar_maquina(papel: str, device: "DeviceIa", atendeu: bool) -> None:
    lista = _MAQUINAS_USADAS.get()
    if lista is None:
        lista = []
        _MAQUINAS_USADAS.set(lista)
    lista.append((papel, device.name, device.agent_id, atendeu))


def _nome_seguro(texto: str) -> str:
    # O detalhe separa campos com "; ": o nome não pode imitar outro campo.
    limpo = " ".join(str(texto).replace(";", ",").split())
    return limpo[:MAX_NOME_NA_AUDITORIA]


def tirar_maquinas_usadas() -> str:
    """Texto das máquinas usadas desde o último evento, e limpa a lista.

    Exemplo: "ia=IA-01 (ag-1); fonte=IA-02 (ag-2); falharam=IA-03 (ag-3)".
    Vazio quando nenhuma máquina foi chamada.
    """

    lista = _MAQUINAS_USADAS.get() or []
    _MAQUINAS_USADAS.set(None)
    grupos: dict[str, list[str]] = {"ia": [], "fonte": [], "falharam": []}
    for papel, nome, agent_id, atendeu in lista:
        grupo = grupos.setdefault(papel if atendeu else "falharam", [])
        texto = f"{_nome_seguro(nome)} ({_nome_seguro(agent_id)})"
        if texto not in grupo:
            grupo.append(texto)
    partes = []
    for papel, nomes in grupos.items():
        if not nomes:
            continue
        resto = len(nomes) - MAX_MAQUINAS_POR_LISTA
        texto = ", ".join(nomes[:MAX_MAQUINAS_POR_LISTA]) + (f" e mais {resto}" if resto > 0 else "")
        partes.append(f"{papel}={texto}")
    return "; ".join(partes)[:MAX_TEXTO_DAS_MAQUINAS]


# ============================================================
# DEVICES CANDIDATOS
# ============================================================

@dataclass(frozen=True)
class DeviceIa:
    """Dados do Device copiados do banco (sem segredo)."""

    agent_id: str
    name: str
    host: str
    port: int
    tls_cert_sha256: str
    token_encrypted: str
    credential_id: int | None
    modo: str
    max_concurrent: int = DEFAULT_AI_MAX_CONCURRENT


def _modo_do_device(agent: Agent) -> str:
    modo = agent.ai_run_mode or DEFAULT_AI_RUN_MODE
    return modo if modo in AI_RUN_MODES else MODO_SEM_TELA


modo_do_device = _modo_do_device


def _limite_do_device(agent: Agent) -> int:
    limite = agent.ai_max_concurrent
    # bool é int em Python; True não é um limite.
    if isinstance(limite, int) and not isinstance(limite, bool) and MIN_AI_MAX_CONCURRENT <= limite <= MAX_AI_MAX_CONCURRENT:
        return limite
    return DEFAULT_AI_MAX_CONCURRENT


def listar_devices_ia(db: Session) -> list[DeviceIa]:
    """Devices que podem receber Fontes agora."""

    agentes = (
        db.query(Agent)
        .filter(
            Agent.is_active == 1,
            Agent.accepting_work.is_(True),
            Agent.workload_role.in_(AI_ROLES),
        )
        .order_by(Agent.agent_id)
        .all()
    )
    devices = []
    for agent in agentes:
        saude, _ = describe_agent_health(agent.status or "", agent.last_heartbeat)
        if saude != "healthy":
            continue
        if not agent.host or not agent.port or not agent.tls_cert_sha256 or not agent.agent_token_encrypted:
            continue
        devices.append(
            DeviceIa(
                agent_id=agent.agent_id,
                name=agent.name or agent.agent_id,
                host=agent.host,
                port=int(agent.port),
                tls_cert_sha256=agent.tls_cert_sha256,
                token_encrypted=agent.agent_token_encrypted,
                credential_id=agent.execution_credential_id,
                modo=_modo_do_device(agent),
                max_concurrent=_limite_do_device(agent),
            )
        )
    return devices


# ============================================================
# CONVERSA COM UM DEVICE
# ============================================================

def _falhou_antes_de_enviar(erro: requests.exceptions.RequestException) -> bool:
    """True quando a conexão nem abriu: o Device não recebeu o pedido."""

    if isinstance(erro, (requests.exceptions.ConnectTimeout, requests.exceptions.SSLError)):
        return True
    if not isinstance(erro, requests.exceptions.ConnectionError):
        return False
    import urllib3

    motivo = erro.args[0] if erro.args else None
    if isinstance(motivo, urllib3.exceptions.MaxRetryError):
        motivo = motivo.reason
    return isinstance(motivo, (urllib3.exceptions.NewConnectionError, urllib3.exceptions.ConnectTimeoutError))


class _Falha(Exception):
    """Falha numa chamada ao Device, já com código seguro."""

    def __init__(self, code: str, credential_id: int | None = None):
        super().__init__(code)
        self.code = code
        self.credential_id = credential_id


def _codigo_da_resposta(resposta: requests.Response) -> str:
    """Lê só `detail.code`. Mensagem e corpo do Cheetah são ignorados."""

    if resposta.status_code in (401, 403):
        try:
            detalhe = resposta.json().get("detail")
        except (ValueError, AttributeError):
            detalhe = None
        # 403 com código é regra do Cheetah (ex.: device_sem_funcao_ia).
        if not (isinstance(detalhe, dict) and isinstance(detalhe.get("code"), str)):
            return "device_recusou"
    try:
        detalhe = resposta.json().get("detail")
    except (ValueError, AttributeError):
        return "device_indisponivel"
    codigo = detalhe.get("code") if isinstance(detalhe, dict) else None
    if isinstance(codigo, str) and _CODIGO_VALIDO.match(codigo):
        return codigo
    return "device_indisponivel"


def _id_do_pedido() -> str | None:
    """Id que o Cheetah usa para guardar o erro, se ele o aceitar."""

    request_id = get_request_id()
    return request_id if request_id and _ID_DO_PEDIDO.fullmatch(request_id) else None


def _erro_da_saida(saida: bytes) -> str | None:
    """Código do erro quando a Fonte rodou e respondeu ok: false.

    Só para o estado da etapa. Quem interpreta a saída é baboon.sources.
    """

    try:
        cabecalho = json.loads(saida.split(b"\n", 1)[0])
    except (ValueError, RecursionError):
        return None
    if not isinstance(cabecalho, dict) or cabecalho.get("ok") is not False:
        return None
    codigo = cabecalho.get("erro")
    return codigo if isinstance(codigo, str) and _CODIGO_VALIDO.match(codigo) else "execucao"


class _Conversa:
    """Chamadas a um Device durante uma execução."""

    def __init__(self, db: Session, device: DeviceIa):
        self.db = db
        self.device = device
        try:
            self.token = descriptografar_agent_token(device.token_encrypted)
        except AgentTokenSecurityError:
            raise _Falha("device_recusou") from None
        self._conta: dict | None = None

    def _url(self, sha256: str, sufixo: str = "") -> str:
        return agent_url(self.device.host, self.device.port, f"/sources/packages/{sha256}{sufixo}")

    def _cabecalhos(self) -> dict:
        cabecalhos = {"Authorization": f"Bearer {self.token}"}
        request_id = get_request_id()
        if request_id:
            cabecalhos["X-Request-ID"] = request_id
        return cabecalhos

    def _chamar(
        self, metodo, url: str, timeout: float, *, incerto_se_cair: bool = False, **kwargs
    ) -> requests.Response:
        """incerto_se_cair: o pedido roda uma função que age. Se a conexão
        cair depois do envio, não dá para saber se a ação foi feita."""

        try:
            resposta = metodo(
                url,
                fingerprint=self.device.tls_cert_sha256,
                headers=self._cabecalhos(),
                timeout=(CONNECT_TIMEOUT_SECONDS, timeout),
                **kwargs,
            )
        except (AgentTlsNotConfiguredError, TlsPinningError):
            raise _Falha("device_recusou") from None
        except requests.exceptions.ReadTimeout:
            # A Fonte pode ter rodado: não repetir em outra máquina.
            raise _Falha("tempo_esgotado") from None
        except requests.exceptions.RequestException as erro:
            if incerto_se_cair and not _falhou_antes_de_enviar(erro):
                # Repetir em outra máquina poderia fazer a ação duas vezes.
                raise _Falha("acao_incerta") from None
            raise _Falha("device_indisponivel") from None
        if resposta.status_code >= 400:
            codigo = _codigo_da_resposta(resposta)
            raise _Falha(
                codigo,
                credential_id=self.device.credential_id if codigo in CODIGOS_DA_CONTA else None,
            )
        return resposta

    def conta(self) -> dict | None:
        """Conta de execução do Device. Só no modo sem tela leva senha."""

        if self.device.modo != MODO_SEM_TELA:
            return None
        if self._conta is None:
            if not self.device.credential_id:
                raise _Falha("device_sem_conta")
            try:
                credencial = resolver_credencial_windows_device(
                    credential_id=self.device.credential_id, db=self.db
                )
            except DeviceExecutionCredentialError:
                raise _Falha("device_sem_conta") from None
            finally:
                # A chamada ao Cheetah demora: não prende o banco.
                soltar_banco(self.db)
            self._conta = {
                "usuario": credencial.username,
                "dominio": credencial.domain or "",
                "senha": credencial.password,
            }
        return self._conta

    def esquecer_conta(self) -> None:
        self._conta = None

    def enviar_pacote(self, sha256: str) -> None:
        caminho = caminho_pacote(sha256)
        try:
            conteudo = caminho.read_bytes()
        except OSError:
            raise SourceError("pacote_ausente") from None
        if hashlib.sha256(conteudo).hexdigest() != sha256:
            raise SourceError("pacote_alterado")
        self._chamar(agent_put, self._url(sha256), UPLOAD_TIMEOUT_SECONDS, data=conteudo)

    def preparar(self, sha256: str, instalar: bool) -> str:
        corpo: dict = {"modo": self.device.modo}
        timeout = PROBE_TIMEOUT_SECONDS
        if instalar:
            timeout = INSTALL_TIMEOUT_SECONDS
            conta = self.conta()
            if conta is not None:
                corpo["conta"] = conta
            else:
                corpo["instalar"] = True
        resposta = self._chamar(agent_post, self._url(sha256, "/prepare"), timeout, json=corpo)
        try:
            ambiente = resposta.json().get("ambiente")
        except (ValueError, AttributeError):
            raise _Falha("device_indisponivel") from None
        if ambiente not in ("pronto", "pendente"):
            raise _Falha("device_indisponivel")
        return ambiente

    def executar(
        self, sha256: str, pedido: dict, timeout: float, limite_saida: int, age: bool = False
    ) -> bytes:
        corpo = {
            "pedido": pedido,
            "modo": self.device.modo,
            "timeout_segundos": timeout,
            "limite_saida_bytes": limite_saida,
        }
        conta = self.conta()
        if conta is not None:
            corpo["conta"] = conta
        resposta = self._chamar(
            agent_post,
            self._url(sha256, "/run"),
            timeout + RUN_MARGIN_SECONDS,
            incerto_se_cair=age,
            json=corpo,
        )
        conteudo = resposta.content
        if len(conteudo) > limite_saida:
            raise SourceError("saida_grande")
        return conteudo


def _garantir_pronto(conversa: _Conversa, sha256: str) -> None:
    """Pacote no Device e bibliotecas instaladas, nesta ordem."""

    chave = (conversa.device.agent_id, sha256, conversa.device.modo)
    if _esta_pronto(chave):
        return
    try:
        ambiente = conversa.preparar(sha256, instalar=False)
    except _Falha as falha:
        if falha.code != "pacote_ausente":
            raise
        conversa.enviar_pacote(sha256)
        ambiente = conversa.preparar(sha256, instalar=False)
    if ambiente == "pendente":
        ambiente = conversa.preparar(sha256, instalar=True)
    if ambiente != "pronto":
        raise _Falha("ambiente_pendente")
    _marcar_pronto(chave, True)


def _executar_no_device(
    conversa: _Conversa, sha256: str, pedido: dict, timeout: float, limite: int, age: bool = False
) -> bytes:
    chave = (conversa.device.agent_id, sha256, conversa.device.modo)
    _garantir_pronto(conversa, sha256)
    try:
        return conversa.executar(sha256, pedido, timeout, limite, age)
    except _Falha as falha:
        # O Device perdeu o pacote ou o ambiente: prepara de novo, uma vez.
        if falha.code not in ("pacote_ausente", "ambiente_pendente"):
            raise
        _marcar_pronto(chave, False)
        _garantir_pronto(conversa, sha256)
        return conversa.executar(sha256, pedido, timeout, limite, age)


class PreparoFalhou(Exception):
    """A máquina não ficou pronta. Só código seguro."""

    def __init__(self, code: str, credential_id: int | None = None):
        super().__init__(code)
        self.code = code
        self.credential_id = credential_id


def preparar_maquina(
    db: Session, device: DeviceIa, pacotes: list[str], opcionais: Iterable[str] = (),
    ao_avancar: Callable[[], None] | None = None,
) -> bool:
    """Envia e instala tudo na máquina. Devolve se ela aceitou a conta Windows.

    opcionais: falhar num deles não impede a máquina de atender.
    """

    try:
        conversa = _Conversa(db, device)
        for sha256, opcional in [*((p, False) for p in pacotes), *((p, True) for p in opcionais)]:
            # Confere de verdade: a memória deste processo pode estar velha.
            _marcar_pronto((device.agent_id, sha256, device.modo), False)
            try:
                _garantir_pronto(conversa, sha256)
            except (_Falha, SourceError) as falha:
                if not opcional or falha.code in CODIGOS_DA_CONTA:
                    raise
                logger.warning(
                    "Item opcional não foi preparado na máquina de IA",
                    extra={"event": "release_device_optional_failed", "status": falha.code},
                )
            if ao_avancar is not None:
                ao_avancar()
    except _Falha as falha:
        raise PreparoFalhou(falha.code, falha.credential_id) from None
    except SourceError as erro:
        raise PreparoFalhou(erro.code) from None
    return conversa._conta is not None


# ============================================================
# EXECUTOR USADO PELAS FONTES
# ============================================================

class ExecutorRemoto:
    """
    Executa Fontes nos Devices de IA durante uma pergunta.

    Criado uma vez por pergunta. Depois do primeiro sucesso, todas as
    chamadas da pergunta usam o mesmo Device.
    """

    def __init__(
        self,
        db: Session,
        *,
        devices: list[DeviceIa] | None = None,
        permitidos: list[str] | None = None,
        papel: str = "fonte",
    ):
        """permitidos: as máquinas escolhidas no assistente (None = qualquer
        uma, como em Testar conexão e Testar Fonte).

        papel: como a Auditoria mostra a máquina ("ia" na chamada à IA,
        "fonte" nas funções das Fontes)."""

        self.db = db
        self._devices = devices
        self._permitidos = None if permitidos is None else frozenset(permitidos)
        self._fixo: _Conversa | None = None
        self.device_usado: str | None = None
        self.papel = papel
        # Etapa da última tentativa, para "Ver detalhes do erro".
        self.ultimo_passo: int | None = None

    def _candidatos(self) -> list[DeviceIa]:
        if self._devices is None:
            self._devices = listar_devices_ia(self.db)
            # A chamada ao Cheetah demora: não prende o banco.
            soltar_banco(self.db)
        devices = self._devices
        if self._permitidos is not None:
            devices = [device for device in devices if device.agent_id in self._permitidos]
        # Menos ocupado em proporção ao limite do Device ("Perguntas ao
        # mesmo tempo"); empate pela ordem estável do banco. Um Device
        # cheio pela conta do Lion ainda entra no fim: a conta pode
        # divergir e o Cheetah responde device_ocupado se estiver cheio.
        def chave(device: DeviceIa) -> tuple[bool, float]:
            em_uso = ocupacao(device.agent_id)
            return (em_uso >= device.max_concurrent, em_uso / device.max_concurrent)

        return sorted(devices, key=chave)

    def todos_cheios(self) -> bool:
        """Todos os Devices de IA estão no limite pela conta deste Lion.

        Sem Device nenhum não é "cheio": a chamada segue e o erro
        sem_maquina_ia aparece na hora, sem esperar na fila.
        """
        candidatos = self._candidatos()
        return bool(candidatos) and all(
            ocupacao(device.agent_id) >= device.max_concurrent for device in candidatos
        )

    def __call__(
        self, sha256: str, pedido: dict, timeout: float, limite_saida: int, *, age: bool = False
    ) -> bytes:
        """age: a função age em sistemas. Queda depois do envio para tudo
        com acao_incerta, sem tentar outra máquina."""

        pedido = {chave: valor for chave, valor in pedido.items() if chave != "pasta_fonte"}
        ordem: list[_Conversa | DeviceIa] = []
        if self._fixo is not None:
            ordem.append(self._fixo)
        ordem.extend(
            d for d in self._candidatos()
            if self._fixo is None or d.agent_id != self._fixo.device.agent_id
        )
        if not ordem:
            raise SourceError("sem_maquina_ia")

        contas_recusadas: set[int] = set()
        ultimo_codigo = "sem_maquina_ia"
        tentativas = 0
        for item in ordem:
            if tentativas >= MAX_DEVICES_POR_CHAMADA:
                break
            device = item.device if isinstance(item, _Conversa) else item
            if device.credential_id is not None and device.credential_id in contas_recusadas:
                continue
            tentativas += 1
            # Etapa no banco: a ocupação da tela e o histórico da execução.
            # Antes de ocupar: um cancelamento para aqui, sem tocar a máquina.
            passo = assistant_runs.abrir_passo(
                self.db, self.papel, pedido.get("funcao"),
                agent_id=device.agent_id, device_name=device.name, tentativa=tentativas,
                request_id=_id_do_pedido(),
            )
            self.ultimo_passo = passo
            resultado_do_passo, codigo_do_passo = "falhou", "execucao"
            _ocupar(device.agent_id)
            try:
                conversa = item if isinstance(item, _Conversa) else _Conversa(self.db, device)
                saida = _executar_no_device(conversa, sha256, pedido, timeout, limite_saida, age)
                codigo_do_passo = _erro_da_saida(saida)
                resultado_do_passo = "falhou" if codigo_do_passo else "ok"
            except _Falha as falha:
                codigo_do_passo = falha.code
                ultimo_codigo = falha.code
                self._registrar_falha(device, falha.code)
                if self._fixo is not None and self._fixo.device.agent_id == device.agent_id:
                    self._fixo = None
                if falha.code in CODIGOS_DA_CONTA:
                    if falha.credential_id is not None:
                        contas_recusadas.add(falha.credential_id)
                    continue
                if falha.code in CODIGOS_DE_MAQUINA:
                    continue
                raise SourceError(falha.code) from None
            finally:
                _liberar(device.agent_id)
                assistant_runs.fechar_passo(self.db, passo, resultado_do_passo, codigo_do_passo)
            self._fixo = conversa
            self.device_usado = device.agent_id
            _anotar_maquina(self.papel, device, True)
            return saida
        raise SourceError(ultimo_codigo)

    def _registrar_falha(self, device: DeviceIa, codigo: str) -> None:
        _anotar_maquina(self.papel, device, False)
        log_event(
            f"Device de IA não executou a fonte ({codigo}).",
            event="source.device_failed",
            category="APPLICATION",
            component=_COMPONENT,
            status="error",
            resource_type="agent",
            resource_id=device.agent_id,
            resource_name=device.name,
            ui_visible=False,
            level=logging.WARNING,
        )


__all__ = [
    "CODIGOS_DA_CONTA",
    "CODIGOS_DE_MAQUINA",
    "DeviceIa",
    "ExecutorRemoto",
    "PreparoFalhou",
    "limpar_estado",
    "listar_devices_ia",
    "modo_do_device",
    "ocupacao",
    "preparar_maquina",
    "tirar_maquinas_usadas",
]
