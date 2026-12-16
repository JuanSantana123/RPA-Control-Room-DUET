"""Variáveis usadas pelo código: publicação, importação, upload e Development.

Cada caminho que cria uma RobotVersion grava os nomes que o código Python
lê (``os.getenv("x")`` e afins) e recusa o pacote quando uma variável não
existe. A execução de Development faz a mesma checagem antes de criar a
Execution, para não haver surpresa em produção.
"""

import asyncio
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi import HTTPException, UploadFile

from variables.code_scan import MAX_SCAN_FILE_BYTES
from variables.declarations import MAX_SCAN_TOTAL_BYTES, read_zip_sources, resolve_declared_variables
from variables.rules import VariableRuleError

RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"
PINNED = b"requests==2.32.3\n"


def _reads(*names: str) -> bytes:
    return ("import os\n" + "".join(f'os.getenv("{name}")\n' for name in names)).encode()


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class ResolveDeclaredVariablesTests(unittest.TestCase):
    def test_codigo_sem_leitura_nao_consulta_o_banco(self):
        self.assertEqual(resolve_declared_variables(None, {"main.py": b"print(1)\n"}), [])

    def test_nome_inexistente_usa_a_copy_de_publicacao(self):
        contents = {"main.py": _reads("financeiro_email", "pasta_saida")}
        with mock.patch("variables.declarations._existing_names", return_value={"financeiro_email"}):
            with self.assertRaises(VariableRuleError) as erro:
                resolve_declared_variables(object(), contents)
        self.assertEqual(
            str(erro.exception),
            "A variável `pasta_saida` não existe. Crie em Variáveis antes de publicar.",
        )

    def test_execucao_de_development_diz_executar(self):
        contents = {"main.py": _reads("pasta_saida")}
        with mock.patch("variables.declarations._existing_names", return_value=set()):
            with self.assertRaises(VariableRuleError) as erro:
                resolve_declared_variables(object(), contents, purpose="executar")
        self.assertEqual(
            str(erro.exception),
            "A variável `pasta_saida` não existe. Crie em Variáveis antes de executar.",
        )

    def test_nomes_existentes_voltam_na_ordem_do_codigo(self):
        contents = {"main.py": _reads("Pasta_Saida", "financeiro_email")}
        with mock.patch(
            "variables.declarations._existing_names",
            return_value={"pasta_saida", "financeiro_email"},
        ):
            self.assertEqual(
                resolve_declared_variables(object(), contents),
                ["Pasta_Saida", "financeiro_email"],
            )

    def test_le_so_os_arquivos_python_do_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.zip"
            path.write_bytes(
                _zip_bytes(
                    {
                        "main.py": _reads("a"),
                        "robo/etapa.py": _reads("b"),
                        "dados.csv": b"x",
                        "venv/Lib/site-packages/m.py": _reads("HOME"),
                    }
                )
            )
            self.assertEqual(
                read_zip_sources(path),
                {"main.py": _reads("a"), "robo/etapa.py": _reads("b")},
            )

    def test_arquivo_python_grande_demais_no_zip_e_recusado(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.zip"
            path.write_bytes(_zip_bytes({"main.py": b"#" * (MAX_SCAN_FILE_BYTES + 1)}))
            with self.assertRaises(VariableRuleError):
                read_zip_sources(path)

    def test_codigo_python_grande_demais_no_total_e_recusado(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.zip"
            parte = b"#" * MAX_SCAN_FILE_BYTES
            arquivos = {f"m{i}.py": parte for i in range(MAX_SCAN_TOTAL_BYTES // MAX_SCAN_FILE_BYTES + 1)}
            path.write_bytes(_zip_bytes(arquivos))
            with self.assertRaises(VariableRuleError):
                read_zip_sources(path)


class CatalogTests(unittest.TestCase):
    def test_catalogo_expoe_variaveis_declaradas(self):
        from robots.serializers import serialize_robot_version_catalog_item
        from schemas.robots import RobotVersionCatalogItem

        from datetime import datetime

        version = SimpleNamespace(
            id=1, version=2, filename="r.zip", file_hash="a" * 64,
            published_at=None, created_at=datetime(2026, 12, 15),
            declared_variables=["financeiro_email"],
        )
        item = serialize_robot_version_catalog_item(
            version, current_version=2, publisher=None, source_project=None,
        )
        self.assertEqual(item["declared_variables"], ["financeiro_email"])
        RobotVersionCatalogItem(**item)


class PublishPathTests(unittest.TestCase):
    """Os caminhos que criam RobotVersion recusam variável inexistente."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        build_temp = self.tmp / "build-temp"
        build_temp.mkdir()
        patcher = mock.patch("packaging.project_packager.BUILD_TEMP_REPOSITORY", build_temp)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._tmp.cleanup)

    def _missing(self, *args, **kwargs):
        raise VariableRuleError("A variável `pasta_saida` não existe. Crie em Variáveis antes de publicar.")

    def test_release_recusa_antes_de_mexer_no_catalogo(self):
        from releases import service

        db = mock.MagicMock()
        contents = {"main.py": _reads("pasta_saida")}
        request = SimpleNamespace(preview_token="t", library_versions={})
        with mock.patch.object(service, "resolve_existing", return_value=None), \
                mock.patch.object(service, "collect_snapshot", return_value=([], contents)), \
                mock.patch.object(service, "snapshot_token", return_value="t"), \
                mock.patch.object(service, "resolve_declared_variables", side_effect=self._missing):
            with self.assertRaises(HTTPException) as erro:
                service.prepare_release(db, SimpleNamespace(id=7), request, 1, [])
        self.assertEqual(erro.exception.status_code, 422)
        self.assertIn("`pasta_saida` não existe", erro.exception.detail)
        db.add.assert_not_called()

    def test_importacao_recusa_sem_gravar(self):
        from robots import import_service

        session = mock.MagicMock()
        upload = UploadFile(
            file=io.BytesIO(_zip_bytes({"main.py": _reads("pasta_saida"), "requirements.txt": PINNED})),
            filename="robo.zip",
        )
        with mock.patch.object(import_service, "SessionLocal", return_value=session), \
                mock.patch.object(import_service, "lock_publication"), \
                mock.patch.object(import_service, "resolve_declared_variables", side_effect=self._missing):
            with self.assertRaises(HTTPException) as erro:
                asyncio.run(import_service.import_robot_package_service(upload, None, "main.py", None))
        self.assertEqual(erro.exception.status_code, 422)
        session.add.assert_not_called()
        session.commit.assert_not_called()

    def test_upload_recusa_sem_gravar(self):
        from robots import upload_service

        repository = self.tmp / "robots"
        repository.mkdir()
        session = mock.MagicMock()
        session.query.return_value.filter.return_value.first.return_value = None
        upload = UploadFile(
            file=io.BytesIO(_zip_bytes({"main.py": _reads("pasta_saida")})),
            filename="robo.zip",
        )
        with mock.patch.object(upload_service, "SessionLocal", return_value=session), \
                mock.patch.object(upload_service, "lock_publication"), \
                mock.patch.object(upload_service, "ROBOT_REPOSITORY", repository), \
                mock.patch.object(upload_service, "resolve_declared_variables", side_effect=self._missing):
            resultado = asyncio.run(upload_service.upload_robot_service(upload, None, None))
        self.assertEqual(resultado["status"], "error")
        self.assertIn("`pasta_saida` não existe", resultado["message"])
        session.add.assert_not_called()
        session.commit.assert_not_called()
        self.assertEqual([p for p in repository.rglob("*") if p.is_file()], [])


# ------------------------------------------------------------
# Execução de Development (mesmos dublês da caracterização)
# ------------------------------------------------------------

from tests.test_execution_dispatch_characterization import (  # noqa: E402
    AGENT_ID,
    PROJECT_ID,
    STATUS,
    Resposta,
    despacho,  # noqa: F401  (fixture)
)


def _executar_dev(despacho):
    return despacho.executar(source_type="development", robot_id=None, project_id=PROJECT_ID)


def test_development_com_variavel_inexistente_nao_cria_execucao(despacho):
    despacho.variaveis.side_effect = VariableRuleError(
        "A variável `pasta_saida` não existe. Crie em Variáveis antes de executar."
    )

    assert _executar_dev(despacho) == {
        "status": "error",
        "message": "A variável `pasta_saida` não existe. Crie em Variáveis antes de executar.",
        "project_id": PROJECT_ID,
        "agent_id": AGENT_ID,
    }
    assert despacho.chamadas == []
    despacho.reservar.assert_not_called()
    assert despacho.adicionados == []
    # O ZIP montado para esta tentativa não fica para trás.
    assert not despacho.artefato.exists()


def test_development_reserva_com_as_variaveis_declaradas(despacho):
    despacho.variaveis.return_value = ["financeiro_email"]

    assert _executar_dev(despacho)["status"] == "success"
    assert despacho.reservar.call_args.kwargs["declared_variables"] == ["financeiro_email"]


def test_development_na_fila_guarda_as_variaveis_declaradas(despacho):
    despacho.variaveis.return_value = ["financeiro_email"]
    despacho.respostas[STATUS] = Resposta(payload={"execution_status": "running"})

    assert _executar_dev(despacho)["status"] == "queued"
    assert despacho.adicionados[0].declared_variables == ["financeiro_email"]


def test_robot_publicado_nao_consulta_declaracao_no_despacho(despacho):
    assert despacho.executar()["status"] == "success"
    despacho.variaveis.assert_not_called()
    assert despacho.reservar.call_args.kwargs["declared_variables"] is None


# ------------------------------------------------------------
# Banco descartável
# ------------------------------------------------------------

@pytest.mark.skipif(
    not RUN_DATABASE_TESTS,
    reason="Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)
def test_resolve_confere_no_banco_sem_diferenciar_maiusculas():
    if "savannaz_test" not in os.environ["DATABASE_URL"]:
        pytest.fail("Os testes de banco exigem um banco descartável chamado savannaz_test.")
    from sqlalchemy import text

    import models  # noqa: F401
    from database import SessionLocal, criar_banco, engine
    from models import GlobalVariable

    def reset():
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))

    reset()
    criar_banco()
    db = SessionLocal()
    try:
        db.add(GlobalVariable(name="Financeiro_Email", name_normalized="financeiro_email", value="x", comment=""))
        db.commit()
        contents = {"main.py": _reads("financeiro_EMAIL")}
        assert resolve_declared_variables(db, contents) == ["financeiro_EMAIL"]
        with pytest.raises(VariableRuleError):
            resolve_declared_variables(db, {"main.py": _reads("outra")})
    finally:
        db.close()
        engine.dispose()
        reset()
