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
            # Cache do provedor: o começo repetido da conversa custa menos na
            # leitura e 25% a mais na escrita. O Amazon Bedrock recusa este campo.
            "cache_control": {"type": "ephemeral"},
        },
        # Modo fixo estrito: sem as reservas que o próprio provedor faz.
        "no_modo_estrito": {"tirar_do_corpo": ["fallbacks"], "tirar_dos_cabecalhos": ["anthropic-beta"]},
        "sem_ferramentas_agora": {"tool_choice": {"type": "none"}},
        # Saída JSON com esquema: entra no corpo só quando o agente pede.
        "saida_json": {"output_config": {"format": {"type": "json_schema", "schema": "{{esquema_saida}}"}}},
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
        # Tokens: o cache vem à parte da entrada; o raciocínio já vem
        # dentro da saída (output_tokens_details só detalha).
        "uso": {
            "entrada": "usage.input_tokens",
            "saida": "usage.output_tokens",
            "cache_lido": "usage.cache_read_input_tokens",
            "cache_gravado": "usage.cache_creation_input_tokens",
            "raciocinio": "usage.output_tokens_details.thinking_tokens",
            "cache_na_entrada": False,
            "raciocinio_na_saida": True,
        },
    },
    # "Buscar modelos": GET no caminho, lendo página a página.
    "modelos": {
        "caminho": "/models?limit=100",
        "lista": "data",
        "id": "id",
        "nome": "display_name",
        "proxima": {"tem_mais": "has_more", "cursor": "last_id", "parametro": "after_id"},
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
        # Tokens: cached_tokens já vem dentro de prompt_tokens e
        # reasoning_tokens dentro de completion_tokens.
        "uso": {
            "entrada": "usage.prompt_tokens",
            "saida": "usage.completion_tokens",
            "cache_lido": "usage.prompt_tokens_details.cached_tokens",
            "raciocinio": "usage.completion_tokens_details.reasoning_tokens",
            "cache_na_entrada": True,
            "raciocinio_na_saida": True,
        },
    },
}

# Molde de sessão (provedor que age): uma conversa aberta no provedor,
# com passos e eventos. Exemplo para a API de Agents da OpenAI (computer
# use), no formato de developers.openai.com; tudo aqui pode ser mudado
# na tela, sem mudar o Lion.
_EVENTOS_DO_AGENTS = "/agents/sessions/{{sessao}}/events"


def _resposta_do_agents(resposta: dict) -> dict:
    return {
        "metodo": "POST",
        "caminho": _EVENTOS_DO_AGENTS,
        "ouvindo": "ouvir_eventos",
        "corpo": {"events": [{
            "type": "agent.session.input.computer_use_approval_request_result",
            "request_id": "{{pedido}}",
            "response": resposta,
        }]},
    }


MOLDE_OPENAI_AGENTS: dict = {
    "sessao": {
        "cabecalhos": {"Authorization": "Bearer {chave}", "OpenAI-Beta": "agents=v1"},
        "passos": {
            "criar": {
                "metodo": "POST",
                "caminho": "/agents/sessions",
                "corpo": {
                    "agent": {
                        "model": "{{modelo}}",
                        "instructions": "{{sistema}}",
                        "tools": [{"type": "computer_use", "include_screenshots": True}],
                    },
                    "environment": {
                        "type": "openai_hosted",
                        "desktop": {"enabled": True},
                        "network": {"access": "enabled"},
                    },
                    "expires_after": {"anchor": "last_active_at", "minutes": 30},
                },
                "guardar": {"sessao": "id"},
            },
            "ouvir_eventos": {"metodo": "GET", "caminho": f"{_EVENTOS_DO_AGENTS}?stream=true", "formato": "eventos"},
            "mandar_pergunta": {
                "metodo": "POST",
                "caminho": _EVENTOS_DO_AGENTS,
                "ouvindo": "ouvir_eventos",
                "corpo": {"events": [{
                    "type": "agent.session.input.message",
                    "input": [{"role": "user", "content": [{"type": "input_text", "text": "{{texto}}"}]}],
                }]},
            },
            "consultar": {"metodo": "GET", "caminho": "/agents/sessions/{{sessao}}"},
            "aprovar_pedido": _resposta_do_agents({"type": "{{pedido_tipo}}", "decision": "approve"}),
            "negar_pedido": _resposta_do_agents({"type": "{{pedido_tipo}}", "decision": "deny"}),
            "negar_login": _resposta_do_agents({"type": "{{pedido_tipo}}", "action": "cancel"}),
            "fechar": {"metodo": "DELETE", "caminho": "/agents/sessions/{{sessao}}"},
        },
        "momentos": {
            "abrir": ["criar"],
            "pergunta": ["mandar_pergunta"],
            "ouvir": ["ouvir_eventos"],
            "aprovar": {"conforme": "pedido_tipo", "casos": {"browser_origin_access": ["aprovar_pedido"]}},
            "negar": {
                "conforme": "pedido_tipo",
                "casos": {"browser_authentication": ["negar_login"]},
                "outros": ["negar_pedido"],
            },
            "encerrar": ["fechar"],
        },
        "eventos": {
            "tipo": "type",
            "id": "event_id",
            "texto": {"tipos": ["agent.session.turn.output_text.delta"], "caminho": "delta"},
            "texto_completo": {"tipos": ["agent.session.turn.output_text.done"], "caminho": "text"},
            "imagem": {
                "tipos": ["agent.session.turn.item.done"],
                "se": {"item.output.type": "computer_screenshot"},
                "caminho": "item.output.image_url",
            },
            "aprovacao": {
                "tipos": ["agent.session.requires_action"],
                "buscar": "consultar",
                "lista": "required_actions[type=computer_use_approval_request]",
                "id": "request_id",
                "descricao": ["request.origin", "request.credential_origin", "request.reason"],
                "guardar": {"pedido_tipo": "request.type"},
            },
            "fim": {"tipos": ["agent.session.turn.completed"], "se": {"turn.subagent_id": None}},
            "erro": {
                "tipos": [
                    "agent.session.turn.failed",
                    "agent.session.turn.cancelled",
                    "agent.session.failed",
                    "agent.session.environment.failed",
                    "error",
                ],
                "se": {"turn.subagent_id": None},
            },
            "erro_mensagem": ["turn.error.message", "error.message"],
        },
        "aprovacao_expira_minutos": 10,
    },
}

MOLDES_PRONTOS: dict[str, dict] = {
    "claude": MOLDE_CLAUDE,
    "openai": MOLDE_OPENAI,
    "openai_agents": MOLDE_OPENAI_AGENTS,
}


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
    "pedido.corpo": {"modelo", "sistema", "mensagens", "ferramentas", "criatividade"},
    "pedido.saida_json": {"esquema_saida"},
    "mensagens.sistema": {"texto", "sistema"},
    "mensagens.usuario": {"texto"},
    "mensagens.assistente": {"texto"},
    "mensagens.assistente_pedindo_fonte": {"resposta"},
    "mensagens.resultado_da_fonte": {"id", "nome", "resultado"},
    "mensagens.resultados_juntos": {"itens"},
    "ferramenta": {"nome", "descricao", "esquema"},
}

_CHAVES = {
    "": {"pedido", "mensagens", "ferramenta", "resposta", "modelos"},
    "pedido": {"caminho", "cabecalhos", "corpo", "sem_ferramentas_agora", "saida_json", "no_modo_estrito"},
    "pedido.no_modo_estrito": {"tirar_do_corpo", "tirar_dos_cabecalhos"},
    "modelos": {"caminho", "lista", "id", "nome", "proxima"},
    "modelos.proxima": {"tem_mais", "cursor", "parametro"},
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
        "uso",
    },
    "resposta.troca_de_modelo": {"lista", "marcador", "nao_reenviar_antes"},
    "resposta.uso": {
        "entrada", "saida", "cache_lido", "cache_gravado", "raciocinio", "cache_na_entrada", "raciocinio_na_saida",
    },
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
    """O caminho do pedido (ou de algum passo da sessão) leva a {chave}."""

    if e_sessao(molde):
        passos = (molde.get("sessao") or {}).get("passos") or {}
        return any(
            isinstance(passo, dict) and isinstance(passo.get("caminho"), str) and "{chave}" in passo["caminho"]
            for passo in passos.values()
        )
    caminho = (molde.get("pedido") or {}).get("caminho")
    return isinstance(caminho, str) and "{chave}" in caminho


def e_sessao(molde) -> bool:
    """Molde de sessão (passos e eventos) em vez de um pedido só."""

    return isinstance(molde, dict) and "sessao" in molde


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


def _conferir_cabecalhos(cabecalhos, lugar: str = "pedido.cabecalhos") -> None:
    if not isinstance(cabecalhos, dict):
        raise MoldeInvalido(f"{lugar} precisa ser um objeto.")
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
    for lugar in ("pedido.sem_ferramentas_agora", "resposta", "modelos"):
        if any("{{" in t for t in _textos(_ler_lugar(molde, lugar))):
            raise MoldeInvalido(f"{lugar} não aceita variáveis.")
    # A chave só pode ir em cabeçalhos.
    for lugar in (
        "pedido.corpo", "pedido.sem_ferramentas_agora", "pedido.saida_json", "mensagens", "ferramenta", "resposta",
    ):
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
    _conferir_uso(resposta.get("uso"))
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


def _conferir_estrito(secao) -> None:
    """Seção opcional pedido.no_modo_estrito: campos do corpo e cabeçalhos
    que ligam a troca de modelo do lado do provedor e saem no modo estrito."""

    if secao is None:
        return
    if not isinstance(secao, dict):
        raise MoldeInvalido("pedido.no_modo_estrito precisa ser um objeto.")
    _conferir_chaves(secao, "pedido.no_modo_estrito")
    for campo in ("tirar_do_corpo", "tirar_dos_cabecalhos"):
        valor = secao.get(campo, [])
        if not isinstance(valor, list) or not all(isinstance(v, str) and v.strip() for v in valor):
            raise MoldeInvalido(f"pedido.no_modo_estrito.{campo} precisa ser uma lista de textos.")


def _conferir_uso(uso) -> None:
    """Seção opcional resposta.uso: onde ler os tokens de cada resposta."""

    if uso is None:
        return
    if not isinstance(uso, dict):
        raise MoldeInvalido("resposta.uso precisa ser um objeto.")
    _conferir_chaves(uso, "resposta.uso")
    for campo in ("entrada", "saida", "cache_lido", "cache_gravado", "raciocinio"):
        if campo in uso:
            try:
                analisar_caminho(uso[campo])
            except (ValueError, TypeError):
                raise MoldeInvalido(f"resposta.uso.{campo} tem um caminho inválido.") from None
    for campo in ("cache_na_entrada", "raciocinio_na_saida"):
        if campo in uso and not isinstance(uso[campo], bool):
            raise MoldeInvalido(f"resposta.uso.{campo} precisa ser verdadeiro ou falso.")


_NOME_DO_PARAMETRO = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]{0,40}$")


def _conferir_modelos(modelos, chave_no_endereco: bool) -> None:
    """Seção opcional "modelos": de onde "Buscar modelos" lê a lista."""

    if not isinstance(modelos, dict):
        raise MoldeInvalido("modelos precisa ser um objeto.")
    _conferir_chaves(modelos, "modelos")
    try:
        _conferir_caminho_do_pedido(modelos.get("caminho"), chave_no_endereco)
    except MoldeInvalido as erro:
        raise MoldeInvalido(str(erro).replace("pedido.caminho", "modelos.caminho")) from None
    for campo in ("lista", "id", "nome"):
        if campo == "nome" and campo not in modelos:
            continue
        try:
            analisar_caminho(modelos.get(campo))
        except ValueError:
            raise MoldeInvalido(f"modelos.{campo} tem um caminho inválido.") from None
    proxima = modelos.get("proxima")
    if proxima is None:
        return
    if not isinstance(proxima, dict):
        raise MoldeInvalido("modelos.proxima precisa ser um objeto.")
    _conferir_chaves(proxima, "modelos.proxima")
    for campo in ("tem_mais", "cursor"):
        try:
            analisar_caminho(proxima.get(campo))
        except ValueError:
            raise MoldeInvalido(f"modelos.proxima.{campo} tem um caminho inválido.") from None
    if not isinstance(proxima.get("parametro"), str) or not _NOME_DO_PARAMETRO.match(proxima["parametro"]):
        raise MoldeInvalido("modelos.proxima.parametro precisa ser um nome simples (ex.: after_id).")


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
    if e_sessao(molde):
        _validar_sessao(molde, chave_no_endereco)
        return molde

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
    _conferir_estrito(pedido.get("no_modo_estrito"))
    if "saida_json" in pedido and not isinstance(pedido["saida_json"], dict):
        raise MoldeInvalido("pedido.saida_json precisa ser um objeto.")
    if "modelos" in molde:
        _conferir_modelos(molde["modelos"], chave_no_endereco)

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


def preencher(valor, variaveis: dict, resposta=None, *, espalhar: bool = False):
    """
    Troca as variáveis {{...}} pelos valores. Uma variável com valor
    vazio faz o campo sumir; valores escritos no molde ficam como estão.

    espalhar (só nos moldes de sessão): uma variável que é item de uma
    lista e vale uma lista entra item a item, ao lado dos itens fixos.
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
            saida = []
            for sub in item:
                novo = trocar(sub)
                if novo is _SUMIR:
                    continue
                if espalhar and isinstance(novo, list) and isinstance(sub, str) and _VARIAVEL.match(sub):
                    saida.extend(novo)
                else:
                    saida.append(novo)
            return saida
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


# ============================================================
# MOLDE DE SESSÃO
# ============================================================
#
# "sessao" no lugar de "pedido/mensagens/resposta":
#
#   cabecalhos  -> como em pedido.cabecalhos ({chave} só aqui ou no ?);
#   passos      -> os pedidos HTTP, com o nome que a pessoa quiser. Cada
#                  um tem metodo, caminho, corpo, guardar, formato (json |
#                  eventos) e ouvindo (o passo de eventos que precisa
#                  estar aberto antes de este mandar);
#   momentos    -> quais passos rodam, em ordem, em cada hora do chat:
#                  abrir, pergunta, ouvir, aprovar, negar,
#                  resultado_da_fonte e encerrar. Os momentos são do chat,
#                  os passos são livres. aprovar e negar também aceitam
#                  {conforme, casos, outros}, para escolher pelo valor de
#                  um nome de eventos.aprovacao.guardar. Sem momentos,
#                  vale o passo com o mesmo nome (pergunta: "enviar");
#   eventos     -> onde ler o tipo de cada evento e o que cada tipo é.
#                  "se" confere outros campos (null = não veio). Em
#                  aprovacao, "buscar" faz um passo e lê o pedido na
#                  resposta dele, e "lista" diz onde estão os pedidos;
#   aprovacao_expira_minutos -> quanto tempo um pedido de aprovação
#                  espera a pessoa (depois disso o Lion cancela).
#
# Um valor guardado entra no caminho só como um trecho inteiro
# ("/sessions/{{sessao}}/events") e sempre codificado.

METODOS_DA_SESSAO = ("GET", "POST", "PUT", "PATCH", "DELETE")
# Momento do chat -> passo que vale quando o molde não diz outro.
MOMENTOS_DA_SESSAO = {
    "abrir": "abrir",
    "pergunta": "enviar",
    "ouvir": "ouvir",
    "aprovar": "aprovar",
    "negar": "negar",
    "resultado_da_fonte": "resultado_da_fonte",
    "encerrar": "encerrar",
}
# Momentos que mandam algo e depois esperam eventos.
MOMENTOS_QUE_ESPERAM = ("pergunta", "aprovar", "negar", "resultado_da_fonte")
MAX_PASSOS = 30
MAX_PASSOS_POR_MOMENTO = 10
MAX_CASOS = 20
PRAZO_DA_APROVACAO_PADRAO = 10
PRAZO_DA_APROVACAO_MAXIMO = 24 * 60

_VARIAVEIS_DO_MOMENTO = {
    "abrir": {"modelo", "sistema", "ferramentas", "texto"},
    "pergunta": {"modelo", "sistema", "ferramentas", "texto"},
    "ouvir": set(),
    "aprovar": {"pedido"},
    "negar": {"pedido"},
    "resultado_da_fonte": {"id", "nome", "resultado"},
    "encerrar": set(),
}
_RESERVADAS = {"modelo", "sistema", "ferramentas", "texto", "pedido", "id", "nome", "resultado", "chave", "resposta"}
_NOME_DO_PASSO = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_NOME_GUARDADO = re.compile(r"^[a-z_]{1,40}$")
_TRECHO_VARIAVEL = re.compile(r"^\{\{([a-z_]{1,40})\}\}$")

_CHAVES_SESSAO = {
    "": {"sessao", "ferramenta"},
    "sessao": {"cabecalhos", "passos", "momentos", "eventos", "aprovacao_expira_minutos"},
    "passo": {"metodo", "caminho", "corpo", "guardar", "formato", "ouvindo"},
    "momento": {"conforme", "casos", "outros"},
    "eventos": {
        "tipo", "id", "texto", "texto_completo", "imagem", "aprovacao", "fonte", "fim", "erro", "erro_mensagem", "guardar",
        "uso",
    },
    "eventos.fim": {"tipos", "se"},
    "eventos.erro": {"tipos", "se"},
    "eventos.texto": {"tipos", "se", "caminho"},
    "eventos.texto_completo": {"tipos", "se", "caminho"},
    "eventos.imagem": {"tipos", "se", "caminho"},
    "eventos.aprovacao": {"tipos", "se", "buscar", "lista", "id", "descricao", "imagem", "guardar"},
    "eventos.fonte": {"tipos", "se", "id", "nome", "argumentos"},
    # Tokens de um evento (os mesmos campos de resposta.uso) e, se o
    # provedor disser, o modelo que respondeu.
    "eventos.uso": {
        "tipos", "se", "entrada", "saida", "cache_lido", "cache_gravado", "raciocinio",
        "cache_na_entrada", "raciocinio_na_saida", "modelo",
    },
}


def _chaves_sessao(objeto: dict, grupo: str, lugar: str) -> None:
    for chave in objeto:
        if chave not in _CHAVES_SESSAO[grupo]:
            onde = f"{lugar}.{chave}" if lugar else chave
            raise MoldeInvalido(f"O campo {onde} não existe no molde.")


def _caminho_de_leitura(valor, lugar: str) -> None:
    try:
        analisar_caminho(valor)
    except ValueError:
        raise MoldeInvalido(f"{lugar} tem um caminho inválido.") from None


def _lista_de_textos(valor, lugar: str, *, obrigatoria: bool = False) -> None:
    if not isinstance(valor, list) or not all(isinstance(v, str) and v and len(v) <= 120 for v in valor):
        raise MoldeInvalido(f"{lugar} precisa ser uma lista de textos.")
    if obrigatoria and not valor:
        raise MoldeInvalido(f"{lugar} precisa ter ao menos um tipo.")


def _guardar(valor, lugar: str) -> set[str]:
    if not isinstance(valor, dict):
        raise MoldeInvalido(f"{lugar} precisa ser um objeto (nome: caminho).")
    for nome, caminho in valor.items():
        if not _NOME_GUARDADO.match(nome) or nome in _RESERVADAS:
            raise MoldeInvalido(f"{lugar} tem um nome inválido ou reservado: {nome[:40]}.")
        _caminho_de_leitura(caminho, f"{lugar}.{nome}")
    return set(valor)


def _conferir_caminho_do_passo(caminho, lugar: str, guardados: set[str], chave_liberada: bool) -> None:
    if not isinstance(caminho, str) or len(caminho) > MAX_CAMINHO_PEDIDO:
        raise MoldeInvalido(f"{lugar} precisa ser um texto de até 500 caracteres.")
    trecho, _, consulta = caminho.partition("?")
    if not trecho.startswith("/") or trecho.startswith("//") or ".." in trecho:
        raise MoldeInvalido(f"{lugar} precisa começar com / e não pode ter .. nem //.")
    for parte in trecho.split("/")[1:]:
        achado = _TRECHO_VARIAVEL.match(parte)
        if achado:
            if achado.group(1) not in guardados:
                raise MoldeInvalido(f"{lugar} usa {{{{{achado.group(1)}}}}}, que nenhum passo guarda.")
            continue
        if parte == "." or any(c.isspace() or c in "#\\{}" for c in parte):
            raise MoldeInvalido(
                f"{lugar}: antes do ?, cada trecho é fixo ou uma variável guardada inteira, como /{{{{sessao}}}}/."
            )
    if not consulta:
        return
    for par in consulta.split("&"):
        nome, igual, valor = par.partition("=")
        if not nome or not igual or any(c.isspace() or c in "#\\{}?" for c in nome):
            raise MoldeInvalido(f"{lugar}: depois do ? use nome=valor.")
        if valor == "{chave}":
            if not chave_liberada:
                raise MoldeInvalido(f"{lugar} usa {{chave}}, mas a chave no endereço está desligada neste provedor.")
            continue
        achado = _TRECHO_VARIAVEL.match(valor)
        if achado:
            if achado.group(1) not in guardados:
                raise MoldeInvalido(f"{lugar} usa {{{{{achado.group(1)}}}}}, que nenhum passo guarda.")
            continue
        if any(c.isspace() or c in "#\\{}?" for c in valor):
            raise MoldeInvalido(f"{lugar}: depois do ? cada valor é fixo, {{chave}} ou uma variável guardada.")


def _caminhos_de_leitura(valor, lugar: str) -> None:
    """Um caminho ou uma lista curta deles."""

    if isinstance(valor, list):
        if not 1 <= len(valor) <= 10:
            raise MoldeInvalido(f"{lugar} precisa ter de 1 a 10 caminhos.")
        for caminho in valor:
            _caminho_de_leitura(caminho, lugar)
        return
    _caminho_de_leitura(valor, lugar)


def _conferir_se(valor, lugar: str) -> None:
    if not isinstance(valor, dict):
        raise MoldeInvalido(f"{lugar} precisa ser um objeto (caminho: valor).")
    for caminho, esperado in valor.items():
        _caminho_de_leitura(caminho, lugar)
        if esperado is not None and not isinstance(esperado, (str, int, float, bool)):
            raise MoldeInvalido(f"{lugar} só compara com texto, número, true, false ou null.")


def _conferir_tipos(valor, lugar: str, *, obrigatoria: bool) -> None:
    """fim e erro: uma lista de tipos, ou {tipos, se}."""

    if isinstance(valor, dict):
        _chaves_sessao(valor, lugar.removeprefix("sessao."), lugar)
        _lista_de_textos(valor.get("tipos"), f"{lugar}.tipos", obrigatoria=obrigatoria)
        _conferir_se(valor.get("se", {}), f"{lugar}.se")
        return
    _lista_de_textos(valor, lugar, obrigatoria=obrigatoria)


def _conferir_eventos(eventos) -> set[str]:
    if not isinstance(eventos, dict):
        raise MoldeInvalido("Falta o campo sessao.eventos no molde.")
    _chaves_sessao(eventos, "eventos", "sessao.eventos")
    _caminho_de_leitura(eventos.get("tipo"), "sessao.eventos.tipo")
    if "id" in eventos:
        _caminho_de_leitura(eventos["id"], "sessao.eventos.id")
    _conferir_tipos(eventos.get("fim"), "sessao.eventos.fim", obrigatoria=True)
    _conferir_tipos(eventos.get("erro", []), "sessao.eventos.erro", obrigatoria=False)
    if "erro_mensagem" in eventos:
        _caminhos_de_leitura(eventos["erro_mensagem"], "sessao.eventos.erro_mensagem")
    campos = {
        "texto": ("caminho",), "texto_completo": ("caminho",), "imagem": ("caminho",),
        "aprovacao": ("id",), "fonte": ("id", "nome", "argumentos"),
    }
    if "uso" in eventos:
        _conferir_uso_da_sessao(eventos["uso"])
    for grupo, obrigatorios in campos.items():
        if grupo not in eventos:
            continue
        lugar = f"sessao.eventos.{grupo}"
        valor = eventos[grupo]
        if not isinstance(valor, dict):
            raise MoldeInvalido(f"{lugar} precisa ser um objeto.")
        _chaves_sessao(valor, f"eventos.{grupo}", lugar)
        _lista_de_textos(valor.get("tipos"), f"{lugar}.tipos", obrigatoria=True)
        for campo, lido in valor.items():
            if campo in ("tipos", "buscar"):
                continue
            if campo == "se":
                _conferir_se(lido, f"{lugar}.se")
            elif campo == "guardar":
                _guardar(lido, f"{lugar}.guardar")
            elif campo == "descricao":
                _caminhos_de_leitura(lido, f"{lugar}.descricao")
            else:
                _caminho_de_leitura(lido, f"{lugar}.{campo}")
        for campo in obrigatorios:
            if campo not in valor:
                raise MoldeInvalido(f"Falta o campo {lugar}.{campo} no molde.")
    return _guardar(eventos["guardar"], "sessao.eventos.guardar") if "guardar" in eventos else set()


def _conferir_uso_da_sessao(uso) -> None:
    lugar = "sessao.eventos.uso"
    if not isinstance(uso, dict):
        raise MoldeInvalido(f"{lugar} precisa ser um objeto.")
    _chaves_sessao(uso, "eventos.uso", lugar)
    _lista_de_textos(uso.get("tipos"), f"{lugar}.tipos", obrigatoria=True)
    _conferir_se(uso.get("se", {}), f"{lugar}.se")
    for campo, valor in uso.items():
        if campo in ("tipos", "se"):
            continue
        onde = f"{lugar}.{campo}"
        if campo in ("cache_na_entrada", "raciocinio_na_saida"):
            if not isinstance(valor, bool):
                raise MoldeInvalido(f"{onde} precisa ser verdadeiro ou falso.")
            continue
        _caminho_de_leitura(valor, onde)


def momentos_da_sessao(sessao: dict) -> dict:
    """Os momentos do molde, já com o que vale quando ele não diz."""

    saida = dict(sessao.get("momentos") or {})
    for momento, passo in MOMENTOS_DA_SESSAO.items():
        if momento not in saida and passo in sessao["passos"]:
            saida[momento] = [passo]
    return saida


def passos_do_momento(sessao: dict, momento: str, extras: dict | None = None) -> list[str]:
    """Os passos do momento, em ordem. Vazio: o molde não diz o que fazer."""

    valor = momentos_da_sessao(sessao).get(momento, [])
    if isinstance(valor, dict):
        caso = (extras or {}).get(valor["conforme"])
        return valor["casos"].get(caso, valor.get("outros", []))
    return valor


def variaveis_do_corpo(passo: dict) -> set:
    return set(_variaveis(passo.get("corpo")))


def _listas_do_momento(valor) -> list[list[str]]:
    if isinstance(valor, dict):
        return [*valor["casos"].values(), *([valor["outros"]] if "outros" in valor else [])]
    return [valor]


def _conferir_lista_de_passos(valor, lugar: str, passos: dict) -> None:
    if not isinstance(valor, list) or not valor:
        raise MoldeInvalido(f"{lugar} precisa ser uma lista com o nome de ao menos um passo.")
    if len(valor) > MAX_PASSOS_POR_MOMENTO:
        raise MoldeInvalido(f"{lugar} aceita até {MAX_PASSOS_POR_MOMENTO} passos.")
    for nome in valor:
        if not isinstance(nome, str) or nome not in passos:
            raise MoldeInvalido(f"{lugar} usa o passo {str(nome)[:40]}, que não existe em sessao.passos.")


def _conferir_momentos(sessao: dict, passos: dict, extras: set[str]) -> dict:
    momentos = sessao.get("momentos", {})
    if not isinstance(momentos, dict):
        raise MoldeInvalido("sessao.momentos precisa ser um objeto.")
    for momento, valor in momentos.items():
        lugar = f"sessao.momentos.{momento}"
        if momento not in MOMENTOS_DA_SESSAO:
            raise MoldeInvalido(
                f"O campo {lugar} não existe no molde. Os momentos são: {', '.join(MOMENTOS_DA_SESSAO)}."
            )
        if not isinstance(valor, dict):
            _conferir_lista_de_passos(valor, lugar, passos)
            continue
        if momento not in ("aprovar", "negar"):
            raise MoldeInvalido(f"{lugar} precisa ser uma lista de passos.")
        _chaves_sessao(valor, "momento", lugar)
        conforme = valor.get("conforme")
        if not isinstance(conforme, str) or conforme not in extras:
            raise MoldeInvalido(
                f"{lugar}.conforme usa {str(conforme)[:40]}, que não está em sessao.eventos.aprovacao.guardar."
            )
        casos = valor.get("casos")
        if not isinstance(casos, dict) or not 1 <= len(casos) <= MAX_CASOS:
            raise MoldeInvalido(f"{lugar}.casos precisa ter de 1 a {MAX_CASOS} casos (valor: lista de passos).")
        for caso, lista in casos.items():
            _conferir_lista_de_passos(lista, f"{lugar}.casos.{caso[:40]}", passos)
        if "outros" in valor:
            _conferir_lista_de_passos(valor["outros"], f"{lugar}.outros", passos)
        elif momento == "negar":
            # Sempre precisa dar para negar, qualquer que seja o pedido.
            raise MoldeInvalido(f"Falta o campo {lugar}.outros no molde.")
    return momentos_da_sessao(sessao)


def _validar_sessao(molde: dict, chave_liberada: bool) -> None:
    _chaves_sessao(molde, "", "")
    sessao = molde["sessao"]
    if not isinstance(sessao, dict):
        raise MoldeInvalido("sessao precisa ser um objeto.")
    _chaves_sessao(sessao, "sessao", "sessao")
    _conferir_cabecalhos(sessao.get("cabecalhos", {}), "sessao.cabecalhos")

    prazo = sessao.get("aprovacao_expira_minutos", PRAZO_DA_APROVACAO_PADRAO)
    if isinstance(prazo, bool) or not isinstance(prazo, int) or not 1 <= prazo <= PRAZO_DA_APROVACAO_MAXIMO:
        raise MoldeInvalido("sessao.aprovacao_expira_minutos precisa ser um número de 1 a 1440.")

    guardados = _conferir_eventos(sessao.get("eventos"))
    eventos = sessao["eventos"]
    aprovacao = eventos.get("aprovacao") or {}
    extras = set(aprovacao.get("guardar") or {})
    passos = sessao.get("passos")
    if not isinstance(passos, dict):
        raise MoldeInvalido("Falta o campo sessao.passos no molde.")
    if len(passos) > MAX_PASSOS:
        raise MoldeInvalido(f"sessao.passos aceita até {MAX_PASSOS} passos.")
    for nome in passos:
        if not _NOME_DO_PASSO.match(nome):
            raise MoldeInvalido(
                f"O nome do passo {nome[:40]} é inválido: use até 40 letras sem acento, números, _ ou -."
            )

    # Primeiro os nomes guardados, para conferir os caminhos depois.
    for nome, passo in passos.items():
        if not isinstance(passo, dict):
            raise MoldeInvalido(f"sessao.passos.{nome} precisa ser um objeto.")
        _chaves_sessao(passo, "passo", f"sessao.passos.{nome}")
        if "guardar" in passo:
            guardados |= _guardar(passo["guardar"], f"sessao.passos.{nome}.guardar")
    repetidos = sorted(extras & guardados)
    if repetidos:
        raise MoldeInvalido(
            f"sessao.eventos.aprovacao.guardar repete o nome {repetidos[0]}, já guardado por um passo ou evento."
        )

    momentos = _conferir_momentos(sessao, passos, extras)
    if "pergunta" not in momentos:
        raise MoldeInvalido("Falta sessao.momentos.pergunta (ou o passo sessao.passos.enviar) no molde.")
    usos: dict[str, set[str]] = {nome: set() for nome in passos}
    for momento, valor in momentos.items():
        for lista in _listas_do_momento(valor):
            for nome in lista:
                usos[nome].add(momento)

    for nome, passo in passos.items():
        lugar = f"sessao.passos.{nome}"
        metodo = passo.get("metodo")
        if metodo not in METODOS_DA_SESSAO:
            raise MoldeInvalido(f"{lugar}.metodo precisa ser um de: {', '.join(METODOS_DA_SESSAO)}.")
        _conferir_caminho_do_passo(passo.get("caminho"), f"{lugar}.caminho", guardados, chave_liberada)
        formato = passo.get("formato", "json")
        if formato not in ("json", "eventos"):
            raise MoldeInvalido(f"{lugar}.formato precisa ser json ou eventos.")
        if "ouvindo" in passo:
            alvo = passos.get(passo["ouvindo"]) if isinstance(passo["ouvindo"], str) else None
            if alvo is None:
                raise MoldeInvalido(
                    f"{lugar}.ouvindo usa o passo {str(passo['ouvindo'])[:40]}, que não existe em sessao.passos."
                )
            if formato != "json" or alvo.get("formato", "json") != "eventos" or "ouvindo" in alvo:
                raise MoldeInvalido(
                    f"{lugar}.ouvindo precisa apontar para um passo com formato eventos, e o próprio passo fica com json."
                )
        fechado = sorted(usos[nome] & {"abrir", "encerrar"})
        if fechado and (formato == "eventos" or "ouvindo" in passo):
            raise MoldeInvalido(f"{lugar} roda em {fechado[0]}, então não pode ter formato eventos nem ouvindo.")
        if "corpo" in passo:
            if metodo == "GET" or not isinstance(passo["corpo"], dict):
                raise MoldeInvalido(f"{lugar}.corpo precisa ser um objeto (e o método não pode ser GET).")
            permitidas = guardados.union(*(_VARIAVEIS_DO_MOMENTO[m] for m in usos[nome] or MOMENTOS_DA_SESSAO))
            if not usos[nome] or usos[nome] & {"aprovar", "negar"}:
                permitidas |= extras
            for variavel, argumento in _variaveis(passo["corpo"]):
                if variavel not in permitidas or argumento is not None:
                    raise MoldeInvalido(f"A variável {{{{{variavel}}}}} não é aceita em {lugar}.corpo.")
    fora_do_lugar = [eventos] + [[passo.get("corpo"), passo.get("guardar")] for passo in passos.values()]
    if any("{chave}" in t for t in _textos(fora_do_lugar)):
        raise MoldeInvalido(
            "A variável {chave} só pode ser usada em sessao.cabecalhos ou depois do ? de um caminho."
        )
    if any("{{" in t for t in _textos(eventos)):
        raise MoldeInvalido("sessao.eventos não aceita variáveis.")

    def ouve(lista: list[str]) -> bool:
        return any(passos[n].get("formato", "json") == "eventos" or "ouvindo" in passos[n] for n in lista)

    if "ouvir" in momentos:
        if not ouve(momentos["ouvir"]):
            raise MoldeInvalido("O momento ouvir precisa de um passo com formato eventos.")
    else:
        for momento in MOMENTOS_QUE_ESPERAM:
            if not all(ouve(lista) for lista in _listas_do_momento(momentos.get(momento, {"casos": {}}))):
                raise MoldeInvalido(
                    f"Falta sessao.momentos.ouvir (ou o passo sessao.passos.ouvir): o momento {momento} não lê eventos."
                )
    if aprovacao:
        if "buscar" in aprovacao:
            busca = passos.get(aprovacao["buscar"]) if isinstance(aprovacao["buscar"], str) else None
            if busca is None or busca.get("formato", "json") != "json" or "ouvindo" in busca:
                raise MoldeInvalido(
                    f"sessao.eventos.aprovacao.buscar usa {str(aprovacao['buscar'])[:40]}, que precisa ser um passo "
                    "de formato json, sem ouvindo."
                )
        for momento in ("aprovar", "negar"):
            if momento not in momentos:
                raise MoldeInvalido(
                    f"Com sessao.eventos.aprovacao, falta sessao.momentos.{momento} (ou o passo sessao.passos.{momento})."
                )
    elif "aprovar" in momentos or "negar" in momentos:
        raise MoldeInvalido("Os momentos aprovar e negar precisam de sessao.eventos.aprovacao.")

    # Fontes: ou tudo, ou nada.
    com_ferramentas = any(
        ("ferramentas", None) in _variaveis(passo.get("corpo"))
        for nome, passo in passos.items()
        if usos[nome] & {"abrir", "pergunta"}
    )
    presentes = {
        "ferramenta": "ferramenta" in molde,
        "sessao.eventos.fonte": "fonte" in eventos,
        "sessao.momentos.resultado_da_fonte": "resultado_da_fonte" in momentos,
        "{{ferramentas}} em um passo de abrir ou pergunta": com_ferramentas,
    }
    if any(presentes.values()) and not all(presentes.values()):
        faltando = [nome for nome, ok in presentes.items() if not ok]
        raise MoldeInvalido(
            "Para usar Fontes, o molde precisa de todos estes campos (ou de nenhum): " + ", ".join(faltando) + "."
        )
    if "ferramenta" in molde:
        for variavel, argumento in _variaveis(molde["ferramenta"]):
            if variavel not in _VARIAVEIS_POR_LUGAR["ferramenta"] or argumento is not None:
                raise MoldeInvalido(f"A variável {{{{{variavel}}}}} não é aceita em ferramenta.")
        if any("{chave}" in t for t in _textos(molde["ferramenta"])):
            raise MoldeInvalido("A variável {chave} só pode ser usada em sessao.cabecalhos ou depois do ? de um caminho.")


def prazo_da_aprovacao_minutos(molde: dict) -> int:
    return int((molde.get("sessao") or {}).get("aprovacao_expira_minutos", PRAZO_DA_APROVACAO_PADRAO))
