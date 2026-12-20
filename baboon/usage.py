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

from dataclasses import dataclass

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
