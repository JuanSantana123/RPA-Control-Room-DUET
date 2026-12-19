"""
Ver detalhes do erro de uma Fonte.

O que a Fonte escreveu fica no Cheetah. O Lion busca só quando alguém que
gerencia os agentes pede, pela etapa (uma etapa = uma máquina), mostra como
texto e audita quem viu, sem guardar o conteúdo.
"""

import json
import unittest
from unittest import mock

import requests

import test_baboon_assistant_runs as execucoes
import test_baboon_assistant_runs_api as rotas
import test_baboon_assistants as base

from baboon import source_errors, source_remote
from baboon import assistants_service as service
from core.request_context import request_id_context
from models import Agent, BaboonAssistantAuditEvent, BaboonAssistantRunStep

PEDIDO = "0f8fad5bd9cb469fa16570867728950e"
PREFIXO = rotas.PREFIXO
SEGREDO_DO_TEXTO = "planilha Preços sem a coluna Total"


# A base dos testes simula a ferramenta; aqui vale a interpretação real.
_EXECUTAR_REAL = service.sources.executar_ferramenta


def _saida(**cabecalho):
    return json.dumps(cabecalho).encode("utf-8") + b"\n"


class _Resposta:
    def __init__(self, status=200, corpo=None, bruto=None):
        self.status_code = status
        self._bruto = bruto if bruto is not None else json.dumps(corpo).encode("utf-8")
        self.lidos = 0
        self.fechada = False

    def iter_content(self, tamanho):
        for inicio in range(0, len(self._bruto), tamanho):
            parte = self._bruto[inicio:inicio + tamanho]
            self.lidos += len(parte)
            yield parte

    def close(self):
        self.fechada = True


def _item(texto=SEGREDO_DO_TEXTO, **campos):
    return {
        "quando": "2026-12-18T12:00:00+00:00", "operacao": "ferramenta",
        "resultado": "execucao", "texto": texto, **campos,
    }


class EtapaDaFonteTests(unittest.TestCase):
    """O que a etapa guarda para o detalhe poder ser buscado depois."""

    # Métodos emprestados: herdar rodaria de novo os testes da base.
    _base = execucoes.AssistantRunsTests
    setUp_base = _base.setUp_base
    tearDown_base = _base.tearDown_base
    setUp = _base.setUp
    tearDown = _base.tearDown
    _role = _base._role
    _user = _base._user
    _status = _base._status
    _maquinas = _base._maquinas
    _com = _base._com
    _etapas = _base._etapas

    def _rodar(self, saida=b"saida", pedido=PEDIDO, executar=None):
        executor = source_remote.ExecutorRemoto(self.db)
        marca = request_id_context.set(pedido)
        try:
            self._com(
                self._maquinas(execucoes._device(base.MAQUINA), executar=executar or (lambda *_a: saida)),
                lambda: executor("a" * 64, {"funcao": "buscar"}, 20, 1000),
            )
        finally:
            request_id_context.reset(marca)
        return executor, self._etapas()[-1]

    def test_etapa_guarda_o_mesmo_id_enviado_ao_cheetah(self):
        enviados = []

        def executar(conversa, *_a):
            enviados.append(conversa._cabecalhos()["X-Request-ID"])
            return b"saida"

        _, etapa = self._rodar(executar=executar)
        self.assertEqual(enviados, [PEDIDO])
        self.assertEqual(etapa.request_id, PEDIDO)

    def test_id_que_o_cheetah_nao_aceita_nao_fica_na_etapa(self):
        for pedido in ("pedido:com:dois:pontos", "a" * 65, None):
            with self.subTest(pedido=pedido):
                _, etapa = self._rodar(pedido=pedido)
                self.assertIsNone(etapa.request_id)

    def test_erro_do_codigo_da_fonte_fecha_a_etapa_como_falhou(self):
        for erro, codigo in (
            ("importacao", "importacao"), ("execucao", "execucao"), ("Erro <b>", "execucao"), (None, "execucao"),
        ):
            with self.subTest(erro=erro):
                executor, etapa = self._rodar(_saida(ok=False, erro=erro))
                self.assertEqual((etapa.status, etapa.error_code), ("falhou", codigo))
                self.assertEqual(executor.ultimo_passo, etapa.id)
                # A máquina atendeu: continua fixada, sem tentar outra.
                self.assertEqual(executor.device_usado, base.MAQUINA)

    def test_saida_com_sucesso_ou_sem_json_continua_ok(self):
        for saida in (_saida(ok=True, texto="x"), b"saida", b"", b"[1]\n", b"\xff\xfe\n"):
            with self.subTest(saida=saida):
                _, etapa = self._rodar(saida)
                self.assertEqual((etapa.status, etapa.error_code), ("ok", None))


class _ComRotas(unittest.TestCase):
    _rotas = rotas.AssistantRunsApiTests
    _base = _rotas._base
    setUp_base = _rotas.setUp_base
    tearDown_base = _rotas.tearDown_base
    _run = _rotas._run
    _etapa = _rotas._etapa
    _role = _rotas._role
    _user = _rotas._user
    _status = _rotas._status
    _como = _rotas._como

    def setUp(self):
        self._rotas.setUp(self)
        maquina = self.db.query(Agent).filter(Agent.agent_id == base.MAQUINA).one()
        self.maquina = maquina
        self.chamadas = []
        self.resposta = _Resposta(corpo={"status": "success", "diagnosticos": [_item()]})

        def get(url, **kwargs):
            self.chamadas.append((url, kwargs))
            if isinstance(self.resposta, Exception):
                raise self.resposta
            return self.resposta

        for patch in (
            mock.patch.object(source_errors, "agent_get", get),
            mock.patch.object(source_errors, "descriptografar_agent_token", lambda t: "claro"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def _falha(self, **campos):
        dados = dict(
            run_id=None, position=1, kind="fonte", name="buscar", agent_id=base.MAQUINA,
            device_name="VM ia-teste", attempt=1, status="falhou", error_code="execucao", request_id=PEDIDO,
        )
        dados.update(campos)
        etapa = BaboonAssistantRunStep(**dados)
        self.db.add(etapa)
        self.db.commit()
        return etapa.id

    def _ver(self, passo, usuario=None):
        return self._como(usuario or self.admin).get(f"{PREFIXO}/admin/run-steps/{passo}/error")

    def _auditoria(self):
        self.db.expire_all()
        return self.db.query(BaboonAssistantAuditEvent).filter(
            BaboonAssistantAuditEvent.event == "source.error_viewed").all()


class VerErroTests(_ComRotas):
    def test_mostra_o_texto_e_audita_sem_o_conteudo(self):
        passo = self._falha()
        resposta = self._ver(passo)
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual(resposta.json(), {
            "step_id": passo, "device_name": "VM ia-teste",
            "items": [{
                "when": "2026-12-18T12:00:00+00:00", "operation": "ferramenta",
                "result": "execucao", "text": SEGREDO_DO_TEXTO,
            }],
        })
        self.assertEqual(resposta.headers["cache-control"], "no-store")
        [(url, kwargs)] = self.chamadas
        self.assertEqual(url, f"https://10.0.0.1:8443/sources/diagnostics/{PEDIDO}")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer claro")
        self.assertEqual(kwargs["fingerprint"], "ab" * 32)
        self.assertTrue(kwargs["stream"])
        self.assertTrue(self.resposta.fechada)
        [evento] = self._auditoria()
        self.assertEqual((evento.outcome, evento.actor_user_id), ("allowed", self.admin.id))
        self.assertIn(str(passo), evento.detail)
        self.assertNotIn("Preços", evento.detail)

    def test_so_quem_gerencia_ve(self):
        passo = self._falha()
        for usuario in (self.ana, self.auditor, self.operador):
            with self.subTest(usuario=usuario.username):
                self.assertEqual(self._ver(passo, usuario).status_code, 403)
        self.assertEqual(self.chamadas, [])

    def test_etapa_sem_detalhe_nao_chama_a_maquina(self):
        self.assertEqual(self._ver(999999).status_code, 404)
        for campos in (
            {"status": "ok", "error_code": None}, {"request_id": None}, {"agent_id": None},
            {"error_code": "device_indisponivel"},
        ):
            with self.subTest(campos=campos):
                self.assertEqual(self._ver(self._falha(**campos)).status_code, 409)
        self.assertEqual(self.chamadas, [])

    def test_maquina_em_manutencao_ainda_mostra(self):
        self.maquina.accepting_work = False
        self.maquina.maintenance_reason = "troca de disco"
        self.db.commit()
        self.assertEqual(self._ver(self._falha()).status_code, 200)

    def test_maquina_removida(self):
        passo = self._falha()
        self.maquina.is_active = 0
        self.db.commit()
        resposta = self._ver(passo)
        self.assertEqual(resposta.status_code, 409)
        self.assertIn("removida", resposta.json()["detail"])
        self.assertEqual(self.chamadas, [])

    def test_cheetah_antigo_pede_atualizacao(self):
        self.resposta = _Resposta(404, {"detail": "Not Found"})
        resposta = self._ver(self._falha())
        self.assertEqual(resposta.status_code, 409)
        self.assertIn("1.0.14", resposta.json()["detail"])

    def test_nada_guardado_e_lista_vazia(self):
        self.resposta = _Resposta(corpo={"status": "success", "diagnosticos": []})
        resposta = self._ver(self._falha())
        self.assertEqual((resposta.status_code, resposta.json()["items"]), (200, []))

    def test_maquina_fora_do_ar_ou_resposta_estranha(self):
        gigante = {"status": "success", "diagnosticos": [_item("x" * 3_000_000)]}
        for nome, resposta in {
            "desligada": requests.exceptions.ConnectTimeout("10.0.0.1 segredo"),
            "erro": _Resposta(500, bruto=b"Traceback segredo"),
            "recusou": _Resposta(401, {"detail": "segredo"}),
            "nao_json": _Resposta(bruto=b"<html>segredo"),
            "formato": _Resposta(corpo={"diagnosticos": [{"texto": ["segredo"]}]}),
            "itens_demais": _Resposta(corpo={"diagnosticos": [_item("segredo")] * 11}),
            "grande": _Resposta(corpo=gigante),
        }.items():
            with self.subTest(nome=nome):
                self.resposta = resposta
                devolvida = self._ver(self._falha())
                self.assertEqual(devolvida.status_code, 502)
                self.assertNotIn("segredo", devolvida.text)
                if nome == "grande":
                    self.assertLess(resposta.lidos, 1_200_000)
        self.assertTrue(all(e.outcome == "error" for e in self._auditoria()))

    def test_texto_passa_pelo_filtro_de_segredos(self):
        self.resposta = _Resposta(corpo={"diagnosticos": [_item("password=abc123 Bearer xyz987\nlinha 2")]})
        texto = self._ver(self._falha()).json()["items"][0]["text"]
        self.assertNotIn("abc123", texto)
        self.assertNotIn("xyz987", texto)
        self.assertIn("\nlinha 2", texto)

    def test_etapas_da_execucao_dizem_se_ha_detalhe(self):
        linha = self._run(self.ana)
        self._falha(run_id=linha.id)
        self._falha(run_id=linha.id, position=2, error_code="device_indisponivel")
        corpo = self._como(self.admin).get(f"{PREFIXO}/runs/{linha.id}").json()
        self.assertEqual([e["has_error_detail"] for e in corpo["steps"]], [True, False])
        # O id do pedido é interno: não vai para a tela.
        self.assertNotIn(PEDIDO, json.dumps(corpo))


class TestarFonteTests(_ComRotas):
    def _testar(self, saida):
        source_remote.limpar_estado()
        marca = request_id_context.set(PEDIDO)
        try:
            with mock.patch.object(service.sources, "executar_ferramenta", _EXECUTAR_REAL), \
                    mock.patch.object(source_remote, "_executar_no_device", lambda *_a: saida), \
                    mock.patch.object(source_remote, "descriptografar_agent_token", lambda t: "claro"):
                return service.testar_fonte(self.db, self.admin, self.fonte.id, "oi")
        finally:
            request_id_context.reset(marca)

    def test_falha_devolve_a_etapa_para_ver_o_erro(self):
        resultado = self._testar(_saida(ok=False, erro="execucao", tipo="KeyError", local="fonte.py:2"))
        self.assertFalse(resultado["ok"])
        self.assertEqual(self._ver(resultado["error_step_id"]).status_code, 200)

    def test_sucesso_nao_devolve_etapa(self):
        self.assertIsNone(self._testar(_saida(ok=True, resultados=[], texto="x"))["error_step_id"])


if __name__ == "__main__":
    unittest.main()
