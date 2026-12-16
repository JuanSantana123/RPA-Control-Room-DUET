# SAVANNAZ — Variáveis globais para automações

**Data:** 2026-12-15

**Status:** aprovado para planejamento (2026-12-15)

**Escopo:** SAVANNAZ Lion (tela, API, banco, publicação) e SAVANNAZ Cheetah (entrega ao Robot)

## 1. Objetivo e motivo

Hoje, quando várias automações precisam do mesmo valor (por exemplo o e-mail do financeiro), ele fica escrito no código de cada Robot ou é criado com `setx` em cada máquina. Quando o valor muda, é preciso alterar Robot por Robot ou máquina por máquina. No modo "sem tela" (outra conta Windows, sessão 0), variáveis de usuário criadas com `setx` em outra conta nem aparecem.

O operador quer cadastrar o valor **uma vez no Lion**, com um comentário que explique para que serve, e que **toda automação que usa a variável receba o valor novo na próxima execução**, sem publicar versão nova nem mexer em máquina.

Exemplo: `financeiro_email` = `financeiro@empresa.com`, comentário "Quem recebe o relatório do fechamento". Os Robots Fechamento e Cobrança leem `os.environ["financeiro_email"]`. O operador troca para `contas@empresa.com` no Lion; a próxima execução de cada um já recebe o valor novo.

## 2. Metas, não-metas e anti-metas

**Metas**

- Tela "Variáveis" no Lion para criar, editar e excluir variáveis com nome, valor e comentário.
- Cada Robot recebe só as variáveis que o **próprio código** lê (`os.getenv("nome")` / `os.environ["nome"]`). O Lion encontra esses nomes nos `.py` do pacote ao publicar; não existe arquivo de declaração (revisão de 2026-12-16, a pedido do operador: "tinha que ser só no código").
- Uma variável pode ter o valor **escondido** (revisão de 2026-12-16): a tela mostra ••••••, o valor fica criptografado no banco e só quem tem a permissão `Variables`/`reveal` vê, clicando no olho.
- O Cheetah entrega ao processo do Robot somente as variáveis declaradas, como variáveis de ambiente do processo, lidas com `os.environ` (ou `$env:` / `%nome%` em programas que o Robot abrir).
- Mudar o valor no Lion vale para a próxima execução de todos os Robots que declaram a variável.
- O Lion mostra quais Robots e versões usam cada variável e avisa antes de excluir.

**Não-metas**

- Guardar segredos. Senhas, tokens e chaves continuam no Vault. A tela deve dizer isso.
- Variáveis por pasta, por máquina ou por ambiente (desenvolvimento/produção). Uma variável tem um único valor global.
- Alterar o Windows da máquina. Nada é gravado com `setx`, no registro ou em arquivo.
- Mudar o valor de um Robot que já está rodando.
- Entregar variáveis às Fontes de IA.

**Anti-metas (falha mesmo se "funcionar")**

- Um Robot rodar com uma variável que o código lê faltando ou vazia sem que a execução falhe de forma visível.
- Valores aparecerem em logs de execução, logs técnicos, diagnósticos ou respostas de erro.
- A lista de variáveis de um Robot publicado mudar depois da publicação (`RobotVersion` é imutável).

## 3. Restrições

- Seguir `AGENTS.md`: Alembic como fonte do schema (upgrade, downgrade e `alembic check` em PostgreSQL descartável), modelos Pydantic explícitos com teste de contrato, nenhuma exceção crua para o cliente, RBAC exato no backend refletido nas ações da tela, textos em PT-BR, componentes compartilhados (`PageHeader`, `PanelHeader`, `SearchField`, `TextField`, `Button`, `useDialogFocus`, `useInteraction` com confirmação digitada para exclusão), tokens semânticos, 320 px, temas claro/escuro.
- Compatibilidade: Robots já publicados, sem declaração, continuam rodando exatamente como hoje (não recebem variáveis). Um Cheetah antigo com um Lion novo, e o contrário, não podem quebrar execuções de Robots sem declaração.
- A conexão Cheetah → Lion usa o mesmo canal e a mesma autenticação já usados pelo Vault (`agent_token` + `execution_id`).
- Lion e Cheetah são instaladores separados; os dois precisam de versão nova e do teste ponta a ponta antes da entrega.

## 4. Abordagens consideradas

| Abordagem | Como funciona | Troca |
|---|---|---|
| **A. Biblioteca, igual ao Vault** | Robot chama `variables.get("nome")`, Cheetah busca no Lion na hora | Respeita pastas e registra cada leitura, mas só funciona em Python com a biblioteca `rpa` |
| **B. Usar o Vault** | Credencial com um campo | Funciona hoje, mas o valor fica escondido como senha, sem comentário, e mistura segredos com valores comuns |
| **C. Variável de ambiente do processo** (**escolhida**) | Cheetah coloca as variáveis no processo do Robot antes de iniciá-lo | Robot lê com `os.environ`, funciona com qualquer programa que ele abrir e substitui o `setx`; não registra se o Robot realmente leu |

Escolha do operador: **C**. Primeiro foi proposto entregar todas as variáveis a todos os Robots; o operador pediu que cada Robot receba **só as que declarar**.

Onde declarar, consideradas:

- **Na tela do Robot no Lion** (marcar caixas): muda sem publicar, mas pode ficar desencontrado do código.
- **Dentro do pacote do Robot** (**escolhida**): a lista acompanha o código e cada versão publicada; voltar para uma versão antiga traz a lista antiga junto. O operador confirmou: "tem que ser dentro do robô". Só os **nomes** ficam no pacote; os **valores** ficam só no Lion.

## 5. Desenho

### 5.1 Nomes lidos do código (substitui o `savannaz-variables.json`)

> Revisão de 2026-12-16. A primeira versão usava um arquivo `savannaz-variables.json`; o operador recusou ("pra que eu iria ter um json? tinha que ser só no código"). O texto abaixo vale; o arquivo não existe mais.

- O Lion lê os `.py` do pacote (`variables/code_scan.py`) e coleta os nomes literais usados em `os.getenv("x")`, `os.environ["x"]` e `os.environ.get("x")`. `"x" in os.environ` e `setdefault` não contam.
- **Todo** nome encontrado tem de existir em Variáveis. Se não existir (incluindo nome reservado ou fora da regra), a publicação é bloqueada: "A variável `X` não existe. Crie em Variáveis antes de publicar." No Development: "... antes de executar." Não há lista de nomes "do Windows" ignorados: o operador decidiu que só valem variáveis de Variáveis.
- Pastas ignoradas: `venv`, `.venv`, `site-packages`, `__pycache__`, `.git`. Código de bibliotecas incluídas no pacote é lido.
- Um `.py` com erro de sintaxe ou que não seja UTF-8 bloqueia a publicação.
- Robot que não lê nenhuma variável: publica e roda como antes.

### 5.2 Regras do nome

- Só `A-Z`, `a-z`, `0-9` e `_`; começa com letra; até 64 caracteres. Ex.: `financeiro_email`.
- Único sem diferenciar maiúsculas de minúsculas (`Financeiro_Email` e `financeiro_email` não podem coexistir), porque o Windows também não diferencia.
- Proibidos os prefixos `RPA_`, `SAVANNAZ_` e `DUET_` (já usados pelo Cheetah, por exemplo `RPA_VAULT_TOKEN`) e nomes de sistema que mudariam o comportamento do processo: `PATH`, `PATHEXT`, `PYTHONPATH`, `PYTHONHOME`, `PYTHONSTARTUP`, `COMSPEC`, `SYSTEMROOT`, `WINDIR`, `TEMP`, `TMP`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `PROGRAMDATA`, `HOMEDRIVE`, `HOMEPATH`, `SYSTEMDRIVE`, `USERNAME`, `USERDOMAIN`, `COMPUTERNAME`, qualquer nome começando por `PYTHON`, e os de certificados confiáveis `SSL_CERT_FILE`, `SSL_CERT_DIR`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE` (trocá-los faria o Robot aceitar HTTPS interceptado sem aviso). Proxies (`HTTP_PROXY` e afins) continuam permitidos: o Robot precisa declarar o nome e o TLS continua validado.
- O nome não muda depois de criado (renomear quebraria Robots publicados). Para "renomear", cria-se outra e exclui-se a antiga.

### 5.3 Valor e comentário

- Valor: texto de 1 linha, até 4.000 caracteres, sem caractere nulo. Pode ser vazio? **Não** — vazio é recusado, para que "faltando" nunca passe como "vazio".
- Comentário: até 500 caracteres, opcional na API, mas a tela pede preenchimento ("Para que serve esta variável?").
- Números e sim/não são guardados como texto; o Robot converte se precisar (é assim que variáveis de ambiente funcionam).
- **Esconder valor** (revisão de 2026-12-16): marcado, o valor é criptografado com a chave mestra do Vault, ligado ao nome (`global_variable:<nome em minúsculas>`). Lista, respostas de criar/editar e histórico devolvem `value: null`. `POST /variables/{id}/reveal` (permissão `reveal`) devolve o valor e grava "Valor revelado" no histórico. Editar sem mandar valor mantém o atual. Mostrar de novo uma escondida exige `reveal` (403 sem ela). Esconder também criptografa o histórico antigo do mesmo nome; mostrar de novo não descriptografa o histórico. O Robot recebe o valor normal. Falha de criptografia: 503 com mensagem PT-BR, sem detalhe técnico. Downgrade da migração recusa enquanto houver variável escondida.

### 5.4 Lion — banco (Alembic)

- `global_variables`: `id`, `name`, `name_normalized` (minúsculas, único), `value`, `comment`, `created_at`, `created_by`, `updated_at`, `updated_by`.
- `global_variable_events`: histórico de criar/editar/excluir com usuário, data/hora, nome, valor anterior e valor novo, comentário anterior e novo.
- `robot_versions.declared_variables`: lista JSON dos nomes encontrados no código, gravada na publicação e nunca alterada.
- `global_variables.hidden` e `global_variable_events.hidden` (booleano, padrão falso; migração `b7d2e4a91c36`).

### 5.5 Lion — publicação

- `prepare_release` lê os `.py` do snapshot (5.1), valida (5.2) e confere se todos os nomes existem no Lion. Se faltar algum, a publicação é bloqueada: "A variável `financeiro_email` não existe. Crie em Variáveis antes de publicar."
- A lista vai para `robot_versions.declared_variables` e para o `savannaz-release.json` (`"variables": [...]`).
- Importação de pacote: mesma leitura e validação.

### 5.6 Lion — API

Permissão nova no RBAC: módulo `Variables` com `view`, `create`, `edit`, `delete` e `reveal` (mesmo padrão de `require_permission("Robots", "view")`). Administrador recebe todas por padrão; os outros perfis só recebem `reveal` se marcado.

- `GET /variables` (view): lista com nome, valor, comentário, último a alterar, quando, e "usada por" (Robots/versões que declaram).
- `POST /variables` (create), `PUT /variables/{id}` (edit — valor e comentário), `DELETE /variables/{id}` (delete).
- `GET /variables/{id}/history` (view).
- Exclusão de variável usada por alguma versão de Robot: permitida, mas a resposta de pré-visualização e a tela listam os Robots afetados e exigem confirmação digitada do nome.
- `POST /variables/{id}/reveal` (reveal): valor de uma variável escondida.
- Para o Cheetah: `POST /vault/agent/variables` com `{"execution_id": N}` (o campo `names` é opcional; ausente = tudo que foi gravado para a execução). Texto original: `GET /vault/agent/variables?execution_id=N` (ou rota irmã equivalente), autenticada por `agent_token`, igual à rota de credenciais. O Lion confere que a execução pertence àquele Device e está em andamento, resolve a lista declarada (versão publicada → `declared_variables`; execução de Development → nomes lidos do código no pedido de execução e guardada em `executions.declared_variables`; a conferência é a mesma da produção, a pedido do operador, "para não ter surpresa em produção") e devolve `{nome: valor}` só dessas. Se alguma não existir mais, responde erro de negócio com os nomes faltando.
- Modelos Pydantic explícitos e teste de contrato para todas as respostas.

### 5.7 Cheetah — entrega

- Em `preparar_ambiente_robot` (`execution/robot_environment.py`), antes de iniciar o processo, o Cheetah chama a rota do Lion uma vez por execução (o Lion é a única fonte da lista) e acrescenta os valores à cópia do ambiente (`ambiente_rpa`). O valor do Lion vence uma variável de mesmo nome que já exista na máquina, só nesse processo.
- Se a chamada falhar ou faltar alguma variável, o Robot **não é iniciado** e a execução termina como falha com: "Não foi possível carregar as variáveis globais: …" (motivo em PT-BR, sem valores).
- Robot que não lê nenhuma variável: o Lion devolve `{}` antes de conferir o estado da execução. Lion antigo sem a rota (404 "Not Found"): o Cheetah segue com `{}`. Cheetah antigo (1.0.11) com Lion novo: o Robot recebe `None` em `os.getenv` sem aviso — reinstalar o Cheetah junto com o Lion.
- Logs do Cheetah: só os **nomes** entregues ("[VARIÁVEIS] Entregues: financeiro_email, pasta_relatorios"), nunca os valores. Se o código do Robot imprimir um valor no próprio log, é escolha de quem escreveu o Robot (confirmado pelo operador). O print atual de URL do `vault_client` não pode ser copiado para valores.
- As variáveis somem quando o processo termina; programas abertos pelo Robot herdam durante a execução.

### 5.8 Tela "Variáveis" no Lion

- Rota nova `/variables`, item no menu perto do Vault, `PageHeader` "Variáveis", descrição "Valores usados pelas automações. Não guarde senhas aqui — use o Vault."
- Tabela com `SearchField` (busca em nome e comentário), colunas Nome, Valor, Comentário, Usada por, Alterada por/em.
- Criar/editar em modal (`TextField`): nome (só na criação), valor, comentário e o interruptor "Esconder valor".
- Variável escondida: ••••••; olho para revelar só com `reveal`. O valor revelado fica só no estado da tela, nunca nos dados atualizados a cada 60 s.
- Excluir com `useInteraction` e confirmação digitada, mostrando os Robots afetados.
- Histórico por variável.
- Botões aparecem conforme a permissão do usuário.
- Na tela do Robot/versão: lista somente leitura "Variáveis usadas".

### 5.9 Testes e entrega

- Lion: pytest (validação de nomes, publicação bloqueada, rota do Cheetah com Device errado/execução encerrada/variável excluída, histórico, RBAC, contrato), Alembic upgrade/downgrade/check, todos os gates de `AGENTS.md`.
- Cheetah: unittest da montagem do ambiente (declarado, não declarado, falha do Lion, nome já existente na máquina, nenhum valor em log).
- Ponta a ponta: instaladores novos de Lion e Cheetah num PostgreSQL descartável, depois na VM, com um Robot de teste que grava `os.environ["financeiro_email"]` no log; trocar o valor e rodar de novo; executar também "sem tela".

## 6. Decisões tomadas por mim (operador confirmou 2 a 7 e 9 em 2026-12-15; 1 esclarecido; 8 mantido só com view/create/edit/delete — o operador retirou o pedido de "usar")

- ~~Nome do arquivo `savannaz-variables.json` na raiz do projeto.~~ Substituído pela leitura do código (5.1).
- Regras de nome e lista de nomes proibidos (5.2); nome não pode ser renomeado.
- Valor vazio recusado; limite de 4.000 caracteres; comentário até 500.
- Publicação **bloqueada** (não só avisada) quando falta variável.
- Exclusão permitida mesmo em uso, com confirmação digitada e lista de afetados.
- Falha da busca = Robot não inicia.
- Módulo RBAC `Variables` com view/create/edit/delete; `reveal` acrescentado em 2026-12-16 (escolha do operador: "Permissão nova").
- Execuções de teste do Development também recebem as variáveis (confirmado pelo operador: "se não, como vai testar").

## 7. Deixado para quem for construir

- Nome exato da rota do Cheetah no Lion e onde registrá-la.
- Detalhes de layout da tela dentro dos componentes compartilhados.
- Ordem das migrações e da seed de permissões.
