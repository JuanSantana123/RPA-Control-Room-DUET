"""Leitores de PDF escolhíveis: pypdf, pdfminer.six e pypdfium2.

Todo leitor devolve uma Unidade("página", n, texto) por página com
texto, para que os trechos e as citações não mudem com o leitor.
Os PDFs são montados aqui mesmo; nenhum arquivo real é lido.
"""

from __future__ import annotations

import io
import unittest
from pathlib import Path

from baboon import knowledge_extract as extracao

RAIZ = Path(__file__).resolve().parents[1]


def _pdf(paginas: list[str]) -> bytes:
    """PDF mínimo, com uma linha de texto Helvetica em cada página."""

    objetos: list[bytes] = []
    total = len(paginas)
    filhos = " ".join(f"{3 + i * 2} 0 R" for i in range(total))
    objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objetos.append(f"<< /Type /Pages /Kids [{filhos}] /Count {total} >>".encode())
    fonte = 3 + total * 2
    for i, texto in enumerate(paginas):
        conteudo = f"BT /F1 18 Tf 72 720 Td ({texto}) Tj ET".encode()
        objetos.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {fonte} 0 R >> >> /Contents {4 + i * 2} 0 R >>".encode()
        )
        objetos.append(b"<< /Length %d >>\nstream\n" % len(conteudo) + conteudo + b"\nendstream")
    objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    saida = io.BytesIO()
    saida.write(b"%PDF-1.4\n")
    posicoes = []
    for numero, corpo in enumerate(objetos, start=1):
        posicoes.append(saida.tell())
        saida.write(b"%d 0 obj\n" % numero + corpo + b"\nendobj\n")
    inicio_xref = saida.tell()
    saida.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1))
    for posicao in posicoes:
        saida.write(b"%010d 00000 n \n" % posicao)
    saida.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, inicio_xref))
    return saida.getvalue()


def _pdf_com_senha() -> bytes:
    from pypdf import PdfReader, PdfWriter

    escritor = PdfWriter()
    for pagina in PdfReader(io.BytesIO(_pdf(["Segredo"]))).pages:
        escritor.add_page(pagina)
    escritor.encrypt(user_password="falsa-123", owner_password="falsa-456", algorithm="AES-128")
    saida = io.BytesIO()
    escritor.write(saida)
    return saida.getvalue()


class LeitoresDePdfTest(unittest.TestCase):
    def test_lista_de_leitores_e_padrao(self):
        self.assertEqual(extracao.LEITORES_PDF, ("pypdf", "pdfminer", "pypdfium2"))
        self.assertEqual(extracao.LEITOR_PDF_PADRAO, "pypdf")

    def test_cada_leitor_devolve_uma_unidade_por_pagina(self):
        documento = _pdf(["Primeira pagina do manual", "Segunda pagina do manual"])
        for leitor in extracao.LEITORES_PDF:
            with self.subTest(leitor=leitor):
                lido = extracao.extrair("pdf", documento, leitor_pdf=leitor)
                self.assertEqual([(u.tipo, u.numero) for u in lido.unidades], [("página", 1), ("página", 2)])
                self.assertIn("Primeira pagina", lido.unidades[0].texto)
                self.assertIn("Segunda pagina", lido.unidades[1].texto)
                self.assertIsNone(lido.titulo)

    def test_sem_escolha_usa_o_pypdf(self):
        documento = _pdf(["Texto padrao"])
        self.assertEqual(
            extracao.extrair("pdf", documento).unidades,
            extracao.extrair("pdf", documento, leitor_pdf="pypdf").unidades,
        )

    def test_pdf_com_senha_tem_a_mesma_mensagem_em_todo_leitor(self):
        documento = _pdf_com_senha()
        for leitor in extracao.LEITORES_PDF:
            with self.subTest(leitor=leitor):
                with self.assertRaises(extracao.ExtracaoFalhou) as erro:
                    extracao.extrair("pdf", documento, leitor_pdf=leitor)
                self.assertEqual(str(erro.exception), "PDF protegido por senha.")

    def test_pdf_corrompido_tem_a_mesma_mensagem_em_todo_leitor(self):
        for leitor in extracao.LEITORES_PDF:
            with self.subTest(leitor=leitor):
                with self.assertRaises(extracao.ExtracaoFalhou) as erro:
                    extracao.extrair("pdf", b"%PDF-1.4\nisto nao e um pdf", leitor_pdf=leitor)
                self.assertEqual(str(erro.exception), "PDF corrompido ou não suportado.")

    def test_caractere_nulo_sai_do_texto(self):
        # O PostgreSQL não grava \x00.
        self.assertEqual(extracao._paginas(["sal\x00do"]).unidades[0].texto, "saldo")

    def test_leitor_desconhecido_e_recusado(self):
        with self.assertRaises(extracao.ExtracaoFalhou) as erro:
            extracao.extrair("pdf", _pdf(["x"]), leitor_pdf="pymupdf")
        self.assertEqual(str(erro.exception), "Leitor de PDF desconhecido.")

    def test_outro_tipo_ignora_o_leitor(self):
        lido = extracao.extrair("txt", b"linha um\nlinha dois", leitor_pdf="pdfminer")
        self.assertEqual(len(lido.unidades), 2)


class LeitoresFixadosNoPacoteTest(unittest.TestCase):
    PINOS = ("pypdf==7.4.1", "pdfminer.six==20260107", "pypdfium2==5.15.2")

    def test_requirements_fixa_os_tres_leitores(self):
        linhas = (RAIZ / "requirements.txt").read_text(encoding="utf-8").split()
        for pino in self.PINOS:
            self.assertIn(pino, linhas)

    def test_lock_do_instalador_fixa_os_tres_leitores(self):
        linhas = (RAIZ / "packaging" / "windows" / "lion" / "runtime_requirements.lock").read_text(
            encoding="utf-8"
        ).split()
        for pino in self.PINOS:
            self.assertIn(pino, linhas)


if __name__ == "__main__":
    unittest.main()
