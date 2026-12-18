"""Filtro de conteúdo dos Agentes, feito por código (não depende da IA).

Regras da empresa (Configurações) mais as regras de cada agente:
- termos bloqueados: a pergunta ou a resposta que cita um deles é
  recusada. Compara palavra inteira, sem diferenciar maiúsculas nem
  acentos. O termo é texto, nunca expressão regular;
- o que esconder (CPF, e-mail, cartão): troca o valor por uma marca
  antes de a pergunta ir para a IA e antes de a resposta ser gravada;
- termos do tema (só no agente): com a lista preenchida, a pergunta
  precisa citar pelo menos um deles. É uma lista de termos, não um
  entendimento do assunto.

O agente só soma regras: nunca tira uma regra da empresa.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

TIPOS_MASCARA = ("cpf", "email", "cartao")
MASCARAS = {"cpf": "[CPF oculto]", "email": "[e-mail oculto]", "cartao": "[cartão oculto]"}
MAX_TERMOS = 200
MAX_TERMO_CHARS = 80

TERMO_BLOQUEADO = "termo_bloqueado"
FORA_DO_TEMA = "fora_do_tema"

_CARTAO = re.compile(r"(?<![\d])(?:\d[ -]?){12,18}\d(?![\d])")
_CPF = re.compile(r"(?<![\d.\-])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d])")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


@dataclass(frozen=True)
class Regras:
    termos_bloqueados: tuple[str, ...] = ()
    mascarar: frozenset[str] = frozenset()
    termos_do_tema: tuple[str, ...] = ()

    @property
    def vazia(self) -> bool:
        return not (self.termos_bloqueados or self.mascarar or self.termos_do_tema)


@dataclass
class Resultado:
    texto: str
    bloqueado: bool = False
    motivo: str | None = None
    mascarados: dict[str, int] = field(default_factory=dict)


# ------------------------------------------------------------ validação

def _lista_de_termos(valor, nome: str) -> list[str]:
    if valor is None:
        return []
    if not isinstance(valor, list):
        raise ValueError(f"{nome}: envie uma lista de termos.")
    termos: list[str] = []
    vistos: set[str] = set()
    for item in valor:
        if not isinstance(item, str):
            raise ValueError(f"{nome}: cada termo precisa ser texto.")
        termo = " ".join(item.split())
        if not termo:
            continue
        if len(termo) > MAX_TERMO_CHARS:
            raise ValueError(f"{nome}: cada termo pode ter no máximo {MAX_TERMO_CHARS} caracteres.")
        chave = _normalizar(termo)
        if chave in vistos:
            continue
        vistos.add(chave)
        termos.append(termo)
    if len(termos) > MAX_TERMOS:
        raise ValueError(f"{nome}: use no máximo {MAX_TERMOS} termos.")
    return termos


def _lista_de_tipos(valor) -> list[str]:
    if valor is None:
        return []
    if not isinstance(valor, list) or any(not isinstance(t, str) for t in valor):
        raise ValueError("O que esconder: envie uma lista de tipos.")
    desconhecidos = [t for t in valor if t not in TIPOS_MASCARA]
    if desconhecidos:
        raise ValueError("O que esconder: use só " + ", ".join(TIPOS_MASCARA) + ".")
    return [t for t in TIPOS_MASCARA if t in valor]


def _dicionario(valor) -> dict:
    if valor is None:
        return {}
    if not isinstance(valor, dict):
        raise ValueError("Filtro: formato inválido.")
    return valor


def normalizar_empresa(valor) -> dict:
    """Valida e limpa o filtro da empresa. Levanta ValueError com a mensagem para a tela."""

    dados = _dicionario(valor)
    return {
        "blocked_terms": _lista_de_termos(dados.get("blocked_terms"), "Termos bloqueados"),
        "mask": _lista_de_tipos(dados.get("mask")),
    }


def normalizar_agente(valor) -> dict:
    """Valida e limpa as regras extras do agente."""

    dados = _dicionario(valor)
    return {
        **normalizar_empresa(dados),
        "topic_terms": _lista_de_termos(dados.get("topic_terms"), "Termos do tema"),
    }


def seguro(valor, normalizar) -> dict:
    """Valor gravado que não passa na validação vira vazio (nunca derruba a pergunta)."""

    try:
        return normalizar(valor)
    except ValueError:
        return normalizar(None)


def juntar(empresa, agente) -> Regras:
    """Regras da empresa mais as do agente. O agente só soma."""

    e = seguro(empresa, normalizar_empresa)
    a = seguro(agente, normalizar_agente)
    vistos = {_normalizar(t) for t in e["blocked_terms"]}
    termos = list(e["blocked_terms"]) + [t for t in a["blocked_terms"] if _normalizar(t) not in vistos]
    return Regras(
        termos_bloqueados=tuple(termos),
        mascarar=frozenset(e["mask"]) | frozenset(a["mask"]),
        termos_do_tema=tuple(a["topic_terms"]),
    )


# ------------------------------------------------------------ comparação

def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.casefold().split())


def _cita(texto_normalizado: str, termo: str) -> bool:
    padrao = r"(?<!\w)" + re.escape(_normalizar(termo)) + r"(?!\w)"
    return re.search(padrao, texto_normalizado) is not None


def _cpf_valido(digitos: str) -> bool:
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False
    numeros = [int(d) for d in digitos]
    for tamanho in (9, 10):
        soma = sum(n * p for n, p in zip(numeros[:tamanho], range(tamanho + 1, 1, -1)))
        resto = (soma * 10) % 11
        if (0 if resto == 10 else resto) != numeros[tamanho]:
            return False
    return True


def _luhn(digitos: str) -> bool:
    if not 13 <= len(digitos) <= 19 or len(set(digitos)) == 1:
        return False
    total = 0
    for i, d in enumerate(reversed(digitos)):
        n = int(d)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _esconder(texto: str, mascarar: frozenset[str]) -> tuple[str, dict[str, int]]:
    contagem: dict[str, int] = {}

    def trocar(tipo: str, valido):
        def _troca(m: re.Match) -> str:
            if valido is not None and not valido(re.sub(r"\D", "", m.group(0))):
                return m.group(0)
            contagem[tipo] = contagem.get(tipo, 0) + 1
            return MASCARAS[tipo]
        return _troca

    # Cartão antes do CPF: um cartão tem mais dígitos que um CPF.
    if "cartao" in mascarar:
        texto = _CARTAO.sub(trocar("cartao", _luhn), texto)
    if "cpf" in mascarar:
        texto = _CPF.sub(trocar("cpf", _cpf_valido), texto)
    if "email" in mascarar:
        texto = _EMAIL.sub(trocar("email", None), texto)
    return texto, contagem


def _conferir(texto: str, regras: Regras, *, tema: bool) -> Resultado:
    texto = texto or ""
    if regras.vazia:
        return Resultado(texto=texto)
    normalizado = _normalizar(texto)
    if any(_cita(normalizado, t) for t in regras.termos_bloqueados):
        return Resultado(texto=texto, bloqueado=True, motivo=TERMO_BLOQUEADO)
    if tema and regras.termos_do_tema and not any(_cita(normalizado, t) for t in regras.termos_do_tema):
        return Resultado(texto=texto, bloqueado=True, motivo=FORA_DO_TEMA)
    escondido, contagem = _esconder(texto, regras.mascarar)
    return Resultado(texto=escondido, mascarados=contagem)


def esconder(texto: str, regras: Regras) -> tuple[str, dict[str, int]]:
    """Só esconde (CPF, e-mail, cartão); não recusa. Para gravar uma
    pergunta que já foi recusada sem guardar o dado."""

    return _esconder(texto or "", regras.mascarar)


def conferir_pergunta(texto: str, regras: Regras) -> Resultado:
    return _conferir(texto, regras, tema=True)


def conferir_resposta(texto: str, regras: Regras) -> Resultado:
    return _conferir(texto, regras, tema=False)


def resumo_para_auditoria(resultado: Resultado) -> str:
    """Só a regra e a contagem; nunca os valores."""

    partes = []
    if resultado.motivo:
        partes.append(f"filtro={resultado.motivo}")
    if resultado.mascarados:
        partes.append("ocultos=" + ",".join(f"{t}:{n}" for t, n in sorted(resultado.mascarados.items())))
    return "; ".join(partes)
