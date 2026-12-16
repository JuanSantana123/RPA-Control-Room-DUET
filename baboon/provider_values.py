"""Variáveis globais nos campos do provedor de IA.

Modelo, endereço base e qualquer valor de texto do molde aceitam
{{global:NOME}}, sozinho ou no meio do texto. O banco guarda o texto
como foi escrito; o valor só entra numa cópia, na hora de usar, e por
isso uma mudança em Variáveis globais vale na próxima pergunta.

Só existem as variáveis cadastradas no Lion: variável do Windows nunca
é lida. O valor entra como texto simples e não pode trazer {chave} nem
{{...}}, para ninguém pôr a chave de API em outro lugar do pedido
editando uma variável. Valor escondido vale, e sai como [oculto] das
mensagens de erro e do log.
"""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy.orm import Session

from baboon import ai_provider
from variables import service as variables_service
from variables.rules import normalize_name


_GLOBAL = re.compile(r"\{\{\s*global\s*:\s*([A-Za-z][A-Za-z0-9_]{0,63})\s*\}\}")
_PARECE_GLOBAL = re.compile(r"\{\{\s*global\b", re.IGNORECASE)
_RESERVADOS = ("{{", "}}", "{chave}")


class ValorIndisponivel(ValueError):
    """A mensagem já está pronta para quem configura; nunca traz o valor."""


def usa_variavel(valor) -> bool:
    if isinstance(valor, str):
        return bool(_PARECE_GLOBAL.search(valor))
    if isinstance(valor, dict):
        return any(usa_variavel(c) or usa_variavel(v) for c, v in valor.items())
    if isinstance(valor, list):
        return any(usa_variavel(v) for v in valor)
    return False


def _juntar_nomes(valor, nomes: dict[str, str]) -> None:
    if isinstance(valor, str):
        for nome in _GLOBAL.findall(valor):
            nomes.setdefault(normalize_name(nome), nome)
        if _PARECE_GLOBAL.search(_GLOBAL.sub("", valor)):
            raise ValorIndisponivel("Variável global mal escrita. Use {{global:NOME}}, com o nome igual ao cadastrado.")
    elif isinstance(valor, dict):
        for chave, item in valor.items():
            if usa_variavel(chave):
                raise ValorIndisponivel("{{global:NOME}} só vale no valor de um campo, não no nome do campo.")
            _juntar_nomes(item, nomes)
    elif isinstance(valor, list):
        for item in valor:
            _juntar_nomes(item, nomes)


def _trocar(valor, valores: dict[str, str]):
    if isinstance(valor, str):
        novo = _GLOBAL.sub(lambda achado: valores[normalize_name(achado.group(1))], valor)
        sem_variaveis = _GLOBAL.sub("\0", valor)
        # Dois valores vizinhos também não podem formar {chave} ou {{...}}.
        if any(novo.count(r) != sem_variaveis.count(r) for r in _RESERVADOS):
            raise ValorIndisponivel("Os valores das variáveis globais não podem formar {chave} nem {{...}}.")
        return novo
    if isinstance(valor, dict):
        return {chave: _trocar(item, valores) for chave, item in valor.items()}
    if isinstance(valor, list):
        return [_trocar(item, valores) for item in valor]
    return valor


def resolver(db: Session, valor):
    """Cópia de `valor` com as variáveis trocadas. Nunca muda o original."""

    nomes: dict[str, str] = {}
    _juntar_nomes(valor, nomes)
    if not nomes:
        return valor
    try:
        achadas = variables_service.read_values(db, set(nomes))
    except HTTPException as erro:
        raise ValorIndisponivel(str(erro.detail)) from None
    faltando = [nome for normalizado, nome in nomes.items() if normalizado not in achadas]
    if faltando:
        raise ValorIndisponivel("Variável global não encontrada: " + ", ".join(faltando) + ".")
    ai_provider.esconder_nos_erros(v.value for v in achadas.values() if v.hidden)
    for normalizado, nome in nomes.items():
        if any(r in achadas[normalizado].value for r in _RESERVADOS):
            raise ValorIndisponivel(f"O valor da variável global {nome} não pode ter {{chave}} nem {{{{...}}}}.")
    return _trocar(valor, {normalizado: v.value for normalizado, v in achadas.items()})
