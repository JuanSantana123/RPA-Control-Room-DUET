import email.parser
import email.policy
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

from executions.deploy_upload import (
    MIN_READ_TIMEOUT_SECONDS,
    MultipartFileStream,
    deploy_timeout,
)


ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024


def _limits(env: dict[str, str]) -> dict[str, int]:
    clean = {key: value for key, value in os.environ.items() if not key.startswith("SAVANNAZ_ROBOT_PACKAGE_")}
    clean.update(env)
    script = (
        "import json, security.artifacts as a;"
        "print(json.dumps({'upload': a.MAX_UPLOAD_SIZE, 'file': a.MAX_SINGLE_FILE_SIZE,"
        "'extracted': a.MAX_UNCOMPRESSED_SIZE, 'files': a.MAX_ZIP_FILES, 'ratio': a.MAX_COMPRESSION_RATIO}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, env=clean, capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_default_package_limits_accept_large_robot_packages():
    limits = _limits({})

    assert limits == {
        "upload": 2048 * MIB,
        "file": 2048 * MIB,
        "extracted": 4096 * MIB,
        "files": 10_000,
        "ratio": 200,
    }


def test_configured_package_limits_are_applied_and_clamped_to_cheetah_ceiling():
    limits = _limits(
        {
            "SAVANNAZ_ROBOT_PACKAGE_MAX_UPLOAD_MB": "3072",
            "SAVANNAZ_ROBOT_PACKAGE_MAX_FILE_MB": "999999",
            "SAVANNAZ_ROBOT_PACKAGE_MAX_EXTRACTED_MB": "abc",
            "SAVANNAZ_ROBOT_PACKAGE_MAX_FILES": "0",
        }
    )

    assert limits["upload"] == 3072 * MIB
    assert limits["file"] == 8192 * MIB
    assert limits["extracted"] == 4096 * MIB
    assert limits["files"] == 10_000
    # A proteção contra ZIP bomb não é configurável.
    assert limits["ratio"] == 200


def test_lion_ceiling_matches_the_cheetah_runner_ceiling():
    from security import artifacts

    assert artifacts.CHEETAH_MAX_UPLOAD_MB * MIB == 8 * 1024 * MIB
    assert artifacts.CHEETAH_MAX_FILE_MB * MIB == 8 * 1024 * MIB
    assert artifacts.CHEETAH_MAX_EXTRACTED_MB * MIB == 16 * 1024 * MIB
    assert artifacts.CHEETAH_MAX_ZIP_FILES == 100_000


class _CaptureHandler(BaseHTTPRequestHandler):
    captured: dict = {}

    def do_POST(self):  # noqa: N802 - assinatura da biblioteca padrão
        length = int(self.headers["Content-Length"])
        body = self.rfile.read(length)
        _CaptureHandler.captured = {
            "headers": dict(self.headers),
            "body": body,
        }
        payload = b'{"status":"success"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        return


def test_deploy_body_is_streamed_as_standard_multipart(tmp_path: Path):
    package = tmp_path / "robo grande.zip"
    content = os.urandom(3 * MIB + 17)
    package.write_bytes(content)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _CaptureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with MultipartFileStream(
            path=package, field_name="file", filename=package.name, content_type="application/zip"
        ) as body:
            assert len(body) > package.stat().st_size
            response = requests.post(
                f"http://127.0.0.1:{server.server_address[1]}/robots/upload",
                data=body,
                headers={"Authorization": "Bearer teste", "Content-Type": body.content_type},
                timeout=deploy_timeout(body.file_size),
            )
    finally:
        server.shutdown()
        server.server_close()

    assert response.status_code == 200
    captured = _CaptureHandler.captured
    assert "chunked" not in captured["headers"].get("Transfer-Encoding", "")
    raw = (
        f"Content-Type: {captured['headers']['Content-Type']}\r\n\r\n".encode("utf-8")
        + captured["body"]
    )
    message = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(raw)
    parts = list(message.iter_parts())
    assert len(parts) == 1
    assert parts[0].get_param("name", header="content-disposition") == "file"
    assert parts[0].get_filename() == "robo grande.zip"
    assert parts[0].get_payload(decode=True) == content


def test_deploy_timeout_scales_with_package_size():
    assert deploy_timeout(1 * MIB) == (10, MIN_READ_TIMEOUT_SECONDS)
    connect, read = deploy_timeout(2048 * MIB)
    assert connect == 10
    assert read > MIN_READ_TIMEOUT_SECONDS + 300


def test_execution_deploy_no_longer_buffers_the_package_in_memory():
    source = (ROOT / "executions" / "service.py").read_text(encoding="utf-8")
    deploy = source.split('"/robots/upload"', 1)[1].split("except requests.RequestException", 1)[0]

    assert "MultipartFileStream(" in deploy
    assert "files={" not in deploy
    assert "timeout=60" not in deploy


def test_lion_launcher_maps_package_limits_and_update_preserves_them():
    scripts = ROOT / "packaging" / "windows" / "lion" / "scripts"
    launcher = (scripts / "run-lion.ps1").read_text(encoding="utf-8")
    common = (scripts / "Common.ps1").read_text(encoding="utf-8")
    configure = (scripts / "configure-database.ps1").read_text(encoding="utf-8")

    assert "Set-SavannazPackageLimits -Settings $settings" in launcher
    helper = common.split("function Set-SavannazPackageLimits", 1)[1].split("\nfunction ", 1)[0]
    # StrictMode: propriedades opcionais só são lidas pelo helper tolerante.
    assert "Get-SavannazOptionalProperty -InputObject $Settings -Name 'robotPackageLimits'" in helper
    for variable in (
        "SAVANNAZ_ROBOT_PACKAGE_MAX_UPLOAD_MB",
        "SAVANNAZ_ROBOT_PACKAGE_MAX_FILE_MB",
        "SAVANNAZ_ROBOT_PACKAGE_MAX_EXTRACTED_MB",
        "SAVANNAZ_ROBOT_PACKAGE_MAX_FILES",
    ):
        assert variable in helper
    assert "$settings['robotPackageLimits'] = $existingPackageLimits" in configure
    assert configure.index("robotPackageLimits") < configure.index("Write-SavannazJsonFile -Path $settingsPath")
