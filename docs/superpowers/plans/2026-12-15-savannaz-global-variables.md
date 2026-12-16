# SAVANNAZ — Variáveis globais: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O operador cadastra variáveis (nome, valor, comentário) no Lion; cada Robot declara no pacote os nomes que usa; o Cheetah entrega só esses valores ao processo do Robot como variáveis de ambiente.

**Architecture:** Lion ganha tabela `global_variables` + histórico, rota administrativa `/variables`, rota do Cheetah `POST /vault/agent/variables` e a lista imutável `robot_versions.declared_variables` gravada na publicação. O Robot declara nomes em `savannaz-variables.json` na raiz do projeto. O Cheetah lê esse arquivo do pacote extraído, pede os valores ao Lion com `agent_token` + `execution_id` e os acrescenta ao ambiente do processo em `preparar_ambiente_robot`; falha = Robot não inicia.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL, Pydantic, pytest (Lion); FastAPI + unittest + PyInstaller (Cheetah); React + TypeScript + Vite (frontend).

**Spec:** `docs/superpowers/specs/2026-12-15-savannaz-global-variables-design.md`


> **Revisão de 2026-12-16 (depois da execução das Tasks 1–8).** O operador recusou o arquivo `savannaz-variables.json`: os nomes agora vêm do código do Robot (`os.getenv`/`os.environ`), lidos pelo Lion em `variables/code_scan.py`. Onde este plano fala do arquivo, vale a seção 5.1 da spec. O operador também pediu valor escondido com a permissão nova `Variables`/`reveal` (spec 5.3, 5.6 e 5.8; migração `b7d2e4a91c36`). As decisões estão no ledger, nas linhas `Revision:`.

## Global Constraints

- Branch Lion: `feat/global-variables` a partir de `main`. Branch Cheetah (`RPA-Agent`): `feat/global-variables` a partir de `main`.
- **Todo commit e todo push só com "ok" explícito do operador**, um pedido por ação. Os passos "Commit" abaixo significam: parar, mostrar o que vai no commit e pedir o ok.
- Testes do Lion sempre com `DATABASE_URL=postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test` (inválido) e `PROGRAMDATA`/`SAVANNAZ_ASSISTANTS_STORAGE_DIR` no scratchpad; testes de banco (`SAVANNAZ_RUN_DATABASE_TESTS=true`) só em PostgreSQL descartável. Nunca imprimir `DATABASE_URL`.
- Arquivo de declaração: `savannaz-variables.json`, formato `{"schema_version": 1, "variables": ["nome", ...]}`.
- Nome: regex `^[A-Za-z][A-Za-z0-9_]{0,63}$`; único sem diferenciar maiúsculas; proibidos prefixos `RPA_`, `SAVANNAZ_`, `DUET_` (sem diferenciar maiúsculas) e os nomes `PATH, PATHEXT, PYTHONPATH, PYTHONHOME, PYTHONSTARTUP, COMSPEC, SYSTEMROOT, WINDIR, TEMP, TMP, USERPROFILE, APPDATA, LOCALAPPDATA, PROGRAMDATA, HOMEDRIVE, HOMEPATH`; nome não pode ser alterado depois de criado.
- Valor: 1 a 4.000 caracteres, sem `\x00`, sem quebra de linha. Comentário: 0 a 500 caracteres.
- Permissões: módulo `Variables`, ações `view`, `create`, `edit`, `delete`. Sem ação `use`.
- Valores nunca aparecem em log do Lion, log do Cheetah, diagnóstico ou resposta de erro. Logs citam só nomes.
- Robot sem `savannaz-variables.json`: comportamento idêntico ao atual; o Cheetah não chama o Lion.
- Textos de tela e de erro em PT-BR. Copy fixa: descrição da página "Valores usados pelas automações. Não guarde senhas aqui — use o Vault."; publicação bloqueada "A variável `{nome}` não existe. Crie em Variáveis antes de publicar."; falha no Cheetah "Não foi possível carregar as variáveis globais: {motivo}".
- Gates de `AGENTS.md` antes de declarar pronto: brand, lint, build, ui-contract, components, visual (inclui 320 px), pytest completo, parser PowerShell, `git diff --check`, Alembic upgrade/downgrade/check em PostgreSQL descartável; Cheetah: unittest completo.

## Review Focus

1. Variável excluída depois que um Robot foi publicado declarando-a → a execução falha antes de iniciar, com o nome faltando na mensagem (Task 5 e Task 6 testam).
2. Execução de outro Device ou já encerrada pedindo variáveis → 403/409 sem valores (Task 5).
3. Robot publicado pedindo nome que não declarou na publicação (pacote adulterado) → recusado (Task 5).
4. Variável com o mesmo nome já existente no Windows da máquina → valor do Lion vence só no processo do Robot (Task 6).
5. Lion antigo (sem a rota, 404) e Robot com declaração → falha clara; Robot sem declaração → roda normal (Task 6).

---

### Task 1: Regras de nome, valor e declaração (Lion)

**Files:**
- Create: `variables/__init__.py`, `variables/rules.py`
- Test: `tests/test_global_variables_rules.py`

**Interfaces:**
- Produces:
  - `DECLARATION_FILE = "savannaz-variables.json"`
  - `class VariableRuleError(ValueError)` — mensagem PT-BR pronta para o usuário.
  - `validate_name(name: str) -> str` — devolve o nome sem espaços nas pontas ou levanta `VariableRuleError`.
  - `normalize_name(name: str) -> str` — `name.lower()`.
  - `validate_value(value: str) -> str`, `validate_comment(comment: str | None) -> str`.
  - `read_declaration(contents: dict[str, bytes]) -> list[str]` — recebe o mapa caminho→bytes de um pacote/snapshot; ausente → `[]`; inválido (JSON, `schema_version != 1`, `variables` não-lista, nome inválido, repetido sem diferenciar maiúsculas) → `VariableRuleError`.

- [ ] **Step 1: Write the failing tests**

```python
def test_aceita_nomes_validos():
    for nome in ("financeiro_email", "A", "x" * 64, "Pasta_2"):
        assert validate_name(nome) == nome

def test_recusa_nomes_invalidos():
    for nome in ("", "1abc", "com espaço", "ação", "x" * 65, "rpa_token", "Savannaz_X", "DUET_A", "path", "TEMP", "PythonPath"):
        with pytest.raises(VariableRuleError):
            validate_name(nome)

def test_valor_e_comentario():
    assert validate_value("financeiro@empresa.com") == "financeiro@empresa.com"
    for invalido in ("", "a\nb", "a\x00", "x" * 4001):
        with pytest.raises(VariableRuleError):
            validate_value(invalido)
    assert validate_comment(None) == ""
    with pytest.raises(VariableRuleError):
        validate_comment("x" * 501)

def test_declaracao_ausente_e_valida():
    assert read_declaration({"main.py": b""}) == []
    body = b'{"schema_version": 1, "variables": ["financeiro_email", "pasta"]}'
    assert read_declaration({"savannaz-variables.json": body}) == ["financeiro_email", "pasta"]

def test_declaracao_invalida():
    for body in (b"{", b'{"schema_version": 2, "variables": []}', b'{"schema_version": 1, "variables": "x"}',
                 b'{"schema_version": 1, "variables": ["a", "A"]}', b'{"schema_version": 1, "variables": ["RPA_X"]}'):
        with pytest.raises(VariableRuleError):
            read_declaration({"savannaz-variables.json": body})
```

- [ ] **Step 2: Run to verify fail** — `.venv/Scripts/python.exe -m pytest tests/test_global_variables_rules.py -q` → FAIL (`ModuleNotFoundError: variables`).
- [ ] **Step 3: Implement `variables/rules.py`** with the interfaces above and the constants from Global Constraints.
- [ ] **Step 4: Run to verify pass** — same command → all PASS.
- [ ] **Step 5: Commit (pedir ok)** — `Add the naming and declaration rules for global variables`.

### Task 2: Banco, migração e permissões (Lion)

**Files:**
- Create: `models/variables.py`, `migrations/versions/<rev>_global_variables.py` (`down_revision = "e6c2f8a4b1d9"`)
- Modify: `models/__init__.py` (importar `GlobalVariable`, `GlobalVariableEvent`), `models/robots.py` (`RobotVersion.declared_variables`), `models/executions.py` (`Execution.declared_variables`), `permissions.py` (`PERMISSOES_INICIAIS`)
- Test: `tests/test_permission_catalog.py`, `tests/test_database_migrations.py`

**Interfaces:**
- Produces:
  - `GlobalVariable` (`global_variables`): `id` PK, `name` String(64) not null, `name_normalized` String(64) not null **unique**, `value` Text not null, `comment` String(500) not null default `""`, `created_at`, `created_by` (FK users.id, nullable), `updated_at`, `updated_by` (FK users.id, nullable).
  - `GlobalVariableEvent` (`global_variable_events`): `id`, `variable_name` String(64), `action` (`created|updated|deleted`), `old_value` Text null, `new_value` Text null, `old_comment` String(500) null, `new_comment` String(500) null, `user_id` FK null, `created_at`; índice em `variable_name`. Sem FK para `global_variables` (o histórico sobrevive à exclusão).
  - `RobotVersion.declared_variables`: JSON not null, `server_default='[]'`.
  - `Execution.declared_variables`: JSON **nullable** — preenchido só em execuções de Development (lista lida do workspace no pedido de execução); NULL nas demais.
  - Permissões `("Variables","view")`, `("Variables","create")`, `("Variables","edit")`, `("Variables","delete")` em `PERMISSOES_INICIAIS` (Administrador recebe por `sincronizar_permissoes_administrador`).

- [ ] **Step 1: Failing test** — em `tests/test_permission_catalog.py`, acrescentar as 4 tuplas `Variables` ao conjunto exigido; rodar → FAIL.
- [ ] **Step 2: Implement models, migração (upgrade e downgrade completos) e permissões.**
- [ ] **Step 3: Run** `pytest tests/test_permission_catalog.py tests/test_database_migrations.py -q` → PASS.
- [ ] **Step 4: Verify on disposable PostgreSQL** — `alembic upgrade head`, `alembic downgrade -1`, `alembic upgrade head`, `alembic check` → sem diferenças.
- [ ] **Step 5: Commit (pedir ok)** — `Store global variables, their history and each release's declared names`.

### Task 3: Serviço e API administrativa (Lion)

**Files:**
- Create: `variables/service.py`, `schemas/variables.py`, `api/variables.py`
- Modify: `main.py` (registrar `variables_router` junto dos outros `include_router`)
- Test: `tests/test_global_variables_api.py`, `tests/test_frontend_assets.py`

**Interfaces:**
- Consumes: Task 1 rules; Task 2 models.
- Produces (schemas Pydantic):
  - `GlobalVariableUsage {robot_id: int, robot_name: str, versions: list[str]}`
  - `GlobalVariableItem {id, name, value, comment, created_at, created_by_username: str | None, updated_at, updated_by_username: str | None, used_by: list[GlobalVariableUsage]}`
  - `GlobalVariablesResponse {status: Literal["success"], variables: list[GlobalVariableItem]}`
  - `GlobalVariableCreateRequest {name, value, comment=""}`, `GlobalVariableUpdateRequest {value, comment}` (sem `name`; `extra="forbid"`)
  - `GlobalVariableEventItem {action, old_value, new_value, old_comment, new_comment, username: str | None, created_at}`; `GlobalVariableHistoryResponse {status, events}`
- Rotas (`APIRouter(prefix="/variables")`):
  - `GET ""` — `Variables:view`
  - `POST ""` — `Variables:create`; nome repetido (normalizado) → 409 "Já existe uma variável com esse nome."
  - `PUT "/{variable_id}"` — `Variables:edit`
  - `DELETE "/{variable_id}"` — `Variables:delete`; corpo `{"confirm_name": str}` deve ser igual ao nome, senão 400.
  - `GET "/{variable_id}/history"` — `Variables:view`
- Serviço: cada criar/editar/excluir grava um `GlobalVariableEvent` na mesma transação. `used_by` vem de `RobotVersion.declared_variables` comparando por nome normalizado.

- [ ] **Step 1: Failing tests** — (a) sem banco: cada rota declara a permissão exata (inspecionar `dependencies` como em `tests/test_agent_ai_settings.py`) e `response_model`; `GlobalVariableUpdateRequest(name="x", ...)` → `ValidationError`; (b) com `SAVANNAZ_RUN_DATABASE_TESTS=true`: criar → listar com `used_by=[]`; duplicado `Financeiro_Email` → 409; editar valor grava evento com `old_value`/`new_value`; excluir com `confirm_name` errado → 400, certo → some da lista e o histórico continua; `RobotVersion` com `declared_variables=["financeiro_email"]` aparece em `used_by`; (c) `tests/test_frontend_assets.py`: recarregar `/variables` no navegador (Accept `text/html`) serve a página, e `GET /variables` com Accept JSON chega na API (mesmo padrão do teste de `/vault`).
- [ ] **Step 2: Run → FAIL.**
- [ ] **Step 3: Implement service, schemas, router and registration.** Erros de regra viram 400 com a mensagem de `VariableRuleError`; nenhuma exceção crua sai (manter `tests/test_api_error_safety.py`).
- [ ] **Step 4: Run** `pytest tests/test_global_variables_api.py tests/test_frontend_assets.py tests/test_api_error_safety.py -q` (sem banco) e o bloco de banco em PostgreSQL descartável → PASS.
- [ ] **Step 5: Commit (pedir ok)** — `Let operators manage global variables in the Lion`.

### Task 4: Publicação, importação e teste no Development (Lion)

**Files:**
- Modify: `releases/service.py` (`prepare_release`, manifesto ~linha 751, `RobotVersion(` ~linha 937), `robots/import_service.py` (`RobotVersion(` ~linha 692), `executions/service.py` (antes de `build_project_package` para execução de Development), `robots/serializers.py` + `schemas/robots.py` (`RobotVersionCatalogItem.declared_variables: list[str]`)
- Create: `variables/declarations.py`
- Test: `tests/test_global_variables_publish.py`, `tests/test_robot_versions.py`

**Interfaces:**
- Consumes: `read_declaration`, `VariableRuleError` (Task 1); `GlobalVariable` (Task 2).
- Produces: `resolve_declared_variables(db, contents: dict[str, bytes]) -> list[str]` em `variables/declarations.py` — lê a declaração e levanta `VariableRuleError("A variável `{nome}` não existe. Crie em Variáveis antes de publicar.")` para o primeiro nome que não existe no banco (ordem do arquivo).
- Publicação: `declared_variables` da nova `RobotVersion` = resultado; manifesto ganha `"variables": [...]`. Importação: idem. Execução de Development: chamar `resolve_declared_variables` sobre o workspace antes de empacotar; erro vira falha da solicitação de execução (400 com a mensagem), sem criar execução; sucesso grava a lista em `Execution.declared_variables` (lista vazia quando não há arquivo).

- [ ] **Step 1: Failing tests** — publicação com arquivo válido grava `declared_variables` e o manifesto; nome inexistente → erro com a copy exata e nenhuma `RobotVersion` criada; sem arquivo → `[]`; `serialize_robot_version_catalog_item` expõe `declared_variables`; execução de Development com nome inexistente → 400 sem `Execution` nova; execução de Development válida grava `Execution.declared_variables`.
- [ ] **Step 2: Run → FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/test_global_variables_publish.py tests/test_robot_versions.py tests/test_entrypoint_manifest_compat.py -q` + bloco de banco → PASS.
- [ ] **Step 5: Commit (pedir ok)** — `Record each release's declared variables and block publishing when one is missing`.

### Task 5: Rota do Cheetah para buscar valores (Lion)

**Files:**
- Modify: `api/variables.py` (segundo router `variables_agent_router = APIRouter(prefix="/vault/agent")`), `main.py`
- Modify: `variables/service.py` (`resolve_variables_for_execution`)
- Test: `tests/test_global_variables_agent.py`

**Interfaces:**
- Consumes: `validar_agent_token` (mesma dependência de `api/vault_credentials.py::resolver_credencial_agent`).
- Produces:
  - `POST /vault/agent/variables` corpo `AgentVariablesRequest {execution_id: int, names: list[str] (1..200)}` → `AgentVariablesResponse {status: "success", variables: dict[str, str]}`.
  - `resolve_variables_for_execution(db, agent, execution_id: int, names: list[str]) -> dict[str, str]`.
- Regras: execução inexistente → 404; `execution.agent_id != agent.agent_id` → 403; status fora de `{"dispatched", "running"}` → 409 "A execução não está em andamento." (confirmar os status reais em `tests/test_execution_dispatch_characterization.py`); lista declarada = `RobotVersion.declared_variables` da versão (`source_type == "robot"`) ou `Execution.declared_variables` (`source_type == "development"`; NULL conta como `[]`) — **mesma conferência nos dois casos**, para o Development se comportar como produção: todo nome pedido precisa estar na lista, senão 403 "O Robot pediu variáveis que não declarou."; nomes que não existem → 409 com `detail = "Variáveis não encontradas: a, b"`. Log técnico só com execution_id, agent_id e nomes.

- [ ] **Step 1: Failing tests** — os casos acima, incluindo Development pedindo nome fora de `Execution.declared_variables` → 403, + sucesso devolvendo só os nomes pedidos + teste que captura logs (`caplog`) e afirma que nenhum valor aparece.
- [ ] **Step 2: Run → FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/test_global_variables_agent.py tests/test_api_error_safety.py -q` + bloco de banco → PASS.
- [ ] **Step 5: Commit (pedir ok)** — `Give the Cheetah the declared variables of a running execution`.

### Task 6: Entrega no Cheetah (RPA-Agent)

**Files:**
- Create: `execution/global_variables.py`
- Modify: `communication/vault_client.py` (método `get_variables`), `execution/robot_environment.py` (`preparar_ambiente_robot`), `execution/runner.py` (tratar `GlobalVariablesError` como falha antes de iniciar)
- Test: `tests/test_global_variables.py`

**Interfaces:**
- Consumes: `POST /vault/agent/variables` (Task 5).
- Produces:
  - `DECLARATION_FILE = "savannaz-variables.json"`
  - `class GlobalVariablesError(RuntimeError)`
  - `read_declared_names(package_root: str) -> list[str]` — ausente → `[]`; inválido → `GlobalVariablesError`. Usar `garantir_arquivo_dentro_diretorio`.
  - `VaultClient.get_variables(execution_id: int, names: list[str]) -> dict[str, str]` — HTTP 4xx/5xx vira `GlobalVariablesError` com o `detail` PT-BR do Lion (404 da rota inexistente: "o Lion não oferece variáveis globais; atualize o Lion"). Não imprimir URL com valores nem o corpo da resposta.
  - `preparar_ambiente_robot(..., variable_loader: Callable[[int, list[str]], dict[str, str]] | None = None)` — se houver nomes declarados, chama o loader e faz `ambiente_rpa[nome] = valor` (remove antes qualquer chave existente que só difira em maiúsculas); registra `"[VARIÁVEIS] Entregues: a, b"`.
- `runner.py`: `GlobalVariablesError` → execução falha com "Não foi possível carregar as variáveis globais: {motivo}" e o processo do Robot não é criado.

- [ ] **Step 1: Failing tests (unittest)** — sem arquivo: loader não é chamado e o ambiente não muda; com arquivo: só os nomes declarados entram; variável já existente `Financeiro_Email` na máquina é substituída; loader levanta erro → `GlobalVariablesError` e nenhum processo; arquivo inválido → erro; log contém nomes e nunca valores.
- [ ] **Step 2: Run** `venv/Scripts/python.exe -m unittest tests.test_global_variables -v` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `venv/Scripts/python.exe -m unittest discover -s tests -v` (com `SAVANNAZ_CHEETAH_DATA_DIR` no scratchpad) → PASS.
- [ ] **Step 5: Commit (pedir ok)** — `Hand each robot the global variables it declares`.

### Task 7: Tela "Variáveis" e lista no Robot (frontend)

**Files:**
- Create: `frontend/src/services/variablesApi.ts`, `frontend/src/hooks/variables/useGlobalVariables.ts`, `frontend/src/pages/Variables.tsx`, `frontend/src/components/variables/VariableEditorDialog.tsx`, `frontend/src/components/variables/VariableHistoryDialog.tsx`
- Modify: `frontend/src/App.tsx` (rota `/variables` com `LazyPage`), `frontend/src/components/navigation/Sidebar.tsx` (grupo "Administração", antes de "Credenciais": `{ to: "/variables", label: "Variáveis", permissions: ["Variables:view"], icon: Variable }`), tela de versões do Robot (lista somente leitura "Variáveis usadas" a partir de `declared_variables`), `frontend/scripts/visual-check.mjs` (casos `variables-390-light`, `variables-1440-dark`, `variables-readonly-1440-light`)
- Test: `tests/test_global_variables_frontend_contract.py` (padrão de `tests/test_baboon_assistants_frontend_contract.py`)

**Interfaces:**
- Consumes: rotas e schemas da Task 3; `declared_variables` da Task 4.
- Produces: tipos TS `GlobalVariable`, `GlobalVariableUsage`, `GlobalVariableEvent` com os mesmos campos dos schemas.
- Composição: `PageHeader` (título "Variáveis", descrição fixa das Global Constraints), `PanelHeader`, `SearchField` (filtra nome e comentário no cliente), tabela Nome/Valor/Comentário/Usada por/Alterada, `Button`, `TextField`/`TextAreaField` no editor, `useDialogFocus` + portal + `ui-modal-backdrop`/`ui-modal-surface`, `useInteraction` com confirmação digitada do nome para excluir (mostrando "Usada por"), `EmptyState`, ações visíveis só com `can("Variables:create|edit|delete")`, campo Nome desabilitado na edição.

- [ ] **Step 1: Failing contract test** — campos dos tipos TS = campos dos schemas Pydantic; Sidebar declara `Variables:view`; App tem rota `/variables`.
- [ ] **Step 2: Run → FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/test_global_variables_frontend_contract.py -q`; em `frontend/`: `npm run test:brand`, `npm run lint`, `npm run build`, `npm run test:ui-contract`, `npm run test:components`, e com Vite rodando `npm run test:visual` → tudo passa.
- [ ] **Step 5: Commit (pedir ok)** — `Add the Variables screen and show each release's variables`.

### Task 8: Instaladores e teste ponta a ponta

**Files:**
- Modify: versão do Cheetah e do Lion, `agent/SAVANNAZ-Cheetah.exe`, `agent/SAVANNAZ-Cheetah-Service.exe`, `packaging/windows/manifests/dependencies.json`, `security/binary-artifacts.json` (mesmo procedimento do commit `a0956d3`)

- [ ] **Step 1:** Gates completos de `AGENTS.md` no Lion e unittest completo no Cheetah → tudo passa.
- [ ] **Step 2:** Gerar Cheetah novo e embutir no Lion; gerar instalador Lion.
- [ ] **Step 3:** Em PostgreSQL descartável: instalar/atualizar a partir da versão anterior, `/health/ready` ok, login, criar `financeiro_email`, publicar Robot de teste que grava `os.environ["financeiro_email"]` no log, conferir "Usada por".
- [ ] **Step 4:** Na VM (instruções ao operador, um comando por linha): executar o Robot (sessão aberta e "sem tela"), trocar o valor, executar de novo e ver o novo valor; excluir a variável e ver a execução falhar antes de iniciar.
- [ ] **Step 5: Commits e pushes (um ok para cada).**
