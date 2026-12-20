"""Agentes: cada versão publicada guarda o SHA-256 do que foi congelado.

O hash é do snapshot em JSON canônico (chaves ordenadas, sem espaços,
UTF-8). Assim dá para provar depois qual configuração respondeu.
Tudo com banco SQLite em memória e valores falsos.
"""
import hashlib
import json

import test_baboon_agent_profile as perfil

from baboon import assistants_service as service
from models import BaboonAssistantRelease


def _hash(snapshot):
    texto = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


class HashDaVersaoTests(perfil._Conversa):
    def _ultima(self):
        return self.db.query(BaboonAssistantRelease).order_by(BaboonAssistantRelease.id.desc()).first()

    def test_publicar_grava_o_hash_do_snapshot(self):
        self._editar(instructions="Responda curto e claro.")
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        versao = self._ultima()
        self.assertEqual(versao.snapshot_sha256, _hash(versao.snapshot))
        self.assertEqual(len(versao.snapshot_sha256), 64)

    def test_versoes_diferentes_tem_hash_diferente(self):
        self._editar(instructions="Primeira.")
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        primeira = self._ultima().snapshot_sha256
        self._editar(instructions="Segunda.")
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self.assertNotEqual(self._ultima().snapshot_sha256, primeira)
