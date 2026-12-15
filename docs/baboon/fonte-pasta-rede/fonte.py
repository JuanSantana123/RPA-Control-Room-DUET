"""Fonte de exemplo dos Assistentes (modo ferramentas): pasta de rede.

Modo ferramentas: quem escreve a resposta é a IA do Lion (o provedor
escolhido no assistente). Cada função pública deste arquivo (nome sem
"_" no início) vira uma ferramenta que a IA pode chamar. A docstring
de cada função é o que a IA lê para decidir quando usá-la.

Ferramentas deste exemplo:
    - buscar: procura as palavras no NOME de todos os arquivos e no
      CONTEÚDO de .txt, .md, .csv, .log e .docx (.pdf, .xlsx, .pptx e
      .doc entram só pelo nome);
    - listar: mostra os arquivos de uma subpasta.

baixar (opcional) devolve o arquivo escolhido, sempre de dentro da pasta.
Funções com "_" no início são internas: a IA não vê.

Só usa a biblioteca padrão do Python: não precisa instalar nada.

Configuração da Fonte (JSON na tela Fontes):
    {
      "pasta": "\\\\servidor\\qualidade",   opcional: sem ela, usa a pasta
                                             "documentos" que vier no ZIP
      "max_arquivos": 3000,                  opcional
      "tempo_maximo_segundos": 15            opcional (máximo 18)
    }

Credencial do Cofre (opcional): campos "usuario" e "senha". Só é usada
quando a pasta é de rede (\\\\servidor\\...) e a conta do Lion não tem
acesso a ela. A senha vai direto para o Windows (WNetAddConnection2),
nunca para uma linha de comando.
"""

import html
import os
import re
import time
import unicodedata
import zipfile


EXTENSOES_TEXTO = {".txt", ".md", ".csv", ".log"}
EXTENSOES_DOCX = {".docx"}
EXTENSOES_SO_NOME = {".pdf", ".xlsx", ".xls", ".pptx", ".ppt", ".doc"}

MAX_BYTES_TEXTO = 2 * 1024 * 1024
MAX_BYTES_DOCX_XML = 20 * 1024 * 1024
MAX_BYTES_DOWNLOAD = 50 * 1024 * 1024
MAX_RESULTADOS = 10
TAMANHO_TRECHO = 700

PALAVRAS_IGNORADAS = {
    "a", "o", "as", "os", "um", "uma", "de", "da", "do", "das", "dos", "e", "em", "no", "na",
    "nos", "nas", "para", "por", "com", "sem", "que", "qual", "quais", "como", "onde", "quando",
    "quem", "se", "ao", "aos", "ou", "eu", "me", "meu", "minha", "sobre", "pelo", "pela", "isso",
    "esse", "essa", "este", "esta", "tem", "ter", "ser", "sao", "e", "ha", "mais", "menos",
}


# ------------------------------------------------------------- texto

def _normalizar_letra(letra):
    """Minúscula e sem acento, sempre um caractere por caractere."""

    base = unicodedata.normalize("NFKD", letra)[:1].lower()[:1]
    return base or letra


def _normalizar(texto):
    return "".join(_normalizar_letra(letra) for letra in texto)


def _termos(pergunta):
    palavras = re.findall(r"[0-9a-z]+", _normalizar(pergunta))
    termos = []
    for palavra in palavras:
        if len(palavra) >= 3 and palavra not in PALAVRAS_IGNORADAS and palavra not in termos:
            termos.append(palavra)
    return termos[:12]


def _ler_texto(caminho):
    with open(caminho, "rb") as arquivo:
        dados = arquivo.read(MAX_BYTES_TEXTO)
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            return dados.decode(codificacao)
        except UnicodeDecodeError:
            continue
    return dados.decode("latin-1", errors="replace")


def _ler_docx(caminho):
    with zipfile.ZipFile(caminho) as pacote:
        info = pacote.getinfo("word/document.xml")
        if info.file_size > MAX_BYTES_DOCX_XML:
            return ""
        xml = pacote.read(info).decode("utf-8", errors="replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", " ", xml)
    texto = re.sub(r"<[^>]+>", "", xml)
    return html.unescape(texto)


def _trecho(texto, texto_normalizado, termos):
    inicio = -1
    for termo in termos:
        posicao = texto_normalizado.find(termo)
        if posicao >= 0 and (inicio < 0 or posicao < inicio):
            inicio = posicao
    if inicio < 0:
        return texto[:TAMANHO_TRECHO].strip()
    comeco = max(0, inicio - TAMANHO_TRECHO // 3)
    trecho = texto[comeco:comeco + TAMANHO_TRECHO].strip()
    if comeco > 0:
        trecho = "..." + trecho
    if comeco + TAMANHO_TRECHO < len(texto):
        trecho += "..."
    return trecho


# ------------------------------------------------------------- pasta

def _pasta(contexto):
    pasta = str((contexto or {}).get("config", {}).get("pasta") or "").strip()
    if pasta:
        return pasta
    # Sem "pasta" configurada: usa a pasta "documentos" que veio no ZIP.
    embutida = os.path.join(os.path.dirname(os.path.abspath(__file__)), "documentos")
    if os.path.isdir(embutida):
        return embutida
    raise ValueError("configure 'pasta' na Fonte")


def _conectar_rede(pasta, credencial):
    """Abre a pasta de rede com a credencial do Cofre, se houver.

    Devolve o compartilhamento conectado (para desconectar no fim) ou None.
    """

    if not credencial or os.name != "nt" or not pasta.startswith("\\\\"):
        return None
    usuario = credencial.get("usuario") or credencial.get("username")
    senha = credencial.get("senha") or credencial.get("password")
    if not usuario or not senha:
        return None

    import ctypes
    from ctypes import wintypes

    partes = [parte for parte in pasta.split("\\") if parte]
    if len(partes) < 2:
        return None
    compartilhamento = "\\\\" + partes[0] + "\\" + partes[1]

    class NETRESOURCEW(ctypes.Structure):
        _fields_ = [
            ("dwScope", wintypes.DWORD),
            ("dwType", wintypes.DWORD),
            ("dwDisplayType", wintypes.DWORD),
            ("dwUsage", wintypes.DWORD),
            ("lpLocalName", wintypes.LPWSTR),
            ("lpRemoteName", wintypes.LPWSTR),
            ("lpComment", wintypes.LPWSTR),
            ("lpProvider", wintypes.LPWSTR),
        ]

    recurso = NETRESOURCEW()
    recurso.dwType = 1  # RESOURCETYPE_DISK
    recurso.lpRemoteName = compartilhamento
    mpr = ctypes.WinDLL("mpr")
    codigo = mpr.WNetAddConnection2W(ctypes.byref(recurso), senha, usuario, 0)
    # 0 = conectou; 1219 = já existe conexão com esse servidor (segue com ela).
    if codigo == 0:
        return compartilhamento
    if codigo == 1219:
        return None
    raise PermissionError(f"não foi possível abrir a pasta de rede (código {codigo})")


def _desconectar_rede(compartilhamento):
    if not compartilhamento:
        return
    try:
        import ctypes

        ctypes.WinDLL("mpr").WNetCancelConnection2W(compartilhamento, 0, True)
    except Exception:
        pass


# ------------------------------------------------------------- buscar

def buscar(pergunta, contexto):
    """Procura documentos da pasta pelas palavras da pergunta.

    Use para qualquer pergunta sobre normas, procedimentos, políticas
    ou documentos. Envie só as palavras importantes (ex.: "prazo férias").
    Devolve trechos com o nome do arquivo de onde vieram.
    """

    pasta = _pasta(contexto)
    config = contexto.get("config", {})
    termos = _termos(pergunta)
    if not termos:
        return []

    max_arquivos = int(config.get("max_arquivos") or 3000)
    tempo_maximo = min(float(config.get("tempo_maximo_segundos") or 15), 18)
    prazo = time.monotonic() + tempo_maximo

    conexao = _conectar_rede(pasta, contexto.get("credencial"))
    try:
        achados = []
        vistos = 0
        for raiz, pastas, arquivos in os.walk(pasta):
            pastas[:] = sorted(p for p in pastas if not p.startswith((".", "~$")))
            for nome in sorted(arquivos):
                if nome.startswith(("~$", ".")):
                    continue
                if vistos >= max_arquivos or time.monotonic() > prazo:
                    break
                vistos += 1
                extensao = os.path.splitext(nome)[1].lower()
                if extensao not in EXTENSOES_TEXTO | EXTENSOES_DOCX | EXTENSOES_SO_NOME:
                    continue

                caminho = os.path.join(raiz, nome)
                relativo = os.path.relpath(caminho, pasta).replace("\\", "/")
                nome_normalizado = _normalizar(relativo)
                pontos = sum(3 for termo in termos if termo in nome_normalizado)

                texto = ""
                if extensao in EXTENSOES_TEXTO or extensao in EXTENSOES_DOCX:
                    try:
                        texto = _ler_texto(caminho) if extensao in EXTENSOES_TEXTO else _ler_docx(caminho)
                    except Exception:
                        texto = ""
                texto_normalizado = _normalizar(texto)
                pontos += sum(min(texto_normalizado.count(termo), 5) for termo in termos)

                if pontos == 0:
                    continue
                if texto:
                    trecho = _trecho(texto, texto_normalizado, termos)
                else:
                    trecho = f"Arquivo encontrado pelo nome: {relativo}. O conteúdo deste tipo de arquivo não é lido."
                achados.append((pontos, relativo, nome, trecho))
            else:
                continue
            break

        achados.sort(key=lambda item: (-item[0], item[1]))
        return [
            {"texto": trecho, "arquivo": nome, "referencia": relativo}
            for _, relativo, nome, trecho in achados[:MAX_RESULTADOS]
        ]
    finally:
        _desconectar_rede(conexao)


# ------------------------------------------------------------- listar

def listar(subpasta, contexto):
    """Lista os arquivos de uma subpasta (ex.: "RH" ou "Financeiro").

    Use quando a pessoa pedir para ver o que existe numa área, ou
    quando buscar não achar nada. Texto vazio lista a pasta principal.
    """

    pasta = _pasta(contexto)
    conexao = _conectar_rede(pasta, contexto.get("credencial"))
    try:
        raiz = os.path.realpath(pasta)
        alvo = os.path.realpath(os.path.join(raiz, (subpasta or "").strip().strip("/\\").replace("/", os.sep)))
        # Nunca sai da pasta configurada.
        if os.path.commonpath([os.path.normcase(raiz), os.path.normcase(alvo)]) != os.path.normcase(raiz):
            return "Essa subpasta não existe."
        if not os.path.isdir(alvo):
            return "Essa subpasta não existe. Peça a lista da pasta principal (texto vazio)."
        linhas = []
        for nome in sorted(os.listdir(alvo))[:200]:
            if nome.startswith(("~$", ".")):
                continue
            relativo = os.path.relpath(os.path.join(alvo, nome), raiz).replace("\\", "/")
            tipo = "Subpasta" if os.path.isdir(os.path.join(alvo, nome)) else "Arquivo"
            linhas.append(f"{tipo}: {relativo}")
        # Texto simples: a IA lê a lista. Para citar um arquivo com
        # download, ela chama buscar com o nome dele.
        return "\n".join(linhas) if linhas else "A subpasta está vazia."
    finally:
        _desconectar_rede(conexao)


# ------------------------------------------------------------- baixar

def baixar(referencia, contexto):
    """Entrega o arquivo citado. Opcional: sem ela, não há download."""

    pasta = _pasta(contexto)
    conexao = _conectar_rede(pasta, contexto.get("credencial"))
    try:
        raiz = os.path.realpath(pasta)
        caminho = os.path.realpath(os.path.join(raiz, referencia.replace("/", os.sep)))
        # Nunca sai da pasta configurada (nem com "..", nem com caminho absoluto).
        if os.path.commonpath([os.path.normcase(raiz), os.path.normcase(caminho)]) != os.path.normcase(raiz):
            raise PermissionError("referência fora da pasta")
        if not os.path.isfile(caminho):
            raise FileNotFoundError("arquivo não existe mais")
        if os.path.getsize(caminho) > MAX_BYTES_DOWNLOAD:
            raise OverflowError("arquivo maior que o limite")
        with open(caminho, "rb") as arquivo:
            return os.path.basename(caminho), arquivo.read()
    finally:
        _desconectar_rede(conexao)
