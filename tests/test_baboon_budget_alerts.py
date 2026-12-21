"""Agentes: e-mail quando o orçamento de IA chega ao limite.

Servidor de e-mail falso neste computador, banco SQLite em memória e
endereços falsos. Nenhum e-mail sai de verdade.
"""

import email
import email.policy
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

from sqlalchemy.orm import sessionmaker

import test_baboon_budgets as base
from fake_mail import FakeSmtp

from baboon import budget_alerts, budgets, usage, usage_store
from mailer.transport import MailError
from models import BaboonAiBudget, EmailSettings, LocaleSettings

AGORA = datetime(2026, 12, 21, 15, 0)


class _Alerta(base._Orcamento):
    def _email(self, **campos):
        dados = {"enabled": True, "to": ["ti@empresa.test"], "subject": "Limite de {{nome}}",
                 "body": "Gasto {{gasto}} de {{limite}} em {{periodo}}"}
        dados.update(campos)
        return dados

    def _servidor(self, porta=25, testado=True):
        self.db.add(EmailSettings(
            id=1, host="127.0.0.1", port=porta, security="none", from_address="robo@empresa.test",
            auth_mode="none", tested_at=datetime(2026, 1, 1) if testado else None,
        ))
        self.db.commit()

    def _rodada(self, agora=AGORA):
        saida = budget_alerts.verificar_orcamentos(sessionmaker(bind=self.db.get_bind()), agora=agora)
        self.db.expire_all()
        return saida

    def _gastar(self, **campos):
        self._uso(created_at=campos.pop("created_at", AGORA), **campos)

    def _falso(self, erro=None):
        enviados = []

        def enviar(servidor, **mensagem):
            enviados.append(mensagem)
            if erro is not None and (erro is True or mensagem["to"] in erro):
                raise MailError("recipient")

        remendo = mock.patch.object(budget_alerts, "send_mail", enviar)
        remendo.start()
        self.addCleanup(remendo.stop)
        return enviados


class EnvioTests(_Alerta):
    def test_envia_o_texto_do_cliente_uma_vez_por_periodo(self):
        orcamento = self._criar(email=self._email(to=["ti@empresa.test", "chefe@empresa.test"]))
        with FakeSmtp() as smtp:
            self._servidor(smtp.port)
            self.assertEqual(self._rodada(), 0)
            self._gastar()
            self.assertEqual(self._rodada(), 1)
            self.assertEqual(self._rodada(), 0)
            self.assertEqual(len(smtp.messages), 2)
            mensagem = email.message_from_bytes(smtp.messages[0], policy=email.policy.default)
            self.assertEqual(mensagem["Subject"], f"Limite de {self.assistente.name}")
            self.assertIn("Gasto 100 tokens de 100 tokens em 21/12/2026", mensagem.get_content())
            self.assertEqual((orcamento.email_status, orcamento.email_attempts), ("sent", 1))
            # Dia seguinte: conta do zero e avisa de novo.
            amanha = AGORA + timedelta(days=1)
            self.assertEqual(self._rodada(amanha), 0)
            self._gastar(created_at=amanha)
            self.assertEqual(self._rodada(amanha), 1)

    def test_desligado_ou_sem_email_configurado_nao_envia(self):
        enviados = self._falso()
        self._criar()
        ligado = self._criar(limit_value="90", email=self._email())
        self._gastar()
        self.assertEqual(self._rodada(), 0)
        self._servidor(testado=False)
        self.assertEqual(self._rodada(), 0)
        self.assertEqual((enviados, ligado.email_period), ([], None))
        # Configurou depois: o aviso do período ainda sai.
        self.db.query(EmailSettings).update({"tested_at": AGORA})
        self.db.commit()
        self.assertEqual(self._rodada(), 1)

    def test_falha_tenta_de_novo_ate_tres_vezes(self):
        self._servidor()
        enviados = self._falso(erro=True)
        orcamento = self._criar(email=self._email())
        self._gastar()
        self.assertEqual(self._rodada(), 0)
        self.assertEqual(self._rodada(AGORA + timedelta(minutes=1)), 0)
        self.assertEqual(len(enviados), 1)
        for minutos in (11, 22, 33, 44):
            self._rodada(AGORA + timedelta(minutes=minutos))
        self.assertEqual((len(enviados), orcamento.email_status, orcamento.email_attempts), (3, "failed", 3))

    def test_falha_de_um_destinatario_nao_repete_para_os_outros(self):
        self._servidor()
        enviados = self._falso(erro=["ruim@empresa.test"])
        orcamento = self._criar(email=self._email(to=["ruim@empresa.test", "ti@empresa.test"]))
        self._gastar()
        self.assertEqual(self._rodada(), 1)
        self._rodada(AGORA + timedelta(minutes=11))
        self.assertEqual((len(enviados), orcamento.email_status), (2, "partial"))

    def test_duas_verificacoes_ao_mesmo_tempo_enviam_uma_vez(self):
        orcamento = self._criar(email=self._email())
        inicio = budgets.inicio_do_periodo("day", AGORA)
        self.assertTrue(budget_alerts._reservar(self.db, orcamento.id, inicio, AGORA))
        self.assertFalse(budget_alerts._reservar(self.db, orcamento.id, inicio, AGORA))

    def test_um_orcamento_com_erro_nao_para_os_outros(self):
        self._servidor()
        enviados = self._falso()
        ruim = self._criar(email=self._email())
        self._criar(limit_value="90", email=self._email())
        self._gastar()
        original = budget_alerts._avisar_um

        def quebra(db, numero, agora):
            if numero == ruim.id:
                raise RuntimeError("falha de teste")
            return original(db, numero, agora)

        with mock.patch.object(budget_alerts, "_avisar_um", quebra):
            self.assertEqual(self._rodada(), 1)
        self.assertEqual(len(enviados), 1)

    def test_nome_com_campo_ou_quebra_de_linha_nao_muda_o_email(self):
        self._servidor()
        enviados = self._falso()
        self.assistente.name = "A {{gasto}}\nBcc: x@empresa.test"
        self.db.commit()
        self._criar(email=self._email())
        self._gastar()
        self._rodada()
        self.assertEqual(enviados[0]["subject"], "Limite de A {{gasto}} Bcc: x@empresa.test")

    def test_valores_seguem_o_idioma_da_ferramenta(self):
        self._servidor()
        enviados = self._falso()
        self._criar(unit="money", currency="USD", limit_value="1500.5", period="month", email=self._email())
        self._gastar(cost=base.Decimal("1600.25"), currency="USD")
        self._rodada()
        self.assertEqual(enviados[0]["text"], "Gasto USD 1.600,25 de USD 1.500,50 em 12/2026")
        self.db.add(LocaleSettings(id=1, default_locale="en"))
        self.db.query(BaboonAiBudget).update({"email_period": None})
        self.db.commit()
        self._rodada()
        self.assertEqual(enviados[1]["text"], "Gasto USD 1,600.25 de USD 1,500.50 em 2026-12")


class ContaDoDiaTests(_Alerta):
    def test_usos_ao_mesmo_tempo_somam_e_o_dia_seguinte_nao(self):
        self._servidor()
        enviados = self._falso()
        self._criar(limit_value="150", email=self._email())
        # Gravado por último, mas com hora anterior à do outro uso.
        self._gastar(created_at=AGORA + timedelta(seconds=1))
        self._gastar()
        self.assertEqual(self._rodada(), 1)
        self._criar(limit_value="250", email=self._email())
        self._gastar(created_at=AGORA + timedelta(days=1))
        self.assertEqual(self._rodada(), 0)
        self.assertEqual(len(enviados), 1)


class CadastroTests(_Alerta):
    def test_recusa_email_errado(self):
        for campos in (
            {"to": []}, {"to": ["sem-arroba"]}, {"to": [f"a{i}@empresa.test" for i in range(21)]},
            {"subject": " "}, {"subject": "a\nb"}, {"subject": "a" * 201}, {"body": " "}, {"body": "a" * 5001},
            {"body": "{{valor}}"}, {"subject": "{{ nome"}, {"subject": "nome}}"},
        ):
            with self.subTest(campos=campos):
                self.assertEqual(self._status(lambda c=campos: self._criar(email=self._email(**c))), 422)
        self.assertEqual(self.db.query(BaboonAiBudget).count(), 0)

    def test_desligar_guarda_o_texto_e_salvar_sem_email_nao_apaga(self):
        orcamento = self._criar(email=self._email(to=["ti@empresa.test", "TI@empresa.test"]))
        self.assertEqual(self._gasto(orcamento)["email"]["to"], ["ti@empresa.test"])
        dados = {"scope": "agent", "assistant_id": self.assistente.id, "period": "day", "unit": "tokens"}
        budgets.salvar(self.db, self.admin, budget_id=orcamento.id, limit_value="100", **dados)
        self.assertTrue(self._gasto(orcamento)["email"]["enabled"])
        budgets.salvar(
            self.db, self.admin, budget_id=orcamento.id, limit_value="100", email=self._email(enabled=False), **dados)
        guardado = self._gasto(orcamento)["email"]
        self.assertEqual((guardado["enabled"], guardado["subject"]), (False, "Limite de {{nome}}"))

    def test_mudar_o_limite_avisa_de_novo_mas_mudar_o_texto_nao(self):
        self._servidor()
        enviados = self._falso()
        orcamento = self._criar(limit_value="50", email=self._email())
        self._gastar()
        self._rodada()
        dados = {"scope": "agent", "assistant_id": self.assistente.id, "period": "day", "unit": "tokens"}
        budgets.salvar(self.db, self.admin, budget_id=orcamento.id, limit_value="50",
                       email=self._email(body="Outro"), **dados)
        self._rodada()
        self.assertEqual(len(enviados), 1)
        budgets.salvar(self.db, self.admin, budget_id=orcamento.id, limit_value="80", **dados)
        self._rodada()
        self.assertEqual(len(enviados), 2)

    def test_auditoria_nao_guarda_enderecos(self):
        self._criar(email=self._email())
        evento = self.db.query(base.BaboonAssistantAuditEvent).filter_by(event="ai_budget.create").one()
        self.assertIn("email=ligado", evento.detail)
        self.assertNotIn("@", evento.detail)


class DisparoTests(_Alerta):
    def _disparos(self):
        disparos = []
        remendo = mock.patch.object(budget_alerts, "_disparar", lambda abrir, agora: disparos.append((abrir, agora)))
        remendo.start()
        self.addCleanup(remendo.stop)
        return disparos

    def _gravar(self):
        gravar = usage_store.gravador(self.db, tipo="conversa", assistente_id=self.assistente.id, provedor=self.provedor)
        gravar(usage.Medida(uso=usage.Uso(entrada_total=90, saida=10), origem="medido"))

    def test_so_confere_depois_do_uso_e_com_email_ligado(self):
        disparos = self._disparos()
        self._criar()
        self._gravar()
        self.assertEqual(disparos, [])
        self._servidor()
        enviados = self._falso()
        self._criar(limit_value="150", email=self._email())
        self.assertEqual(disparos, [])
        self._gravar()
        [(abrir, agora)] = disparos
        # A hora é a da chamada gravada, e o uso dela já está na conta.
        self.assertEqual(agora, self.db.query(base.BaboonAiUsage).order_by(base.BaboonAiUsage.id.desc()).first().created_at)
        self.assertEqual(budget_alerts.verificar_orcamentos(abrir, agora=agora), 1)
        self.assertEqual(len(enviados), 1)

    def test_falha_na_conferencia_nao_derruba_o_uso(self):
        self._criar(email=self._email())
        with mock.patch.object(budget_alerts, "_disparar", side_effect=RuntimeError("sem thread")):
            self._gravar()
        self.assertEqual(self.db.query(base.BaboonAiUsage).count(), 1)


class FilaTests(unittest.TestCase):
    def test_uso_no_meio_da_conferencia_pede_so_mais_uma_por_dia(self):
        comecou, liberar = threading.Event(), threading.Event()
        vistos = []

        def verificar(abrir, agora):
            vistos.append(agora)
            comecou.set()
            liberar.wait(5)

        with mock.patch.object(budget_alerts, "verificar_orcamentos", verificar):
            ontem, segundo = AGORA - timedelta(days=1), timedelta(seconds=1)
            budget_alerts._disparar(None, ontem)
            self.assertTrue(comecou.wait(5))
            trabalho = budget_alerts._thread
            for momento in (ontem + segundo, AGORA + segundo, AGORA):
                budget_alerts._disparar(None, momento)
            liberar.set()
            trabalho.join(5)
        self.assertEqual(vistos, [ontem, ontem + segundo, AGORA + segundo])
        self.assertIsNone(budget_alerts._thread)


if __name__ == "__main__":
    unittest.main()
