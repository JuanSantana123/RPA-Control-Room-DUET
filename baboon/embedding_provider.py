"""
Chamada a um provedor de embeddings pelo molde (baboon.embedding_template).

A chamada sai pela máquina de IA (transporte de ai_remote), como numa
pergunta. Os textos vão em lotes de até "lote_maximo" do molde e os
vetores voltam na mesma ordem dos textos.

Cada lote também cabe nos limites de tamanho: o pedido fica abaixo do
que a máquina de IA aceita e a resposta (cerca de 24 bytes por número)
abaixo de max_bytes. Sem saber as dimensões, o primeiro lote conta com
vetores grandes; os seguintes usam o tamanho que veio.
"""

from __future__ import annotations

import json

from baboon import ai_provider, usage
from baboon import embedding_template as molde_vetor
from baboon.ai_provider import ProviderError
from baboon.ai_remote import MAX_PEDIDO_BYTES

TEXTO_DE_TESTE = "Teste de conexão do SAVANNAZ."
TIMEOUT_SECONDS = 60
BYTES_POR_NUMERO = 24
BYTES_POR_VETOR = 64
DIMENSOES_SE_NAO_SABE = 4096
FOLGA_DA_RESPOSTA = 4096
# Parte do pedido que os textos podem ocupar (o resto é o molde e o cabeçalho).
TEXTOS_NO_PEDIDO = int(MAX_PEDIDO_BYTES * 0.75)


def _quantos_cabem(textos: list[str], inicio: int, lote: int, dimensoes: int, max_bytes: int) -> int:
    por_vetor = dimensoes * BYTES_POR_NUMERO + BYTES_POR_VETOR
    pela_resposta = max(1, (max_bytes - FOLGA_DA_RESPOSTA) // por_vetor)
    limite = min(lote, pela_resposta, len(textos) - inicio)
    usados = 0
    quantos = 0
    while quantos < limite:
        custo = len(json.dumps(textos[inicio + quantos])) + 2
        if quantos and usados + custo > TEXTOS_NO_PEDIDO:
            break
        usados += custo
        quantos += 1
    return quantos


def gerar_vetores(
    template: dict,
    api_key: str | None,
    model: str,
    base_url: str,
    textos: list[str],
    *,
    tipo: str,
    dimensoes: int | None = None,
    transport=None,
    timeout: float = TIMEOUT_SECONDS,
    max_bytes: int = ai_provider.MAX_RESPONSE_BYTES,
) -> list[list[float]]:
    """Vetores dos textos, na ordem. tipo: "documento" ou "pergunta"."""

    lote = int(template["lote_maximo"])
    saida: list[list[float]] = []
    inicio = 0
    while inicio < len(textos):
        tamanho = len(saida[0]) if saida else (dimensoes or DIMENSOES_SE_NAO_SABE)
        quantos = _quantos_cabem(textos, inicio, lote, tamanho, max_bytes)
        parte = textos[inicio : inicio + quantos]
        inicio += quantos
        corpo = molde_vetor.montar_corpo(template, modelo=model, textos=parte, tipo=tipo, dimensoes=dimensoes)
        dados = ai_provider._enviar(template, base_url, api_key, corpo, timeout, transport, [], max_bytes)
        # Só a entrada conta: os vetores da resposta não são tokens gerados.
        usage.anotar(usage.ler_uso(template["resposta"].get("uso"), dados), modelo_pedido=model,
                     modelo_usado=model, conserto=False, enviado=corpo, recebido="")
        try:
            vetores = molde_vetor.ler_vetores(template, dados, esperados=len(parte))
        except ValueError as erro:
            raise ProviderError("molde_sem_vetores", "resposta.vetores", str(erro)) from None
        if saida and vetores and len(vetores[0]) != len(saida[0]):
            raise ProviderError("molde_sem_vetores", "resposta.vetores", "Os lotes vieram com tamanhos diferentes.")
        saida.extend(vetores)
    return saida


def testar_conexao(template: dict, api_key: str | None, model: str, base_url: str, transport=None) -> int:
    """Gera o vetor de um texto curto. Devolve quantas dimensões ele tem."""

    vetores = gerar_vetores(template, api_key, model, base_url, [TEXTO_DE_TESTE], tipo="documento", transport=transport)
    return len(vetores[0])
