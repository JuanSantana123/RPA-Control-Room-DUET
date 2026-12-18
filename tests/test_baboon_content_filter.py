"""Filtro de conteúdo dos Agentes: só valores falsos, gerados aqui."""

import unittest

from baboon import content_filter as filtro


def _cpf_falso(base: str) -> str:
    """CPF com dígitos verificadores válidos a partir de 9 dígitos falsos."""

    numeros = [int(d) for d in base]
    for tamanho in (10, 11):
        soma = sum(n * p for n, p in zip(numeros, range(tamanho, 1, -1)))
        resto = (soma * 10) % 11
        numeros.append(0 if resto == 10 else resto)
    return "".join(str(n) for n in numeros)


def _cartao_falso(base: str) -> str:
    """Número que passa no Luhn a partir de dígitos falsos."""

    total = 0
    for i, d in enumerate(reversed(base)):
        n = int(d)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return base + str((10 - total % 10) % 10)


CPF = _cpf_falso("123456789")
CARTAO = _cartao_falso("400000000000000")


def _regras(empresa=None, agente=None):
    return filtro.juntar(empresa, agente)


class TermosBloqueadosTests(unittest.TestCase):
    def test_ignora_maiusculas_e_acentos(self):
        regras = _regras({"blocked_terms": ["salário do diretor"], "mask": []})
        resultado = filtro.conferir_pergunta("Qual o SALARIO   do Diretor?", regras)
        self.assertTrue(resultado.bloqueado)
        self.assertEqual(resultado.motivo, "termo_bloqueado")

    def test_so_palavra_inteira(self):
        regras = _regras({"blocked_terms": ["cu"], "mask": []})
        self.assertFalse(filtro.conferir_pergunta("Fale da cultura da empresa", regras).bloqueado)
        self.assertTrue(filtro.conferir_pergunta("isso é cu.", regras).bloqueado)

    def test_termo_com_simbolos_nao_vira_regex(self):
        regras = _regras({"blocked_terms": ["a.b", "(x"], "mask": []})
        self.assertFalse(filtro.conferir_pergunta("axb", regras).bloqueado)
        self.assertTrue(filtro.conferir_pergunta("veja a.b agora", regras).bloqueado)
        self.assertTrue(filtro.conferir_pergunta("abre (x fecha", regras).bloqueado)

    def test_agente_soma_termos_e_nao_tira_os_da_empresa(self):
        regras = _regras(
            {"blocked_terms": ["demissão"], "mask": []},
            {"blocked_terms": ["bônus"], "mask": [], "topic_terms": []},
        )
        self.assertTrue(filtro.conferir_pergunta("e a demissao?", regras).bloqueado)
        self.assertTrue(filtro.conferir_pergunta("e o bonus?", regras).bloqueado)

    def test_resposta_com_termo_bloqueado_e_recusada(self):
        regras = _regras({"blocked_terms": ["confidencial"], "mask": []})
        resultado = filtro.conferir_resposta("Isto é Confidencial.", regras)
        self.assertTrue(resultado.bloqueado)
        self.assertEqual(resultado.motivo, "termo_bloqueado")


class MascaraTests(unittest.TestCase):
    def test_cpf_valido_com_e_sem_pontuacao(self):
        regras = _regras({"blocked_terms": [], "mask": ["cpf"]})
        formatado = f"{CPF[:3]}.{CPF[3:6]}.{CPF[6:9]}-{CPF[9:]}"
        resultado = filtro.conferir_pergunta(f"meu cpf {CPF} ou {formatado}", regras)
        self.assertNotIn(CPF, resultado.texto)
        self.assertNotIn(formatado, resultado.texto)
        self.assertEqual(resultado.texto.count(filtro.MASCARAS["cpf"]), 2)
        self.assertEqual(resultado.mascarados, {"cpf": 2})
        self.assertFalse(resultado.bloqueado)

    def test_onze_digitos_sem_digito_verificador_valido_ficam(self):
        regras = _regras({"blocked_terms": [], "mask": ["cpf"]})
        invalido = CPF[:9] + str((int(CPF[9]) + 1) % 10) + CPF[10]
        self.assertEqual(filtro.conferir_pergunta(f"pedido {invalido}", regras).texto, f"pedido {invalido}")
        self.assertEqual(filtro.conferir_pergunta("11111111111", regras).texto, "11111111111")

    def test_email(self):
        regras = _regras({"blocked_terms": [], "mask": ["email"]})
        resultado = filtro.conferir_resposta("fale com fulano.teste@exemplo.com.br hoje", regras)
        self.assertEqual(resultado.texto, f"fale com {filtro.MASCARAS['email']} hoje")

    def test_cartao_so_com_luhn(self):
        regras = _regras({"blocked_terms": [], "mask": ["cartao"]})
        espacado = " ".join(CARTAO[i:i + 4] for i in range(0, 16, 4))
        resultado = filtro.conferir_pergunta(f"cartão {espacado}", regras)
        self.assertEqual(resultado.texto, f"cartão {filtro.MASCARAS['cartao']}")
        errado = CARTAO[:-1] + str((int(CARTAO[-1]) + 1) % 10)
        self.assertEqual(filtro.conferir_pergunta(errado, regras).texto, errado)

    def test_tipo_nao_escolhido_nao_esconde(self):
        regras = _regras({"blocked_terms": [], "mask": ["email"]})
        self.assertIn(CPF, filtro.conferir_pergunta(f"cpf {CPF}", regras).texto)

    def test_agente_soma_tipos(self):
        regras = _regras({"blocked_terms": [], "mask": ["email"]}, {"blocked_terms": [], "mask": ["cpf"], "topic_terms": []})
        texto = filtro.conferir_pergunta(f"{CPF} a@b.com", regras).texto
        self.assertNotIn(CPF, texto)
        self.assertNotIn("a@b.com", texto)


class TemaTests(unittest.TestCase):
    def test_sem_termo_do_tema_recusa(self):
        regras = _regras(None, {"blocked_terms": [], "mask": [], "topic_terms": ["férias", "folha de pagamento"]})
        self.assertEqual(filtro.conferir_pergunta("Quem ganhou o jogo?", regras).motivo, "fora_do_tema")
        self.assertFalse(filtro.conferir_pergunta("Quantos dias de FERIAS tenho?", regras).bloqueado)
        self.assertFalse(filtro.conferir_pergunta("e a folha de pagamento", regras).bloqueado)

    def test_sem_lista_de_tema_tudo_passa(self):
        self.assertFalse(filtro.conferir_pergunta("qualquer coisa", _regras()).bloqueado)

    def test_resposta_nao_confere_tema(self):
        regras = _regras(None, {"blocked_terms": [], "mask": [], "topic_terms": ["férias"]})
        self.assertFalse(filtro.conferir_resposta("Resposta sem o termo.", regras).bloqueado)


class ValidacaoTests(unittest.TestCase):
    def test_limpa_repetidos_e_vazios(self):
        limpo = filtro.normalizar_empresa({"blocked_terms": [" a ", "", "A", "b"], "mask": ["cpf", "cpf"]})
        self.assertEqual(limpo, {"blocked_terms": ["a", "b"], "mask": ["cpf"]})

    def test_agente_tem_tema(self):
        limpo = filtro.normalizar_agente({"blocked_terms": [], "mask": [], "topic_terms": ["férias"]})
        self.assertEqual(limpo["topic_terms"], ["férias"])

    def test_tipo_desconhecido_e_recusado(self):
        with self.assertRaises(ValueError):
            filtro.normalizar_empresa({"blocked_terms": [], "mask": ["rg"]})

    def test_limites_de_quantidade_e_tamanho(self):
        with self.assertRaises(ValueError):
            filtro.normalizar_empresa({"blocked_terms": ["x" * (filtro.MAX_TERMO_CHARS + 1)], "mask": []})
        with self.assertRaises(ValueError):
            filtro.normalizar_empresa({"blocked_terms": [f"t{i}" for i in range(filtro.MAX_TERMOS + 1)], "mask": []})

    def test_vazio_vira_padrao(self):
        self.assertEqual(filtro.normalizar_empresa(None), {"blocked_terms": [], "mask": []})
        self.assertEqual(filtro.normalizar_agente(None), {"blocked_terms": [], "mask": [], "topic_terms": []})

    def test_formato_errado_e_recusado(self):
        for ruim in ("texto", {"blocked_terms": "a"}, {"blocked_terms": [1]}):
            with self.assertRaises(ValueError):
                filtro.normalizar_empresa(ruim)


if __name__ == "__main__":
    unittest.main()
