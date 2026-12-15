"""Processo isolado que executa o código de uma Fonte dos Assistentes.

Este arquivo NÃO é importado pelo Lion. O servidor o executa com
`python -I source_runner.py`, em um processo separado, com variáveis
de ambiente mínimas (sem DATABASE_URL, chave mestra ou tokens).

Protocolo:

    entrada padrão: um JSON
        {
          "operacao": "ferramenta" | "responder" | "baixar",
          "pasta_fonte": "<pasta com fonte.py>",
          "funcao": "buscar",        (ferramenta)
          "permitidas": ["buscar"],  (ferramenta: lidas na publicação)
          "pergunta": "...",         (ferramenta, responder)
          "historico": [...],        (responder)
          "referencia": "...",       (baixar)
          "limite_bytes": 52428800,  (baixar)
          "config": {...},
          "credencial": {...} | null
        }

    saída padrão:
        ferramenta -> uma linha JSON {"ok": true, "resultados": [...],
                      "texto": "..." | null}
        responder  -> uma linha JSON {"ok": true, "texto": "...",
                      "arquivos": [{"nome", "referencia"}]}
        baixar     -> uma linha JSON {"ok": true, "nome": "...", "tamanho": N}
                      seguida dos bytes do arquivo
        falha      -> uma linha JSON {"ok": false, "erro": "<código>", ...}

O código da Fonte pode usar print à vontade: durante a execução a
saída padrão dela vai para a saída de erro, que o Lion descarta.
A mensagem de uma exceção da Fonte nunca é devolvida, porque pode
conter dados da origem ou segredos; só o tipo e a linha.
"""

import inspect
import json
import os
import sys
import traceback


MAX_RESULTADOS = 10
MAX_TEXTO_TRECHO = 4000
MAX_NOME = 255
MAX_REFERENCIA = 2000
MAX_TEXTO_LIVRE = 20000
MAX_ARQUIVOS_RESPOSTA = 10


def _responder(saida, dados: dict, conteudo: bytes | None = None) -> None:
    saida.write(json.dumps(dados, ensure_ascii=False).encode("utf-8") + b"\n")
    if conteudo:
        saida.write(conteudo)
    saida.flush()


def _local_do_erro(pasta_fonte: str) -> str | None:
    """Arquivo e linha do erro dentro da Fonte, sem a mensagem."""

    _, _, tb = sys.exc_info()
    local = None
    raiz = os.path.normcase(os.path.abspath(pasta_fonte))
    for quadro in traceback.extract_tb(tb):
        caminho = os.path.normcase(os.path.abspath(quadro.filename))
        if caminho.startswith(raiz + os.sep):
            relativo = os.path.relpath(caminho, raiz).replace("\\", "/")
            local = f"{relativo}:{quadro.lineno}"
    return local


def _funcao_da_fonte(fonte, nome: str):
    """Só funções definidas no próprio fonte.py (não importadas)."""

    funcao = getattr(fonte, nome, None)
    if not inspect.isfunction(funcao) or getattr(funcao, "__module__", None) != "fonte":
        return None
    return funcao


def _chamar(funcao, argumento, contexto: dict):
    """Chama a função com 1 argumento ou com (argumento, contexto)."""

    try:
        parametros = inspect.signature(funcao).parameters
    except (TypeError, ValueError):
        parametros = {}
    if len(parametros) >= 2:
        return funcao(argumento, contexto)
    return funcao(argumento)


def _normalizar_resultados(bruto) -> list[dict]:
    if not isinstance(bruto, (list, tuple)):
        raise TypeError("buscar deve devolver uma lista")

    resultados = []
    for item in list(bruto)[:MAX_RESULTADOS]:
        if not isinstance(item, dict):
            raise TypeError("cada resultado deve ser um dicionário")
        texto = item.get("texto")
        arquivo = item.get("arquivo")
        if not isinstance(texto, str) or not isinstance(arquivo, str) or not arquivo.strip():
            raise TypeError("resultado sem 'texto' ou 'arquivo'")
        referencia = item.get("referencia", arquivo)
        if not isinstance(referencia, str) or not referencia:
            raise TypeError("'referencia' deve ser texto")
        if len(referencia) > MAX_REFERENCIA:
            raise ValueError("'referencia' longa demais")
        resultados.append(
            {
                "texto": texto[:MAX_TEXTO_TRECHO],
                "arquivo": arquivo.strip()[:MAX_NOME],
                "referencia": referencia,
            }
        )
    return resultados


def _normalizar_ferramenta(bruto) -> dict:
    """Uma ferramenta devolve lista de trechos ou texto simples."""

    if bruto is None:
        return {"resultados": [], "texto": ""}
    if isinstance(bruto, str):
        return {"resultados": [], "texto": bruto[:MAX_TEXTO_LIVRE]}
    return {"resultados": _normalizar_resultados(bruto), "texto": None}


def _normalizar_resposta(bruto) -> dict:
    """responder devolve texto ou {"texto", "arquivos": [{"nome", "referencia"}]}."""

    if isinstance(bruto, str):
        return {"texto": bruto[:MAX_TEXTO_LIVRE], "arquivos": []}
    if not isinstance(bruto, dict):
        raise TypeError("responder deve devolver texto ou dicionário")
    texto = bruto.get("texto")
    if not isinstance(texto, str):
        raise TypeError("responder sem 'texto'")
    arquivos = []
    for item in list(bruto.get("arquivos") or [])[:MAX_ARQUIVOS_RESPOSTA]:
        if not isinstance(item, dict):
            raise TypeError("cada arquivo deve ser um dicionário")
        referencia = item.get("referencia")
        nome = item.get("nome") or (referencia.replace("\\", "/").rsplit("/", 1)[-1] if isinstance(referencia, str) else None)
        if not isinstance(referencia, str) or not referencia or not isinstance(nome, str) or not nome.strip():
            raise TypeError("arquivo sem 'nome' ou 'referencia'")
        if len(referencia) > MAX_REFERENCIA:
            raise ValueError("'referencia' longa demais")
        arquivos.append({"nome": nome.strip()[:MAX_NOME], "referencia": referencia})
    return {"texto": texto[:MAX_TEXTO_LIVRE], "arquivos": arquivos}


def _historico(bruto) -> list[dict]:
    historico = []
    for item in list(bruto or [])[-10:]:
        if isinstance(item, dict) and item.get("papel") in ("usuario", "assistente"):
            historico.append({"papel": item["papel"], "texto": str(item.get("texto") or "")})
    return historico


def _normalizar_download(bruto, referencia: str, limite: int) -> tuple[str, bytes]:
    nome = None
    conteudo = bruto
    if isinstance(bruto, tuple) and len(bruto) == 2:
        nome, conteudo = bruto
    if isinstance(conteudo, bytearray):
        conteudo = bytes(conteudo)
    if not isinstance(conteudo, bytes):
        raise TypeError("baixar deve devolver bytes ou (nome, bytes)")
    if len(conteudo) > limite:
        raise OverflowError("arquivo maior que o limite")
    if not isinstance(nome, str) or not nome.strip():
        nome = referencia.replace("\\", "/").rsplit("/", 1)[-1]
    return nome.strip()[:MAX_NOME], conteudo


def main() -> int:
    saida = sys.stdout.buffer
    # Qualquer print da Fonte vai para a saída de erro, que é descartada.
    sys.stdout = sys.stderr

    try:
        pedido = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        _responder(saida, {"ok": False, "erro": "pedido_invalido"})
        return 2

    pasta_fonte = pedido.get("pasta_fonte") or ""
    operacao = pedido.get("operacao")
    contexto = {
        "config": pedido.get("config") or {},
        "credencial": pedido.get("credencial"),
    }

    # -I não coloca nenhuma pasta no sys.path: a da Fonte entra aqui.
    sys.path.insert(0, pasta_fonte)

    try:
        import fonte  # noqa: PLC0415  (módulo da TI)
    except Exception as erro:
        _responder(
            saida,
            {"ok": False, "erro": "importacao", "tipo": type(erro).__name__, "local": _local_do_erro(pasta_fonte)},
        )
        return 1

    try:
        if operacao == "ferramenta":
            nome = str(pedido.get("funcao") or "")
            permitidas = pedido.get("permitidas") or []
            funcao = _funcao_da_fonte(fonte, nome) if nome in permitidas else None
            if funcao is None or nome in ("baixar", "responder") or nome.startswith("_"):
                _responder(saida, {"ok": False, "erro": "operacao_invalida"})
                return 2
            pergunta = str(pedido.get("pergunta") or "")
            dados = _normalizar_ferramenta(_chamar(funcao, pergunta, contexto))
            _responder(saida, {"ok": True, **dados})
            return 0

        if operacao == "responder":
            funcao = _funcao_da_fonte(fonte, "responder")
            if funcao is None:
                _responder(saida, {"ok": False, "erro": "operacao_invalida"})
                return 2
            contexto["historico"] = _historico(pedido.get("historico"))
            pergunta = str(pedido.get("pergunta") or "")
            _responder(saida, {"ok": True, **_normalizar_resposta(_chamar(funcao, pergunta, contexto))})
            return 0

        if operacao == "baixar":
            referencia = str(pedido.get("referencia") or "")
            limite = int(pedido.get("limite_bytes") or 0)
            funcao = _funcao_da_fonte(fonte, "baixar")
            if funcao is None:
                _responder(saida, {"ok": False, "erro": "operacao_invalida"})
                return 2
            nome, conteudo = _normalizar_download(_chamar(funcao, referencia, contexto), referencia, limite)
            _responder(saida, {"ok": True, "nome": nome, "tamanho": len(conteudo)}, conteudo)
            return 0

        _responder(saida, {"ok": False, "erro": "operacao_invalida"})
        return 2

    except OverflowError:
        _responder(saida, {"ok": False, "erro": "arquivo_grande"})
        return 1
    except Exception as erro:
        _responder(
            saida,
            {"ok": False, "erro": "execucao", "tipo": type(erro).__name__, "local": _local_do_erro(pasta_fonte)},
        )
        return 1


if __name__ == "__main__":
    try:
        codigo = main()
    finally:
        try:
            sys.stderr.flush()
        except Exception:
            pass
    # Encerra sem esperar threads esquecidas pela Fonte.
    os._exit(codigo)
