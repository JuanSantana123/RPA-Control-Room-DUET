"""Molde do provedor de IA: como o Lion fala com cada provedor.

Nenhum provedor fica fixo no código. O molde, salvo com o provedor
e editável na tela, diz:

    pedido      -> caminho, cabeçalhos e corpo do pedido HTTP;
    mensagens   -> como escrever cada mensagem da conversa;
    ferramenta  -> como descrever uma função das Fontes;
    resposta    -> onde ler o texto, os pedidos de função etc.

Os moldes do Claude e da OpenAI são só moldes prontos: a pessoa pode
copiar e mudar qualquer parte.

Variáveis:

    "{{nome}}"  ocupa o valor inteiro de um campo; se o valor da
                variável for vazio (None, "", [], {}), o campo some;
    "{chave}"   a chave do provedor, permitida só dentro de cabeçalhos.

Caminhos de leitura: `a.b[0].c`, `a[*].c` (todos), `a[campo=valor].c`
(só os itens da lista com aquele valor). Um filtro ou `[*]` devolve
uma lista.

Este módulo só valida e monta; quem faz o pedido é ai_provider.
"""

from __future__ import annotations

import copy
import json
import re


MAX_TEMPLATE_BYTES = 256 * 1024
MAX_CAMINHO_PEDIDO = 500

# ============================================================
# MOLDES PRONTOS
# ============================================================

MOLDE_CLAUDE: dict = {
    "pedido": {
        "caminho": "/messages",
        "cabecalhos": {
            "x-api-key": "{chave}",
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "server-side-fallback-2026-07-01",
        },
        "corpo": {
            "model": "{{modelo}}",
            "system": "{{sistema}}",
            "messages": "{{mensagens}}",
            "tools": "{{ferramentas}}",
            "max_tokens": 4000,
            "output_config": {"effort": "medium"},
            "fallbacks": "default",
        },
        "sem_ferramentas_agora": {"tool_choice": {"type": "none"}},
    },
    "mensagens": {
        "usuario": {"role": "user", "content": "{{texto}}"},
        "assistente": {"role": "assistant", "content": "{{texto}}"},
        "assistente_pedindo_fonte": {"role": "assistant", "content": "{{resposta:content}}"},
        "resultado_da_fonte": {"type": "tool_result", "tool_use_id": "{{id}}", "content": "{{resultado}}"},
        "resultados_juntos": {"role": "user", "content": "{{itens}}"},
    },
    "ferramenta": {"name": "{{nome}}", "description": "{{descricao}}", "input_schema": "{{esquema}}"},
    "resposta": {
        "texto": "content[type=text].text",
        "pedidos_de_fonte": "content[type=tool_use]",
        "pedido_id": "id",
        "pedido_nome": "name",
        "pedido_argumentos": "input",
        "motivo": "stop_reason",
        "motivo_recusa": ["refusal"],
        "motivo_corte": ["max_tokens"],
        "modelo": "model",
        "erro_mensagem": "error.message",
        "troca_de_modelo": {
            "lista": "content",
            "marcador": "type=fallback",
            "nao_reenviar_antes": ["thinking", "redacted_thinking", "tool_use"],
        },
    },
}

MOLDE_OPENAI: dict = {
    "pedido": {
        "caminho": "/chat/completions",
        "cabecalhos": {"Authorization": "Bearer {chave}"},
        "corpo": {
            "model": "{{modelo}}",
            "messages": "{{mensagens}}",
            "tools": "{{ferramentas}}",
            "max_tokens": 4000,
        },
        "sem_ferramentas_agora": {"tool_choice": "none"},
    },
    "mensagens": {
        "sistema": {"role": "system", "content": "{{sistema}}"},
        "usuario": {"role": "user", "content": "{{texto}}"},
        "assistente": {"role": "assistant", "content": "{{texto}}"},
        "assistente_pedindo_fonte": {
            "role": "assistant",
            "content": "{{resposta:choices[0].message.content}}",
            "tool_calls": "{{resposta:choices[0].message.tool_calls}}",
        },
        "resultado_da_fonte": {"role": "tool", "tool_call_id": "{{id}}", "content": "{{resultado}}"},
    },
    "ferramenta": {
        "type": "function",
        "function": {"name": "{{nome}}", "description": "{{descricao}}", "parameters": "{{esquema}}"},
    },
    "resposta": {
        "texto": "choices[0].message.content",
        "pedidos_de_fonte": "choices[0].message.tool_calls",
        "pedido_id": "id",
        "pedido_nome": "function.name",
        "pedido_argumentos": "function.arguments",
        "motivo": "choices[0].finish_reason",
        "motivo_recusa": ["content_filter"],
        "motivo_corte": ["length"],
        "modelo": "model",
        "erro_mensagem": "error.message",
    },
}

MOLDES_PRONTOS: dict[str, dict] = {"claude": MOLDE_CLAUDE, "openai": MOLDE_OPENAI}


def molde_pronto(nome: str) -> dict:
    """Cópia de um molde pronto (quem recebe pode mudar à vontade)."""

    return copy.deepcopy(MOLDES_PRONTOS[nome])


# ============================================================
# CAMINHOS DE LEITURA
# ============================================================

_PASSO_NOME = re.compile(r"[A-Za-z_][A-Za-z0-9_\-]*")
_PASSO_INDICE = re.compile(r"\[(\d{1,4}|\*|[A-Za-z_][A-Za-z0-9_\-]*=[^\[\]\s]{1,80})\]")


def analisar_caminho(caminho: str) -> list[tuple]:
    """
    Converte `a.b[0].c[t=x]` em passos:
    ("campo", "a"), ("campo", "b"), ("indice", 0), ("campo", "c"),
    ("filtro", "t", "x"). Também ("todos",) para `[*]`.
    """

    if not isinstance(caminho, str) or not caminho or len(caminho) > 200:
        raise ValueError("caminho_invalido")
    passos: list[tuple] = []
    posicao = 0
    esperando_nome = True
    while posicao < len(caminho):
        if esperando_nome:
            achado = _PASSO_NOME.match(caminho, posicao)
            if not achado:
                raise ValueError("caminho_invalido")
            passos.append(("campo", achado.group()))
            posicao = achado.end()
            esperando_nome = False
            continue
        if caminho[posicao] == ".":
            posicao += 1
            esperando_nome = True
            continue
        achado = _PASSO_INDICE.match(caminho, posicao)
        if not achado:
            raise ValueError("caminho_invalido")
        conteudo = achado.group(1)
        if conteudo == "*":
            passos.append(("todos",))
        elif conteudo.isdigit():
            passos.append(("indice", int(conteudo)))
        else:
            campo, valor = conteudo.split("=", 1)
            passos.append(("filtro", campo, valor))
        posicao = achado.end()
    if esperando_nome:
        raise ValueError("caminho_invalido")
    return passos


def _igual(valor, esperado: str) -> bool:
    if isinstance(valor, bool):
        return str(valor).lower() == esperado
    return valor is not None and str(valor) == esperado


def _aplicar(atual, passos: list[tuple]):
    if not passos:
        return atual
    passo, resto = passos[0], passos[1:]
    if passo[0] == "campo":
        if not isinstance(atual, dict):
            return None
        return _aplicar(atual.get(passo[1]), resto)
    if passo[0] == "indice":
        if not isinstance(atual, list) or passo[1] >= len(atual):
            return None
        return _aplicar(atual[passo[1]], resto)
    if not isinstance(atual, list):
        return None
    if passo[0] == "todos":
        itens = atual
    else:
        itens = [i for i in atual if isinstance(i, dict) and _igual(i.get(passo[1]), passo[2])]
    lidos = [_aplicar(item, resto) for item in itens]
    return [v for v in lidos if v is not None]


def ler(dados, caminho: str):
    """Valor no caminho, ou None se o caminho não existir nos dados."""

    return _aplicar(dados, analisar_caminho(caminho))


# ============================================================
# VALIDAÇÃO
# ============================================================

class MoldeInvalido(ValueError):
    """Molde recusado. A mensagem cita o lugar, nunca o valor."""


_VARIAVEL = re.compile(r"^\{\{([a-z_]+)(?::(.+))?\}\}$")

_VARIAVEIS_POR_LUGAR = {
    "pedido.corpo": {"modelo", "sistema", "mensagens", "ferramentas"},
    "mensagens.sistema": {"texto", "sistema"},
    "mensagens.usuario": {"texto"},
    "mensagens.assistente": {"texto"},
    "mensagens.assistente_pedindo_fonte": {"resposta"},
    "mensagens.resultado_da_fonte": {"id", "nome", "resultado"},
    "mensagens.resultados_juntos": {"itens"},
    "ferramenta": {"nome", "descricao", "esquema"},
}

_CHAVES = {
    "": {"pedido", "mensagens", "ferramenta", "resposta"},
    "pedido": {"caminho", "cabecalhos", "corpo", "sem_ferramentas_agora"},
    "mensagens": {
        "sistema",
        "usuario",
        "assistente",
        "assistente_pedindo_fonte",
        "resultado_da_fonte",
        "resultados_juntos",
    },
    "resposta": {
        "texto",
        "pedidos_de_fonte",
        "pedido_id",
        "pedido_nome",
        "pedido_argumentos",
        "motivo",
        "motivo_recusa",
        "motivo_corte",
        "modelo",
        "erro_mensagem",
        "troca_de_modelo",
    },
    "resposta.troca_de_modelo": {"lista", "marcador", "nao_reenviar_antes"},
}

_CAMINHOS_DE_RESPOSTA = ("texto", "pedidos_de_fonte", "pedido_id", "pedido_nome", "pedido_argumentos", "motivo", "modelo", "erro_mensagem")

# Grupo das funções: ou tudo, ou nada.
_GRUPO_FERRAMENTAS = (
    "ferramenta",
    "mensagens.assistente_pedindo_fonte",
    "mensagens.resultado_da_fonte",
    "resposta.pedidos_de_fonte",
    "resposta.pedido_nome",
    "resposta.pedido_argumentos",
    "pedido.corpo {{ferramentas}}",
)

_CABECALHOS_PROIBIDOS = {"host", "content-length", "transfer-encoding", "cookie", "connection"}
_CABECALHO_NOME = re.compile(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]{1,80}$")
_CABECALHO_DE_SEGREDO = re.compile(r"auth|key|token|secret|senha|password", re.IGNORECASE)


def _textos(valor):
    """Todos os textos dentro de um valor JSON."""

    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for item in valor.values():
            yield from _textos(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from _textos(item)


def _variaveis(valor) -> list[tuple[str, str | None]]:
    encontradas = []
    for texto in _textos(valor):
        if "{{" not in texto and "}}" not in texto:
            continue
        achado = _VARIAVEL.match(texto)
        if not achado:
            raise MoldeInvalido("Uma variável {{...}} precisa ocupar o valor inteiro do campo.")
        encontradas.append((achado.group(1), achado.group(2)))
    return encontradas


def _ler_lugar(molde: dict, lugar: str):
    atual = molde
    for parte in lugar.split("."):
        if not isinstance(atual, dict):
            return None
        atual = atual.get(parte)
    return atual


def _conferir_chaves(objeto, lugar: str) -> None:
    permitidas = _CHAVES[lugar]
    for chave in objeto:
        if chave not in permitidas:
            onde = f"{lugar}.{chave}" if lugar else chave
            raise MoldeInvalido(f"O campo {onde} não existe no molde.")


def chave_no_endereco(molde: dict) -> bool:
    """O caminho do pedido leva a {chave} (depois do ?)."""

    caminho = (molde.get("pedido") or {}).get("caminho")
    return isinstance(caminho, str) and "{chave}" in caminho


def _conferir_caminho_do_pedido(caminho, chave_no_endereco: bool) -> None:
    """
    O caminho pode ter valores fixos depois do ? (ex.: ?api-version=...).
    A {chave} só entra depois do ?, e só no provedor com a chave no
    endereço liberada.
    """

    if not isinstance(caminho, str) or len(caminho) > MAX_CAMINHO_PEDIDO:
        raise MoldeInvalido("pedido.caminho precisa ser um texto de até 500 caracteres.")
    trecho, _, consulta = caminho.partition("?")
    if (
        not trecho.startswith("/")
        or trecho.startswith("//")
        or any(c.isspace() or c in "#\\{}" for c in trecho)
        or ".." in trecho
    ):
        raise MoldeInvalido(
            "pedido.caminho precisa começar com / e, antes do ?, não pode ter espaço, #, .. nem variáveis."
        )
    sem_chave = consulta.replace("{chave}", "")
    if any(c.isspace() or c in "#\\{}?" for c in sem_chave):
        raise MoldeInvalido(
            "Depois do ? em pedido.caminho só cabem valores fixos (nome=valor) e a variável {chave}."
        )
    if "{chave}" in consulta and not chave_no_endereco:
        raise MoldeInvalido(
            "pedido.caminho usa {chave}, mas a chave no endereço está desligada neste provedor."
        )


def _conferir_cabecalhos(cabecalhos) -> None:
    if not isinstance(cabecalhos, dict):
        raise MoldeInvalido("pedido.cabecalhos precisa ser um objeto.")
    vistos: set[str] = set()
    for nome, valor in cabecalhos.items():
        if not _CABECALHO_NOME.match(nome):
            raise MoldeInvalido("pedido.cabecalhos tem um nome de cabeçalho inválido.")
        minusculo = nome.lower()
        if minusculo in vistos:
            raise MoldeInvalido(f"O cabeçalho {nome} aparece repetido.")
        vistos.add(minusculo)
        if minusculo in _CABECALHOS_PROIBIDOS:
            raise MoldeInvalido(f"O cabeçalho {nome} não pode ser definido no molde.")
        if not isinstance(valor, str) or len(valor) > 500 or "\r" in valor or "\n" in valor:
            raise MoldeInvalido(f"O valor do cabeçalho {nome} precisa ser um texto de uma linha.")
        if "{{" in valor:
            raise MoldeInvalido(f"O cabeçalho {nome} só aceita a variável {{chave}}.")
        if _CABECALHO_DE_SEGREDO.search(nome) and "{chave}" not in valor:
            raise MoldeInvalido(
                f"O cabeçalho {nome} parece levar uma chave: use {{chave}} e informe a chave no campo Chave."
            )


def _conferir_variaveis(molde: dict) -> None:
    for lugar, permitidas in _VARIAVEIS_POR_LUGAR.items():
        for nome, argumento in _variaveis(_ler_lugar(molde, lugar)):
            if nome not in permitidas:
                raise MoldeInvalido(f"A variável {{{{{nome}}}}} não é aceita em {lugar}.")
            if nome == "resposta":
                try:
                    analisar_caminho(argumento or "")
                except ValueError:
                    raise MoldeInvalido(f"{lugar} tem um caminho de resposta inválido.") from None
            elif argumento is not None:
                raise MoldeInvalido(f"A variável {{{{{nome}}}}} em {lugar} não aceita complemento.")
    # Os lugares sem variáveis.
    for lugar in ("pedido.sem_ferramentas_agora", "resposta"):
        if any("{{" in t for t in _textos(_ler_lugar(molde, lugar))):
            raise MoldeInvalido(f"{lugar} não aceita variáveis.")
    # A chave só pode ir em cabeçalhos.
    for lugar in ("pedido.corpo", "pedido.sem_ferramentas_agora", "mensagens", "ferramenta", "resposta"):
        if any("{chave}" in t for t in _textos(_ler_lugar(molde, lugar))):
            raise MoldeInvalido(
                "A variável {chave} só pode ser usada em pedido.cabecalhos ou depois do ? em pedido.caminho."
            )


def _conferir_resposta(resposta: dict) -> None:
    for campo in _CAMINHOS_DE_RESPOSTA:
        if campo in resposta:
            try:
                analisar_caminho(resposta[campo])
            except ValueError:
                raise MoldeInvalido(f"resposta.{campo} tem um caminho inválido.") from None
    for campo in ("motivo_recusa", "motivo_corte"):
        valor = resposta.get(campo, [])
        if not isinstance(valor, list) or not all(isinstance(v, str) and v for v in valor):
            raise MoldeInvalido(f"resposta.{campo} precisa ser uma lista de textos.")
    troca = resposta.get("troca_de_modelo")
    if troca is None:
        return
    if not isinstance(troca, dict):
        raise MoldeInvalido("resposta.troca_de_modelo precisa ser um objeto.")
    _conferir_chaves(troca, "resposta.troca_de_modelo")
    try:
        analisar_caminho(troca.get("lista"))
    except ValueError:
        raise MoldeInvalido("resposta.troca_de_modelo.lista tem um caminho inválido.") from None
    marcador = troca.get("marcador")
    if not isinstance(marcador, str) or not re.match(r"^[A-Za-z_][A-Za-z0-9_\-]*=[^\s]{1,80}$", marcador):
        raise MoldeInvalido("resposta.troca_de_modelo.marcador precisa ser campo=valor.")
    tipos = troca.get("nao_reenviar_antes", [])
    if not isinstance(tipos, list) or not all(isinstance(t, str) and t for t in tipos):
        raise MoldeInvalido("resposta.troca_de_modelo.nao_reenviar_antes precisa ser uma lista de textos.")


def tem_ferramentas(molde: dict) -> bool:
    return "ferramenta" in molde


def _conferir_grupo_ferramentas(molde: dict) -> None:
    presentes = []
    for item in _GRUPO_FERRAMENTAS:
        if item == "pedido.corpo {{ferramentas}}":
            presentes.append(("ferramentas", None) in _variaveis(molde["pedido"]["corpo"]))
        else:
            presentes.append(_ler_lugar(molde, item) is not None)
    if any(presentes) and not all(presentes):
        faltando = [nome for nome, ok in zip(_GRUPO_FERRAMENTAS, presentes) if not ok]
        raise MoldeInvalido(
            "Para usar Fontes, o molde precisa de todos estes campos (ou de nenhum): "
            + ", ".join(faltando)
            + "."
        )


def validar_molde(molde, *, chave_no_endereco: bool = False) -> dict:
    """
    Confere o molde inteiro. Devolve o próprio molde ou lança MoldeInvalido.

    chave_no_endereco: o provedor liberou a {chave} no caminho do pedido
    (depois do ?). Desligado, a chave só vai nos cabeçalhos.
    """

    if not isinstance(molde, dict):
        raise MoldeInvalido("O molde precisa ser um objeto JSON.")
    try:
        tamanho = len(json.dumps(molde, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):
        raise MoldeInvalido("O molde precisa ser um objeto JSON.") from None
    if tamanho > MAX_TEMPLATE_BYTES:
        raise MoldeInvalido("O molde passa de 256 KB.")

    _conferir_chaves(molde, "")
    for parte in ("pedido", "mensagens", "resposta"):
        if not isinstance(molde.get(parte), dict):
            raise MoldeInvalido(f"Falta o campo {parte} no molde.")
        _conferir_chaves(molde[parte], parte)

    pedido = molde["pedido"]
    _conferir_caminho_do_pedido(pedido.get("caminho"), chave_no_endereco)
    _conferir_cabecalhos(pedido.get("cabecalhos", {}))
    if not isinstance(pedido.get("corpo"), dict):
        raise MoldeInvalido("Falta o campo pedido.corpo no molde.")
    if "sem_ferramentas_agora" in pedido and not isinstance(pedido["sem_ferramentas_agora"], dict):
        raise MoldeInvalido("pedido.sem_ferramentas_agora precisa ser um objeto.")

    mensagens = molde["mensagens"]
    for campo in ("usuario", "assistente"):
        if campo not in mensagens:
            raise MoldeInvalido(f"Falta o campo mensagens.{campo} no molde.")
    if not isinstance(molde["resposta"].get("texto"), str):
        raise MoldeInvalido("Falta o campo resposta.texto no molde.")

    _conferir_variaveis(molde)
    _conferir_resposta(molde["resposta"])

    variaveis_do_corpo = _variaveis(pedido["corpo"])
    if ("mensagens", None) not in variaveis_do_corpo:
        raise MoldeInvalido("pedido.corpo precisa usar {{mensagens}}.")
    if ("sistema", None) not in variaveis_do_corpo and "sistema" not in mensagens:
        raise MoldeInvalido("Use {{sistema}} em pedido.corpo ou crie mensagens.sistema.")
    _conferir_grupo_ferramentas(molde)
    return molde


# ============================================================
# MONTAGEM
# ============================================================

def _vazio(valor) -> bool:
    return valor is None or valor == "" or valor == [] or valor == {}


_SUMIR = object()


def preencher(valor, variaveis: dict, resposta=None):
    """
    Troca as variáveis {{...}} pelos valores. Uma variável com valor
    vazio faz o campo sumir; valores escritos no molde ficam como estão.
    """

    def trocar(item):
        if isinstance(item, str):
            achado = _VARIAVEL.match(item)
            if not achado:
                return item
            nome, argumento = achado.group(1), achado.group(2)
            novo = ler(resposta, argumento) if nome == "resposta" else variaveis.get(nome)
            return _SUMIR if _vazio(novo) else copy.deepcopy(novo)
        if isinstance(item, dict):
            saida = {}
            for chave, sub in item.items():
                novo = trocar(sub)
                if novo is not _SUMIR:
                    saida[chave] = novo
            return saida
        if isinstance(item, list):
            return [n for n in (trocar(sub) for sub in item) if n is not _SUMIR]
        return item

    resultado = trocar(valor)
    return None if resultado is _SUMIR else resultado


def juntar(base: dict, extra: dict) -> dict:
    """Mistura `extra` dentro de `base` (objetos se juntam; o resto troca)."""

    saida = copy.deepcopy(base)
    for chave, valor in extra.items():
        if isinstance(valor, dict) and isinstance(saida.get(chave), dict):
            saida[chave] = juntar(saida[chave], valor)
        else:
            saida[chave] = copy.deepcopy(valor)
    return saida
