# ============================================================
# ENVIO DO PACOTE DO ROBÔ PARA O CHEETAH
# ============================================================
#
# requests monta o corpo multipart inteiro em memória quando
# recebe files=. Pacotes grandes (modelos, bases locais) podem
# ter alguns GB, por isso o corpo é transmitido em partes, com
# Content-Length conhecido, sem carregar o arquivo na memória.
#
# O contrato HTTP com o Cheetah não muda: continua sendo um
# multipart/form-data com o campo "file".
# ============================================================

from __future__ import annotations

import os
import shutil
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from core.legacy_compat import LEGACY_RELEASE_MANIFEST, LEGACY_RUNTIME_MANIFEST


# Manifestos SAVANNAZ e o nome legado que o Cheetah em produção
# lê para resolver o entrypoint do Robot.
MANIFESTOS_COMPATIVEIS = (
    ("savannaz-release.json", LEGACY_RELEASE_MANIFEST),
    ("savannaz-runtime.json", LEGACY_RUNTIME_MANIFEST),
)


@contextmanager
def pacote_compativel_cheetah(path: Path) -> Iterator[Path]:
    """
    Entrega ao Cheetah um pacote que ele consegue resolver.

    O Cheetah instalado procura o manifesto pelo nome legado. Sem
    ele, ignora o entrypoint escolhido e executa main.py. Quando o
    pacote só tem o nome SAVANNAZ, uma cópia temporária recebe o
    manifesto também no nome legado, com o mesmo conteúdo. O
    artefato armazenado (Release imutável) nunca é alterado.
    """

    path = Path(path)

    if not zipfile.is_zipfile(path):
        yield path
        return

    with zipfile.ZipFile(path) as pacote:
        nomes = set(pacote.namelist())
        faltando = [
            (canonico, legado, pacote.read(canonico))
            for canonico, legado in MANIFESTOS_COMPATIVEIS
            if canonico in nomes and legado not in nomes
        ]

    if not faltando:
        yield path
        return

    with tempfile.TemporaryDirectory(prefix="savannaz-deploy-") as pasta:
        copia = Path(pasta) / path.name
        shutil.copyfile(path, copia)

        with zipfile.ZipFile(copia, "a", compression=zipfile.ZIP_DEFLATED) as pacote:
            for _canonico, legado, conteudo in faltando:
                pacote.writestr(legado, conteudo)

        yield copia


CHUNK_SIZE = 1024 * 1024

# Tempo mínimo de resposta e taxa conservadora usada para
# escalar o tempo de espera ao tamanho do pacote. O Cheetah
# valida o ZIP inteiro antes de responder.
MIN_READ_TIMEOUT_SECONDS = 60
CONNECT_TIMEOUT_SECONDS = 10
ASSUMED_BYTES_PER_SECOND = 5 * 1024 * 1024


def _quote_filename(filename: str) -> str:
    return filename.replace("\\", "\\\\").replace('"', '\\"')


class MultipartFileStream:
    """
    Corpo multipart/form-data lido sob demanda.

    Expõe read() e __len__() para que requests envie o corpo
    em partes com o Content-Length correto.
    """

    def __init__(
        self,
        *,
        path: str | Path,
        field_name: str,
        filename: str,
        content_type: str,
    ) -> None:
        self.boundary = f"savannaz-{uuid.uuid4().hex}"
        self._path = Path(path)
        self._file_size = os.path.getsize(self._path)
        self._preamble = (
            f"--{self.boundary}\r\n"
            f'Content-Disposition: form-data; name="{field_name}"; '
            f'filename="{_quote_filename(filename)}"\r\n'
            f"Content-Type: {content_type}\r\n"
            "\r\n"
        ).encode("utf-8")
        self._epilogue = f"\r\n--{self.boundary}--\r\n".encode("utf-8")
        self._parts = [self._preamble, None, self._epilogue]
        self._index = 0
        self._offset = 0
        self._file = None

    @property
    def content_type(self) -> str:
        return f"multipart/form-data; boundary={self.boundary}"

    @property
    def file_size(self) -> int:
        return self._file_size

    def __len__(self) -> int:
        return len(self._preamble) + self._file_size + len(self._epilogue)

    def __enter__(self) -> "MultipartFileStream":
        self._file = open(self._path, "rb")
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = CHUNK_SIZE

        output = bytearray()

        while len(output) < size and self._index < len(self._parts):
            part = self._parts[self._index]

            if part is None:
                if self._file is None:
                    raise ValueError("O pacote não foi aberto para envio.")
                data = self._file.read(size - len(output))
                if data:
                    output.extend(data)
                    continue
                self._index += 1
                continue

            chunk = part[self._offset:self._offset + size - len(output)]
            output.extend(chunk)
            self._offset += len(chunk)

            if self._offset >= len(part):
                self._index += 1
                self._offset = 0

        return bytes(output)


def deploy_timeout(file_size: int) -> tuple[int, int]:
    """
    Retorna (conexão, leitura) escalados ao tamanho do pacote.
    """

    scaled = int(file_size / ASSUMED_BYTES_PER_SECOND)

    return (
        CONNECT_TIMEOUT_SECONDS,
        max(MIN_READ_TIMEOUT_SECONDS, MIN_READ_TIMEOUT_SECONDS + scaled),
    )
