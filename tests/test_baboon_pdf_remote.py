"""Leitores locais de PDF rodando na máquina de IA (Cheetah).

O Lion manda o PDF a um pacote interno (fonte.py + requirements.txt com
a versão fixa do leitor). Aqui o fonte.py roda neste processo, com
máquinas falsas e PDFs criados no teste.
"""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import get_args
from unittest import mock

from test_baboon_document_provider import _ComLeitorExterno
from test_baboon_pdf_readers import _pdf, _pdf_com_senha

from baboon import ai_provider, ai_remote, document_provider, pdf_reading, pdf_remote, source_remote, sources
from baboon import knowledge_extract as extracao
from baboon.sources import SourceError
from models.assistants import ASSISTANT_RUN_STEP_KINDS
from schemas.baboon_assistants import AssistantRunStepKind

RAIZ = Path(__file__).resolve().parents[1]
LEITORES = extracao.LEITORES_PDF
# Guardado antes de a base dos testes trocar por um falso.
BAIXAR_DE_VERDADE = sources.baixar


class _Maquina:
    """Executor falso: roda o fonte.py do pacote e embala como o Cheetah."""

    def __init__(self, leitor="pypdf", falhas=(), resposta=None, cheios=0):
        espaco: dict = {"__name__": "fonte"}
        _, conteudo = pdf_remote.pacote(leitor)
        with zipfile.ZipFile(io.BytesIO(conteudo)) as arquivo:
            exec(compile(arquivo.read("fonte.py"), "fonte.py", "exec"), espaco)
        self.fonte, self.falhas, self.resposta, self.cheios = espaco, list(falhas), resposta, cheios
        self.pedidos: list[dict] = []
        self.hashes: list[str] = []

    def todos_cheios(self):
        self.cheios -= 1
        return self.cheios >= 0

    def __call__(self, sha256, pedido, timeout, limite_saida):
        self.pedidos.append(pedido)
        self.hashes.append(sha256)
        if self.falhas:
            raise SourceError(self.falhas.pop(0))
        conteudo = self.resposta
        if conteudo is None:
            _, conteudo = self.fonte["baixar"](
                pedido["referencia"], {"config": pedido["config"], "credencial": pedido["credencial"]})
        return json.dumps({"ok": True, "nome": "pdf.json", "tamanho": len(conteudo)}).encode() + b"\n" + conteudo


class _ComPasta(unittest.TestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        troca = mock.patch.object(ai_remote, "caminho_pacote", lambda sha: Path(tmp.name) / f"{sha}.zip")
        troca.start()
        self.addCleanup(troca.stop)

    def _ler(self, maquina, leitor="pypdf", conteudo=None, **extra):
        return pdf_remote.ler_pdf(maquina, leitor, conteudo if conteudo is not None else _pdf(["x"]),
                                  dormir=lambda segundos: None, **extra)


class PacoteTests(unittest.TestCase):
    def test_pacote_e_sempre_igual_e_aceito_como_fonte(self):
        for leitor in LEITORES:
            with self.subTest(leitor=leitor):
                pdf_remote.pacote.cache_clear()
                primeiro = pdf_remote.pacote(leitor)
                pdf_remote.pacote.cache_clear()
                self.assertEqual(primeiro, pdf_remote.pacote(leitor))
                with zipfile.ZipFile(io.BytesIO(primeiro[1])) as arquivo:
                    self.assertEqual(sorted(arquivo.namelist()), ["fonte.py", "requirements.txt"])

    def test_versoes_sao_as_mesmas_do_lion(self):
        lock = (RAIZ / "packaging/windows/lion/runtime_requirements.lock").read_text(encoding="utf-8").split()
        for leitor, linhas in pdf_remote.REQUISITOS.items():
            for linha in linhas:
                with self.subTest(leitor=leitor, linha=linha):
                    self.assertRegex(linha, r"^[A-Za-z0-9_.-]+==\S+$")
                    self.assertIn(linha, lock)
        self.assertEqual(set(pdf_remote.REQUISITOS), set(LEITORES))


class LeituraTests(_ComPasta):
    def test_le_igual_ao_lion(self):
        documento = _pdf(["Primeira pagina", "", "Terceira pagina"])
        for leitor in LEITORES:
            with self.subTest(leitor=leitor):
                self.assertEqual(
                    self._ler(_Maquina(leitor), leitor, documento),
                    extracao.extrair("pdf", documento, leitor_pdf=leitor))

    def test_problema_do_arquivo_tem_a_mesma_mensagem_do_lion(self):
        for leitor in LEITORES:
            for documento in (_pdf_com_senha(), b"%PDF-1.4\nisto nao e um pdf"):
                with self.subTest(leitor=leitor, tamanho=len(documento)):
                    with self.assertRaises(extracao.ExtracaoFalhou) as local:
                        extracao.extrair("pdf", documento, leitor_pdf=leitor)
                    with self.assertRaises(extracao.ExtracaoFalhou) as remoto:
                        self._ler(_Maquina(leitor), leitor, documento)
                    self.assertEqual(str(remoto.exception), str(local.exception))
                    self.assertNotIsInstance(remoto.exception, pdf_remote.LeitorIndisponivel)

    def test_pdf_nao_vai_dentro_do_pacote(self):
        maquina = _Maquina()
        self._ler(maquina)
        self.assertEqual(maquina.hashes, [pdf_remote.pacote("pypdf")[0]])
        self.assertIn("documento", maquina.pedidos[0]["credencial"])

    def test_espera_vaga_e_tenta_de_novo(self):
        maquina = _Maquina(falhas=["device_ocupado"], cheios=2)
        self.assertEqual(len(self._ler(maquina).unidades), 1)
        self.assertEqual(len(maquina.pedidos), 2)

    def test_fila_tem_prazo(self):
        agora = iter(range(0, 100_000, 100))
        with self.assertRaisesRegex(pdf_remote.LeitorIndisponivel, "ocupadas"):
            self._ler(_Maquina(cheios=10_000), relogio=lambda: next(agora))

    def test_falhas_da_maquina_sao_claras(self):
        casos = {
            "sem_maquina_ia": "Nenhuma máquina de IA",
            "pedido_grande": r"1\.0\.14",
            "tempo_esgotado": "tempo",
            "ambiente_falhou": "instalar",
            "senha_incorreta": "conta",
            "execucao": "execucao",
        }
        for codigo, texto in casos.items():
            with self.subTest(codigo=codigo):
                with self.assertRaisesRegex(pdf_remote.LeitorIndisponivel, texto):
                    self._ler(_Maquina(falhas=[codigo]))

    def test_pdf_acima_do_limite_nao_e_enviado(self):
        maquina = _Maquina()
        with mock.patch.object(pdf_remote, "MAX_PDF_BYTES", 10):
            with self.assertRaisesRegex(pdf_remote.LeitorIndisponivel, "grande"):
                self._ler(maquina)
        self.assertEqual(maquina.pedidos, [])

    def test_resposta_estranha_e_recusada(self):
        for resposta in (b"", b"[]", b"{}", b"\xff", b'{"paginas": "x"}', b'{"paginas": [1]}',
                         b'{"falha": "<b>outra</b>"}', b'{"paginas": ["\\ud800"]}'):
            with self.subTest(resposta=resposta):
                with self.assertRaises(pdf_remote.LeitorIndisponivel) as erro:
                    self._ler(_Maquina(resposta=resposta))
                self.assertNotIn("<b>", str(erro.exception))


class ConfiguracaoTests(_ComLeitorExterno):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        troca = mock.patch.object(ai_remote, "caminho_pacote", lambda sha: Path(tmp.name) / f"{sha}.zip")
        troca.start()
        self.addCleanup(troca.stop)
        # O tearDown da base devolve o original.
        sources.baixar = BAIXAR_DE_VERDADE

    def test_cada_leitor_le_na_maquina_e_nao_no_lion(self):
        for leitor in LEITORES:
            with self.subTest(leitor=leitor):
                self._configurar(pdf_reader_location="cheetah", pdf_reader=leitor)
                maquina = _Maquina(leitor)
                with mock.patch.object(pdf_remote, "criar_executor", return_value=maquina), \
                     mock.patch.object(extracao, "extrair", side_effect=AssertionError("leu no Lion")):
                    lido = pdf_reading.extrair(self.db, "pdf", _pdf(["Saldo"]))
                self.assertEqual(lido.unidades[0].texto, "Saldo")
                self.assertEqual(len(maquina.pedidos), 1)

    def test_sem_maquina_o_anexo_avisa_e_nao_le_no_lion(self):
        self._configurar(pdf_reader_location="cheetah", pdf_reader="pypdf")
        troca = mock.patch.object(source_remote, "listar_devices_ia", return_value=[])
        troca.start()
        self.addCleanup(troca.stop)
        erro = self._falha(lambda: self._anexar(nome="nota.pdf", texto=_pdf(["x"])))
        self.assertEqual(erro.status_code, 502)
        self.assertIn("Nenhuma máquina de IA", erro.message)

    def test_a_maquina_que_le_aparece_na_execucao(self):
        # O papel do executor vira a etapa; o banco só aceita os tipos conhecidos.
        self.assertIn(pdf_remote.criar_executor(self.db).papel, ASSISTANT_RUN_STEP_KINDS)
        # A resposta da API tem de aceitar tudo o que o banco aceita.
        self.assertEqual(set(get_args(AssistantRunStepKind)), set(ASSISTANT_RUN_STEP_KINDS))

    def test_cheetah_antigo_que_recusa_o_tamanho_fala_do_pdf(self):
        self._ligar("cheetah")
        with mock.patch.object(document_provider, "ler_pdf",
                               side_effect=ai_provider.ProviderError("pedido_grande_ia")):
            with self.assertRaisesRegex(pdf_remote.LeitorIndisponivel, r"PDF .*1\.0\.14"):
                pdf_reading.extrair(self.db, "pdf", _pdf(["x"]))


if __name__ == "__main__":
    unittest.main()
