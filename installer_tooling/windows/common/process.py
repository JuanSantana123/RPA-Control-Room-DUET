from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from .redaction import redact_text


@dataclass(frozen=True, slots=True)
class ProcessResult:
    ok: bool
    exit_code: int
    stdout: str
    stderr: str


def run_verified_process(
    executable: Path,
    arguments: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    secrets: Sequence[str] = (),
    timeout: int = 600,
) -> ProcessResult:
    if not executable.is_file():
        return ProcessResult(False, 127, "", f"Executável ausente: {executable.name}")
    completed = subprocess.run(
        [str(executable), *arguments],
        cwd=cwd,
        env=dict(env) if env else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    return ProcessResult(
        completed.returncode == 0,
        completed.returncode,
        redact_text(completed.stdout, secrets),
        redact_text(completed.stderr, secrets),
    )
