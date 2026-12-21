"""Agentes: otimização de tokens (etapas ligadas por agente).

Tudo nasce desligado. Ligado, o corte avisa a IA de que falta conteúdo
e o uso registra qual otimização estava ligada.

Tudo com banco SQLite em memória, pasta temporária e valores falsos.
"""

import json
import unittest
from unittest import mock

import httpx2
import test_baboon_agent_profile as perfil
import test_baboon_fallback_providers as reservas

from baboon import ai_provider, optimization
from baboon import assistants_service as service
from baboon import provider_template as moldes
from models import (
    BaboonAiUsage, BaboonAssistantAuditEvent, BaboonAssistantRelease, BaboonConversation, BaboonMessage,
)

Trecho = ai_provider.Excerpt


def _mensagem(*blocos, motivo="end_turn"):
    return {
        "id": "m1", "model": "modelo-x", "stop_reason": motivo, "content": list(blocos),
        "usage": {"input_tokens": 100, "output_tokens": 5},
    }


class CorteDoResultadoTests(unittest.TestCase):
    def test_sem_limite_ou_dentro_dele_fica_igual(self):
        self.assertEqual(optimization.cortar_resultado("abc", None), ("abc", 3))
        self.assertEqual(optimization.cortar_resultado("abc", 3), ("abc", 3))

    def test_corta_e_avisa_com_o_tamanho_real(self):
        texto, guardados = optimization.cortar_resultado("a" * 5000, 1000)
        self.assertEqual(guardados, 1000)
        self.assertTrue(texto.startswith("a" * 1000 + "\n\n[Resultado cortado"))
        self.assertIn("5000", texto)
        self.assertIn("1000", texto)

    def _perguntar(self, resultado, limite):
        fila = [
            _mensagem({"type": "tool_use", "id": "t1", "name": "buscar", "input": {"texto": "x"}}, motivo="tool_use"),
            _mensagem({"type": "text", "text": "Pronto."}),
        ]
        vistos = []

        def handler(request):
            vistos.append(json.loads(request.content))
            return httpx2.Response(200, json=fila.pop(0))

        resposta = ai_provider.responder(
            template=moldes.MOLDE_CLAUDE, api_key="chave-falsa", model="modelo-x",
            base_url="https://ia.exemplo/v1", instructions="", history=[], question="oi",
            tools=[ai_provider.ToolSpec("buscar", "Busca")], executar=lambda nome, texto: resultado,
            transport=httpx2.MockTransport(handler),
            limites=ai_provider.Limites(max_tool_result_chars=limite),
        )
        return resposta, vistos[1]["messages"][-1]["content"][0]["content"]

    def test_a_ia_recebe_o_resultado_cortado(self):
        grande = ai_provider.ToolOutcome(text="z" * 9000, images=["data:image/png;base64,AA"])
        _, visto = self._perguntar(grande, 1000)
        self.assertEqual(visto.count("z"), 1000)
        self.assertIn("Resultado cortado", visto)
        _, inteiro = self._perguntar(grande, None)
        self.assertEqual(inteiro, "z" * 9000)

    def test_trecho_que_a_ia_nao_viu_nao_vira_fonte(self):
        dois = ai_provider.ToolOutcome(excerpts=[Trecho("a" * 900, "a.pdf"), Trecho("b" * 900, "b.pdf")])
        resposta, visto = self._perguntar(dois, 500)
        self.assertEqual([t.arquivo for t in resposta.excerpts], ["a.pdf"])
        self.assertNotIn("b.pdf", visto)
        resposta, _ = self._perguntar(dois, None)
        self.assertEqual(len(resposta.excerpts), 2)


class LimiteNoAgenteTests(reservas._Reservas):
    def _limites_vistos(self):
        original, vistos = service.ai_provider.responder, []

        def responder(**kwargs):
            vistos.append(kwargs["limites"].max_tool_result_chars)
            return original(**kwargs)

        return vistos, mock.patch.object(service.ai_provider, "responder", responder)

    def test_nasce_desligado(self):
        self._salvar()
        vistos, espiao = self._limites_vistos()
        with espiao:
            self._perguntar(self.ana)
        self.assertEqual(vistos, [None])
        self.assertIsNone(self._admin_item(self.admin, self.assistente)["tool_result_max_chars"])

    def test_vale_no_principal_e_na_reserva(self):
        self._salvar(self.openai, tool_result_max_chars=2000)
        vistos, espiao = self._limites_vistos()
        with espiao, self._com_falhas(claude_opus_5_5="limite_provedor"):
            self._perguntar(self.ana)
        self.assertEqual(self.tentados, ["claude-opus-5-5", "gpt-5"])
        self.assertEqual(vistos, [2000])  # só a reserva passa do espião de falhas

    def test_mantem_limpa_recusa_e_duplica(self):
        self._salvar(tool_result_max_chars=2000, publicar=False)
        self._editar()
        self.assertEqual(self.assistente.tool_result_max_chars, 2000)
        copia = service.duplicar_assistente(self.db, self.admin, self.assistente.id)
        self.assertEqual(copia.tool_result_max_chars, 2000)
        self._editar(tool_result_max_chars=None)
        self.assertIsNone(self.assistente.tool_result_max_chars)
        for ruim in (0, 499, 1_000_001, "2000", True, 1.5):
            with self.subTest(valor=ruim):
                self.assertEqual(self._status(lambda r=ruim: self._editar(tool_result_max_chars=r)), 422)

    def test_versao_antiga_sem_o_campo_nao_vira_rascunho_mudado(self):
        self._salvar()
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        versao.snapshot = {k: v for k, v in versao.snapshot.items() if k != "tool_result_max_chars"}
        self.db.commit()
        self.assertFalse(self._admin_item(self.admin, self.assistente)["draft_changed"])
        self._salvar(tool_result_max_chars=2000, publicar=False)
        self.assertTrue(self._admin_item(self.admin, self.assistente)["draft_changed"])

    def test_mudar_audita(self):
        self._salvar(tool_result_max_chars=2000, publicar=False)
        self._salvar(tool_result_max_chars=2000, publicar=False)
        self._salvar(tool_result_max_chars=None, publicar=False)
        eventos = self.db.query(BaboonAssistantAuditEvent).filter(
            BaboonAssistantAuditEvent.event == "assistant.optimization"
        ).all()
        self.assertEqual(len(eventos), 2)
        self.assertIn("2000", eventos[0].detail)

    def test_uso_registra_a_otimizacao_ligada(self):
        from baboon import usage

        def responder(**kwargs):
            usage.anotar(usage.Uso(entrada_total=10, entrada_sem_cache=10, saida=1), modelo_pedido="m",
                         modelo_usado="m", conserto=False, enviado={}, recebido={})
            return ai_provider.Answer(text="ok")

        for limite, esperado in ((None, None), (2000, "resultado=2000")):
            self._salvar(tool_result_max_chars=limite)
            with mock.patch.object(service.ai_provider, "responder", responder):
                self._perguntar(self.ana)
            linha = self.db.query(BaboonAiUsage).order_by(BaboonAiUsage.id.desc()).first()
            self.assertEqual(linha.strategy, esperado)



class EncaixarHistoricoTests(unittest.TestCase):
    def _mensagens(self, *tamanhos):
        return [(i + 1, "user" if i % 2 == 0 else "assistant", chr(97 + i) * t) for i, t in enumerate(tamanhos)]

    def test_sem_limite_ou_cabendo_nada_muda(self):
        mensagens = self._mensagens(10, 10, 10, 10)
        self.assertEqual(optimization.encaixar_historico(mensagens, None), mensagens)
        self.assertEqual(optimization.encaixar_historico(mensagens, 40), mensagens)

    def test_sai_a_mais_antiga_e_nunca_comeca_pela_resposta(self):
        mensagens = self._mensagens(10, 10, 10, 10)
        # 35 deixaria a resposta 2 sem a pergunta 1: a troca sai inteira.
        self.assertEqual([m[0] for m in optimization.encaixar_historico(mensagens, 35)], [3, 4])

    def test_ultima_troca_maior_que_o_limite_vai_cortada_com_aviso(self):
        guardadas = optimization.encaixar_historico(self._mensagens(10, 10, 50, 5000), 1000)
        self.assertEqual([m[0] for m in guardadas], [3, 4])
        self.assertEqual(guardadas[0][2], "c" * 50)
        self.assertTrue(guardadas[1][2].startswith("d" * 950 + "\n"))
        self.assertNotIn("d" * 951, guardadas[1][2])
        self.assertIn("cortada", guardadas[1][2])


class LimiteDoHistoricoTests(perfil._Conversa):
    def _conversar_longo(self, vezes, **campos):
        self._editar(**campos)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        conversa = None
        for numero in range(vezes):
            resposta = self._perguntar(self.ana, conversa, pergunta=f"P{numero} " + "x" * 600)
            conversa = resposta["conversation"]["id"]
        return conversa

    def _perguntas_do_historico(self):
        return [texto[:2] for papel, texto in self.respostas[-1]["history"] if papel == "user"]

    def test_desligado_vale_so_a_quantidade(self):
        self._conversar_longo(4)
        self.assertEqual(self._perguntas_do_historico(), ["P0", "P1", "P2"])

    def test_ligado_corta_pelo_tamanho(self):
        self._conversar_longo(4, history_max_chars=1400)
        self.assertEqual(self._perguntas_do_historico(), ["P1", "P2"])

    def test_resumo_recebe_o_que_o_tamanho_tirou(self):
        # A quantidade (5 trocas) sozinha não tiraria nada da janela.
        self._conversar_longo(4, memory_mode="summary", memory_turns=5, history_max_chars=1000)
        resumos = [r["question"] for r in self.respostas if r["instructions"] == service.INSTRUCOES_DO_RESUMO]
        self.assertEqual(len(resumos), 2)
        self.assertIn("P0 ", resumos[0])
        self.assertNotIn("P1 ", resumos[0])
        self.assertIn("P1 ", resumos[1])
        self.assertNotIn("P0 ", resumos[1])
        historico = self.respostas[-1]["history"]
        self.assertEqual(len(historico), 2)
        self.assertIn("P2 ", historico[0][1])
        self.assertNotIn("P1 ", historico[0][1])

    def test_anexo_antigo_so_usa_o_que_sobrou(self):
        from baboon import chat_attachments

        conversa_id = self._conversar_longo(1, history_max_chars=1000)
        pergunta = self.db.query(BaboonMessage).filter(BaboonMessage.role == "user").one()
        anexo = mock.Mock(status=chat_attachments.PRONTO, extracted_text="z" * 5000, filename="a.txt")
        conversa = self.db.get(BaboonConversation, conversa_id)
        with mock.patch.object(chat_attachments, "da_mensagem", return_value={pergunta.id: [anexo]}):
            com = service._historico_da_conversa(self.db, conversa, 60000, 5, 1000)
            sem = service._historico_da_conversa(self.db, conversa, 60000, 5)
        self.assertLessEqual(sum(len(t) for _, t in com), 1000)
        self.assertIn("z" * 5000, sem[0][1])

    def test_salva_mantem_recusa_duplica_e_rotula(self):
        self._editar(history_max_chars=3000, tool_result_max_chars=2000)
        self._editar()
        self.assertEqual(self.assistente.history_max_chars, 3000)
        self.assertEqual(service.duplicar_assistente(self.db, self.admin, self.assistente.id).history_max_chars, 3000)
        self.assertEqual(optimization.estrategia(self.assistente), "resultado=2000;historico=3000")
        for ruim in (0, 999, 1_000_001, "3000", True):
            with self.subTest(valor=ruim):
                self.assertEqual(self._status(lambda r=ruim: self._editar(history_max_chars=r)), 422)
        eventos = self.db.query(BaboonAssistantAuditEvent).filter(
            BaboonAssistantAuditEvent.event == "assistant.optimization",
            BaboonAssistantAuditEvent.assistant_id == self.assistente.id,
        ).all()
        self.assertEqual(len(eventos), 1)
        self.assertIn("3000", eventos[0].detail)

    def test_versao_antiga_sem_o_campo_nao_vira_rascunho_mudado(self):
        self._conversar_longo(1)
        versao = self.db.get(BaboonAssistantRelease, self.assistente.published_release_id)
        versao.snapshot = {k: v for k, v in versao.snapshot.items() if k != "history_max_chars"}
        self.db.commit()
        self.assertFalse(self._admin_item(self.admin, self.assistente)["draft_changed"])


if __name__ == "__main__":
    unittest.main()
