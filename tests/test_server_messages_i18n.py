"""Toda mensagem do servidor precisa ter inglês no navegador.

O servidor fala português. Com o Lion em inglês, o navegador troca o texto pelo
de frontend/src/i18n/en/server.ts. Mensagem nova sem inglês falha aqui.
"""

import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server_messages import ROOT, textos_do_servidor  # noqa: E402

EN = ROOT / "frontend" / "src" / "i18n" / "en"
LINHA = re.compile(r'^\s*("(?:[^"\\]|\\.)*"|[A-Za-zÀ-ÿ_]\w*):\s*("(?:[^"\\]|\\.)*"),?\s*$', re.M)
MARCA = re.compile(r"\{\w+\}")

# Textos que a pessoa não lê: ficam como estão nos dois idiomas.
REGISTRO_TECNICO = re.compile(r"(^|; )[a-z_]+=\{\d+\}|^\{0\} \(\{1\} bytes\)")
PROGRAMA_REMOTO = "programa enviado para a máquina"
NAO_VAO_PARA_A_TELA = {
    "instrução ou resposta para o modelo de IA": {
        "baboon/ai_provider.py": (
            "Você é um assistente interno", "\nOs trechos devolvidos", "\nResponda só", "Responda só", "A resposta anterior não é",
            "Limite de chamadas de ferramentas desta", "Texto enviado para a função", "\n\nInstruções deste assistente",
            "ERRO: ", " (precisa ser um objeto", " (não segue o esquema", "A função não encontrou nada.",
            "Teste de conexão do SAVANNAZ.", "Chame a função eco",
        ),
        "baboon/provider_session.py": (
            "ERRO: A pessoa negou", "Teste de conexão do SAVANNAZ. Não faça",
        ),
        "baboon/assistants_service.py": (
            "Você resume conversas", "{0}Mensagens novas", "Resumo da conversa até aqui", "{0} a ação: {1}",
        ),
        "baboon/chat_attachments.py": ("[Anexos que a pessoa", "(sem texto que dê", "<<<ANEXO"),
        "baboon/external_text.py": ("As mensagens abaixo", "[texto oculto"),
        "baboon/mcp_bridge_fonte.py": (
            "[imagem", "[áudio", "[arquivo não suportado", "Use a operação baixar.",
        ),
        "baboon/mcp_execute_tools.py": ("Acompanhe o resultado com",),
        "baboon/document_provider.py": ("Teste de leitura do SAVANNAZ.",),
    },
    PROGRAMA_REMOTO: {
        "baboon/ai_remote.py": ("",),
        "baboon/document_remote.py": ("",),
        "baboon/pdf_custom.py": ("",),
        "baboon/pdf_remote.py": ("",),
    },
    "arquivo criado dentro do projeto do robô": {
        "development/repository.py": ("# =====", "# Dependências específicas"),
    },
    "e-mail, que sai do servidor já no idioma da pessoa": {
        "auth/email_code_service.py": ("Código de acesso do SAVANNAZ", "Seu código de acesso ao SAVANNAZ é"),
        "auth/initial_password_service.py": ("Um usuário do SAVANNAZ foi criado para você.",),
        "mailer/service.py": ("Teste de e-mail do SAVANNAZ", "Este é um teste. O SAVANNAZ"),
    },
    "começo de mensagem usado só para comparar": {
        "executions/service.py": ("Nome do ", "Formato de robô "),
    },
}
# Programas remotos são textos longos; mensagem comum desses arquivos é traduzida.
PROGRAMA = 700


def _catalogo(nome: str) -> dict[str, str]:
    texto = (EN / nome).read_text(encoding="utf-8")
    return {
        (json.loads(chave) if chave.startswith('"') else chave): json.loads(valor)
        for chave, valor in LINHA.findall(texto)
    }


def _dispensado(texto: str, onde: str) -> bool:
    if REGISTRO_TECNICO.search(texto):
        return True
    arquivo = onde.rsplit(":", 1)[0]
    for motivo, arquivos in NAO_VAO_PARA_A_TELA.items():
        if arquivo not in arquivos:
            continue
        if motivo == PROGRAMA_REMOTO:
            return len(texto) >= PROGRAMA
        if texto.startswith(arquivos[arquivo]):
            return True
    return False


def test_every_server_message_has_english():
    conhecidos: dict[str, str] = {}
    for arquivo in EN.glob("*.ts"):
        if arquivo.name != "index.ts":
            conhecidos |= _catalogo(arquivo.name)
    faltando = [
        f"{onde}: {texto[:110]}"
        for texto, onde in textos_do_servidor().items()
        if texto not in conhecidos and not _dispensado(texto, onde)
    ]
    assert not faltando, "Sem inglês em frontend/src/i18n/en/server.ts:\n" + "\n".join(faltando)


def test_server_catalog_keeps_the_same_placeholders():
    catalogo = _catalogo("server.ts")
    assert len(catalogo) > 1500
    errados = [
        chave for chave, ingles in catalogo.items()
        if not ingles.strip() or sorted(MARCA.findall(chave)) != sorted(MARCA.findall(ingles))
    ]
    assert not errados, errados


def test_server_catalog_has_no_portuguese_left():
    sobras = [
        ingles for chave, ingles in _catalogo("server.ts").items()
        if re.search(r"[ãõç]", re.sub(r"\S*/\S*|`[^`]*`", "", ingles))
    ]
    assert not sobras, sobras


def test_permissoes_e_ferramentas_do_mcp_tem_nome_nos_dois_idiomas():
    from baboon.mcp_tools import MCP_TOOL_CATALOG

    fonte = (ROOT / "permissions.py").read_text(encoding="utf-8-sig")
    lista = next(
        no.value for no in ast.parse(fonte).body
        if isinstance(no, ast.Assign) and ast.unparse(no.targets[0]) == "PERMISSOES_INICIAIS"
    )
    rotulos = (ROOT / "frontend" / "src" / "utils" / "permissionLabels.ts").read_text(encoding="utf-8")
    codigos = {parte for par in ast.literal_eval(lista) for parte in par}
    assert codigos and not [item for item in sorted(codigos) if f'case "{item}": return t(' not in rotulos]

    servidor = (EN / "server.ts").read_text(encoding="utf-8")
    textos = [texto for item in MCP_TOOL_CATALOG for texto in (item.title, item.description)]
    assert not [texto for texto in textos if json.dumps(texto, ensure_ascii=False) + ": " not in servidor]
