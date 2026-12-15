"""Fontes dos Assistentes: pacote, isolamento e limites.

Roda o runner de verdade num processo separado. Cobre: validação
do ZIP sem executar código, zip-slip, SHA-256 adulterado, ambiente
limpo (nenhuma variável do servidor chega à Fonte), tempo limite,
mensagem de exceção nunca devolvida, download com tamanho máximo,
leitura das funções públicas (ferramentas) e o modo responder.
"""

import io
import os
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from baboon import sources


def _zip(arquivos: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as arquivo_zip:
        for nome, conteudo in arquivos.items():
            arquivo_zip.writestr(nome, conteudo)
    return buffer.getvalue()


FONTE_SIMPLES = '''
def buscar(pergunta, contexto):
    pasta = contexto["config"].get("rotulo", "x")
    return [{"texto": "achei " + pergunta, "arquivo": pasta + "/manual.txt"}]

def baixar(referencia, contexto):
    return ("manual.txt", ("conteudo de " + referencia).encode("utf-8"))
'''


class SourcePackageTests(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="savannaz-fontes-")
        self.env = mock.patch.dict(os.environ, {"SAVANNAZ_ASSISTANTS_STORAGE_DIR": self.pasta})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.pasta, ignore_errors=True)

    def _codigo(self, funcao):
        with self.assertRaises(sources.SourceError) as contexto:
            funcao()
        return contexto.exception.code

    # -------------------------------------------------------- pacote

    def test_rejeita_pacote_sem_fonte_ou_sem_funcoes(self):
        self.assertEqual(self._codigo(lambda: sources.validar_pacote(b"")), "pacote_vazio")
        self.assertEqual(self._codigo(lambda: sources.validar_pacote(b"nao e zip")), "pacote_nao_zip")
        self.assertEqual(
            self._codigo(lambda: sources.validar_pacote(_zip({"outro.py": "x = 1"}))), "pacote_sem_fonte"
        )
        self.assertEqual(
            self._codigo(lambda: sources.validar_pacote(_zip({"fonte.py": "def _interna(p): pass"}))),
            "fonte_sem_funcoes",
        )
        self.assertEqual(
            self._codigo(lambda: sources.validar_pacote(_zip({"fonte.py": "def ("}))), "fonte_sintaxe"
        )

    def test_validacao_nao_executa_o_codigo(self):
        marcador = os.path.join(self.pasta, "executou.txt")
        codigo = f"open({marcador!r}, 'w').write('x')\n" + FONTE_SIMPLES
        sources.validar_pacote(_zip({"fonte.py": codigo}))
        self.assertFalse(os.path.exists(marcador))

    def test_rejeita_zip_slip(self):
        for nome in ("../fora.py", "/abs.py", "C:/win.py", "a/../../b.py"):
            pacote = _zip({"fonte.py": FONTE_SIMPLES, nome: "x"})
            self.assertEqual(self._codigo(lambda p=pacote: sources.validar_pacote(p)), "pacote_caminho_invalido", nome)

    def test_sha_adulterado_nao_executa(self):
        pacote = sources.gravar_pacote(_zip({"fonte.py": FONTE_SIMPLES}))
        caminho = os.path.join(self.pasta, "packages", f"{pacote.sha256}.zip")
        with open(caminho, "ab") as arquivo:
            arquivo.write(b"adulterado")
        self.assertEqual(
            self._codigo(lambda: sources.buscar(pacote.sha256, "oi", {}, None)), "pacote_alterado"
        )

    def test_sha_invalido_nao_vira_caminho(self):
        self.assertEqual(self._codigo(lambda: sources.buscar("../../x", "oi", {}, None)), "pacote_invalido")

    # ------------------------------------------------------ execução

    def test_busca_e_download(self):
        pacote = sources.gravar_pacote(_zip({"fonte.py": FONTE_SIMPLES}))
        resultados = sources.buscar(pacote.sha256, "férias", {"rotulo": "rh"}, None)
        self.assertEqual(len(resultados), 1)
        self.assertEqual(resultados[0].texto, "achei férias")
        self.assertEqual(resultados[0].arquivo, "rh/manual.txt")
        # referencia padrão = arquivo
        self.assertEqual(resultados[0].referencia, "rh/manual.txt")

        nome, conteudo = sources.baixar(pacote.sha256, "rh/manual.txt", {}, None)
        self.assertEqual(nome, "manual.txt")
        self.assertEqual(conteudo, "conteudo de rh/manual.txt".encode("utf-8"))

    def test_fonte_recebe_ambiente_limpo(self):
        codigo = '''
import os
def buscar(pergunta):
    nomes = sorted(os.environ)
    vazou = [n for n in ("DATABASE_URL", "SAVANNAZ_SEGREDO_TESTE") if n in os.environ]
    return [{"texto": ",".join(vazou) or "limpo", "arquivo": "env"}]
def baixar(referencia):
    return b""
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        with mock.patch.dict(os.environ, {"SAVANNAZ_SEGREDO_TESTE": "nao-pode-vazar"}):
            resultados = sources.buscar(pacote.sha256, "x", {}, None)
        self.assertEqual(resultados[0].texto, "limpo")

    def test_print_na_fonte_nao_corrompe_resposta(self):
        codigo = '''
def buscar(pergunta):
    print("barulho no stdout")
    return [{"texto": "ok", "arquivo": "a.txt"}]
def baixar(referencia):
    return b""
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        self.assertEqual(sources.buscar(pacote.sha256, "x", {}, None)[0].texto, "ok")

    def test_tempo_limite(self):
        codigo = '''
import time
def buscar(pergunta):
    time.sleep(30)
def baixar(referencia):
    return b""
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        self.assertEqual(
            self._codigo(lambda: sources.buscar(pacote.sha256, "x", {}, None, timeout=2)), "tempo_esgotado"
        )

    def test_erro_da_fonte_nao_devolve_mensagem(self):
        codigo = '''
def buscar(pergunta):
    raise RuntimeError("senha=super-secreta")
def baixar(referencia):
    return b""
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        with self.assertRaises(sources.SourceError) as contexto:
            sources.buscar(pacote.sha256, "x", {}, None)
        self.assertEqual(contexto.exception.code, "execucao")
        self.assertNotIn("super-secreta", contexto.exception.detail or "")
        self.assertIn("RuntimeError", contexto.exception.detail or "")
        self.assertNotIn(self.pasta, contexto.exception.detail or "")

    def test_download_acima_do_limite(self):
        codigo = '''
def buscar(pergunta):
    return []
def baixar(referencia):
    return ("grande.bin", b"x" * 5000)
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        self.assertEqual(
            self._codigo(lambda: sources.baixar(pacote.sha256, "r", {}, None, limite_bytes=1000)), "arquivo_grande"
        )

    def test_resposta_fora_do_formato(self):
        codigo = '''
def buscar(pergunta):
    return 42
def baixar(referencia):
    return b""
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        self.assertIn(self._codigo(lambda: sources.buscar(pacote.sha256, "x", {}, None)), {"resposta_invalida", "execucao"})

    # ------------------------------------------------- funções (ferramentas)

    def test_le_funcoes_publicas_sem_executar(self):
        codigo = '''
import os

def buscar(texto, contexto):
    """Procura nos manuais."""
    return []

def listar(texto):
    """Lista as pastas."""
    return "a, b"

def _ajuda(x):
    return x

def baixar(referencia):
    return b""

class Coisa:
    def metodo(self, x):
        return x
'''
        capacidades = sources.validar_pacote(_zip({"fonte.py": codigo}))
        self.assertEqual(
            capacidades["tools"],
            [{"name": "buscar", "description": "Procura nos manuais."}, {"name": "listar", "description": "Lista as pastas."}],
        )
        self.assertFalse(capacidades["responder"])
        self.assertTrue(capacidades["baixar"])

    def test_rejeita_assinatura_e_async(self):
        for codigo in (
            "def buscar(a, b, c):\n    return []",
            "def buscar():\n    return []",
            "async def buscar(texto):\n    return []",
            "def buscar(texto, *, obrigatorio):\n    return []",
        ):
            erro = None
            try:
                sources.validar_pacote(_zip({"fonte.py": codigo}))
            except sources.SourceError as falha:
                erro = falha
            self.assertIsNotNone(erro, codigo)
            self.assertEqual(erro.code, "fonte_assinatura", codigo)
            self.assertEqual(erro.detail, "buscar")

    def test_rejeita_muitas_funcoes(self):
        codigo = "\n".join(f"def f{i}(texto):\n    return []" for i in range(sources.MAX_TOOLS + 1))
        self.assertEqual(self._codigo(lambda: sources.validar_pacote(_zip({"fonte.py": codigo}))), "fonte_muitas_funcoes")

    def test_capacidades_antigas_sem_coluna(self):
        self.assertEqual(sources.capacidades(None), sources.CAPACIDADES_LEGADAS)
        self.assertEqual(sources.capacidades("{quebrado"), sources.CAPACIDADES_LEGADAS)

    def test_ferramenta_com_texto_e_lista_permitida(self):
        codigo = '''
def listar(texto):
    return "pastas: rh, ti"

def segredo(texto):
    return "nao deveria rodar"
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        self.assertEqual(pacote.capabilities["tools"][0]["name"], "listar")
        saida = sources.executar_ferramenta(pacote.sha256, "listar", ["listar"], "x", {}, None)
        self.assertEqual(saida.texto, "pastas: rh, ti")
        self.assertEqual(saida.resultados, [])
        # Fora da lista permitida não roda, nem no servidor nem no runner.
        self.assertEqual(
            self._codigo(lambda: sources.executar_ferramenta(pacote.sha256, "segredo", ["listar"], "x", {}, None)),
            "operacao_invalida",
        )

    # ------------------------------------------------------- responder

    def test_responder_recebe_historico_e_devolve_arquivos(self):
        codigo = '''
def responder(pergunta, contexto):
    papeis = ",".join(m["papel"] for m in contexto["historico"])
    return {
        "texto": f"{pergunta} | {papeis} | {contexto['config'].get('k')}",
        "arquivos": [{"referencia": "rh/manual.pdf"}],
    }

def baixar(referencia):
    return b"pdf"
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        self.assertTrue(pacote.capabilities["responder"])
        self.assertEqual(pacote.capabilities["tools"], [])
        historico = [{"papel": "usuario", "texto": "oi"}, {"papel": "assistente", "texto": "olá"}]
        saida = sources.responder(pacote.sha256, "férias?", historico, {"k": "v"}, None)
        self.assertEqual(saida.texto, "férias? | usuario,assistente | v")
        self.assertEqual(saida.arquivos, [("manual.pdf", "rh/manual.pdf")])

    def test_responder_erro_nao_devolve_mensagem(self):
        codigo = '''
def responder(pergunta):
    raise ValueError("chave=sk-segredo")
'''
        pacote = sources.gravar_pacote(_zip({"fonte.py": codigo}))
        with self.assertRaises(sources.SourceError) as contexto:
            sources.responder(pacote.sha256, "x", [], {}, None)
        self.assertEqual(contexto.exception.code, "execucao")
        self.assertNotIn("sk-segredo", contexto.exception.detail or "")


if __name__ == "__main__":
    unittest.main()
