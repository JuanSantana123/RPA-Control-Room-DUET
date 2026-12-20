"""
Servidores MCP de fora usados pelos agentes (E4).

O dev cadastra o servidor (local por comando ou remoto por URL), testa
numa máquina de IA, escolhe o que cada ferramenta pode fazer e liga as
ferramentas aos agentes. Quem pergunta pode conectar a própria conta
(login por pessoa, OAuth com PKCE); o token fica cifrado no Lion, só
daquela pessoa naquele servidor.

Toda conversa com o servidor sai pela ponte (mcp_bridge) numa máquina
com o Cheetah. Nenhum segredo volta para a tela.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit

from sqlalchemy.orm import Session

from baboon import ai_access, ai_provider, mcp_bridge, source_remote, sources
from baboon import assistants_service as service
from baboon.provider_session import imagem_segura
from core.event_logger import log_event
from models import (
    BaboonAssistant,
    BaboonAssistantMcpServer,
    BaboonMcpOauthState,
    BaboonMcpServer,
    BaboonMcpServerDevice,
    BaboonMcpUserToken,
    User,
    VaultCredential,
    VaultField,
)
from models.assistants import MCP_AUTH_MODES, MCP_TOOL_POLICIES, MCP_TRANSPORTS

AssistantServiceError = service.AssistantServiceError

_COMPONENT = "baboon"
VERSOES_MCP = ("2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26")
CHAVES_DE_AUTH = frozenset(
    {
        "header",
        "prefix",
        "token_field",
        "client_secret_field",
        "authorization_endpoint",
        "token_endpoint",
        "client_id",
        "scopes",
        "resource",
        "redirect_uri",
    }
)
# Ferramenta nova ou sem escolha: pede aprovação.
POLITICA_PADRAO = "act"
# Da mais restrita para a mais livre.
_ORDEM_DAS_POLITICAS = {"off": 0, "act": 1, "read": 2}
# Margem para a máquina subir a ponte e responder além do tempo do servidor.
MARGEM_SEGUNDOS = 15
MAX_ICONE_BYTES = 128 * 1024  # igual ao da ponte (mcp_bridge_fonte.MAX_ICONE_BYTES)
VALIDADE_DO_LOGIN = timedelta(minutes=10)
_NOME_SEGURO = re.compile(r"[^A-Za-z0-9_-]")
_NOME_DE_VARIAVEL = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_NOME_DE_CABECALHO = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,128}$")

MENSAGENS = {
    "precisa_login": "O servidor pediu login. Confira a forma de login ou conecte a conta em Contas conectadas.",
    "token_recusado": "O servidor recusou o login. Confira a credencial ou conecte a conta de novo.",
    "tempo_esgotado": "O servidor MCP não respondeu dentro do tempo limite.",
    "sem_conexao": "Não consegui conectar ao servidor MCP a partir da máquina de IA.",
    "resposta_invalida": "O servidor MCP respondeu num formato inesperado.",
    "servidor_caiu": "O servidor MCP local fechou antes de responder.",
    "descoberta_falhou": "Não encontrei os dados de login deste servidor.",
    "url_invalida": "Endereço inválido.",
    "auth_invalida": "A configuração de login está incompleta.",
    "acao_incerta": "A conexão caiu durante uma ação: não sei se ela foi feita. Confira antes de tentar de novo.",
    "erro_interno": "A ponte MCP falhou na máquina de IA.",
    "credencial": "Não consegui abrir a credencial do Vault.",
}


def _mensagem(codigo: str | None, mensagem: str | None = None) -> str:
    if codigo in MENSAGENS:
        return MENSAGENS[codigo]
    if codigo in service.SOURCE_ERROR_MESSAGES:
        return service._mensagem_fonte(codigo)  # noqa: SLF001
    return (mensagem or "O servidor MCP falhou.").strip()[:300]


# ---------------------------------------------------------------- nomes


def nome_da_ferramenta(server_id: int, tool: str) -> str:
    """Nome que a IA vê: só [A-Za-z0-9_-], até 64, único por servidor e ferramenta."""

    saneado = _NOME_SEGURO.sub("_", str(tool))
    nome = f"mcp_{int(server_id)}_{saneado}"
    if saneado != tool or len(nome) > 64:
        resumo = hashlib.sha256(str(tool).encode("utf-8")).hexdigest()[:8]
        nome = f"{nome[:55]}_{resumo}"
    return nome


# ---------------------------------------------------------------- validação


def _url_http(valor, campo: str, *, obrigatoria: bool = True) -> str | None:
    texto = str(valor or "").strip()
    if not texto:
        if obrigatoria:
            raise AssistantServiceError(422, f"Informe {campo}.")
        return None
    partes = urlsplit(texto)
    if partes.scheme not in ("http", "https") or not partes.netloc or len(texto) > 500:
        raise AssistantServiceError(422, f"{campo[0].upper()}{campo[1:]} precisa ser um endereço http ou https.")
    return texto


def _lista_de_textos(valor, campo: str, maximo: int = 100) -> list[str]:
    if valor is None:
        return []
    if not isinstance(valor, list) or len(valor) > maximo:
        raise AssistantServiceError(422, f"{campo}: use uma lista com até {maximo} itens.")
    itens = []
    for item in valor:
        if not isinstance(item, str) or len(item) > 1000:
            raise AssistantServiceError(422, f"{campo}: cada item precisa ser um texto de até 1000 caracteres.")
        itens.append(item)
    return itens


def _mapa_de_textos(valor, campo: str, padrao_chave: re.Pattern) -> dict[str, str]:
    if valor is None:
        return {}
    if not isinstance(valor, dict) or len(valor) > 100:
        raise AssistantServiceError(422, f"{campo}: use até 100 pares nome e valor.")
    saida = {}
    for chave, item in valor.items():
        if not isinstance(chave, str) or not padrao_chave.match(chave):
            raise AssistantServiceError(422, f"{campo}: nome inválido ({str(chave)[:40]}).")
        if not isinstance(item, str) or len(item) > 2000:
            raise AssistantServiceError(422, f"{campo}: o valor de {chave} precisa ser um texto de até 2000 caracteres.")
        saida[chave] = item
    return saida


def _campos_da_credencial(db: Session, credential_id: int) -> set[str]:
    return {nome for (nome,) in db.query(VaultField.name).filter(VaultField.credential_id == credential_id)}


def _auth_valida(db: Session, transport: str, modo: str, auth, credential_id: int | None, secret_env) -> dict:
    if auth is None:
        auth = {}
    if not isinstance(auth, dict):
        raise AssistantServiceError(422, "Login: configuração inválida.")
    desconhecidas = sorted(set(auth) - CHAVES_DE_AUTH)
    if desconhecidas:
        raise AssistantServiceError(422, f"Login: campo desconhecido ({', '.join(desconhecidas)[:80]}).")
    limpo: dict = {}
    for chave in ("header", "prefix", "token_field", "client_secret_field", "client_id", "resource"):
        if chave in auth and auth[chave] is not None:
            if not isinstance(auth[chave], str) or len(auth[chave]) > 500:
                raise AssistantServiceError(422, f"Login: {chave} precisa ser um texto de até 500 caracteres.")
            limpo[chave] = auth[chave]
    if "header" in limpo and limpo["header"] and not _NOME_DE_CABECALHO.match(limpo["header"]):
        raise AssistantServiceError(422, "Login: nome de cabeçalho inválido.")
    for chave in ("authorization_endpoint", "token_endpoint", "redirect_uri"):
        if auth.get(chave):
            limpo[chave] = _url_http(auth[chave], f"o endereço {chave}")
    if auth.get("scopes") is not None:
        limpo["scopes"] = _lista_de_textos(auth["scopes"], "Escopos", 50)

    if transport == "stdio" and modo not in ("none", "vault"):
        raise AssistantServiceError(
            422, "Servidor local usa sem login ou credencial do Vault (variáveis de ambiente)."
        )
    campos = _campos_da_credencial(db, credential_id) if credential_id else set()

    def _campo(chave: str, rotulo: str) -> None:
        if not credential_id:
            raise AssistantServiceError(422, "Escolha a credencial do Vault.")
        nome = limpo.get(chave)
        if not nome or nome not in campos:
            raise AssistantServiceError(422, f"Escolha um campo da credencial para {rotulo}.")

    if modo == "vault":
        if not credential_id:
            raise AssistantServiceError(422, "Escolha a credencial do Vault.")
        if transport == "http":
            _campo("token_field", "o token")
        else:
            if not secret_env:
                raise AssistantServiceError(422, "Escolha as variáveis de ambiente que vêm do Vault.")
            faltando = sorted(c for c in secret_env.values() if c not in campos)
            if faltando:
                raise AssistantServiceError(422, f"A credencial não tem estes campos: {', '.join(faltando)[:120]}.")
    elif modo == "client_credentials":
        _campo("client_secret_field", "o segredo do app")
        if not limpo.get("token_endpoint") or not limpo.get("client_id"):
            raise AssistantServiceError(422, "Informe o endereço do token e o ID do app.")
    elif modo == "oauth_user":
        if not limpo.get("authorization_endpoint") or not limpo.get("token_endpoint") or not limpo.get("client_id"):
            raise AssistantServiceError(422, "Informe o endereço de login, o do token e o ID do app.")
        if credential_id and limpo.get("client_secret_field") and limpo["client_secret_field"] not in campos:
            raise AssistantServiceError(422, "A credencial não tem o campo do segredo do app.")
    return limpo


def _politicas_validas(valor, ferramentas: list[dict]) -> dict[str, str]:
    if valor is None:
        return {}
    if not isinstance(valor, dict):
        raise AssistantServiceError(422, "Políticas das ferramentas inválidas.")
    conhecidas = {t.get("name") for t in ferramentas if isinstance(t, dict)}
    saida = {}
    for nome, politica in valor.items():
        if nome not in conhecidas:
            raise AssistantServiceError(422, f"Ferramenta desconhecida: {str(nome)[:80]}. Teste o servidor antes.")
        if politica not in MCP_TOOL_POLICIES:
            raise AssistantServiceError(422, f"Escolha Desligada, Pode usar ou Pede aprovação para {str(nome)[:80]}.")
        saida[nome] = politica
    return saida


# ---------------------------------------------------------------- cadastro


def _obter_servidor(db: Session, server_id: int) -> BaboonMcpServer:
    servidor = db.get(BaboonMcpServer, server_id) if server_id else None
    if servidor is None:
        raise AssistantServiceError(404, "Servidor MCP não encontrado.")
    return servidor


def maquinas_do_servidor(db: Session, server_id: int) -> list[str]:
    return sorted(
        agent_id
        for (agent_id,) in db.query(BaboonMcpServerDevice.agent_id).filter(BaboonMcpServerDevice.server_id == server_id)
    )


def salvar_servidor(
    db: Session,
    actor: User,
    *,
    server_id: int | None = None,
    name,
    description=None,
    transport,
    command=None,
    args=None,
    env=None,
    url=None,
    headers=None,
    auth_mode="none",
    auth=None,
    vault_credential_id=None,
    secret_env=None,
    timeout_seconds=60,
    protocol_version=None,
    device_ids=None,
    tool_policies=None,
) -> BaboonMcpServer:
    """Cria ou substitui o cadastro. As ferramentas lidas no teste ficam.

    protocol_version: None mantém a versão atual; "" limpa (o Lion negocia).
    """

    anterior = _obter_servidor(db, server_id) if server_id else None
    if anterior is not None:
        service.exigir_edicao_de_ferramenta(db, actor, anterior)
        service._exigir_fora_do_ar(db, actor, "mcp_servers", "server_id", anterior.id)  # noqa: SLF001
    nome = service._nome(name)  # noqa: SLF001
    if service._nome_duplicado(db, BaboonMcpServer, nome, server_id):  # noqa: SLF001
        raise AssistantServiceError(409, "Já existe um servidor MCP com esse nome.")
    if transport not in MCP_TRANSPORTS:
        raise AssistantServiceError(422, "Escolha servidor local (comando) ou remoto (URL).")
    if auth_mode not in MCP_AUTH_MODES:
        raise AssistantServiceError(422, "Forma de login desconhecida.")
    if transport == "stdio":
        comando = str(command or "").strip()
        if not comando or len(comando) > 300:
            raise AssistantServiceError(422, "Informe o comando do servidor local (até 300 caracteres).")
        if url:
            raise AssistantServiceError(422, "Servidor local não usa URL.")
        endereco = None
    else:
        comando = None
        endereco = _url_http(url, "a URL do servidor")
    argumentos = _lista_de_textos(args, "Argumentos")
    ambiente = _mapa_de_textos(env, "Variáveis de ambiente", _NOME_DE_VARIAVEL)
    cabecalhos = _mapa_de_textos(headers, "Cabeçalhos", _NOME_DE_CABECALHO)
    credencial_id = service._validar_credencial(db, vault_credential_id)  # noqa: SLF001
    segredos = _mapa_de_textos(secret_env, "Variáveis do Vault", _NOME_DE_VARIAVEL)
    login = _auth_valida(db, transport, auth_mode, auth, credencial_id, segredos)
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 3600:
        raise AssistantServiceError(422, "O tempo limite vai de 1 a 3600 segundos.")
    versao = anterior.protocol_version if anterior is not None else None
    if protocol_version is not None:
        if protocol_version not in ("", *VERSOES_MCP):
            raise AssistantServiceError(422, "Versão do MCP desconhecida.")
        versao = protocol_version or None
    maquinas = service._maquinas_de_ia_validas(db, list(device_ids or []))  # noqa: SLF001
    ferramentas = list(anterior.tools or []) if anterior is not None else []
    politicas = _politicas_validas(tool_policies, ferramentas)

    agora = service._utcnow()  # noqa: SLF001
    if anterior is None:
        servidor = BaboonMcpServer(created_at=agora, created_by_user_id=actor.id, tools=[], tool_policies={})
        db.add(servidor)
        evento = "mcp.create"
    else:
        servidor = anterior
        evento = "mcp.update"
        if (servidor.url, servidor.command, servidor.args or []) != (endereco, comando, argumentos or []):
            servidor.icon = None  # outro servidor: o ícone volta no próximo teste
    servidor.name = nome
    servidor.description = service._texto_opcional(description, 500)  # noqa: SLF001
    servidor.transport = transport
    servidor.command = comando
    servidor.args = argumentos
    servidor.env = ambiente
    servidor.url = endereco
    servidor.headers = cabecalhos
    servidor.auth_mode = auth_mode
    servidor.auth = login
    servidor.vault_credential_id = credencial_id
    servidor.secret_env = segredos
    servidor.timeout_seconds = timeout_seconds
    servidor.protocol_version = versao
    if tool_policies is not None:
        servidor.tool_policies = politicas
    servidor.updated_at = agora
    servidor.updated_by_user_id = actor.id
    db.flush()
    db.query(BaboonMcpServerDevice).filter(BaboonMcpServerDevice.server_id == servidor.id).delete()
    for agent_id in maquinas:
        db.add(BaboonMcpServerDevice(server_id=servidor.id, agent_id=agent_id))
    service.registrar_auditoria(
        db, event=evento, outcome="changed", message="Servidor MCP salvo.", actor=actor,
        detail=f"{nome}; {transport}; login {auth_mode}",
    )
    db.commit()
    db.refresh(servidor)
    return servidor


def _em_uso(db: Session, server_id: int) -> list[dict]:
    """Agentes que usam o servidor no rascunho ou na versão no ar."""

    ids = {
        assistant_id
        for (assistant_id,) in db.query(BaboonAssistantMcpServer.assistant_id).filter(
            BaboonAssistantMcpServer.server_id == server_id
        )
    }
    for assistente, copia in service._versoes_no_ar(db):  # noqa: SLF001
        for item in (copia or {}).get("mcp_servers") or []:
            if isinstance(item, dict) and item.get("server_id") == server_id:
                ids.add(assistente.id)
    if not ids:
        return []
    linhas = db.query(BaboonAssistant).filter(BaboonAssistant.id.in_(ids)).order_by(BaboonAssistant.name).all()
    return [{"id": a.id, "name": a.name} for a in linhas]


def serializar_servidor(db: Session, servidor: BaboonMcpServer, usuario: User | None = None) -> dict:
    """O cadastro para a tela. Nunca leva valores do Vault nem tokens."""

    credencial = db.get(VaultCredential, servidor.vault_credential_id) if servidor.vault_credential_id else None
    politicas = servidor.tool_policies or {}
    ferramentas = [
        {
            "name": t.get("name"),
            "title": t.get("title"),
            "description": t.get("description") or "",
            "input_schema": t.get("input_schema"),
            "annotations": t.get("annotations") or {},
            "policy": politicas.get(t.get("name"), POLITICA_PADRAO),
        }
        for t in servidor.tools or []
        if isinstance(t, dict)
    ]
    return {
        "id": servidor.id,
        "name": servidor.name,
        "description": servidor.description,
        "transport": servidor.transport,
        "command": servidor.command,
        "args": list(servidor.args or []),
        "env": dict(servidor.env or {}),
        "url": servidor.url,
        "headers": dict(servidor.headers or {}),
        "auth_mode": servidor.auth_mode,
        "auth": dict(servidor.auth or {}),
        "vault_credential_id": servidor.vault_credential_id,
        "vault_credential_name": credencial.name if credencial else None,
        "secret_env": dict(servidor.secret_env or {}),
        "timeout_seconds": servidor.timeout_seconds,
        "protocol_version": servidor.protocol_version,
        "icon": servidor.icon,
        "device_ids": maquinas_do_servidor(db, servidor.id),
        "tools": ferramentas,
        "tools_updated_at": servidor.tools_updated_at,
        "used_by": _em_uso(db, servidor.id),
        "updated_at": servidor.updated_at,
        "can_edit": usuario is not None and ai_access.pode_editar(db, usuario, servidor),
    }


def listar_servidores(db: Session, usuario: User | None = None) -> list[dict]:
    linhas = db.query(BaboonMcpServer).order_by(BaboonMcpServer.name).all()
    return [serializar_servidor(db, s, usuario) for s in linhas]


def opcoes_de_servidores(db: Session) -> list[dict]:
    """Para escolher no agente: nome e ferramentas, sem comando, URL ou login."""

    saida = []
    for item in listar_servidores(db):
        saida.append({chave: item[chave] for chave in ("id", "name", "description", "transport", "auth_mode", "tools")})
    return saida


def excluir_servidor(db: Session, actor: User, server_id: int) -> None:
    servidor = _obter_servidor(db, server_id)
    service.exigir_edicao_de_ferramenta(db, actor, servidor)
    uso = _em_uso(db, servidor.id)
    if uso:
        nomes = ", ".join(a["name"] for a in uso)
        raise AssistantServiceError(
            409, f"Servidor em uso por: {nomes[:300]}. Tire do agente e publique de novo antes de excluir."
        )
    nome = servidor.name
    db.delete(servidor)
    service.registrar_auditoria(
        db, event="mcp.delete", outcome="changed", message="Servidor MCP excluído.", actor=actor, detail=nome,
    )
    db.commit()


# ---------------------------------------------------------------- ponte


def _config_da_ponte(servidor: BaboonMcpServer, op: str) -> dict:
    auth = dict(servidor.auth or {})
    return {
        "op": op,
        "timeout": servidor.timeout_seconds or 60,
        "transport": servidor.transport,
        "command": servidor.command,
        "args": list(servidor.args or []),
        "env": dict(servidor.env or {}),
        "url": servidor.url,
        "headers": dict(servidor.headers or {}),
        "protocol_version": servidor.protocol_version,
        "auth": {
            "mode": servidor.auth_mode,
            **{
                chave: auth[chave]
                for chave in ("header", "prefix", "token_endpoint", "client_id", "scopes", "resource")
                if chave in auth
            },
        },
    }


def _valores_do_vault(db: Session, credential_id: int | None, server_id: int) -> dict[str, str]:
    if not credential_id:
        return {}
    credencial = db.get(VaultCredential, credential_id)
    if not credencial:
        raise sources.SourceError("credencial")
    valores: dict[str, str] = {}
    for campo in db.query(VaultField).filter(VaultField.credential_id == credencial.id).all():
        if not campo.is_secret:
            valores[campo.name] = campo.value
            continue
        try:
            valores[campo.name] = service.descriptografar(
                campo.value, associated_data=f"vault_field:{credencial.id}"
            )
        except Exception as erro:
            log_event(
                f"Falha ao abrir credencial do Vault para um servidor MCP ({type(erro).__name__}).",
                event="mcp.credential_failed", category="SECURITY", component=_COMPONENT,
                status="error", resource_name=str(server_id),
            )
            raise sources.SourceError("credencial") from erro
    return valores


def _ad_do_token(server_id: int, user_id: int) -> str:
    return f"mcp_token:{server_id}:{user_id}"


def _tokens_da_pessoa(db: Session, server_id: int, user_id: int) -> dict | None:
    linha = db.query(BaboonMcpUserToken).filter_by(server_id=server_id, user_id=user_id).one_or_none()
    if linha is None:
        return None
    try:
        dados = json.loads(service.descriptografar(linha.tokens_encrypted, associated_data=_ad_do_token(server_id, user_id)))
    except Exception as erro:
        log_event(
            f"Falha ao abrir o login de uma pessoa num servidor MCP ({type(erro).__name__}).",
            event="mcp.token_failed", category="SECURITY", component=_COMPONENT,
            status="error", resource_name=str(server_id),
        )
        return None
    return dados if isinstance(dados, dict) and dados.get("access_token") else None


def _epoca_para_data(valor) -> datetime | None:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    try:
        return datetime.fromtimestamp(numero, UTC).replace(tzinfo=None)
    except (OverflowError, OSError, ValueError):
        return None


def _gravar_tokens(db: Session, server_id: int, user_id: int, novos: dict, anteriores: dict | None = None) -> None:
    """Guarda (cifrado) o token da pessoa. Renovação sem refresh mantém o antigo."""

    if not isinstance(novos, dict) or not novos.get("access_token"):
        return
    dados = {
        "access_token": str(novos["access_token"]),
        "refresh_token": novos.get("refresh_token") or (anteriores or {}).get("refresh_token"),
        "expires_at": novos.get("expires_at"),
        "scope": novos.get("scope") or (anteriores or {}).get("scope"),
    }
    dados = {k: v for k, v in dados.items() if v is not None}
    cifrado = service.criptografar(json.dumps(dados), associated_data=_ad_do_token(server_id, user_id))
    agora = service._utcnow()  # noqa: SLF001
    linha = db.query(BaboonMcpUserToken).filter_by(server_id=server_id, user_id=user_id).one_or_none()
    if linha is None:
        linha = BaboonMcpUserToken(server_id=server_id, user_id=user_id, created_at=agora)
        db.add(linha)
    linha.tokens_encrypted = cifrado
    linha.expires_at = _epoca_para_data(dados.get("expires_at"))
    linha.scope = str(dados.get("scope"))[:500] if dados.get("scope") else None
    linha.updated_at = agora


def _credencial_da_ponte(db: Session, servidor: BaboonMcpServer, usuario: User | None) -> dict | None:
    """O segredo que vai para a ponte. None = pessoa sem conta conectada."""

    modo = servidor.auth_mode
    auth = servidor.auth or {}
    if modo == "none":
        return {}
    valores = _valores_do_vault(db, servidor.vault_credential_id, servidor.id)
    if modo == "vault":
        if servidor.transport == "stdio":
            return {"env": {var: valores.get(campo, "") for var, campo in (servidor.secret_env or {}).items()}}
        return {"token": valores.get(auth.get("token_field") or "", "")}
    segredo = valores.get(auth.get("client_secret_field") or "")
    if modo == "client_credentials":
        return {"client_secret": segredo or ""}
    # oauth_user
    tokens = _tokens_da_pessoa(db, servidor.id, usuario.id) if usuario is not None else None
    if tokens is None:
        return None
    credencial = dict(tokens)
    if segredo:
        credencial["client_secret"] = segredo
    return credencial


def _executor(db: Session, maquinas: list[str] | None, papel: str = "mcp") -> source_remote.ExecutorRemoto:
    return source_remote.ExecutorRemoto(db, permitidos=maquinas, papel=papel)


def _rodar(config: dict, credencial: dict | None, executor, servidor_timeout: int, *, age=False, funcao="mcp") -> dict:
    return mcp_bridge.rodar(
        config, credencial, executor=executor, timeout=(servidor_timeout or 60) + MARGEM_SEGUNDOS,
        age=age, funcao=funcao,
    )


def testar_servidor(db: Session, actor: User, server_id: int, agent_id: str | None = None) -> dict:
    """Conecta numa máquina de IA, lista as ferramentas e guarda a lista."""

    servidor = _obter_servidor(db, server_id)
    service.exigir_edicao_de_ferramenta(db, actor, servidor)
    if agent_id:
        maquinas = service._maquinas_de_ia_validas(db, [agent_id])  # noqa: SLF001
    else:
        maquinas = maquinas_do_servidor(db, servidor.id) or None
    executor = _executor(db, maquinas)
    nome, sid, tempo, modo = servidor.name, servidor.id, servidor.timeout_seconds, servidor.auth_mode
    config = _config_da_ponte(servidor, "listar")
    resposta: dict
    try:
        credencial = _credencial_da_ponte(db, servidor, actor)
        if credencial is None:
            resposta = {"ok": False, "codigo": "precisa_login",
                        "mensagem": "Conecte sua conta neste servidor em Contas conectadas antes de testar."}
        else:
            resposta = _rodar(config, credencial, executor, tempo, funcao=f"{nome}: testar")
    except sources.SourceError as falha:
        resposta = {"ok": False, "codigo": falha.code, "mensagem": None}
    servidor = db.get(BaboonMcpServer, sid)
    maquina = executor.device_usado
    if resposta.get("ok"):
        ferramentas = _ferramentas_lidas(resposta.get("tools"))
        servidor.tools = ferramentas
        servidor.icon = _icone_valido(resposta.get("icon"))
        servidor.protocol_version = str(resposta.get("protocol_version") or "")[:20] or servidor.protocol_version
        servidor.tools_updated_at = service._utcnow()  # noqa: SLF001
        if modo == "oauth_user" and resposta.get("tokens_novos"):
            _gravar_tokens(db, sid, actor.id, resposta["tokens_novos"], _tokens_da_pessoa(db, sid, actor.id))
        mensagem = f"Conectado. {len(ferramentas)} ferramenta(s) encontrada(s)."
        service.registrar_auditoria(
            db, event="mcp.test", outcome="allowed", message="Servidor MCP testado.", actor=actor,
            detail=f"{nome}; {len(ferramentas)} ferramentas; MCP {servidor.protocol_version or '-'}",
        )
        db.commit()
        return {"ok": True, "machine": maquina, "message": mensagem, "tools_count": len(ferramentas),
                "protocol_version": servidor.protocol_version}
    codigo = str(resposta.get("codigo") or "erro_interno")
    mensagem = _mensagem(codigo, resposta.get("mensagem"))
    service.registrar_auditoria(
        db, event="mcp.test", outcome="error", message="Teste do servidor MCP falhou.", actor=actor,
        detail=f"{nome}; {codigo}",
    )
    db.commit()
    return {"ok": False, "machine": maquina, "message": mensagem, "tools_count": len(servidor.tools or []),
            "protocol_version": servidor.protocol_version}


def _icone_valido(valor) -> str | None:
    """Confere de novo no Lion: só imagem embutida pequena (png, jpeg, webp); senão a tela usa o ícone genérico."""

    if not isinstance(valor, str) or len(valor) > (MAX_ICONE_BYTES * 4) // 3 + 32:
        return None
    return imagem_segura(valor)


def _ferramentas_lidas(lista) -> list[dict]:
    saida = []
    vistos = set()
    for item in lista if isinstance(lista, list) else []:
        if not isinstance(item, dict):
            continue
        nome = item.get("name")
        if not isinstance(nome, str) or not nome or len(nome) > 200 or nome in vistos:
            continue
        vistos.add(nome)
        esquema = item.get("input_schema")
        anotacoes = item.get("annotations")
        saida.append(
            {
                "name": nome,
                "title": str(item["title"])[:200] if item.get("title") else None,
                "description": str(item.get("description") or "")[:2000],
                "input_schema": esquema if isinstance(esquema, dict) else {"type": "object"},
                "annotations": anotacoes if isinstance(anotacoes, dict) else {},
            }
        )
        if len(saida) >= 500:
            break
    return saida


def descobrir_login(db: Session, actor: User, url, agent_id: str | None = None) -> dict:
    """Lê do servidor remoto onde é o login (RFC 9728 / RFC 8414)."""

    endereco = _url_http(url, "a URL do servidor")
    maquinas = service._maquinas_de_ia_validas(db, [agent_id]) if agent_id else None  # noqa: SLF001
    executor = _executor(db, maquinas)
    try:
        resposta = _rodar({"op": "descobrir", "timeout": 30, "url": endereco}, {}, executor, 30,
                          funcao="descobrir login")
    except sources.SourceError as falha:
        resposta = {"ok": False, "codigo": falha.code}
    if not resposta.get("ok"):
        return {"ok": False, "message": _mensagem(str(resposta.get("codigo") or ""), resposta.get("mensagem"))}
    chaves = ("authorization_endpoint", "token_endpoint", "registration_endpoint", "scopes_supported",
              "resource", "pkce_s256")
    return {"ok": True, **{c: resposta.get(c) for c in chaves}}


# ---------------------------------------------------------------- login por pessoa


def _b64url(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def _hash_do_estado(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def iniciar_login(db: Session, usuario: User, server_id: int, redirect_uri) -> dict:
    servidor = _obter_servidor(db, server_id)
    if servidor.auth_mode != "oauth_user":
        raise AssistantServiceError(409, "Este servidor não usa login por pessoa.")
    auth = servidor.auth or {}
    # O endereço cadastrado no servidor de login vence o que o navegador mandar.
    retorno = auth.get("redirect_uri") or _url_http(redirect_uri, "o endereço de retorno")
    state = secrets.token_urlsafe(32)
    verificador = secrets.token_urlsafe(64)
    estado_hash = _hash_do_estado(state)
    agora = service._utcnow()  # noqa: SLF001
    db.query(BaboonMcpOauthState).filter(BaboonMcpOauthState.expires_at < agora).delete()
    db.add(
        BaboonMcpOauthState(
            state_hash=estado_hash, server_id=servidor.id, user_id=usuario.id,
            verifier_encrypted=service.criptografar(verificador, associated_data=f"mcp_oauth:{estado_hash}"),
            redirect_uri=retorno, created_at=agora, expires_at=agora + VALIDADE_DO_LOGIN,
        )
    )
    parametros = {
        "response_type": "code",
        "client_id": auth.get("client_id") or "",
        "redirect_uri": retorno,
        "state": state,
        "code_challenge": _b64url(hashlib.sha256(verificador.encode("ascii")).digest()),
        "code_challenge_method": "S256",
    }
    if auth.get("scopes"):
        parametros["scope"] = " ".join(auth["scopes"])
    if auth.get("resource"):
        parametros["resource"] = auth["resource"]
    db.commit()
    endpoint = auth.get("authorization_endpoint") or ""
    separador = "&" if urlsplit(endpoint).query else "?"
    return {"authorization_url": f"{endpoint}{separador}{urlencode(parametros)}"}


def concluir_login(db: Session, usuario: User, state, code, agent_id: str | None = None) -> dict:
    if not isinstance(state, str) or not state or not isinstance(code, str) or not code or len(code) > 4000:
        raise AssistantServiceError(400, "Login inválido ou vencido. Tente conectar de novo.")
    estado_hash = _hash_do_estado(state)
    estado = db.query(BaboonMcpOauthState).filter_by(state_hash=estado_hash).one_or_none()
    agora = service._utcnow()  # noqa: SLF001
    if estado is None or estado.user_id != usuario.id or estado.expires_at <= agora:
        raise AssistantServiceError(400, "Login inválido ou vencido. Tente conectar de novo.")
    servidor = _obter_servidor(db, estado.server_id)
    try:
        verificador = service.descriptografar(estado.verifier_encrypted, associated_data=f"mcp_oauth:{estado_hash}")
    except Exception:
        raise AssistantServiceError(400, "Login inválido ou vencido. Tente conectar de novo.") from None
    retorno = estado.redirect_uri
    # Uso único: o estado some antes de falar com o servidor de login.
    db.delete(estado)
    db.commit()
    servidor = db.get(BaboonMcpServer, servidor.id)
    sid, nome, tempo = servidor.id, servidor.name, servidor.timeout_seconds
    config = {**_config_da_ponte(servidor, "token"), "redirect_uri": retorno}
    try:
        valores = _valores_do_vault(db, servidor.vault_credential_id, sid)
        credencial = {"code": code, "code_verifier": verificador}
        segredo = valores.get((servidor.auth or {}).get("client_secret_field") or "")
        if segredo:
            credencial["client_secret"] = segredo
        maquinas = (
            service._maquinas_de_ia_validas(db, [agent_id]) if agent_id else maquinas_do_servidor(db, sid) or None  # noqa: SLF001
        )
        resposta = _rodar(config, credencial, _executor(db, maquinas), tempo, funcao=f"{nome}: login")
    except sources.SourceError as falha:
        resposta = {"ok": False, "codigo": falha.code}
    novos = resposta.get("tokens_novos") if resposta.get("ok") else None
    if not isinstance(novos, dict) or not novos.get("access_token"):
        service.registrar_auditoria(
            db, event="mcp.connect", outcome="error", message="Login no servidor MCP falhou.", actor=usuario,
            detail=f"{nome}; {resposta.get('codigo') or 'sem_token'}",
        )
        db.commit()
        raise AssistantServiceError(
            502, f"Não consegui concluir o login: {_mensagem(str(resposta.get('codigo') or 'token_recusado'))}"
        )
    _gravar_tokens(db, sid, usuario.id, novos)
    service.registrar_auditoria(
        db, event="mcp.connect", outcome="changed", message="Conta conectada ao servidor MCP.", actor=usuario,
        detail=nome,
    )
    db.commit()
    return {"server_id": sid, "name": nome, "connected": True}


def desconectar(db: Session, usuario: User, server_id: int) -> None:
    servidor = _obter_servidor(db, server_id)
    apagados = db.query(BaboonMcpUserToken).filter_by(server_id=servidor.id, user_id=usuario.id).delete()
    if apagados:
        service.registrar_auditoria(
            db, event="mcp.disconnect", outcome="changed", message="Conta desconectada do servidor MCP.",
            actor=usuario, detail=servidor.name,
        )
    db.commit()


def conexoes(db: Session, usuario: User) -> list[dict]:
    """Servidores com login por pessoa e se esta pessoa já conectou. Sem tokens."""

    servidores = db.query(BaboonMcpServer).filter_by(auth_mode="oauth_user").order_by(BaboonMcpServer.name).all()
    tokens = {
        t.server_id: t
        for t in db.query(BaboonMcpUserToken).filter(BaboonMcpUserToken.user_id == usuario.id).all()
    }
    return [
        {
            "server_id": s.id,
            "name": s.name,
            "connected": s.id in tokens,
            "expires_at": tokens[s.id].expires_at if s.id in tokens else None,
        }
        for s in servidores
    ]


# ---------------------------------------------------------------- agentes


def validar_ligacoes(db: Session, pedidas) -> list[dict]:
    if pedidas is None:
        return []
    if not isinstance(pedidas, list):
        raise AssistantServiceError(422, "Servidores MCP do agente inválidos.")
    saida: list[dict] = []
    vistos: set[int] = set()
    for item in pedidas:
        if not isinstance(item, dict):
            raise AssistantServiceError(422, "Servidores MCP do agente inválidos.")
        try:
            server_id = int(item.get("server_id"))
        except (TypeError, ValueError):
            raise AssistantServiceError(422, "Servidor MCP inválido.") from None
        servidor = db.get(BaboonMcpServer, server_id)
        if servidor is None:
            raise AssistantServiceError(422, "Servidor MCP inexistente.")
        if server_id in vistos:
            continue
        conhecidas = {t.get("name") for t in servidor.tools or [] if isinstance(t, dict)}
        ferramentas: list[str] = []
        for nome in item.get("tools") or []:
            if nome not in conhecidas:
                raise AssistantServiceError(
                    422, f"O servidor {servidor.name} não tem a ferramenta {str(nome)[:80]}. Teste o servidor de novo."
                )
            if nome not in ferramentas:
                ferramentas.append(nome)
        if not ferramentas:
            raise AssistantServiceError(422, f"Escolha ao menos uma ferramenta de {servidor.name}.")
        vistos.add(server_id)
        saida.append({"server_id": server_id, "tools": ferramentas})
    return saida


def gravar_ligacoes(db: Session, assistant_id: int, ligacoes: list[dict]) -> None:
    db.query(BaboonAssistantMcpServer).filter(BaboonAssistantMcpServer.assistant_id == assistant_id).delete()
    for item in ligacoes:
        db.add(BaboonAssistantMcpServer(assistant_id=assistant_id, server_id=item["server_id"], tools=list(item["tools"])))


def ligacoes_do_agente(db: Session, assistant_id: int) -> list[dict]:
    linhas = (
        db.query(BaboonAssistantMcpServer)
        .filter(BaboonAssistantMcpServer.assistant_id == assistant_id)
        .order_by(BaboonAssistantMcpServer.server_id)
        .all()
    )
    return [{"server_id": l.server_id, "tools": list(l.tools or [])} for l in linhas]


def snapshot_do_agente(db: Session, assistant_id: int) -> list[dict]:
    """Para a versão publicada: ferramentas e a política de cada uma hoje."""

    saida = []
    for item in ligacoes_do_agente(db, assistant_id):
        servidor = db.get(BaboonMcpServer, item["server_id"])
        politicas = (servidor.tool_policies or {}) if servidor else {}
        ferramentas = sorted(item["tools"])
        saida.append(
            {
                "server_id": item["server_id"],
                "tools": ferramentas,
                "policies": {t: politicas.get(t, POLITICA_PADRAO) for t in ferramentas},
            }
        )
    return saida


def _mais_restrita(a: str, b: str) -> str:
    a = a if a in _ORDEM_DAS_POLITICAS else POLITICA_PADRAO
    b = b if b in _ORDEM_DAS_POLITICAS else POLITICA_PADRAO
    return a if _ORDEM_DAS_POLITICAS[a] <= _ORDEM_DAS_POLITICAS[b] else b


@dataclass
class _Ligada:
    server_id: int
    servidor: str
    tool: str
    maquinas: list[str]


@dataclass
class KitMcp:
    """As ferramentas MCP de uma pergunta como a IA as vê, e quais agem."""

    db: Session
    usuario: User | None
    mapa: dict = field(default_factory=dict)
    specs: list = field(default_factory=list)
    agem: set = field(default_factory=set)
    _ligadas: dict = field(default_factory=dict)
    _executores: dict = field(default_factory=dict)

    def executar(self, nome: str, argumentos, age: bool = False) -> ai_provider.ToolOutcome:
        ligada: _Ligada = self._ligadas[nome]
        db = self.db
        servidor = db.get(BaboonMcpServer, ligada.server_id)
        if servidor is None:
            return ai_provider.ToolOutcome(error="Este servidor MCP foi excluído.")
        if not isinstance(argumentos, dict):
            argumentos = {}
        chave = tuple(ligada.maquinas)
        executor = self._executores.get(chave)
        if executor is None:
            executor = self._executores[chave] = _executor(db, ligada.maquinas)
        sid, modo, tempo = servidor.id, servidor.auth_mode, servidor.timeout_seconds
        config = {**_config_da_ponte(servidor, "chamar"), "tool": ligada.tool, "arguments": argumentos, "acts": bool(age)}
        try:
            credencial = _credencial_da_ponte(db, servidor, self.usuario)
            if credencial is None:
                return ai_provider.ToolOutcome(
                    error=(
                        f"Para usar {ligada.servidor}, conecte sua conta em Contas conectadas "
                        "(menu Agentes) e pergunte de novo."
                    )
                )
            anteriores = dict(credencial) if modo == "oauth_user" else None
            resposta = _rodar(config, credencial, executor, tempo, age=age,
                              funcao=f"{ligada.servidor}: {ligada.tool}")
        except sources.SourceError as falha:
            if falha.code == "acao_incerta":
                raise ai_provider.ProviderError("acao_incerta") from None
            return ai_provider.ToolOutcome(error=f"A ferramenta falhou: {_mensagem(falha.code)}")
        if modo == "oauth_user" and self.usuario is not None and resposta.get("tokens_novos"):
            _gravar_tokens(db, sid, self.usuario.id, resposta["tokens_novos"], anteriores)
            db.commit()
        if not resposta.get("ok"):
            codigo = str(resposta.get("codigo") or "erro_interno")
            if codigo == "acao_incerta":
                raise ai_provider.ProviderError("acao_incerta")
            return ai_provider.ToolOutcome(error=f"A ferramenta falhou: {_mensagem(codigo, resposta.get('mensagem'))}")
        texto = str(resposta.get("texto") or "")
        if resposta.get("is_error"):
            return ai_provider.ToolOutcome(error=f"O servidor respondeu com erro: {texto[:4000]}")
        imagens = [i for i in resposta.get("imagens") or [] if isinstance(i, str)][:4]  # mesmo limite da ponte (MAX_IMAGENS)
        return ai_provider.ToolOutcome(text=texto, images=imagens)


def ferramentas_da_versao(db: Session, config, avisos: list[str] | None = None):
    """(servidor, [(ferramenta de hoje, política)]) de cada servidor.

    Vale a política mais restrita entre a versão e o servidor hoje.
    Ferramenta que sumiu do servidor ou está desligada fica de fora.
    """

    for item in getattr(config, "mcp_servers", None) or []:
        if not isinstance(item, dict):
            continue
        servidor = db.get(BaboonMcpServer, item.get("server_id"))
        if servidor is None:
            if avisos is not None:
                avisos.append("Um servidor MCP deste agente foi excluído.")
            continue
        atuais = {t.get("name"): t for t in servidor.tools or [] if isinstance(t, dict)}
        politicas_hoje = servidor.tool_policies or {}
        politicas_versao = item.get("policies") or {}
        liberadas = []
        for tool in item.get("tools") or []:
            politica = _mais_restrita(
                politicas_versao.get(tool, POLITICA_PADRAO), politicas_hoje.get(tool, POLITICA_PADRAO)
            )
            if atuais.get(tool) is not None and politica != "off":
                liberadas.append((atuais[tool], politica))
        yield servidor, liberadas


def kit_do_agente(db: Session, usuario: User | None, config, avisos: list[str] | None = None) -> KitMcp:
    """Monta as ferramentas MCP da versão (ou rascunho) para esta pergunta."""

    kit = KitMcp(db=db, usuario=usuario)
    for servidor, liberadas in ferramentas_da_versao(db, config, avisos):
        maquinas = maquinas_do_servidor(db, servidor.id) or list(getattr(config, "ai_devices", None) or [])
        for atual, politica in liberadas:
            tool = atual["name"]
            nome = nome_da_ferramenta(servidor.id, tool)
            titulo = atual.get("title") or tool
            descricao = f"[{servidor.name}] {titulo}. {atual.get('description') or ''}".strip()[:1100]
            esquema = atual.get("input_schema") if isinstance(atual.get("input_schema"), dict) else {"type": "object"}
            kit.mapa[nome] = (servidor.id, tool)
            kit._ligadas[nome] = _Ligada(server_id=servidor.id, servidor=servidor.name, tool=tool, maquinas=maquinas)
            kit.specs.append(ai_provider.ToolSpec(name=nome, description=descricao, input_schema=esquema))
            if politica == "act":
                kit.agem.add(nome)
    return kit
