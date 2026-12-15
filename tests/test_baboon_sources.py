"""Fontes dos Assistentes: pacote, requirements e leitura das respostas.

O Lion nunca executa o código de uma Fonte: quem executa é a máquina
de IA (Cheetah). Aqui o executor é falso e devolve bytes prontos no
formato do runner. Cobre: validação do ZIP sem executar código,
zip-slip, requirements.txt com versão fixa (o ZIP recusado não fica
gravado), exemplos de docs/baboon aceitos, SHA-256 inválido, recusa
sem máquina de IA, lista de funções permitidas e a leitura das
respostas (ferramenta, responder, baixar, erro e formato inválido).

O runner é do Cheetah, que é quem roda a Fonte (RPA-Agent,
ai_sources/runner_code.py). Lá estão testados: ambiente sem segredos,
tempo limite, limite de saída e erro sem mensagem nos logs
(tests/test_ai_sources_execution.py). Ainda sem teste lá: print da
Fonte sem estragar a resposta e a mensagem da exceção fora da
resposta devolvida ao Lion.
"""

import io
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from baboon import sources

DOCS_BABOON = Path(__file__).resolve().parents[1] / "docs" / "baboon"

SHA = "a" * 64


def _zip(arquivos: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as arquivo_zip:
        for nome, conteudo in arquivos.items():
            arquivo_zip.writestr(nome, conteudo)
    return buffer.getvalue()


def _linha(cabecalho: dict) -> bytes:
    return json.dumps(cabecalho, ensure_ascii=False).encode("utf-8") + b"\n"


class _ExecutorFalso:
    """Devolve a saída pronta e guarda os pedidos recebidos."""

    def __init__(self, saida: bytes):
        self.saida = saida
        self.chamadas: list[tuple] = []

    def __call__(self, sha256, pedido, timeout, limite_saida):
        self.chamadas.append((sha256, pedido, timeout, limite_saida))
        return self.saida


FONTE_SIMPLES = '''
def buscar(pergunta, contexto):
    pasta = contexto["config"].get("rotulo", "x")
    return [{"texto": "achei " + pergunta, "arquivo": pasta + "/manual.txt"}]

def baixar(referencia, contexto):
    return ("manual.txt", ("conteudo de " + referencia).encode("utf-8"))
'''


class _Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="savannaz-fontes-")
        self.env = mock.patch.dict(os.environ, {"SAVANNAZ_ASSISTANTS_STORAGE_DIR": self.pasta})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.pasta, ignore_errors=True)

    def _erro(self, funcao) -> sources.SourceError:
        with self.assertRaises(sources.SourceError) as contexto:
            funcao()
        return contexto.exception

    def _codigo(self, funcao) -> str:
        return self._erro(funcao).code


class SourcePackageTests(_Base):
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

    def test_grava_pelo_sha_e_reaproveita(self):
        conteudo = _zip({"fonte.py": FONTE_SIMPLES})
        primeiro = sources.gravar_pacote(conteudo)
        segundo = sources.gravar_pacote(conteudo)
        self.assertEqual(primeiro.sha256, segundo.sha256)
        self.assertEqual(sources.caminho_pacote(primeiro.sha256).read_bytes(), conteudo)
        self.assertEqual(len(list((Path(self.pasta) / "packages").iterdir())), 1)

    def test_sha_invalido_nao_vira_caminho(self):
        executor = _ExecutorFalso(_linha({"ok": True, "resultados": []}))
        self.assertEqual(
            self._codigo(lambda: sources.buscar("../../x", "oi", {}, None, executor=executor)), "pacote_invalido"
        )
        self.assertEqual(executor.chamadas, [])

    def test_lion_nao_executa_fonte_sem_maquina_de_ia(self):
        self.assertEqual(self._codigo(lambda: sources.buscar(SHA, "oi", {}, None)), "sem_maquina_ia")
        self.assertEqual(
            self._codigo(lambda: sources.responder(SHA, "oi", [], {}, None)), "sem_maquina_ia"
        )
        self.assertEqual(self._codigo(lambda: sources.baixar(SHA, "r", {}, None)), "sem_maquina_ia")
        # O executor local e o runner do Lion não existem mais.
        for nome in ("preparar_pasta", "ambiente_isolado", "_executar", "RUNNER_PATH"):
            self.assertFalse(hasattr(sources, nome), nome)
        self.assertFalse((Path(sources.__file__).parent / "source_runner.py").exists())


class RequirementsTests(_Base):
    def test_sem_requirements_e_aceito(self):
        sources.validar_pacote(_zip({"fonte.py": FONTE_SIMPLES}))

    def test_requirements_com_versao_fixa_e_aceito(self):
        sources.validar_pacote(
            _zip({"fonte.py": FONTE_SIMPLES, "requirements.txt": "# comentário\nrequests==2.32.3\npypdf[crypto]==5.1.0\n"})
        )

    def test_requirements_sem_versao_e_recusado_com_linha_e_exemplo(self):
        erro = self._erro(
            lambda: sources.validar_pacote(
                _zip({"fonte.py": FONTE_SIMPLES, "requirements.txt": "requests==2.32.3\npandas\n"})
            )
        )
        self.assertEqual(erro.code, "requirements_invalido")
        self.assertIn("requirements.txt, linha 2", erro.detail)
        self.assertIn("pandas==", erro.detail)

    def test_versao_solta_endereco_e_subpasta_sao_recusados(self):
        for arquivos in (
            {"requirements.txt": "requests>=2\n"},
            {"requirements.txt": "--index-url https://usuario:senha@exemplo.invalid/simple\n"},
            {"requirements.txt": "git+https://exemplo.invalid/repo.git\n"},
            {"libs/Requirements.TXT": "requests\n"},
        ):
            erro = self._erro(lambda a=arquivos: sources.validar_pacote(_zip({"fonte.py": FONTE_SIMPLES, **a})))
            self.assertEqual(erro.code, "requirements_invalido", arquivos)
            # Um endereço pode levar usuário e senha: nunca é repetido.
            self.assertNotIn("senha", erro.detail)
            self.assertNotIn("exemplo.invalid", erro.detail)

    def test_pacote_recusado_nao_fica_gravado(self):
        conteudo = _zip({"fonte.py": FONTE_SIMPLES, "requirements.txt": "pandas\n"})
        self.assertEqual(self._codigo(lambda: sources.gravar_pacote(conteudo)), "requirements_invalido")
        self.assertFalse((Path(self.pasta) / "packages").exists())

    def test_publicar_versao_devolve_422_com_a_linha(self):
        from baboon import assistants_service

        conteudo = _zip({"fonte.py": FONTE_SIMPLES, "requirements.txt": "requests\n"})
        with mock.patch.object(assistants_service, "_obter_fonte", return_value=mock.Mock(id=1)):
            with self.assertRaises(assistants_service.AssistantServiceError) as contexto:
                assistants_service.publicar_versao(
                    mock.Mock(), mock.Mock(id=1), source_id=1, filename="f.zip", content=conteudo, notes=None
                )
        self.assertEqual(contexto.exception.status_code, 422)
        mensagem = contexto.exception.message
        self.assertIn("O requirements.txt da fonte é inválido.", mensagem)
        self.assertIn("requirements.txt, linha 1", mensagem)
        self.assertIn("requests==", mensagem)
        self.assertFalse((Path(self.pasta) / "packages").exists())

    def test_exemplos_da_documentacao_sao_aceitos(self):
        exemplos = sorted(p for p in DOCS_BABOON.iterdir() if (p / "fonte.py").is_file())
        self.assertGreaterEqual(len(exemplos), 2)
        for pasta in exemplos:
            arquivos = {
                arquivo.relative_to(pasta).as_posix(): arquivo.read_bytes()
                for arquivo in pasta.rglob("*")
                if arquivo.is_file() and "__pycache__" not in arquivo.parts
            }
            with self.subTest(exemplo=pasta.name):
                sources.validar_pacote(_zip(arquivos))

    def test_exemplo_claude_traz_anthropic_com_versao_fixa(self):
        requirements = (DOCS_BABOON / "fonte-responder-claude" / "requirements.txt").read_text(encoding="utf-8")
        self.assertRegex(requirements, r"(?m)^anthropic==\d")


class FunctionsTests(_Base):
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
            erro = self._erro(lambda c=codigo: sources.validar_pacote(_zip({"fonte.py": c})))
            self.assertEqual(erro.code, "fonte_assinatura", codigo)
            self.assertEqual(erro.detail, "buscar")

    def test_rejeita_muitas_funcoes(self):
        codigo = "\n".join(f"def f{i}(texto):\n    return []" for i in range(sources.MAX_TOOLS + 1))
        self.assertEqual(self._codigo(lambda: sources.validar_pacote(_zip({"fonte.py": codigo}))), "fonte_muitas_funcoes")

    def test_responder_vira_modo_responder(self):
        capacidades = sources.validar_pacote(_zip({"fonte.py": "def responder(pergunta):\n    return 'x'\n"}))
        self.assertTrue(capacidades["responder"])
        self.assertEqual(capacidades["tools"], [])

    def test_capacidades_antigas_sem_coluna(self):
        self.assertEqual(sources.capacidades(None), sources.CAPACIDADES_LEGADAS)
        self.assertEqual(sources.capacidades("{quebrado"), sources.CAPACIDADES_LEGADAS)


class ResponseTests(_Base):
    """Leitura, no Lion, da saída que a máquina de IA devolve."""

    def test_ferramenta_monta_pedido_e_le_resultados(self):
        executor = _ExecutorFalso(
            _linha({"ok": True, "resultados": [{"texto": "achei", "arquivo": "rh/manual.txt", "referencia": "rh/manual.txt"}]})
        )
        resultados = sources.buscar(SHA, "férias", {"rotulo": "rh"}, {"api_key": "k"}, executor=executor)
        self.assertEqual(
            resultados, [sources.SearchResult(texto="achei", arquivo="rh/manual.txt", referencia="rh/manual.txt")]
        )
        sha, pedido, timeout, limite = executor.chamadas[0]
        self.assertEqual(sha, SHA)
        self.assertEqual(
            pedido,
            {
                "operacao": "ferramenta",
                "funcao": "buscar",
                "permitidas": ["buscar"],
                "pergunta": "férias",
                "config": {"rotulo": "rh"},
                "credencial": {"api_key": "k"},
            },
        )
        self.assertEqual((timeout, limite), (sources.SEARCH_TIMEOUT_SECONDS, sources.MAX_SEARCH_OUTPUT_BYTES))
        self.assertNotIn("pasta_fonte", pedido)

    def test_ferramenta_com_texto_e_lista_permitida(self):
        executor = _ExecutorFalso(_linha({"ok": True, "resultados": [], "texto": "pastas: rh, ti"}))
        saida = sources.executar_ferramenta(SHA, "listar", ["listar"], "x", {}, None, executor=executor)
        self.assertEqual(saida.texto, "pastas: rh, ti")
        self.assertEqual(saida.resultados, [])
        # Fora da lista permitida, nem chega à máquina de IA.
        self.assertEqual(
            self._codigo(
                lambda: sources.executar_ferramenta(SHA, "segredo", ["listar"], "x", {}, None, executor=executor)
            ),
            "operacao_invalida",
        )
        # Funções de papel fixo e nomes fora do padrão também não,
        # mesmo que apareçam na lista.
        for nome in ("responder", "baixar", "nome com espaço"):
            self.assertEqual(
                self._codigo(
                    lambda n=nome: sources.executar_ferramenta(SHA, n, [n], "x", {}, None, executor=executor)
                ),
                "operacao_invalida",
                nome,
            )
        self.assertEqual(len(executor.chamadas), 1)

    def test_resposta_fora_do_formato(self):
        for saida in (
            b"nao e json\n",
            b"[1, 2]\n",
            _linha({"ok": True, "resultados": 42}),
            _linha({"ok": True, "resultados": [{"texto": "x", "arquivo": "", "referencia": "r"}]}),
            _linha({"ok": True, "resultados": [], "texto": 7}),
        ):
            self.assertEqual(
                self._codigo(lambda s=saida: sources.buscar(SHA, "x", {}, None, executor=_ExecutorFalso(s))),
                "resposta_invalida",
                saida,
            )

    def test_erro_da_fonte_traz_so_tipo_e_local(self):
        saida = _linha({"ok": False, "erro": "execucao", "tipo": "RuntimeError", "local": "fonte.py:3"})
        erro = self._erro(lambda: sources.buscar(SHA, "x", {}, None, executor=_ExecutorFalso(saida)))
        self.assertEqual(erro.code, "execucao")
        self.assertEqual(erro.detail, "RuntimeError em fonte.py:3")

    def test_responder_recebe_historico_e_devolve_arquivos(self):
        executor = _ExecutorFalso(
            _linha({"ok": True, "texto": "resposta", "arquivos": [{"nome": " manual.pdf ", "referencia": "rh/manual.pdf"}]})
        )
        historico = [{"papel": "usuario", "texto": "oi"}, {"papel": "assistente", "texto": "olá"}]
        saida = sources.responder(SHA, "férias?", historico, {"k": "v"}, None, executor=executor)
        self.assertEqual(saida.texto, "resposta")
        self.assertEqual(saida.arquivos, [("manual.pdf", "rh/manual.pdf")])
        _, pedido, timeout, _ = executor.chamadas[0]
        self.assertEqual(pedido["operacao"], "responder")
        self.assertEqual(pedido["historico"], historico)
        self.assertEqual(timeout, sources.RESPONDER_TIMEOUT_SECONDS)

    def test_responder_fora_do_formato(self):
        for cabecalho in (
            {"ok": True, "texto": None},
            {"ok": True, "texto": "x", "arquivos": "a"},
            {"ok": True, "texto": "x", "arquivos": [{"nome": "", "referencia": "r"}]},
        ):
            self.assertEqual(
                self._codigo(
                    lambda c=cabecalho: sources.responder(SHA, "x", [], {}, None, executor=_ExecutorFalso(_linha(c)))
                ),
                "resposta_invalida",
            )

    def test_download_le_cabecalho_e_bytes(self):
        conteudo = "conteudo de rh/manual.txt".encode("utf-8")
        executor = _ExecutorFalso(_linha({"ok": True, "nome": "manual.txt", "tamanho": len(conteudo)}) + conteudo)
        self.assertEqual(sources.baixar(SHA, "rh/manual.txt", {}, None, executor=executor), ("manual.txt", conteudo))
        _, pedido, _, limite = executor.chamadas[0]
        self.assertEqual(pedido["limite_bytes"], sources.MAX_DOWNLOAD_BYTES)
        self.assertEqual(limite, sources.MAX_DOWNLOAD_BYTES + 64 * 1024)

    def test_download_tamanho_errado_ou_acima_do_limite(self):
        errado = _linha({"ok": True, "nome": "a.bin", "tamanho": 3}) + b"12345"
        self.assertEqual(
            self._codigo(lambda: sources.baixar(SHA, "r", {}, None, executor=_ExecutorFalso(errado))),
            "resposta_invalida",
        )
        grande = _linha({"ok": True, "nome": "a.bin", "tamanho": 5000}) + b"x" * 5000
        self.assertEqual(
            self._codigo(
                lambda: sources.baixar(SHA, "r", {}, None, limite_bytes=1000, executor=_ExecutorFalso(grande))
            ),
            "arquivo_grande",
        )


if __name__ == "__main__":
    unittest.main()
