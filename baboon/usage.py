"""Tokens de cada chamada à IA, lidos pelo molde do provedor.

Nada de provedor fica fixo aqui: a seção resposta.uso do molde diz onde
cada número está na resposta. Regras:

- campo ausente, nulo ou inválido fica None (desconhecido), nunca 0;
- cache_na_entrada: o provedor já soma o cache dentro da entrada
  (senão o cache vem à parte e é somado aqui, uma única vez);
- raciocinio_na_saida: o provedor já soma o raciocínio dentro da saída
  (padrão verdadeiro; falso soma o raciocínio na saída aqui).

Só números: nenhum texto da conversa passa por aqui.
"""

from __future__ import annotations

import contextvars
import json
import logging
import math
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable

from baboon import provider_template as moldes


CAMPOS_DE_NUMERO = ("entrada", "saida", "cache_lido", "cache_gravado", "raciocinio")
MARCADORES = ("cache_na_entrada", "raciocinio_na_saida")


@dataclass(frozen=True)
class Uso:
    """Tokens de uma chamada. None = o provedor não informou."""

    entrada_total: int | None = None
    entrada_sem_cache: int | None = None
    cache_lido: int | None = None
    cache_gravado: int | None = None
    saida: int | None = None
    raciocinio: int | None = None

    @property
    def conhecido(self) -> bool:
        return any(
            v is not None
            for v in (self.entrada_total, self.cache_lido, self.cache_gravado, self.saida, self.raciocinio)
        )


DESCONHECIDO = Uso()


def _numero(dados, caminho) -> int | None:
    if not caminho:
        return None
    try:
        valor = moldes.ler(dados, caminho)
    except (ValueError, TypeError):
        return None
    # bool é int em Python: True não pode virar 1 token.
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        return None
    return valor


def ler_uso(regras: dict | None, dados) -> Uso:
    """Uso de uma resposta, segundo resposta.uso do molde."""

    if not isinstance(regras, dict):
        return DESCONHECIDO
    lidos = {campo: _numero(dados, regras.get(campo)) for campo in CAMPOS_DE_NUMERO}
    entrada, saida = lidos["entrada"], lidos["saida"]
    cache_lido, cache_gravado = lidos["cache_lido"], lidos["cache_gravado"]
    raciocinio = lidos["raciocinio"]
    cache_conhecido = sum(v for v in (cache_lido, cache_gravado) if v is not None)

    if entrada is None:
        entrada_total = entrada_sem_cache = None
    elif regras.get("cache_na_entrada", False):
        entrada_total = entrada
        entrada_sem_cache = max(entrada - cache_conhecido, 0)
    else:
        entrada_total = entrada + cache_conhecido
        entrada_sem_cache = entrada

    if saida is not None and raciocinio is not None and not regras.get("raciocinio_na_saida", True):
        saida = saida + raciocinio

    return Uso(
        entrada_total=entrada_total,
        entrada_sem_cache=entrada_sem_cache,
        cache_lido=cache_lido,
        cache_gravado=cache_gravado,
        saida=saida,
        raciocinio=raciocinio,
    )



# ============================================================
# ORIGEM DE CADA NÚMERO E GRAVAÇÃO POR CHAMADA
# ============================================================

ORIGENS = ("medido", "estimado", "desconhecido")

# Estimativa grosseira, só quando o provedor não informa nada: cerca de
# 4 caracteres por token. Fica marcada como "estimado" e nunca é somada
# com números medidos.
CARACTERES_POR_TOKEN = 4

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Medida:
    """Uma chamada à IA: tokens, de onde vieram e qual modelo respondeu."""

    uso: Uso
    origem: str
    modelo_pedido: str | None = None
    modelo_usado: str | None = None
    # Chamada que pediu à IA para consertar um JSON inválido.
    conserto: bool = False


def medir(uso: Uso, *, caracteres_enviados: int, caracteres_recebidos: int) -> Medida:
    """Medido se o provedor informou algo; senão estimado pelos caracteres."""

    if uso.conhecido:
        return Medida(uso=uso, origem="medido")
    if caracteres_enviados <= 0 and caracteres_recebidos <= 0:
        return Medida(uso=DESCONHECIDO, origem="desconhecido")
    entrada = math.ceil(max(caracteres_enviados, 0) / CARACTERES_POR_TOKEN)
    saida = math.ceil(max(caracteres_recebidos, 0) / CARACTERES_POR_TOKEN)
    return Medida(uso=Uso(entrada_total=entrada, entrada_sem_cache=entrada, saida=saida), origem="estimado")


_GRAVADOR: contextvars.ContextVar[Callable[[Medida], None] | None] = contextvars.ContextVar(
    "savannaz_gravador_de_uso", default=None
)


@contextmanager
def gravando(gravar: Callable[[Medida], None]):
    """Enquanto ativo, cada chamada à IA é entregue a `gravar` na hora."""

    marca = _GRAVADOR.set(gravar)
    try:
        yield
    finally:
        _GRAVADOR.reset(marca)


def _caracteres(dados) -> int:
    # Nada enviado ou recebido não vira um token estimado.
    if dados is None or dados == "":
        return 0
    try:
        return len(json.dumps(dados, ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        return 0


def anotar(
    uso: Uso, *, modelo_pedido: str | None, modelo_usado: str | None, conserto: bool,
    enviado, recebido,
) -> None:
    """
    Entrega a chamada a quem está gravando. Falha ao gravar nunca
    atrapalha a resposta. Só os tamanhos do pedido e da resposta são
    usados (na estimativa), nunca o texto.
    """

    gravar = _GRAVADOR.get()
    if gravar is None:
        return
    if uso.conhecido:
        medida = medir(uso, caracteres_enviados=0, caracteres_recebidos=0)
    else:
        medida = medir(uso, caracteres_enviados=_caracteres(enviado), caracteres_recebidos=_caracteres(recebido))
    medida = Medida(
        uso=medida.uso, origem=medida.origem, modelo_pedido=(modelo_pedido or None) and str(modelo_pedido)[:80],
        modelo_usado=(modelo_usado or None) and str(modelo_usado)[:80], conserto=bool(conserto),
    )
    try:
        gravar(medida)
    except Exception as falha:  # noqa: BLE001 - gravar uso nunca derruba a pergunta
        _log.warning("Uso da IA não foi gravado (%s).", type(falha).__name__)
