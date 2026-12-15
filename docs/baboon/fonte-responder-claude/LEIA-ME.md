# Fonte de exemplo: agente de RH com Claude (modo responder)

Esta Fonte **responde sozinha**. Ela tem uma função `responder` no `fonte.py`. Por isso o Lion não chama a IA dele: entrega a pergunta para este código e mostra a resposta que o código devolver.

Use este modo quando a TI já tem um agente pronto (com a própria IA, as próprias regras e as próprias ferramentas) e quer só colocá-lo no Lion, com login, perfis, histórico e auditoria.

## Diferença para o modo ferramentas

| | Modo ferramentas | Modo responder (este exemplo) |
|---|---|---|
| Quem escreve a resposta | A IA do Lion (o provedor do assistente) | O código da Fonte |
| Provedor de IA no assistente | Obrigatório | Não usa |
| Outras fontes no mesmo assistente | Pode ter várias | Não: esta Fonte fica sozinha |
| Para onde vão os dados | Para o provedor escolhido no Lion | Para onde o código mandar |

> **Atenção:** o Lion não controla para onde o código envia os dados. Neste exemplo, a pergunta, as últimas mensagens da conversa e os trechos dos documentos vão para a Anthropic. Essa decisão é responsabilidade da TI que publica a Fonte.

## O que ela faz

1. Procura as palavras da pergunta nos arquivos `.txt` e `.md` da pasta `documentos` que vem dentro do ZIP.
2. Manda os melhores trechos, as últimas mensagens e a pergunta para o Claude.
3. Devolve o texto do Claude e a lista de arquivos usados. Cada arquivo vira um botão de download (função `baixar`).

Ela usa a biblioteca padrão e o pacote `anthropic`, que vem no `requirements.txt` desta pasta com versão fixa (`anthropic==2.13.0`). Toda biblioteca extra precisa de versão fixa (`nome==versão`); sem isso o envio é recusado.

A Fonte roda numa máquina de IA (um Device com Função **IA** ou **RPA e IA**, em **Dispositivos**), nunca no Lion. Sem uma máquina de IA online e liberada, o assistente responde que não há máquina disponível. A máquina de IA instala o `anthropic` uma vez por versão da Fonte. A primeira pergunta depois de publicar pode demorar enquanto a instalação acontece.

## Como publicar

1. No **Cofre**, crie uma credencial de automação com um campo **secreto** chamado `api_key` e cole a chave da Anthropic. Não cole a chave em nenhum outro lugar. Sem essa credencial, o assistente responde "falta a chave da IA no Cofre".
2. Monte o ZIP com o `fonte.py` e o `requirements.txt` **na raiz** e uma pasta `documentos` ao lado, com os arquivos do RH (a demo usa os de `exemplo-documentos`).
3. No SAVANNAZ, abra **Inteligência artificial > Assistentes > Fontes de conhecimento > Nova fonte**. Escolha a credencial do passo 1. A configuração pode ficar `{}`, ou:

   ```json
   { "modelo": "claude-opus-5-5", "max_tokens": 2000 }
   ```

4. Envie o ZIP em **Nova versão**. Em **Versões e teste**, o Lion deve mostrar: *Tipo: Responde sozinha (função responder)*.
5. Faça uma pergunta de teste, por exemplo "Quantos dias de férias posso vender?".
6. Em **Assistentes**, crie um assistente e marque **só** esta Fonte. O campo de provedor some, porque a IA do Lion não é usada. O formulário mostra em qual credencial do Cofre está a chave.

> **Onde fica a chave:** a chave do Claude desta Fonte fica na credencial do Cofre ligada à Fonte, e não em **Provedores de IA**. Os provedores são só a IA do Lion, usada pelas Fontes do tipo **Ferramentas da IA do Lion**.
>
> **Onde fica o jeito de responder:** numa Fonte que responde sozinha, as regras ficam no próprio código (o texto enviado ao Claude). Para mudar, publique uma versão nova do ZIP. O campo **Instruções** do assistente não é usado.

## Escrever o seu próprio responder

```python
def responder(pergunta, contexto):
    # contexto = {
    #   "config": {...},                  JSON da tela Fontes de conhecimento
    #   "credencial": {...} ou None,      campos da credencial do Cofre
    #   "historico": [                    até 10 mensagens anteriores
    #       {"papel": "usuario" ou "assistente", "texto": "..."}
    #   ],
    # }
    return "resposta em texto"
    # ou, com arquivos para baixar:
    return {"texto": "resposta", "arquivos": [{"nome": "Política.pdf", "referencia": "id"}]}

def baixar(referencia, contexto):   # opcional
    return ("Política.pdf", conteudo_em_bytes)
```

## Limites do SAVANNAZ

| Item | Limite |
|---|---|
| ZIP | até 20 MB |
| `responder` | até 150 segundos |
| Texto da resposta | até 20.000 caracteres |
| Arquivos por resposta | até 10 |
| `baixar` | até 60 segundos e 50 MB |

A mensagem de erro de uma exceção nunca aparece na tela. Aparecem só o tipo do erro e a linha do `fonte.py` onde ele aconteceu.
