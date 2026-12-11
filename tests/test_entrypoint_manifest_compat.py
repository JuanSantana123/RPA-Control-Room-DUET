"""
O Cheetah em produção resolve o entrypoint pelo nome legado do
manifesto. Sem ele, ignora o entrypoint escolhido e executa main.py.
"""

import json
import zipfile
from pathlib import Path

from core.legacy_compat import LEGACY_RELEASE_MANIFEST, LEGACY_RUNTIME_MANIFEST
from executions.deploy_upload import pacote_compativel_cheetah
from packaging.project_packager import RUNTIME_MANIFEST, gravar_runtime_manifest


def test_development_build_writes_runtime_manifest_under_both_names(tmp_path: Path):
    gravar_runtime_manifest(tmp_path, "vigiar.py")

    for nome in (RUNTIME_MANIFEST, LEGACY_RUNTIME_MANIFEST):
        dados = json.loads((tmp_path / nome).read_text(encoding="utf-8"))
        assert dados["entrypoint_path"] == "vigiar.py"


def test_release_package_gets_legacy_manifest_without_touching_stored_artifact(tmp_path: Path):
    manifesto = json.dumps({"entrypoint_path": "vigiar.py"}).encode()
    release = tmp_path / "servicenow_filas.zip"
    with zipfile.ZipFile(release, "w") as pacote:
        pacote.writestr("savannaz-release.json", manifesto)
        pacote.writestr("vigiar.py", "print('ok')")
    original = release.read_bytes()

    with pacote_compativel_cheetah(release) as envio:
        assert envio != release
        with zipfile.ZipFile(envio) as pacote:
            assert pacote.read(LEGACY_RELEASE_MANIFEST) == manifesto
            assert pacote.read("savannaz-release.json") == manifesto
        copia = envio

    assert release.read_bytes() == original
    assert not copia.exists()


def test_package_already_compatible_is_sent_as_is(tmp_path: Path):
    release = tmp_path / "robot.zip"
    with zipfile.ZipFile(release, "w") as pacote:
        pacote.writestr("main.py", "print('ok')")

    with pacote_compativel_cheetah(release) as envio:
        assert envio == release
