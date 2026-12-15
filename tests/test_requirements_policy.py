"""Versão fixa obrigatória no requirements.txt de robôs.

Cobre a regra (core/requirements_policy.py) e cada caminho do Lion que
cria versão de robô ou projeto: Publicar, Enviar ZIP, Analisar,
Importar e Template. Nenhum teste usa banco: a sessão é simulada.
"""

import asyncio
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi import HTTPException, UploadFile

from core.requirements_policy import (
    RequirementsPolicyError,
    validate_package_requirements,
    validate_requirements_text,
    validate_zip_requirements,
)

LOOSE = b"requests==2.32.3\npandas\n"
LOOSE_MESSAGE = (
    "requirements.txt, linha 2: `pandas` precisa de versão fixa. "
    "Exemplo: `pandas==2.2.3`."
)
PINNED = b"# deps\nrequests==2.32.3\npandas==2.2.3\n"


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _upload(name: str, data: bytes) -> UploadFile:
    return UploadFile(file=io.BytesIO(data), filename=name)


def _error(text: str) -> str:
    with pytest_raises(RequirementsPolicyError) as caught:
        validate_requirements_text(text)
    return str(caught.exception)


class pytest_raises:
    """assertRaises sem precisar de um TestCase."""

    def __init__(self, kind):
        self.kind = kind
        self.exception = None

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        if kind is None:
            raise AssertionError(f"{self.kind.__name__} não foi levantado")
        if not issubclass(kind, self.kind):
            return False
        self.exception = value
        return True


class RequirementsRuleTests(unittest.TestCase):
    def test_aceita_versao_fixa_extras_hash_comentario_e_continuacao(self):
        validate_requirements_text(
            "\ufeff# comentário\n"
            "\n"
            "requests==2.32.3  # http\n"
            "uvicorn[standard] == 0.32.1\n"
            "pywin32==308\n"
            "Pillow==11.0.0 \\\n"
            "    --hash=sha256:" + "a" * 64 + " \\\n"
            "    --hash=sha256:" + "b" * 64 + "\n"
            "zope.interface==7.2\n"
            "torch==2.5.1+cpu\n"
        )

    def test_arquivo_vazio_e_so_comentarios_sao_aceitos(self):
        validate_requirements_text("")
        validate_requirements_text("# nada\n\n   \n")

    def test_mensagens_do_plano(self):
        self.assertEqual(
            _error("requests==2.32.3\nnumpy==2.1.3\npandas\n"),
            "requirements.txt, linha 3: `pandas` precisa de versão fixa. Exemplo: `pandas==2.2.3`.",
        )
        self.assertEqual(
            _error("a==1\nb==1\nc==1\nrequests>=2.0\n"),
            "requirements.txt, linha 4: `requests>=2.0` não é aceito. Use versão fixa. "
            "Exemplo: `requests==2.32.3`.",
        )
        self.assertEqual(
            _error("--index-url https://pypi.example/simple\n"),
            "requirements.txt, linha 1: `--index-url` não é aceito. "
            "O endereço dos pacotes é configurado no Cheetah.",
        )

    def test_recusa_toda_versao_solta(self):
        for line in (
            "pandas>=2",
            "pandas<=2",
            "pandas<3",
            "pandas>1",
            "pandas~=2.2",
            "pandas!=2.0",
            "pandas===2.2.3",
            "pandas==2.*",
            "pandas>=2,<3",
            "pandas[excel]",
        ):
            with self.subTest(line=line):
                with self.assertRaises(RequirementsPolicyError):
                    validate_requirements_text(line)

    def test_recusa_opcoes_urls_caminhos_e_marcadores(self):
        for line in (
            "-i https://x/simple",
            "--extra-index-url https://x/simple",
            "--index-url=https://x/simple",
            "-f ./wheels",
            "--find-links https://x",
            "--no-index",
            "--trusted-host x",
            "--pre",
            "-r outros.txt",
            "--requirement outros.txt",
            "-c limites.txt",
            "-e .",
            "-e git+https://x/repo.git#egg=pkg",
            "git+https://github.com/x/y.git",
            "https://x/pkg-1.0-py3-none-any.whl",
            "pkg @ https://x/pkg.whl",
            "pkg @ file:///C:/pkg.whl",
            "./libs/pkg",
            "..\\libs\\pkg",
            "C:\\libs\\pkg.whl",
            "pkg.whl",
            'pywin32==308; sys_platform == "win32"',
            "requests==2.32.3 --hash=md5:abc",
        ):
            with self.subTest(line=line):
                with self.assertRaises(RequirementsPolicyError):
                    validate_requirements_text(line)

    def test_credencial_no_endereco_nunca_aparece_na_mensagem(self):
        for line in (
            "--index-url https://usuario:segredo123@pypi.example/simple",
            "--extra-index-url=https://usuario:segredo123@pypi.example/simple",
            "pkg @ https://usuario:segredo123@x/pkg.whl",
            "git+https://usuario:segredo123@x/repo.git",
            "https://usuario:segredo123@x/pkg.whl",
        ):
            with self.subTest(line=line):
                message = _error(line)
                self.assertNotIn("segredo123", message)
                self.assertNotIn("usuario", message)

    def test_continuacao_informa_a_linha_de_inicio(self):
        message = _error("requests==2.32.3\npandas \\\n  >=2\n")
        self.assertTrue(message.startswith("requirements.txt, linha 2:"), message)

    def test_pacote_desconhecido_ganha_exemplo_generico(self):
        self.assertEqual(
            _error("minha-lib\n"),
            "requirements.txt, linha 1: `minha-lib` precisa de versão fixa. "
            "Exemplo: `minha-lib==1.2.3` (use a versão que você testou).",
        )

    def test_arquivo_fora_de_utf8_e_grande_demais(self):
        with self.assertRaises(RequirementsPolicyError):
            validate_package_requirements({"requirements.txt": b"\xff\xfe\x00p"})
        with self.assertRaises(RequirementsPolicyError):
            validate_package_requirements({"requirements.txt": b"# x\n" * 70000})

    def test_pacote_valida_todo_requirements_inclusive_maiusculas_e_subpastas(self):
        validate_package_requirements({"main.py": b"", "requirements.txt": PINNED})
        for name in ("requirements.txt", "src/requirements.txt", "Robo/REQUIREMENTS.TXT"):
            with self.subTest(name=name):
                with self.assertRaises(RequirementsPolicyError) as caught:
                    validate_package_requirements({"main.py": b"", name: b"pandas\n"})
                self.assertTrue(str(caught.exception).startswith(f"{name}, linha 1:"))
        # Outros arquivos .txt não são requirements.
        validate_package_requirements({"dados/requirements.txt.bak": b"pandas\n", "leia.txt": b"pandas"})

    def test_zip_le_so_os_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "robo.zip"
            path.write_bytes(_zip_bytes({"main.py": b"print(1)", "src/requirements.txt": b"pandas\n"}))
            with self.assertRaises(RequirementsPolicyError) as caught:
                validate_zip_requirements(path)
            self.assertIn("src/requirements.txt, linha 1:", str(caught.exception))
            path.write_bytes(_zip_bytes({"main.py": b"print(1)", "requirements.txt": PINNED}))
            validate_zip_requirements(path)


class RequirementsPathTests(unittest.TestCase):
    """Cada caminho do Lion recusa o pacote e mostra a linha."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        build_temp = self.tmp / "build-temp"
        build_temp.mkdir()
        patcher = mock.patch("packaging.project_packager.BUILD_TEMP_REPOSITORY", build_temp)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._tmp.cleanup)

    def test_publicar_do_desenvolvimento(self):
        from releases import service

        def build(_db, _project_id, destination):
            destination.write_bytes(_zip_bytes({"main.py": b"print(1)", "requirements.txt": LOOSE}))
            return SimpleNamespace(package_path=destination, dependencies=[])

        project = SimpleNamespace(id=7)
        with mock.patch.object(service.packager, "build_project_package", side_effect=build):
            with self.assertRaises(HTTPException) as caught:
                service.collect_snapshot(None, project)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(caught.exception.detail, LOOSE_MESSAGE)

    def test_publicar_aceita_versao_fixa(self):
        from releases import service

        def build(_db, _project_id, destination):
            destination.write_bytes(_zip_bytes({"main.py": b"print(1)", "requirements.txt": PINNED}))
            return SimpleNamespace(package_path=destination, dependencies=[])

        with mock.patch.object(service.packager, "build_project_package", side_effect=build):
            dependencies, contents = service.collect_snapshot(None, SimpleNamespace(id=7))
        self.assertEqual(dependencies, [])
        self.assertIn("requirements.txt", contents)

    def test_analisar_pacote(self):
        from robots.import_analysis_service import analyze_robot_package_service

        upload = _upload("robo.zip", _zip_bytes({"main.py": b"print(1)", "requirements.txt": LOOSE}))
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(analyze_robot_package_service(upload))
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(caught.exception.detail, LOOSE_MESSAGE)

    def test_importar_pacote(self):
        from robots import import_service

        session = mock.MagicMock()
        upload = _upload("robo.zip", _zip_bytes({"main.py": b"print(1)", "requirements.txt": LOOSE}))
        with mock.patch.object(import_service, "SessionLocal", return_value=session), \
                mock.patch.object(import_service, "lock_publication"):
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(import_service.import_robot_package_service(upload, None, "main.py", None))
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(caught.exception.detail, LOOSE_MESSAGE)
        session.add.assert_not_called()
        session.commit.assert_not_called()

    def test_enviar_zip(self):
        from robots import upload_service

        repository = self.tmp / "robots"
        repository.mkdir()
        session = mock.MagicMock()
        session.query.return_value.filter.return_value.first.return_value = None
        upload = _upload("robo.zip", _zip_bytes({"main.py": b"print(1)", "requirements.txt": LOOSE}))
        with mock.patch.object(upload_service, "SessionLocal", return_value=session), \
                mock.patch.object(upload_service, "lock_publication"), \
                mock.patch.object(upload_service, "ROBOT_REPOSITORY", repository):
            result = asyncio.run(upload_service.upload_robot_service(upload, None, None))
        self.assertEqual(result, {"status": "error", "message": LOOSE_MESSAGE})
        session.add.assert_not_called()
        session.commit.assert_not_called()
        # A tentativa recusada não deixa o ZIP para trás.
        self.assertEqual([p for p in repository.rglob("*") if p.is_file()], [])

    def test_enviar_template(self):
        from automation_templates.service import salvar_upload_temporario

        upload = _upload("modelo.zip", _zip_bytes({"main.py": b"print(1)", "requirements.txt": LOOSE}))
        with mock.patch("automation_templates.service.tempfile.gettempdir", return_value=str(self.tmp)):
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(salvar_upload_temporario(upload))
        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.detail, LOOSE_MESSAGE)


class DevelopmentTemplateTests(unittest.TestCase):
    def test_modelo_do_desenvolvimento_sugere_versao_fixa(self):
        source = (Path(__file__).resolve().parents[1] / "development" / "repository.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("# requests==2.32.3", source)
        self.assertIn("# pandas==2.2.3", source)
        self.assertNotIn('"# requests\\n"', source)


if __name__ == "__main__":
    unittest.main()
