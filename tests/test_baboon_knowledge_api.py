"""
Rotas de Conhecimento, anexos do chat e agentes afetados.

O banco é SQLite em memória compartilhado entre threads (StaticPool): as
rotas rodam fora da thread do teste e precisam ver os mesmos dados.
"""

from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine as criar_engine_de_verdade
from sqlalchemy.pool import StaticPool

import test_baboon_assistants as base
import test_baboon_chat_attachments as ca

from api import baboon_assistants as api
from baboon import knowledge_processing as processamento
from models import BaboonKnowledgeDocument

PREFIXO = "/baboon/assistants"


def _engine_compartilhado(url, *args, **kwargs):
    return criar_engine_de_verdade(
        url, poolclass=StaticPool, connect_args={"check_same_thread": False}
    )


class _Api(ca._ComAnexos):
    def setUp(self):
        engine = mock.patch.object(base, "create_engine", _engine_compartilhado)
        engine.start()
        self.addCleanup(engine.stop)
        super().setUp()
        app = FastAPI()
        app.include_router(api.router)
        app.dependency_overrides[api.get_db] = lambda: self.db
        self.quem = {"usuario": self.admin}
        app.dependency_overrides[api.get_usuario_atual] = lambda: self.quem["usuario"]
        self.cliente = TestClient(app)
        self.cliente.__enter__()
        self.addCleanup(self.cliente.__exit__, None, None, None)

    def _como(self, usuario):
        self.quem["usuario"] = usuario
        return self.cliente

    def _criar_base(self, nome="Normas RH", papeis=None):
        resposta = self._como(self.admin).post(
            f"{PREFIXO}/knowledge/bases",
            json={
                "name": nome, "description": "Normas internas",
                "roles": papeis if papeis is not None else [{"role_id": self.rh.id, "level": "ler"}],
            },
        )
        self.assertEqual(resposta.status_code, 201, resposta.text)
        return resposta.json()


class BasesApiTests(_Api):
    def test_cria_lista_edita_e_exclui(self):
        criada = self._criar_base()
        self.assertEqual((criada["chunk_size"], criada["chunk_overlap"], criada["top_k"]), (1200, 150, 5))
        self.assertEqual(criada["my_level"], "promover")
        lista = self._como(self.ana).get(f"{PREFIXO}/knowledge/bases").json()
        self.assertEqual([(b["name"], b["my_level"]) for b in lista], [("Normas RH", "ler")])
        self.assertEqual(self._como(self.bruno).get(f"{PREFIXO}/knowledge/bases").json(), [])
        editada = self._como(self.admin).put(
            f"{PREFIXO}/knowledge/bases/{criada['id']}",
            json={"name": "Normas", "description": None, "chunk_size": 800, "chunk_overlap": 100, "top_k": 3,
                  "roles": []},
        )
        self.assertEqual(editada.status_code, 200, editada.text)
        self.assertEqual(editada.json()["name"], "Normas")
        self.assertEqual(self._como(self.ana).put(
            f"{PREFIXO}/knowledge/bases/{criada['id']}", json={"name": "X", "roles": []},
        ).status_code, 404)
        self.assertEqual(self._como(self.admin).delete(f"{PREFIXO}/knowledge/bases/{criada['id']}").status_code, 204)
        self.assertEqual(self._como(self.admin).get(f"{PREFIXO}/knowledge/bases").json(), [])

    def test_quem_so_usa_nao_cria_base(self):
        resposta = self._como(self.ana).post(f"{PREFIXO}/knowledge/bases", json={"name": "Minha", "roles": []})
        self.assertEqual(resposta.status_code, 403)

    def test_nivel_invalido_e_422_com_mensagem(self):
        resposta = self._como(self.admin).post(
            f"{PREFIXO}/knowledge/bases", json={"name": "B", "roles": [{"role_id": self.rh.id, "level": "dono"}]},
        )
        self.assertEqual(resposta.status_code, 422)


class DocumentosApiTests(_Api):
    def test_arquivo_site_revogar_reprocessar_e_baixar(self):
        criada = self._criar_base(papeis=[{"role_id": self.rh.id, "level": "contribuir"}])
        enviado = self._como(self.ana).post(
            f"{PREFIXO}/knowledge/bases/{criada['id']}/files",
            files={"file": ("ferias.txt", "Férias: 30 dias.".encode(), "text/plain")},
        )
        self.assertEqual(enviado.status_code, 201, enviado.text)
        documento = enviado.json()
        self.assertEqual((documento["kind"], documento["status"]), ("arquivo", "pendente"))
        while processamento.processar_proximo(self.db):
            pass
        self.db.expire_all()
        lista = self._como(self.ana).get(f"{PREFIXO}/knowledge/bases/{criada['id']}/documents").json()
        self.assertEqual([(d["title"], d["status"]) for d in lista], [("ferias.txt", "pronta")])

        baixado = self._como(self.ana).get(f"{PREFIXO}/knowledge/documents/{documento['id']}/file")
        self.assertEqual(baixado.status_code, 200)
        self.assertEqual(baixado.content, "Férias: 30 dias.".encode())
        self.assertEqual(baixado.headers["x-content-type-options"], "nosniff")
        self.assertIn("attachment", baixado.headers["content-disposition"])
        self.assertEqual(self._como(self.bruno).get(
            f"{PREFIXO}/knowledge/documents/{documento['id']}/file").status_code, 404)

        site = self._como(self.ana).post(
            f"{PREFIXO}/knowledge/bases/{criada['id']}/sites", json={"url": "https://intranet.exemplo/normas"},
        )
        self.assertEqual(site.status_code, 201, site.text)
        self.assertEqual(site.json()["kind"], "site")
        self.assertEqual(self._como(self.ana).get(
            f"{PREFIXO}/knowledge/documents/{site.json()['id']}/file").status_code, 409)

        revogado = self._como(self.ana).post(f"{PREFIXO}/knowledge/documents/{documento['id']}/revoke")
        self.assertEqual((revogado.status_code, revogado.json()["status"]), (200, "revogada"))
        self.assertEqual(self._como(self.ana).get(
            f"{PREFIXO}/knowledge/documents/{documento['id']}/file").status_code, 404)
        de_novo = self._como(self.ana).post(f"{PREFIXO}/knowledge/documents/{documento['id']}/reprocess")
        self.assertEqual((de_novo.status_code, de_novo.json()["status"]), (200, "pendente"))

    def test_quem_so_le_nao_envia(self):
        criada = self._criar_base()
        resposta = self._como(self.ana).post(
            f"{PREFIXO}/knowledge/bases/{criada['id']}/files",
            files={"file": ("a.txt", b"texto", "text/plain")},
        )
        self.assertEqual(resposta.status_code, 403)


class AnexosApiTests(_Api):
    def test_anexa_lista_pergunta_baixa_e_remove(self):
        url = f"{PREFIXO}/available/{self.assistente.id}/attachments"
        primeiro = self._como(self.ana).post(url, files={"file": ("nota.txt", b"Saldo: 12 dias.", "text/plain")})
        self.assertEqual(primeiro.status_code, 201, primeiro.text)
        segundo = self._como(self.ana).post(url, files={"file": ("outra.txt", b"Outra nota.", "text/plain")})
        self.assertEqual([a["name"] for a in self._como(self.ana).get(url).json()], ["nota.txt", "outra.txt"])
        self.assertEqual(self._como(self.bruno).get(url).status_code, 404)

        apagado = self._como(self.ana).delete(f"{PREFIXO}/attachments/{segundo.json()['id']}")
        self.assertEqual(apagado.status_code, 204)

        resposta = self._como(self.ana).post(
            f"{PREFIXO}/available/{self.assistente.id}/ask",
            json={"question": "Quanto tenho?", "attachment_ids": [primeiro.json()["id"]]},
        )
        self.assertEqual(resposta.status_code, 200, resposta.text)
        perguntou = resposta.json()
        self.assertIn("Saldo: 12 dias.", self.respostas[-1]["question"])
        conversa = self._como(self.ana).get(f"{PREFIXO}/conversations/{perguntou['conversation']['id']}").json()
        self.assertEqual(conversa["messages"][0]["attachments"][0]["name"], "nota.txt")

        baixado = self._como(self.ana).get(f"{PREFIXO}/attachments/{primeiro.json()['id']}/file")
        self.assertEqual((baixado.status_code, baixado.content), (200, b"Saldo: 12 dias."))
        self.assertEqual(self._como(self.bruno).get(
            f"{PREFIXO}/attachments/{primeiro.json()['id']}/file").status_code, 404)
        self.assertEqual(self._como(self.ana).delete(
            f"{PREFIXO}/attachments/{primeiro.json()['id']}").status_code, 409)

    def test_incorporar_exige_contribuir(self):
        criada = self._criar_base(papeis=[{"role_id": self.rh.id, "level": "ler"}])
        anexo = self._como(self.ana).post(
            f"{PREFIXO}/available/{self.assistente.id}/attachments",
            files={"file": ("nota.txt", b"Saldo: 12 dias.", "text/plain")},
        ).json()
        url = f"{PREFIXO}/attachments/{anexo['id']}/incorporate"
        self.assertEqual(self._como(self.ana).post(url, json={"base_id": criada["id"]}).status_code, 403)
        self._como(self.admin).put(
            f"{PREFIXO}/knowledge/bases/{criada['id']}",
            json={"name": "Normas RH", "roles": [{"role_id": self.rh.id, "level": "contribuir"}]},
        )
        incorporado = self._como(self.ana).post(url, json={"base_id": criada["id"]})
        self.assertEqual(incorporado.status_code, 201, incorporado.text)
        self.assertEqual(incorporado.json()["title"], "nota.txt")
        self.assertIsNotNone(self.db.get(BaboonKnowledgeDocument, incorporado.json()["id"]))

    def test_rascunho_aceita_anexos(self):
        url = f"{PREFIXO}/admin/assistants/{self.assistente.id}/draft/attachments"
        anexo = self._como(self.admin).post(url, files={"file": ("nota.txt", b"Saldo: 3 dias.", "text/plain")})
        self.assertEqual(anexo.status_code, 201, anexo.text)
        self.assertEqual(self._como(self.ana).post(
            url, files={"file": ("x.txt", b"x", "text/plain")}).status_code, 403)
        resposta = self._como(self.admin).post(
            f"{PREFIXO}/admin/assistants/{self.assistente.id}/draft/ask",
            json={"question": "Quanto?", "attachment_ids": [anexo.json()["id"]]},
        )
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIn("Saldo: 3 dias.", self.respostas[-1]["question"])


class AgentesAfetadosApiTests(_Api):
    def test_previa_so_para_quem_gerencia(self):
        atuais = self._como(self.admin).get(f"{PREFIXO}/admin/settings").json()
        atuais.pop("updated_at", None)
        proposta = {**atuais, "answer_deadline_seconds": atuais["answer_deadline_seconds"] + 10}
        resposta = self._como(self.admin).post(f"{PREFIXO}/admin/settings/affected-agents", json=proposta)
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual([a["id"] for a in resposta.json()], [self.assistente.id])
        self.assertIn("Tempo total", resposta.json()[0]["reasons"][0])
        self.assertEqual(self._como(self.ana).post(
            f"{PREFIXO}/admin/settings/affected-agents", json=proposta).status_code, 403)


class ResponsavelApiTests(_Api):
    def test_lista_so_usuarios_ativos_para_quem_edita(self):
        self.bruno.is_active = False
        self.db.commit()
        resposta = self._como(self.admin).get(f"{PREFIXO}/admin/owner-options")
        self.assertEqual(resposta.status_code, 200, resposta.text)
        ids = [u["id"] for u in resposta.json()]
        self.assertIn(self.admin.id, ids)
        self.assertIn(self.ana.id, ids)
        self.assertNotIn(self.bruno.id, ids)
        self.assertEqual(set(resposta.json()[0]), {"id", "name"})
        self.assertEqual(self._como(self.ana).get(f"{PREFIXO}/admin/owner-options").status_code, 403)
