# Provedores de IA por molde (sem provedor fixo no código)

Data: 2026-12-16. Status: aprovado e implementado (seções 13 a 15 acrescentadas depois).

## 1. Por quê

Hoje o Lion conhece dois provedores no código: Claude (SDK `anthropic`) e
"Compatível com OpenAI" (POST em `/chat/completions`). Os parâmetros
(`max_tokens`, `output_config.effort`) também estão fixos. Resultado: o
ChatGPT com `gpt-5.4-mini` falha no "Testar conexão" (HTTP 400,
provavelmente porque a família GPT-5 exige `max_completion_tokens`), e
corrigir isso exige um Lion novo.

Objetivo do usuário: configurar qualquer IA (Claude, ChatGPT, DeepSeek,
Gemini, LLM local, uma IA que ainda não existe) pela tela, sem mexer no
Lion quando um provedor mudar.

## 2. Metas e não metas

Metas:
- Nenhum provedor fixo no código. Claude e OpenAI viram **moldes prontos**,
  editáveis como qualquer outro.
- Tudo o que é do provedor fica no molde: endereço, cabeçalhos, onde vai a
  chave, corpo do pedido, parâmetros, formato das mensagens, das funções
  (Fontes) e como ler a resposta.
- "Testar conexão" diz qual parte do molde não bateu.
- Provedores já cadastrados continuam funcionando sem ação do usuário.

Não metas:
- Streaming.
- Provedores que não usam HTTP + JSON, ou que exigem assinatura de pedido
  (ex.: AWS SigV4). Para esses: LiteLLM no meio.
- Executar código definido pelo usuário. O molde é só dados.

Anti-metas (seria falha mesmo funcionando):
- A chave aparecer na tela, em log, em erro ou na auditoria. Na URL, só
  com a liberação por provedor da seção 14.
- Um molde quebrado derrubar outros assistentes ou o Lion.

## 3. O que fica no código (o motor)

O motor não sabe nada de provedor específico. Ele:
1. Monta o pedido a partir do molde.
2. Faz as voltas: pergunta, roda a Fonte pedida, devolve o resultado,
   até a resposta final.
3. Aplica os limites da aba Configurações (seção 13): consultas por
   pergunta, tempo por chamada, tempo total (a fase de ferramentas usa
   2/3 dele), tamanho da resposta; novas tentativas em 429/5xx.
4. Aplica a segurança: chave criptografada, sem seguir redirecionamento,
   tamanho máximo de resposta, regras do sistema (`_REGRAS_BASE`) sempre
   enviadas.
5. Traduz o status HTTP nos códigos de erro atuais
   (`chave_invalida`, `sem_permissao`, `modelo_inexistente`,
   `limite_provedor`, `pedido_recusado`, `provedor_indisponivel`,
   `sem_conexao`).

## 4. Formato do molde

JSON guardado por provedor. Duas notações:
- `{{nome}}` como valor inteiro de um campo: o motor troca pelo valor
  (texto, lista ou objeto). Se o valor estiver vazio (ex.: assistente sem
  Fontes), o campo é removido.
- Caminho de leitura: `a.b[0].c`, `a[*]` (todos), `a[tipo=valor]` (filtro).

Variáveis disponíveis: `{{modelo}}`, `{{sistema}}`, `{{mensagens}}`,
`{{ferramentas}}`, `{{texto}}`, `{{nome}}`, `{{descricao}}`,
`{{esquema}}`, `{{id}}`, `{{resultado}}`, `{{itens}}`,
`{{resposta:<caminho>}}` (copia um pedaço da última resposta).
A chave aparece como `{chave}` dentro de um cabeçalho. Depois do `?` em
`pedido.caminho`, só com a liberação da seção 14.

### Molde pronto: Claude

```json
{
  "pedido": {
    "caminho": "/messages",
    "cabecalhos": {
      "x-api-key": "{chave}",
      "anthropic-version": "2023-06-01",
      "anthropic-beta": "server-side-fallback-2026-07-01"
    },
    "corpo": {
      "model": "{{modelo}}",
      "system": "{{sistema}}",
      "messages": "{{mensagens}}",
      "tools": "{{ferramentas}}",
      "max_tokens": 4000,
      "output_config": {"effort": "medium"},
      "fallbacks": "default"
    },
    "sem_ferramentas_agora": {"tool_choice": {"type": "none"}}
  },
  "mensagens": {
    "usuario": {"role": "user", "content": "{{texto}}"},
    "assistente": {"role": "assistant", "content": "{{texto}}"},
    "assistente_pedindo_fonte": {"role": "assistant", "content": "{{resposta:content}}"},
    "resultado_da_fonte": {"type": "tool_result", "tool_use_id": "{{id}}", "content": "{{resultado}}"},
    "resultados_juntos": {"role": "user", "content": "{{itens}}"}
  },
  "ferramenta": {"name": "{{nome}}", "description": "{{descricao}}", "input_schema": "{{esquema}}"},
  "resposta": {
    "texto": "content[type=text].text",
    "pedidos_de_fonte": "content[type=tool_use]",
    "pedido_id": "id",
    "pedido_nome": "name",
    "pedido_argumentos": "input",
    "motivo": "stop_reason",
    "motivo_recusa": ["refusal"],
    "motivo_corte": ["max_tokens"],
    "modelo": "model",
    "erro_mensagem": "error.message",
    "troca_de_modelo": {
      "lista": "content",
      "marcador": "type=fallback",
      "nao_reenviar_antes": ["thinking", "redacted_thinking", "tool_use"]
    }
  }
}
```

Endereço base padrão: `https://api.anthropic.com/v1`.

A reserva automática (`anthropic-beta` + `fallbacks`) vem ligada no molde
pronto. Se o modelo escolhido não aceitar reserva, o administrador remove
essas duas linhas; `troca_de_modelo` pode ficar, pois sem marcador na
resposta nada muda.

### Molde pronto: OpenAI (ChatGPT, DeepSeek, Gemini, Ollama, vLLM...)

```json
{
  "pedido": {
    "caminho": "/chat/completions",
    "cabecalhos": {"Authorization": "Bearer {chave}"},
    "corpo": {
      "model": "{{modelo}}",
      "messages": "{{mensagens}}",
      "tools": "{{ferramentas}}",
      "max_tokens": 4000
    },
    "sem_ferramentas_agora": {"tool_choice": "none"}
  },
  "mensagens": {
    "sistema": {"role": "system", "content": "{{sistema}}"},
    "usuario": {"role": "user", "content": "{{texto}}"},
    "assistente": {"role": "assistant", "content": "{{texto}}"},
    "assistente_pedindo_fonte": {
      "role": "assistant",
      "content": "{{resposta:choices[0].message.content}}",
      "tool_calls": "{{resposta:choices[0].message.tool_calls}}"
    },
    "resultado_da_fonte": {"role": "tool", "tool_call_id": "{{id}}", "content": "{{resultado}}"}
  },
  "ferramenta": {
    "type": "function",
    "function": {"name": "{{nome}}", "description": "{{descricao}}", "parameters": "{{esquema}}"}
  },
  "resposta": {
    "texto": "choices[0].message.content",
    "pedidos_de_fonte": "choices[0].message.tool_calls",
    "pedido_id": "id",
    "pedido_nome": "function.name",
    "pedido_argumentos": "function.arguments",
    "motivo": "choices[0].finish_reason",
    "motivo_recusa": ["content_filter"],
    "motivo_corte": ["length"],
    "modelo": "model",
    "erro_mensagem": "error.message"
  }
}
```

Para GPT-5: trocar `"max_tokens": 4000` por `"max_completion_tokens": 4000`.

Regras do motor:
- `mensagens.sistema` existe: o sistema entra como primeira mensagem.
  Não existe: o corpo precisa usar `{{sistema}}`.
- `resultados_juntos` existe: todos os resultados de uma volta vão numa
  mensagem só. Não existe: uma mensagem por resultado.
- `pedido_argumentos` pode vir como objeto ou como texto JSON; o motor
  aceita os dois e lê o campo `texto`, como hoje.
- `sem_ferramentas_agora` é mesclado no corpo quando o limite de consultas
  acaba, para forçar a resposta final.
- `resposta.troca_de_modelo` (opcional, genérico): quando a lista indicada
  contém o marcador, o provedor trocou de modelo no meio da resposta.
  1. Texto e pedidos de Fonte são lidos só depois do último marcador.
  2. Ao reenviar a resposta (`{{resposta:...}}` da mesma lista), os itens
     dos tipos em `nao_reenviar_antes` que vieram antes do último marcador
     são descartados; o marcador e o resto ficam.
  Mesmo comportamento de `_depois_do_fallback` e `_blocos_para_eco` de
  hoje, mas descrito no molde.

## 5. Decisões que mudam o comportamento atual

1. **Citação:** todos os provedores passam a citar como hoje faz o formato
   OpenAI: trechos numerados `[1]`, `[2]` no resultado da Fonte, e a IA
   escreve o número no texto. A citação nativa do Claude (`search_result`)
   sai.
2. **Reserva automática do Claude** (beta `server-side-fallback`): continua,
   agora configurada no molde (cabeçalho, parâmetro e
   `resposta.troca_de_modelo`). Hoje o Lion liga a reserva só para uma
   lista fixa de modelos; depois, quem decide é o molde.
3. **SDK `anthropic`:** deixa de ser usado pelos Assistentes. Tudo vai por
   `httpx2`, com as mesmas regras de hoje (sem redirecionamento, timeouts,
   novas tentativas). A dependência sai num passo separado, se nada mais
   usar.
4. **Campo "Tipo":** sai da tela. A coluna `kind` fica no banco por uma
   versão, só como histórico, e o motor não a lê. A API continua aceitando
   `kind` e ignora (compatibilidade).

## 6. Banco e API

- Migração Alembic: nova coluna `template` (JSONB). Provedores existentes:
  `anthropic` recebe o molde Claude e `base_url`
  `https://api.anthropic.com/v1`; `openai_compatible` recebe o molde
  OpenAI. Depois do preenchimento a coluna vira NOT NULL. Downgrade remove
  a coluna e o `base_url` preenchido para Claude.
- `ProviderSave`: novo campo `template` (objeto); `base_url` passa a ser
  obrigatório; `kind` opcional e ignorado.
- `ProviderItem`: devolve `template` (não contém segredo, a chave nunca
  fica no molde).
- Novo endpoint somente leitura com os moldes prontos, para o botão
  "Usar molde pronto". Mesma permissão de leitura de provedores.
- `runs_in_cloud` passa a ser calculado só pelo host do endereço.

## 7. Validação ao salvar

- Objeto JSON, no máximo 256 KB.
- Seções obrigatórias: `pedido.caminho`, `pedido.corpo`,
  `mensagens.usuario`, `mensagens.assistente`, `resposta.texto`. As de
  ferramenta são obrigatórias só se o provedor for usado com Fontes; o
  teste avisa se faltarem.
- Só variáveis conhecidas. `{chave}` em cabeçalho; depois do `?` do
  caminho só com a liberação da seção 14.
- `pedido.caminho` aceita `?` com valores fixos (ex.:
  `/chat/completions?api-version=2024-10-21`, Azure OpenAI).
- Cabeçalhos proibidos: `Host`, `Content-Length`, `Transfer-Encoding`,
  `Cookie`, `Connection`.
- Caminhos de leitura com a sintaxe válida.
- Erro devolvido diz o campo e o motivo, nunca repete valores.

## 8. Testar conexão

Faz uma volta real com uma função de teste `eco`, usando o molde:
1. Envia o pedido. Falha HTTP: mostra o código de erro atual.
2. Procura o pedido de função em `resposta.pedidos_de_fonte`. Não achou:
   "Não encontrei o pedido de função no caminho `<caminho>`".
3. Lê id, nome e argumentos. Falhou: diz qual campo.

Gasta poucos tokens (um pedido curto). O texto de erro do provedor vai só
para o log do servidor: curto (300 caracteres), sem chave, sem pergunta,
com o ID de correlação. Nunca para a tela.

## 9. Tela

Diálogo do provedor: Nome, Endereço base, Modelo, Chave e "Molde" (caixa
de texto JSON), com o botão "Usar molde pronto" (Claude ou OpenAI) e
exemplos curtos (GPT-5, DeepSeek, Ollama). Primitivas compartilhadas
(`TextField`, `PremiumSelect`, `Button`), textos em português.

## 10. Segurança

- O molde não tem poder novo: o administrador já escolhe o endereço e a
  chave hoje. Continua restrito à permissão atual de provedores.
- A chave entra em cabeçalho, só no envio, e é mascarada em qualquer
  log. Com a liberação da seção 14, pode ir no endereço; o Lion tira a
  parte depois do `?` dos logs do `httpx2`.
- Sem redirecionamento, resposta limitada em tamanho, JSON da resposta
  lido como dado não confiável.

## 11. Testes

- Motor com transporte falso (`httpx2.MockTransport`): os dois moldes
  prontos fazem a volta completa com Fonte, limite de consultas, recusa,
  corte, erro HTTP.
- Um molde inventado (formato diferente dos dois) funciona: prova que não
  há provedor fixo.
- Troca de modelo: resposta com marcador `fallback` lê só o que vem depois
  e não reenvia `tool_use`/`thinking` anteriores; sem marcador, nada muda.
- Validação: cada regra da seção 7.
- Migração: upgrade, downgrade e `alembic check` em PostgreSQL descartável.
- Contrato de API (Pydantic) e `test_api_error_safety`.
- Front: lint, build, brand, componentes, visual.
- Nenhum teste lê variável de ambiente real nem chave real.

## 12. Abordagens consideradas

- **Só caixa de parâmetros, formatos fixos:** pequena, resolve o GPT-5,
  mas deixa Claude e OpenAI no código. Rejeitada pelo usuário.
- **Moldes só para provedores novos, Claude/OpenAI no código:** mantém
  citação nativa e reserva automática, mas continua fixo. Rejeitada pelo
  usuário.
- **Tudo por molde (escolhida):** nenhum provedor fixo; custa a citação
  nativa do Claude. A reserva automática continua, configurada no molde.

## 13. Limites na tela (aba Configurações)

Pedido do usuário: nada de limite fixo no código; tudo ajustável pela tela,
com avisos.

- Nova aba **Configurações** (permissão `Assistants:manage`). Tabela
  `baboon_assistant_settings` com uma linha só (`id = 1`). Sem linha, valem
  os valores de fábrica.
- Valores padrão (de fábrica): 5 consultas às Fontes por pergunta, 120 s
  por chamada à IA, 150 s de tempo total, 5 MB de resposta, 10 perguntas
  por minuto por pessoa. A variável
  `SAVANNAZ_ASSISTANTS_QUESTIONS_PER_MINUTE` vira só o valor inicial.
- Regras: tempo por chamada entre 5 s e o tempo total; tempo total a
  partir de 10 s; nenhum padrão acima do teto.
- Endpoints: `GET` e `PUT /baboon/assistants/admin/settings`.
- Valem só para o modo ferramentas (IA do Lion). Uma Fonte que responde
  sozinha mantém o prazo dela (150 s); a tela de conversa espera esse
  prazo.
- A tela de conversa espera o tempo total do assistente mais 50 s.

## 14. Tetos travados e chave no endereço

- **Tetos** (de fábrica): 50 consultas, 1800 s de tempo total, 50 MB de
  resposta. Ficam travados na tela. "Liberar edição" mostra o aviso e pede
  a frase `ALTERAR LIMITES`. O servidor exige a mesma frase ao salvar um
  teto diferente (422 sem ela) e grava `settings.ceilings` na auditoria,
  com antes e depois.
- **Chave no endereço:** os moldes prontos mandam a chave em cabeçalho.
  Por provedor, "Permitir chave no endereço" libera `{chave}` depois do
  `?` do caminho. Ao ligar: aviso "a chave pode ficar gravada em logs e
  proxies", frase `CHAVE NO ENDEREÇO` (o servidor exige) e auditoria
  `provider.key_in_url`. Coluna `key_in_url` em `baboon_ai_providers`.

## 15. Exceção por assistente

- No editor do assistente (modo ferramentas): "Consultas às fontes por
  pergunta" e "Tempo total da pergunta", opcionais. Vazio usa a aba
  Configurações.
- Sempre limitados pelos tetos atuais: se o teto baixar depois, vale o
  teto.
- Colunas `max_tool_calls` e `answer_deadline_seconds` (anuláveis) em
  `baboon_assistants`. A API devolve também os valores efetivos.
- Migração `d9f3b5c72a18`: o downgrade recusa se algum provedor tiver
  chave no endereço ou `?` no caminho, para não perder configuração em
  silêncio.
