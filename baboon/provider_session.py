"""
Motor de sessão por passos: provedores que mantêm uma conversa aberta
(por exemplo a API de Agents com computer use).

O molde de sessão (provider_template, campo "sessao") diz os passos (com
os nomes que a pessoa quiser), quais rodam em cada momento do chat e
como ler cada evento. Este módulo só fala com o provedor: não toca no
banco. O estado devolvido (valores guardados, como o id da sessão) é
JSON e nunca leva a chave.

Regras de segurança:
- Só o endereço base do provedor é usado; o caminho de cada passo vem
  do molde e um valor guardado entra nele codificado, como um trecho.
- Redirecionamentos não são seguidos.
- A chave vai nos cabeçalhos (ou depois do ?, só com a chave no
  endereço liberada) e nunca aparece no estado nem no log.
- Imagens: só data:image png/jpeg/webp em base64, conferidas e com
  teto de tamanho e de quantidade. Endereços remotos são descartados.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import quote, quote_plus, urlsplit

import httpx2

from baboon import provider_template as moldes
from baboon import usage
from baboon.ai_provider import (
    Excerpt,
    Limites,
    ProviderError,
    ToolOutcome,
    ToolSpec,
    TOOL_INPUT_SCHEMA,
    MAX_ERROR_LOG_CHARS,
    _Controle,
    _erro_http,
    _resultado_em_texto,
    _sistema,
    _dicionario_da_ferramenta,
    _texto_da_ferramenta,
    valores_escondidos,
)
from core.event_logger import log_event

# Tetos de segurança do motor (não do provedor).
MAX_EVENTO_BYTES = 8 * 1024 * 1024
MAX_EVENTOS = 5000
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_IMAGENS = 4
MAX_IMAGEM_BYTES = 2 * 1024 * 1024
MAX_TEXTO = 200_000
MAX_GUARDADO = 1000
MAX_VISTOS = 5000
MAX_PEDIDOS = 20
MAX_MENSAGEM_DO_PROVEDOR = 600
MAX_REABERTURAS = 3
MAX_NEGACOES_NO_TESTE = 10
ENCERRAR_TIMEOUT_SECONDS = 10

_AVISO_LIMITE = "Limite de chamadas de ferramentas desta pergunta atingido. Responda com o que já foi encontrado."
_NEGADA = "ERRO: A pessoa negou esta ação. Não a repita sem pedir de novo."
_TRECHO_VARIAVEL = re.compile(r"^\{\{([a-z_]{1,40})\}\}$")
_IMAGEM = re.compile(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})$")
_ASSINATURAS = {
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpeg": (b"\xff\xd8\xff",),
}


# ============================================================
# RESULTADOS
# ============================================================

@dataclass
class Aprovacao:
    """Algo que espera a pessoa decidir.

    tipo "provedor": o provedor quer agir (por exemplo clicar na tela).
    tipo "fonte": a IA chamou uma função de Fonte marcada como "age".
    """

    tipo: str
    id: str
    descricao: str = ""
    imagem: str | None = None
    nome: str | None = None
    argumentos: str | None = None
    # Nomes de eventos.aprovacao.guardar: escolhem os passos da resposta.
    extras: dict = field(default_factory=dict)
    # Falso quando o molde só sabe negar este pedido.
    pode_aprovar: bool = True
    # Outros pedidos que vieram juntos: cada um espera a sua decisão.
    restantes: list[dict] = field(default_factory=list)

    def para_guardar(self) -> dict:
        """O que o Lion guarda enquanto espera (sem a imagem)."""

        return {
            "tipo": self.tipo,
            "id": self.id,
            "descricao": self.descricao,
            "nome": self.nome,
            "argumentos": self.argumentos,
            "extras": dict(self.extras),
            "pode_aprovar": self.pode_aprovar,
            "restantes": list(self.restantes),
        }

    @classmethod
    def de_guardada(cls, dados) -> "Aprovacao":
        if not isinstance(dados, dict) or dados.get("tipo") not in ("provedor", "fonte"):
            raise ProviderError("aprovacao_invalida")
        ident = dados.get("id")
        if not isinstance(ident, str) or not ident:
            raise ProviderError("aprovacao_invalida")
        extras = dados.get("extras") if isinstance(dados.get("extras"), dict) else {}
        restantes = dados.get("restantes") if isinstance(dados.get("restantes"), list) else []
        return cls(
            tipo=dados["tipo"],
            id=ident,
            descricao=str(dados.get("descricao") or "")[:500],
            nome=dados.get("nome") if isinstance(dados.get("nome"), str) else None,
            argumentos=dados.get("argumentos") if isinstance(dados.get("argumentos"), str) else None,
            extras={n: v for n, v in extras.items() if isinstance(n, str) and isinstance(v, str)},
            pode_aprovar=dados.get("pode_aprovar", True) is not False,
            restantes=[r for r in restantes if isinstance(r, dict)],
        )


@dataclass
class Rodada:
    text: str
    excerpts: list[Excerpt] = field(default_factory=list)
    cited_indexes: set[int] = field(default_factory=set)
    model: str = ""
    tool_calls: int = 0
    imagens: list[str] = field(default_factory=list)
    aprovacao: Aprovacao | None = None
    # JSON; nunca leva a chave. None quando não há sessão aberta.
    estado: dict | None = None


# ============================================================
# IMAGENS E ENDEREÇOS
# ============================================================

def imagem_segura(valor) -> str | None:
    """A imagem, se for data:image png/jpeg/webp em base64 válida e
    dentro do teto; senão None. Nunca aceita um endereço remoto."""

    if not isinstance(valor, str) or len(valor) > (MAX_IMAGEM_BYTES * 4) // 3 + 64:
        return None
    achado = _IMAGEM.match(valor)
    if not achado:
        return None
    tipo, dados = achado.groups()
    try:
        bruto = base64.b64decode(dados, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not bruto or len(bruto) > MAX_IMAGEM_BYTES:
        return None
    if tipo == "webp":
        if not (bruto[:4] == b"RIFF" and bruto[8:12] == b"WEBP"):
            return None
    elif not bruto.startswith(_ASSINATURAS[tipo]):
        return None
    return valor


def _segredos(chave: str | None, extras=()) -> list[str]:
    lista = [chave, quote(chave, safe=""), quote_plus(chave)] if chave else []
    return [s for s in [*lista, *extras] if s and len(s) >= 4]


def _sem_segredos(texto: str, segredos: list[str]) -> str:
    for segredo in segredos:
        texto = texto.replace(segredo, "[oculto]")
    return texto


def montar_url(base_url: str, caminho: str, guardados: dict, chave: str | None) -> str:
    """Endereço base + caminho do passo. Valores guardados entram
    codificados, cada um como um trecho inteiro; o resultado precisa
    ficar no mesmo servidor e debaixo do endereço base."""

    base = base_url.rstrip("/")
    trecho, _, consulta = caminho.partition("?")
    partes = []
    for parte in trecho.split("/")[1:]:
        achado = _TRECHO_VARIAVEL.match(parte)
        if achado:
            valor = guardados.get(achado.group(1))
            if not isinstance(valor, str) or not valor or valor in (".", ".."):
                raise ProviderError("molde_campo", "sessao.passos")
            parte = quote(valor, safe="")
        if parte in (".", "..") or "{" in parte or "}" in parte:
            raise ProviderError("molde_campo", "sessao.passos")
        partes.append(parte)
    pares = []
    for par in consulta.split("&") if consulta else []:
        nome, _, valor = par.partition("=")
        if valor == "{chave}":
            if not chave:
                continue
            valor = quote(chave, safe="")
        else:
            achado = _TRECHO_VARIAVEL.match(valor)
            if achado:
                lido = guardados.get(achado.group(1))
                if not isinstance(lido, str) or not lido:
                    continue
                valor = quote(lido, safe="")
        pares.append(f"{nome}={valor}")
    url = base + "/" + "/".join(partes)
    if pares:
        url += "?" + "&".join(pares)

    origem, final = urlsplit(base), urlsplit(url)
    prefixo = origem.path.rstrip("/") + "/"
    if (final.scheme, final.netloc) != (origem.scheme, origem.netloc) or not final.path.startswith(prefixo):
        raise ProviderError("molde_campo", "sessao.passos")
    return url


# ============================================================
# EVENTOS (SSE)
# ============================================================

class _LeitorSSE:
    """Lê text/event-stream em pedaços, com tetos. Devolve o texto de
    cada `data:` (várias linhas juntas com \\n), já despachado."""

    def __init__(self) -> None:
        self.resto = b""
        self.dados: list[bytes] = []
        self.tamanho = 0
        self.total = 0
        self.eventos = 0

    def _despachar(self) -> list[str]:
        if not self.dados:
            return []
        texto = b"\n".join(self.dados).decode("utf-8", errors="replace")
        self.dados, self.tamanho = [], 0
        self.eventos += 1
        if self.eventos > MAX_EVENTOS:
            raise ProviderError("provedor_indisponivel")
        return [texto]

    def alimentar(self, pedaco: bytes) -> list[str]:
        self.total += len(pedaco)
        if self.total > MAX_TOTAL_BYTES:
            raise ProviderError("provedor_indisponivel")
        self.resto += pedaco
        saida: list[str] = []
        while True:
            fim = self.resto.find(b"\n")
            if fim < 0:
                break
            linha, self.resto = self.resto[:fim], self.resto[fim + 1:]
            saida.extend(self._linha(linha.rstrip(b"\r")))
        if len(self.resto) + self.tamanho > MAX_EVENTO_BYTES:
            raise ProviderError("provedor_indisponivel")
        return saida

    def _linha(self, linha: bytes) -> list[str]:
        if not linha:
            return self._despachar()
        if linha.startswith(b":"):
            return []
        campo, _, valor = linha.partition(b":")
        if campo == b"data":
            if valor.startswith(b" "):
                valor = valor[1:]
            self.tamanho += len(valor) + 1
            if self.tamanho > MAX_EVENTO_BYTES:
                raise ProviderError("provedor_indisponivel")
            self.dados.append(valor)
        return []

    def terminar(self) -> list[str]:
        saida = self._linha(self.resto.rstrip(b"\r")) if self.resto else []
        self.resto = b""
        return saida + self._despachar()


# ============================================================
# UMA RODADA
# ============================================================

_FIM = object()
_SEM_FIM = object()


class _Turno:
    def __init__(
        self,
        *,
        molde: dict,
        chave: str | None,
        base_url: str,
        model: str,
        tools: list[ToolSpec],
        executar: Callable[[str, "str | dict"], ToolOutcome],
        precisa_aprovar: Callable[[str], bool] | None,
        estado: dict | None,
        transport,
        limites: Limites,
        extras_secretos=(),
        estrito: bool = False,
    ) -> None:
        self.molde = molde
        self.sessao = molde["sessao"]
        self.passos = self.sessao["passos"]
        self.eventos = self.sessao["eventos"]
        self.chave = chave
        self.base_url = base_url
        self.model = model
        # Fixo estrito: um evento de uso com outro modelo encerra a vez.
        self.estrito = bool(estrito)
        self.tools = tools
        self.nomes = {t.name for t in tools}
        self.especs = {t.name: t for t in tools}
        self.executar = executar
        self.precisa_aprovar = precisa_aprovar
        self.guardados = _guardados_de(estado)
        # Eventos já lidos nesta sessão: alguns provedores repetem os
        # antigos quando a leitura reabre.
        self.vistos: dict[str, None] = dict.fromkeys(_vistos_de(estado))
        self.tipos: dict[str, None] = {}
        self.transport = transport
        self.limites = limites
        self.controle = _Controle(limites)
        self.prazo = self.controle.inicio + limites.answer_deadline_seconds
        # A chave (e suas formas codificadas) barra um valor guardado;
        # a pergunta só é tirada do log.
        self.segredos = _segredos(chave)
        self.ocultos_no_log = _segredos(chave, [*extras_secretos, *valores_escondidos()])
        self.todos: list[Excerpt] = []
        self.completos: list[str] = []
        self.partes: list[str] = []
        self.imagens: list[str] = []
        self.cliente: httpx2.Client | None = None
        self.ultimo_status: int | None = None
        # O passo de eventos aberto agora, e se o provedor já aceitou a pergunta.
        self.aberto: str | None = None
        self.pergunta_aceita = False

    # ---------- HTTP ----------

    def _cabecalhos(self, formato: str) -> dict:
        cabecalhos = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if formato == "eventos" else "application/json",
        }
        nomes = {n.lower(): n for n in cabecalhos}
        for nome, valor in (self.sessao.get("cabecalhos") or {}).items():
            if "{chave}" in valor:
                if not self.chave:
                    continue
                valor = valor.replace("{chave}", self.chave)
            anterior = nomes.pop(nome.lower(), None)
            if anterior:
                cabecalhos.pop(anterior)
            cabecalhos[nome] = valor
            nomes[nome.lower()] = nome
        return cabecalhos

    def _tempo(self) -> float:
        if time.monotonic() > self.prazo:
            raise ProviderError("provedor_indisponivel")
        return self.controle.tempo_da_chamada()

    def _pedido(self, nome: str, variaveis: dict):
        passo = self.passos[nome]
        formato = passo.get("formato", "json")
        url = montar_url(self.base_url, passo["caminho"], self.guardados, self.chave)
        corpo = None
        if "corpo" in passo:
            corpo = moldes.preencher(passo["corpo"], {**self.guardados, **variaveis}, espalhar=True) or {}
        tempo = self._tempo()
        argumentos = {
            "headers": self._cabecalhos(formato),
            "timeout": httpx2.Timeout(tempo, connect=10.0),
        }
        if corpo is not None:
            argumentos["json"] = corpo
        return passo, formato, url, argumentos

    def _erro_http(self, nome: str, resposta) -> ProviderError:
        self.ultimo_status = resposta.status_code
        mensagem = ""
        try:
            resposta.read()
            if len(resposta.content) <= MAX_EVENTO_BYTES:
                mensagem = self._mensagem_do_provedor(resposta.json())
        except (ValueError, httpx2.HTTPError):
            mensagem = ""
        self._registrar(f"Provedor de IA respondeu HTTP {resposta.status_code} no passo {nome}", mensagem,
                        http_status=resposta.status_code)
        erro = _erro_http(resposta.status_code)
        erro.mensagem = self._para_a_tela(f"Passo {nome}: HTTP {resposta.status_code}", mensagem)
        return erro

    def _mensagem_do_provedor(self, dados) -> str:
        return _primeiros_textos(dados, self.eventos.get("erro_mensagem"), so_um=True)

    def _limpa(self, mensagem: str, teto: int) -> str:
        # Duas vezes: juntar os espaços pode remontar um segredo quebrado em linhas.
        mensagem = " ".join(_sem_segredos(mensagem, self.ocultos_no_log).split())
        return _sem_segredos(mensagem, self.ocultos_no_log)[:teto]

    def _para_a_tela(self, texto: str, mensagem: str = "") -> str:
        return self._limpa(f"{texto}: {mensagem}" if mensagem else texto, MAX_MENSAGEM_DO_PROVEDOR)

    def _registrar(self, texto: str, mensagem: str = "", **extras) -> None:
        mensagem = self._limpa(mensagem, MAX_ERROR_LOG_CHARS)
        if mensagem:
            texto += f": {mensagem}"
        log_event(
            texto,
            event="baboon.provider.session_error",
            category="INTEGRATION",
            component="baboon",
            status="error",
            ui_visible=False,
            level=logging.WARNING,
            **extras,
        )

    def _conferir(self, nome: str, resposta) -> None:
        if not 200 <= resposta.status_code < 300:
            raise self._erro_http(nome, resposta)
        if ("texto", None) in moldes.variaveis_do_corpo(self.passos[nome]):
            self.pergunta_aceita = True

    def _pedir(self, nome: str, variaveis: dict, *, ler: bool = False):
        """Um passo json. Guarda o que o molde pede e, com `ler`, devolve
        a resposta."""

        passo, _, url, argumentos = self._pedido(nome, variaveis)
        try:
            resposta = self.cliente.request(passo["metodo"], url, **argumentos)
        except httpx2.HTTPError:
            raise self._sem_conexao(nome) from None
        self._conferir(nome, resposta)
        if not ler and "guardar" not in passo:
            return None
        if len(resposta.content) > self.limites.max_response_bytes:
            raise ProviderError("provedor_indisponivel",
                                mensagem=self._para_a_tela(f"Passo {nome}: a resposta passou do limite de tamanho"))
        try:
            dados = resposta.json()
        except ValueError:
            raise ProviderError("provedor_indisponivel",
                                mensagem=self._para_a_tela(f"Passo {nome}: a resposta não é JSON")) from None
        self._guardar(passo.get("guardar", {}), dados)
        return dados

    def _sem_conexao(self, nome: str) -> ProviderError:
        return ProviderError("sem_conexao", mensagem=self._para_a_tela(f"Passo {nome}: sem resposta do provedor"))

    def mandar(self, nome: str, variaveis: dict, *, escutar: bool = True):
        """Faz o passo. Devolve None quando ele não lê eventos; quando lê,
        devolve o que os eventos disseram. Com `escutar` falso, só manda."""

        passo = self.passos[nome]
        if passo.get("formato", "json") == "eventos":
            return self._ler_eventos(nome, variaveis, escutar=escutar)
        alvo = passo.get("ouvindo")
        if alvo and escutar and self.aberto is None:
            # A leitura abre antes: o provedor pode não repetir o que
            # acontecer enquanto ninguém ouve.
            return self._ler_eventos(alvo, {}, depois_de_abrir=lambda: self._pedir(nome, variaveis))
        self._pedir(nome, variaveis)
        return None

    def _ler_eventos(self, nome: str, variaveis: dict, *, escutar: bool = True, depois_de_abrir=None):
        passo, _, url, argumentos = self._pedido(nome, variaveis)
        anterior = self.aberto
        try:
            with self.cliente.stream(passo["metodo"], url, **argumentos) as resposta:
                self._conferir(nome, resposta)
                if not escutar:
                    return None
                self.aberto = nome
                if depois_de_abrir:
                    depois_de_abrir()
                return self._consumir(resposta)
        except httpx2.HTTPError:
            raise self._sem_conexao(nome) from None
        finally:
            self.aberto = anterior

    def _rodar(self, momento: str, variaveis: dict, extras: dict | None = None, *, escutar: bool = True):
        """Os passos do momento, em ordem, até um deles terminar a vez ou
        pedir aprovação."""

        resultado = None
        for nome in moldes.passos_do_momento(self.sessao, momento, extras):
            novo = self.mandar(nome, variaveis, escutar=escutar)
            if novo is not None and novo is not _SEM_FIM:
                return novo
            resultado = novo if novo is not None else resultado
        return resultado

    def ouvir(self):
        if not moldes.passos_do_momento(self.sessao, "ouvir"):
            raise self._sem_fim()
        for _ in range(MAX_REABERTURAS + 1):
            resultado = self._rodar("ouvir", {})
            if resultado is not None and resultado is not _SEM_FIM:
                return resultado
        raise self._sem_fim()

    def _sem_fim(self) -> ProviderError:
        tipos = ", ".join(list(self.tipos)[:10]) or "nenhum"
        return ProviderError("provedor_indisponivel", mensagem=self._para_a_tela(
            f"Os eventos acabaram sem nenhum dos tipos de sessao.eventos.fim. Tipos recebidos: {tipos}"))

    def seguir(self, momento: str, variaveis: dict, extras: dict | None = None):
        """Momento que manda algo e depois espera os eventos."""

        resultado = self._rodar(momento, variaveis, extras)
        return self.ouvir() if resultado is None or resultado is _SEM_FIM else resultado

    # ---------- valores guardados ----------

    def _guardar(self, regras: dict, dados) -> None:
        for nome, caminho in regras.items():
            valor = moldes.ler(dados, caminho)
            if valor is None:
                continue
            self.guardados[nome] = self._valor_guardado(valor)

    def _valor_guardado(self, valor) -> str:
        if isinstance(valor, bool) or not isinstance(valor, (str, int)):
            raise ProviderError("provedor_indisponivel")
        valor = str(valor)
        if (
            not valor
            or len(valor) > MAX_GUARDADO
            or any(ord(c) < 32 for c in valor)
            or any(segredo in valor for segredo in self.segredos)
        ):
            raise ProviderError("provedor_indisponivel")
        return valor

    # ---------- eventos ----------

    def _consumir(self, resposta):
        leitor = _LeitorSSE()
        for pedaco in resposta.iter_bytes():
            if time.monotonic() > self.prazo:
                raise ProviderError("provedor_indisponivel")
            for dados in leitor.alimentar(pedaco):
                resultado = self._evento(dados)
                if resultado is not None:
                    return resultado
        for dados in leitor.terminar():
            resultado = self._evento(dados)
            if resultado is not None:
                return resultado
        return _SEM_FIM

    def _evento(self, dados: str):
        if dados.strip() == "[DONE]":
            return _FIM
        try:
            evento = json.loads(dados)
        except ValueError:
            return None
        if not isinstance(evento, dict):
            return None
        regras = self.eventos
        if "id" in regras and self._ja_visto(moldes.ler(evento, regras["id"])):
            return None
        if "guardar" in regras:
            self._guardar(regras["guardar"], evento)
        tipo = moldes.ler(evento, regras["tipo"])
        tipo = str(tipo) if isinstance(tipo, (str, int)) and not isinstance(tipo, bool) else ""

        if tipo and len(self.tipos) < 50:
            self.tipos[tipo[:80]] = None

        if _bate(regras.get("uso"), tipo, evento):
            self._uso(regras["uso"], evento)
        if _bate(regras.get("erro"), tipo, evento):
            mensagem = self._mensagem_do_provedor(evento)
            self._registrar("Provedor de IA mandou um evento de erro", mensagem)
            raise ProviderError("provedor_indisponivel",
                                mensagem=self._para_a_tela(f"Evento de erro {tipo}", mensagem))
        if _bate(regras.get("texto"), tipo, evento):
            pedaco = moldes.ler(evento, regras["texto"]["caminho"])
            if isinstance(pedaco, str):
                self.partes.append(pedaco)
                self._cortar_texto()
        if _bate(regras.get("texto_completo"), tipo, evento):
            inteiro = moldes.ler(evento, regras["texto_completo"]["caminho"])
            if isinstance(inteiro, str):
                self.completos.append(inteiro)
                self.partes = []
                self._cortar_texto()
        if _bate(regras.get("imagem"), tipo, evento):
            self._imagem(moldes.ler(evento, regras["imagem"]["caminho"]))
        if _bate(regras.get("aprovacao"), tipo, evento):
            return self._pedido_de_aprovacao(evento)
        if _bate(regras.get("fonte"), tipo, evento):
            return self._fonte(evento)
        if _bate(regras["fim"], tipo, evento):
            return _FIM
        return None

    def _uso(self, regra: dict, evento: dict) -> None:
        """Tokens do evento ao gravador de uso (só números). Sem tokens
        no evento, nada é estimado: o texto da sessão não passa por aqui."""

        lido = usage.ler_uso(regra, evento)
        modelo_usado = moldes.ler(evento, regra["modelo"]) if regra.get("modelo") else None
        modelo_usado = str(modelo_usado or self.model)[:80]
        if lido.conhecido:
            usage.anotar(lido, modelo_pedido=self.model, modelo_usado=modelo_usado, conserto=False,
                         enviado=None, recebido=None)
        if self.estrito and modelo_usado != str(self.model)[:80]:
            raise ProviderError("modelo_trocado")

    def _ja_visto(self, ident) -> bool:
        if isinstance(ident, bool) or not isinstance(ident, (str, int)) or ident == "":
            return False
        # Só um resumo curto: o estado fica guardado com a conversa.
        marca = hashlib.blake2s(str(ident).encode("utf-8"), digest_size=6).hexdigest()
        if marca in self.vistos:
            return True
        self.vistos[marca] = None
        return False

    def _texto(self) -> str:
        blocos = [*self.completos, "".join(self.partes)]
        return "\n\n".join(b.strip() for b in blocos if b.strip())

    def _cortar_texto(self) -> None:
        if sum(len(p) for p in (*self.completos, *self.partes)) > MAX_TEXTO:
            self.completos, self.partes = [], [self._texto()[:MAX_TEXTO]]

    def _imagem(self, valor) -> None:
        segura = imagem_segura(valor)
        if segura and len(self.imagens) < MAX_IMAGENS:
            self.imagens.append(segura)

    def _pedido_de_aprovacao(self, evento: dict) -> Aprovacao:
        """O pedido está no próprio evento ou, com `buscar`, na resposta
        de outro passo (o evento só avisa que algo espera)."""

        regras = self.eventos["aprovacao"]
        origem = self._pedir(regras["buscar"], {}, ler=True) if "buscar" in regras else evento
        itens = [origem]
        if "lista" in regras:
            lidos = moldes.ler(origem, regras["lista"])
            itens = lidos if isinstance(lidos, list) else [lidos] if isinstance(lidos, dict) else []
        if not itens:
            raise ProviderError("molde_sem_aprovacao", "sessao.eventos.aprovacao")
        pedidos = [self._um_pedido(regras, item) for item in itens[:MAX_PEDIDOS]]
        primeiro = pedidos[0]
        primeiro.restantes = [p.para_guardar() for p in pedidos[1:]]
        return primeiro

    def _um_pedido(self, regras: dict, item) -> Aprovacao:
        ident = moldes.ler(item, regras["id"])
        if isinstance(ident, bool) or not isinstance(ident, (str, int)) or not str(ident):
            raise ProviderError("provedor_indisponivel")
        imagem = imagem_segura(moldes.ler(item, regras["imagem"])) if regras.get("imagem") else None
        extras = {}
        for nome, caminho in regras.get("guardar", {}).items():
            valor = moldes.ler(item, caminho)
            if valor is not None:
                extras[nome] = self._valor_guardado(valor)
        return Aprovacao(
            tipo="provedor",
            id=str(ident)[:MAX_GUARDADO],
            descricao=_primeiros_textos(item, regras.get("descricao"))[:500],
            imagem=imagem,
            extras=extras,
            pode_aprovar=bool(moldes.passos_do_momento(self.sessao, "aprovar", extras)),
        )

    def _fonte(self, evento: dict):
        regras = self.eventos["fonte"]
        ident = moldes.ler(evento, regras["id"])
        nome = moldes.ler(evento, regras["nome"])
        nome = nome if isinstance(nome, str) else ""
        ident = str(ident) if isinstance(ident, (str, int)) and not isinstance(ident, bool) else ""
        bruto = moldes.ler(evento, regras["argumentos"])
        spec = self.especs.get(nome)
        if spec is not None and spec.input_schema is not None:
            # Ferramenta com campos próprios: guarda o objeto exato que a IA
            # mandou, para executar depois exatamente o que foi aprovado.
            argumento = _dicionario_da_ferramenta(bruto)
            if isinstance(argumento, str):
                return self.responder_fonte(ident, nome, argumento)
            guardado = json.dumps(argumento, ensure_ascii=False)
        else:
            argumento = guardado = _texto_da_ferramenta(bruto)
        if nome in self.nomes and self.precisa_aprovar and self.precisa_aprovar(nome):
            return Aprovacao(tipo="fonte", id=ident[:MAX_GUARDADO], descricao=f"Usar a função {nome}",
                             nome=nome, argumentos=guardado)
        return self.responder_fonte(ident, nome, self._rodar_fonte(nome, argumento))

    def _rodar_fonte(self, nome: str, argumento) -> str:
        if nome not in self.nomes:
            return "ERRO: ferramenta inexistente."
        spec = self.especs.get(nome)
        if spec is not None and spec.input_schema is not None and not isinstance(argumento, dict):
            # Volta de uma aprovação: o objeto foi guardado como JSON.
            argumento = _dicionario_da_ferramenta(argumento)
            if isinstance(argumento, str):
                return argumento
        if not self.controle.pode_chamar():
            return f"ERRO: {_AVISO_LIMITE}"
        self.controle.chamadas += 1
        return _resultado_em_texto(
            self.executar(nome, argumento), self.todos, self.limites.max_tool_result_chars,
        )

    def responder_fonte(self, ident: str, nome: str, conteudo: str):
        """Manda o resultado da função. Sem eventos próprios, continua
        lendo os eventos que já estavam abertos (devolve None)."""

        return self._rodar("resultado_da_fonte", {"id": ident, "nome": nome, "resultado": conteudo})

    # ---------- fim ----------

    def rodada(self, aprovacao: Aprovacao | None) -> Rodada:
        texto = self._texto()
        citados = {
            int(n) - 1 for n in re.findall(r"\[(\d{1,3})\]", texto) if 1 <= int(n) <= len(self.todos)
        }
        return Rodada(
            text=texto,
            excerpts=self.todos,
            cited_indexes=citados,
            model=str(self.model)[:80],
            tool_calls=self.controle.chamadas,
            imagens=self.imagens,
            aprovacao=aprovacao,
            estado=self.estado(),
        )

    def estado(self) -> dict | None:
        if not self.guardados:
            return None
        estado = {"guardados": dict(self.guardados)}
        if self.vistos:
            estado["vistos"] = list(self.vistos)[-MAX_VISTOS:]
        return estado


def _bate(regra, tipo: str, evento: dict) -> bool:
    """O evento é de um dos tipos da regra e passa no `se` dela."""

    if not regra:
        return False
    if isinstance(regra, list):
        return tipo in regra
    if tipo not in regra["tipos"]:
        return False
    for caminho, esperado in regra.get("se", {}).items():
        lido = moldes.ler(evento, caminho)
        if isinstance(lido, bool) != isinstance(esperado, bool) or lido != esperado:
            return False
    return True


def _primeiros_textos(dados, caminhos, *, so_um: bool = False) -> str:
    """Os textos dos caminhos (um só ou uma lista), separados por " - "."""

    if not caminhos:
        return ""
    textos = []
    for caminho in caminhos if isinstance(caminhos, list) else [caminhos]:
        lido = moldes.ler(dados, caminho)
        if isinstance(lido, str) and lido.strip():
            textos.append(lido)
    return " - ".join(textos[:1] if so_um else textos)


def _vistos_de(estado) -> list[str]:
    lista = estado.get("vistos") if isinstance(estado, dict) else None
    return [v for v in lista if isinstance(v, str)][-MAX_VISTOS:] if isinstance(lista, list) else []


def _guardados_de(estado) -> dict:
    if not isinstance(estado, dict) or not isinstance(estado.get("guardados"), dict):
        return {}
    return {
        nome: valor
        for nome, valor in estado["guardados"].items()
        if isinstance(nome, str) and isinstance(valor, str) and valor
    }


def _ferramentas(molde: dict, tools: list[ToolSpec]) -> list:
    return [
        moldes.preencher(
            molde["ferramenta"],
            {"nome": t.name, "descricao": t.description, "esquema": t.input_schema or TOOL_INPUT_SCHEMA},
        )
        for t in tools
    ]


def _cliente(transport) -> httpx2.Client:
    return httpx2.Client(follow_redirects=False, transport=transport)


def _fim_do_passo(turno: _Turno, resultado) -> Aprovacao | None:
    if isinstance(resultado, Aprovacao):
        return resultado
    return None


# ============================================================
# ENTRADAS
# ============================================================

def perguntar(
    *,
    template: dict,
    api_key: str | None,
    model: str,
    base_url: str,
    instructions: str,
    question: str,
    tools: list[ToolSpec],
    executar: Callable[[str, "str | dict"], ToolOutcome],
    precisa_aprovar: Callable[[str], bool] | None = None,
    estado: dict | None = None,
    transport=None,
    limites: Limites | None = None,
    guardrails: str | None = None,
    estrito: bool = False,
) -> Rodada:
    """
    Manda a pergunta na sessão (abre uma, se ainda não houver) e lê os
    eventos até o fim da vez ou até algo precisar de aprovação.

    Em qualquer erro a sessão é encerrada (sem lançar outro erro) e o
    ProviderError sobe: o estado anterior não vale mais.
    """

    molde = template
    if tools and not moldes.tem_ferramentas(molde):
        raise ProviderError("molde_incompleto")
    limites = limites or Limites()
    turno = _Turno(
        molde=molde, chave=api_key, base_url=base_url, model=model, tools=tools, executar=executar,
        precisa_aprovar=precisa_aprovar, estado=estado, transport=transport, limites=limites,
        extras_secretos=[question], estrito=estrito,
    )
    variaveis = {
        "modelo": model,
        "sistema": _sistema(instructions, limites, guardrails=guardrails),
        "ferramentas": _ferramentas(molde, tools) if tools else [],
        "texto": question,
    }
    try:
        with _cliente(transport) as cliente:
            turno.cliente = cliente
            resultado = _abrir_e_enviar(turno, variaveis)
            rodada = turno.rodada(_fim_do_passo(turno, resultado))
            if not rodada.text and not rodada.imagens and rodada.aprovacao is None:
                raise ProviderError("resposta_vazia")
            return rodada
    except BaseException:
        _encerrar_turno(turno, transport)
        raise


def _abrir_e_enviar(turno: _Turno, variaveis: dict):
    tinha_sessao = bool(turno.guardados)
    sabe_abrir = bool(moldes.passos_do_momento(turno.sessao, "abrir"))
    if not tinha_sessao:
        turno._rodar("abrir", variaveis)
    turno.pergunta_aceita = False
    try:
        return turno.seguir("pergunta", variaveis)
    except ProviderError:
        # A sessão guardada pode ter acabado no provedor: abre outra, uma
        # vez. Nunca depois de a pergunta ser aceita: repetir a pergunta
        # poderia repetir uma ação.
        if not (tinha_sessao and sabe_abrir and turno.ultimo_status in (404, 410)) or turno.pergunta_aceita:
            raise
    turno.guardados, turno.vistos = {}, {}
    turno.completos, turno.partes, turno.imagens = [], [], []
    turno._rodar("abrir", variaveis)
    return turno.seguir("pergunta", variaveis)


def decidir(
    *,
    template: dict,
    api_key: str | None,
    model: str,
    base_url: str,
    estado: dict | None,
    aprovacao: dict,
    aprovar: bool,
    tools: list[ToolSpec],
    executar: Callable[[str, "str | dict"], ToolOutcome],
    precisa_aprovar: Callable[[str], bool] | None = None,
    transport=None,
    limites: Limites | None = None,
    estrito: bool = False,
) -> Rodada:
    """Responde a um pedido de aprovação e lê os eventos seguintes.
    Aqui o texto pode vir vazio (por exemplo depois de negar)."""

    pendente = Aprovacao.de_guardada(aprovacao)
    if aprovar and not pendente.pode_aprovar:
        raise ProviderError("aprovacao_invalida")
    limites = limites or Limites()
    turno = _Turno(
        molde=template, chave=api_key, base_url=base_url, model=model, tools=tools, executar=executar,
        precisa_aprovar=precisa_aprovar, estado=estado, transport=transport, limites=limites, estrito=estrito,
    )
    try:
        with _cliente(transport) as cliente:
            turno.cliente = cliente
            if pendente.tipo == "provedor":
                momento, variaveis = "aprovar" if aprovar else "negar", {**pendente.extras, "pedido": pendente.id}
                if pendente.restantes:
                    # O provedor espera todas as respostas: a próxima já é conhecida.
                    turno._rodar(momento, variaveis, pendente.extras, escutar=False)
                    resultado = Aprovacao.de_guardada({**pendente.restantes[0], "restantes": pendente.restantes[1:]})
                else:
                    resultado = turno.seguir(momento, variaveis, pendente.extras)
            else:
                nome = pendente.nome or ""
                conteudo = turno._rodar_fonte(nome, pendente.argumentos or "") if aprovar else _NEGADA
                resultado = turno.responder_fonte(pendente.id, nome, conteudo)
                if resultado is None or resultado is _SEM_FIM:
                    resultado = turno.ouvir()
            return turno.rodada(_fim_do_passo(turno, resultado))
    except BaseException:
        _encerrar_turno(turno, transport)
        raise


def encerrar(*, template: dict, api_key: str | None, base_url: str, estado: dict | None, transport=None) -> None:
    """Fecha a sessão no provedor, se o molde souber como. Nunca lança."""

    try:
        passos = moldes.passos_do_momento(template["sessao"], "encerrar")
        if not passos or not _guardados_de(estado):
            return
        turno = _turno_curto(template, api_key, base_url, estado, transport)
        with _cliente(transport) as cliente:
            turno.cliente = cliente
            for nome in passos:
                try:
                    turno.mandar(nome, {})
                except ProviderError:
                    continue
    except Exception:  # noqa: BLE001 - encerrar é sempre o melhor possível
        return


def _turno_curto(template: dict, api_key: str | None, base_url: str, estado, transport) -> _Turno:
    """Um turno só para fechar ou negar, com prazo curto e sem Fontes."""

    return _Turno(
        molde=template, chave=api_key, base_url=base_url, model="", tools=[], executar=lambda n, t: None,
        precisa_aprovar=None, estado=estado, transport=transport,
        limites=Limites(answer_deadline_seconds=ENCERRAR_TIMEOUT_SECONDS,
                        call_timeout_seconds=ENCERRAR_TIMEOUT_SECONDS),
    )


def cancelar(
    *, template: dict, api_key: str | None, base_url: str, estado: dict | None, aprovacao, transport=None
) -> None:
    """
    A aprovação venceu (ou o assistente não pode mais agir): nega o
    pedido do provedor, sem esperar o que vem depois, e fecha a sessão.
    Uma função de Fonte que esperava não roda: só fecha. Nunca lança.
    """

    try:
        pendente = Aprovacao.de_guardada(aprovacao)
        if pendente.tipo == "provedor" and _guardados_de(estado):
            turno = _turno_curto(template, api_key, base_url, estado, transport)
            with _cliente(transport) as cliente:
                turno.cliente = cliente
                for pedido in (pendente, *map(Aprovacao.de_guardada, pendente.restantes)):
                    turno._rodar("negar", {**pedido.extras, "pedido": pedido.id}, pedido.extras, escutar=False)
    except Exception:  # noqa: BLE001 - cancelar é sempre o melhor possível
        pass
    encerrar(template=template, api_key=api_key, base_url=base_url, estado=estado, transport=transport)


def _encerrar_turno(turno: _Turno, transport) -> None:
    if turno.guardados:
        encerrar(template=turno.molde, api_key=turno.chave, base_url=turno.base_url,
                 estado={"guardados": dict(turno.guardados)}, transport=transport)


def testar_conexao(template: dict, api_key: str | None, model: str, base_url: str, transport=None) -> None:
    """
    Uma volta real: pede "ok", nega todo pedido de aprovação (nada age
    no teste) e encerra a sessão no fim.
    """

    try:
        rodada = perguntar(
            template=template, api_key=api_key, model=model, base_url=base_url,
            instructions="Teste de conexão do SAVANNAZ. Não faça nenhuma ação.",
            question="Responda só: ok.", tools=[],
            executar=lambda nome, texto: ToolOutcome(error="Teste de conexão: nenhuma função roda."),
            transport=transport,
        )
    except ProviderError as erro:
        if erro.code == "resposta_vazia":
            raise ProviderError("molde_sem_texto", "sessao.eventos.texto") from None
        raise
    estado = rodada.estado
    try:
        for _ in range(MAX_NEGACOES_NO_TESTE):
            if rodada.aprovacao is None:
                break
            rodada = decidir(
                template=template, api_key=api_key, model=model, base_url=base_url, estado=estado,
                aprovacao=rodada.aprovacao.para_guardar(), aprovar=False, tools=[],
                executar=lambda nome, texto: ToolOutcome(error="Teste de conexão: nenhuma função roda."),
                transport=transport,
            )
            estado = rodada.estado or estado
        if rodada.aprovacao is not None:
            raise ProviderError("pedido_recusado")
        if not rodada.text:
            raise ProviderError("molde_sem_texto", "sessao.eventos.texto")
    finally:
        encerrar(template=template, api_key=api_key, base_url=base_url, estado=estado, transport=transport)
