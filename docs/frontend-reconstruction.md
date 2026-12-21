# Reconstrução integral do frontend — inventário e evidências

Atualizado em 26/09/2026. Este registro separa implementação, integração real local e limites de validação. A stack usada para os testes é dedicada e sintética; nenhuma automação foi publicada ou executada.

## Arquitetura e direção

O frontend continua em React, TypeScript e Vite, preservando rotas, hooks de domínio, contratos HTTP, sessão por cookie HttpOnly e RBAC recebido do backend. A reconstrução adota base mineral/grafite, Horizon Teal como interação e verde apenas para saúde/sucesso; elevação permanece neutra e seleção de texto é semântica nos dois temas. Marca e favicon SAVANNAZ são vetoriais e locais; não há CDN, analytics ou serviço visual externo.

O design system está em `frontend/src/styles/tokens.css`, com cores semânticas, superfícies, texto, bordas, tipografia, espaçamento, raios, elevação, movimento, camadas, shell e breakpoints. `theme-overrides.css` fecha a cobertura dos módulos legados. A escolha claro/escuro/sistema é persistida e resolvida antes do React para evitar flash.

`motion.css`, `controls.css`, `skeletons.css` e `refinements.css` formam a camada transversal de interação. Ela aplica transições de rota sem alterar o referencial dos overlays, feedback de hover/press/busy, entradas graduais, fundo ambiente, menus contextuais, selects acessíveis do design system e toggles animados preservando foco e semântica. `prefers-reduced-motion` desativa o movimento não essencial. Skeletons distintos para dashboard, tabelas, cards e painéis substituem spinners genéricos nas superfícies assíncronas.

O shell compartilhado organiza Operação, Construção e Administração, preserva RBAC, fornece skip link, foco visível, cabeçalho adaptativo e drawer móvel com fechamento por Escape/backdrop. A topbar foi reduzida às ações globais: removeu título/subtítulo duplicados e o controle de tema passou a usar exclusivamente ícones acessíveis para claro, escuro e sistema. Páginas são carregadas sob demanda; Monaco/Studio fica fora do bundle inicial. Busca e notificações sem implementação real foram removidas para não expor controles fictícios.

## Matriz rastreável

| Entrada | Finalidade, superfícies e permissões | Integrações preservadas | Implementação e validação |
|---|---|---|---|
| `/login` | Autenticação pública; formulário, envio, erro e ajuda | `POST /auth/login`, `GET /auth/me` | Reconstruída; login real, sessão, claro/escuro e 320/390/768/1440 validados. |
| `/` | `Dashboard:view`; indicadores, resultados por período, capacidade, execuções ativas, agenda, alertas, loading/erro/vazio | `/dashboard/overview`, `/executions` | Reconstruída e integrada; desktop/tablet/mobile e ambos os temas validados. |
| `/devices` (`/agents` redireciona) | `Agents:view/create/edit/delete/bootstrap`; dispositivos, cadastro, disponibilidade, saúde, ambiente, download e exclusão | `/agents`, `/agents/{id}/availability`, `/workload-role`, `/ai-settings`, `/execution-credential`, `/display`, `/environment`, `/download`, `/vault/device-credentials` | Reconstruída e integrada; ganhou busca, filtros, indicadores de capacidade/atenção, saúde derivada do heartbeat, atualização sem sobreposição e manutenção com motivo obrigatório. Cada mutação usa sua capacidade específica; leitura preserva saúde, manutenção e configuração sem expor switches, bootstrap ou comandos administrativos. Falhas de refresh preservam dados úteis; a pausa é atômica com a reserva. Cards, ações e estados foram validados em 390/768/1440 e nos dois temas. Cada card mostra a Credencial Windows de execução (somente o ID vindo de `execution_credential_id`; nunca segredo) e, com `Agents:edit` + `DeviceCredentials:view`, permite associá-la via `PATCH /agents/{id}/execution-credential`; `status: error` com HTTP 200 é tratado como falha. Fluxo Associar → escolher → Salvar verificado em navegador contra o build empacotado com API simulada; a execução real na VM permanece pendente. Cada card mostra a Função (RPA, IA ou RPA e IA); com `Agents:edit` ela muda via `PATCH /agents/{id}/workload-role`, com aviso de lentidão do chat em "RPA e IA". O servidor recusa tirar RPA de um Device com robô na fila, em execução ou com agendamento ativo, e nenhum seletor, agendamento, fila ou reserva envia robô a um Device só de IA. Devices com Função IA ou RPA e IA mostram as Fontes de IA: modo (Sem tela, padrão, ou Sessão aberta, com aviso de que a sessão Windows fica aberta) e Perguntas ao mesmo tempo (1 a 32, padrão 4), alterados com `Agents:edit` via `PATCH /agents/{id}/ai-settings`; o Cheetah recebe o limite no heartbeat. O editor foi verificado em 320 e 1440 px nos dois temas com API simulada (aviso, rejeição de 33, aceite de 8, sem estouro horizontal). Lint, build e auditorias passaram; a validação da tela em navegador e na VM permanece pendente. |
| `/automations/overview` | Entrada do ciclo; prioridades, capacidade, continuidade e atalhos conforme RBAC | projetos ativos, robôs da raiz, pastas e Devices disponíveis | Nova visão geral com payloads externos estreitados em runtime, requisições paralelas somente para domínios permitidos, skeleton contextual, falha parcial recuperável e atualização que preserva dados anteriores. Projetos recentes abrem diretamente o Studio. |
| `/automations/build` (`/development` compatível) | `Development:view`; projetos, busca, criação, Kanban e ciclo de aprovação | `/development/projects`, `/workflow/board`, preview/publish | Área de Construção do módulo. Mantém resumo, filtros e alternância entre Projetos, Kanban e Lixeira. A criação virou fluxo guiado e focado: ao abrir, métricas, filtros e grade cedem espaço ao formulário sem perder o estado do domínio; a ação por URL permite entrada direta e responsiva. |
| `/development/:projectId/studio` | Edição; checkout/checkin, explorer, Monaco, terminal, arquivos e bibliotecas | `/workspace/*`, `/checkout`, `/checkin`, bibliotecas, WebSocket | Reconstruída; desktop e 390 px validados. Checkout, arquivo temporário, salvar, excluir e checkin exercitados; terminal real não acionado. |
| `/automations/catalog/robots` (`/robots` compatível) | `Robots:view/create/delete`, `Executions:execute`, `Development:create`; árvore hierárquica, cards, upload/download, releases e ações | `/robot-folders`, `/robots/*`, `/versions`, execução, abrir como projeto | Catálogo operacional isolado de Bibliotecas. A árvore de pastas é ordenada e pesquisável, mantém ancestrais visíveis, oferece expansão global, ação rápida de subpasta e seleção acessível; criação escolhe o pai, antecipa o caminho e usa editor portaled com backdrop no viewport inteiro. Mantém métricas, breadcrumb navegável, busca, ordenação, grade/lista, upload direto, histórico, autoria, origem, hash e dependências de cada release; a Raiz aceita upload sem pasta artificial. |
| `/automations/catalog/libraries` | `Libraries:view`; árvore, busca, versões, publicação e vínculos | `/libraries/tree`, versões e dependências | Catálogo compartilhado em rota própria, carregado somente quando acessado. A gestão hierárquica compartilha toolbar e editor de pasta com Publicados: ordenação natural, busca com ancestrais, expansão/recolhimento, criação rápida, destino inline e prévia completa do caminho. Modais são portaled para o `body`, cobrem o viewport e preservam foco, permissões exatas e modo somente leitura. |
| `/executions` | `Executions:view/execute/stop/cancel`; resumo, filtros, detalhes, polling e fila | `/executions`, `/priority`, `/cancel`, `/execution/stop` | Reconstruída; leitura/polling, vazio e layouts validados. A fila expõe posição por dispositivo, tempo de espera, prioridade e janela de atenção; prioridade, cancelamento e parada aparecem somente com suas permissões exatas. O modal somente leitura substitui o seletor por um resumo estático e preserva diagnóstico/cópia. Operações reais não foram acionadas. |
| `/history` | `History:view`; pesquisa, situação, resultado e rastreabilidade | `/executions/history` | Reconstruída com pesquisa multicoluna, filtro padronizado de situação, contagem visível/total, recuperação de vazio e badge de status compartilhado. A tabela preserva todas as colunas por rolagem interna e teve os índices de largura corrigidos para a estrutura real de dez colunas. |
| `/schedules` | `Schedules:view/create/edit/delete`; pesquisa, situação, lista, formulário, status e exclusão | `/schedules`, `/options`, `/status` | Reconstruída e integrada com busca por robô/Device/tipo/ID, filtro de situação, contagem e vazio recuperável. O modal é portaled, responsivo e dividido por intenção, com skeleton de opções, erro recuperável, preservação do rascunho, validação antes do envio, foco/rolagem contidos e ações sempre alcançáveis. Criação, edição/status e exclusão são independentes; leitura conserva agenda e política de atraso sem comandos proibidos. Gravação exige robô publicado e não foi disparada. |
| `/logs` | `Logs:view`; atualização, falha parcial, níveis, vazio e timestamp | `GET /logs?limit=500[&level=&start=&end=]` | Módulos ausentes restaurados; página reconstruída e integrada. Conteúdo permanece texto, sem HTML injetado. Auditoria: ações autenticadas (POST/PUT/PATCH/DELETE) registram usuário, rota, recurso, origem (IP do socket) e resultado `accepted`/`denied`/`rejected`/`failed`, sem corpo nem query; eventos de domínio suprimem o genérico. "Aceita" não significa execução concluída. A consulta completa a página com arquivos rotacionados de dias anteriores. Filtro de período (mais recentes, 1 h, 24 h, 7 d, 30 d, personalizado) e nível aplicados no servidor antes do limite; arquivos rotacionados fora do período não são lidos. Exportação CSV no navegador contém exatamente os registros exibidos, somente campos do contrato, com neutralização de fórmulas; quando a leitura é truncada, o aviso orienta reduzir o período. |
| `/vault` | `Vault:view/create/edit/delete` e `DeviceCredentials:view/create/edit/delete`; pastas, credenciais e credenciais de dispositivo | `/vault/folders`, `/vault/credentials`, device credentials | Reconstruída com capacidades de mutação derivadas do RBAC exato: usuários de leitura mantêm busca, atualização e cópia de valores públicos, recebem contexto “Somente leitura” e não veem ações proibidas. Credenciais de automação são consultadas no servidor pela pasta selecionada, descartam respostas obsoletas, preservam dados no refresh da mesma pasta e pesquisam somente metadados não secretos. Formulários, vazios e layouts foram validados; segredos não foram criados, lidos nem alterados. |
| `/roles` | `Roles:view/create/edit/delete`; criação, busca, permissões, contagens e exclusão | `/roles`, `/roles/permissions`, `/roles/{id}/permissions` | Reconstruída com busca por nome/descrição/ID, contagem filtrada e capacidades independentes. Leitura permite consultar o catálogo e as permissões efetivas em switches bloqueados; criação, salvamento e exclusão só aparecem com autorização correspondente. O salvamento agora possui busy real e bloqueia repetição. Nenhum perfil real foi alterado. |
| `/users` | `Users:view/create/edit/delete`; busca, situação, criação, perfis, senha, status e exclusão | `/auth/users`, `/roles`, `/password`, `/status` | Reconstruída com busca combinada, filtro padronizado de situação, recuperação de vazio e sessão/permissões vindas exclusivamente do `AuthProvider`, sem segunda consulta concorrente a `/auth/me`. Leitura mantém identidade, perfis e situação; criação, edição de perfis, senha, status e exclusão respeitam capacidades exatas. A criação não pede senha: o SAVANNAZ cria a inicial, envia ou mostra uma vez, e a lista mostra quem ainda não entrou, com reenvio. Nenhuma conta real foi alterada. |
| `/settings` | `Settings:view` (ver) e `Settings:manage` (salvar e testar); aba E-mail com servidor de envio, login, código do login e teste | `/settings/email`, `/settings/email/test`, `/settings/email/status` | Reconstruída; somente leitura, 320 px e temas cobertos pela matriz visual; falta envio real |
| `/agentes` (antes `/baboon/assistentes`, que redireciona mantendo `?aba=`; `/baboon` abre aqui quando a pessoa tem só permissões `Assistants:*`) | `Assistants:use` (Conversar), `Assistants:create` (criar e editar os próprios assistentes), `Assistants:manage` (tudo, inclusive publicar e Configurações), `Assistants:audit` (Auditoria), `AITools:view/create/manage` (Fontes, Servidores MCP e Leitores de PDF), `AIConnections:view/manage` (Provedores de IA e Bancos de vetores); uma página por área desde 2026-12-18 (`/agentes/conversas`, `/conhecimento`, `/ferramentas`, `/provedores`, `/execucoes`, `/auditoria`, `/configuracoes`); `?aba=` antigo redireciona | `/baboon/assistants/available`, `/conversations`, `/files/{id}`, `/admin/capabilities`, `/admin/assistants`, `/admin/roles`, `/admin/sources`, `/admin/source-options`, `/admin/providers`, `/admin/provider-options`, `/admin/provider-templates`, `/admin/settings`, `/admin/vault-credentials`, `/audit` | Chatbots dos Assistentes (Parte 1 + 2). A chave da IA é só escrita (a tela mostra apenas se existe); provedor na nuvem gera aviso no cadastro do provedor e do assistente. Excluir fonte, provedor e assistente exige digitar o nome. Contrato de campos e de rotas em `tests/test_baboon_assistants_frontend_contract.py`; oito casos visuais `assistants-*` (320/390/1440, claro/escuro, conversa aberta, edição e versões da fonte). |
| `/baboon/mcp` (`/baboon` redireciona) | `MCP:access` (meus tokens), `MCP:manage` (todos os tokens, interruptor, limites e ferramentas), `MCP:audit` (auditoria); abas na própria página por `?aba=` | `/baboon/mcp/tokens`, `/admin/tokens`, `/tools`, `/roles`, `/settings`, `/audit` | Nova área de IA (entrega 2 do Baboon). O token aparece uma única vez, com cópia e alternativa manual; revogação exige digitar o nome; toda mudança de ferramenta ou configuração exige motivo e vai para a auditoria. Desde a entrega 3 a página mostra o endereço `/mcp` (montado a partir de `config/runtime`); desde a entrega 4 avisa que as ferramentas de execução exigem token com escopo de execução. Contrato de campos em `tests/test_baboon_frontend_contract.py`; sete casos visuais `baboon-*` (320/390/1440, claro/escuro, dois diálogos). |
| `*` | Estado 404 autenticado e retorno | Nenhuma | Implementada e compilada. |

Cobertura verificável: 16 entradas funcionais e o estado 404 inventariados; 16 entradas reconstruídas; 16 conectadas aos contratos existentes. Ações que poderiam executar robôs, publicar pacotes, cancelar trabalho, alterar segredos ou comprometer a conta administrativa foram deliberadamente excluídas da execução, mas seus controles e contratos foram preservados.

## Estados, acessibilidade e responsividade

- Reflow dedicado em 390, 768 e 1440 px; base compartilhada também verificada em 320 px. Tabelas operacionais viram cartões rotulados no celular, sem perder ações essenciais.
- Tema claro, escuro e sistema; superfícies, formulários, tabelas, modais, Studio e estados vazios cobertos nos dois temas.
- Skip link, landmarks, títulos, labels programáticos, foco visível, `role=status`/`role=alert`, Escape no drawer, semântica de botões e preferência por movimento reduzido.
- Estados de sessão, módulos, envio, vazio, erro, sucesso, 404 e falhas parciais preservados. O servidor continua autoridade para autorização.
- O Dashboard ganhou um Centro de Comando responsivo com disponibilidade calculada, capacidade operacional e atalhos contextuais, usando exclusivamente dados e permissões já retornados pelo backend.
- Todos os pontos com seleção simples, inclusive o arquivo de entrada do Studio, usam `PremiumSelect`: combobox/listbox com portal, navegação por teclado, seleção marcada, reposicionamento no viewport e integração preservada com os handlers existentes. Checkboxes funcionais são apresentados como toggles animados. A auditoria de workflows falha se esses controles regredirem para aparência nativa não padronizada.
- Emojis e glifos decorativos foram removidos da interface. Ícones estruturais e de ação usam Lucide, traço consistente e superfícies monocromáticas; cor permanece reservada a estado semântico e ação primária.
- Contadores, barras de busca, grids, tabelas e ações foram normalizados. O drawer de detalhes do Kanban ganhou grid responsivo, labels programáticos, transição e formulários consistentes. No Vault, a ausência de `DeviceCredentials:view` apresenta estado restrito e evita a requisição proibida; permissões de criação, edição e exclusão também controlam cada affordance de forma independente, preservando o backend como autoridade.
- O modal de agendamento define a referência visual compartilhada: backdrop escuro e blur semântico, superfície, borda, raio e elevação vêm dos tokens `--modal-*`. Agendamentos, pastas, Bibliotecas, versões, execução, confirmações, Desenvolvimento/Kanban e Studio usam `ui-modal-backdrop`/`ui-modal-surface`, portal no `body`, enquadramento por `dvh`, foco contido e retorno ao acionador. A auditoria reprova cobertura parcial do viewport ou estilo divergente.
- A auditoria automatizada é uma proteção contra regressões, não uma declaração de conformidade integral WCAG 2.2 AA; revisão assistiva/manual continua sendo um gate de aceitação.

## Ajustes mínimos de backend

### Estágios do fluxo de Desenvolvimento

1. **Problema:** em banco novo, `POST /development/projects` retornava 500 porque o estágio estrutural `BACKLOG` não existia.
2. **Alternativa somente no frontend:** não é válida; inventar o estágio no navegador deixaria o registro sem a referência exigida pelo domínio e pelo banco.
3. **Justificativa:** `development/bootstrap.py` cria somente códigos ausentes, preserva códigos/posições existentes e é chamado após a criação das tabelas. Nenhum endpoint, payload ou regra de autorização mudou.
4. **Impacto:** na inicialização, podem ser inseridos até sete estágios canônicos em uma instalação vazia: Backlog, Em desenvolvimento, Pronto para testes, Em testes, Homologação, Aprovado e Publicado.
5. **Testes:** banco PostgreSQL sintético dedicado; bootstrap idempotente; sete estágios consultados; criação real de projeto, Kanban, Studio, checkout/checkin e ciclo de arquivo aprovados.
6. **Reversão:** remover a chamada em `main.py` e `development/bootstrap.py`. Linhas já referenciadas não devem ser apagadas; em banco dedicado vazio, podem ser removidas antes de criar projetos.

### Dependências de execução

`cryptography==50.0.1` e `psycopg2-binary==2.9.13` foram registradas em `requirements.txt`, pois são imports necessários para iniciar a aplicação com PostgreSQL. A alteração não muda contratos e pode ser revertida removendo essas duas linhas caso o empacotamento externo volte a fornecê-las explicitamente.

### Erro explícito no cadastro de dispositivos

A tentativa de criar o dispositivo na porta 3001 falhou porque `SAVANNAZ_AGENT_TOKEN_KEY` não estava configurada no processo do Control Room. O serviço agora distingue essa falha de segurança, executa rollback, registra `agent_creation_security_configuration_missing` e retorna `error_code: agent_token_key_unavailable` com orientação explícita para configurar a chave e reiniciar o backend. A chave não é criada, persistida ou exibida pelo frontend; continua sendo segredo operacional externo obrigatório.

## Verificações e evidências

- A matriz por família, consumidores e estados está em `docs/frontend-component-audit.md`; ela distingue auditado, implementado, aplicado, validado e bloqueado.
- O catálogo local de desenvolvimento está em `/component-lab` e não entra no build de produção. `npm run test:components` aprovou 390 px escuro, 1440 px claro e 320 px com movimento reduzido, inclusive foco, nomes acessíveis, labels, overflow e tamanho mínimo de ação.
- TypeScript passou a exigir `strict` e `noUncheckedIndexedAccess`. `exactOptionalPropertyTypes` foi avaliado e permaneceu fora desta rodada até a migração controlada dos 21 contratos opcionais encontrados.
- `npm run build`: aprovado com 2.195 módulos transformados; Studio/Monaco permanece isolado do bundle inicial.
- `npm run lint`: aprovado sem erros e sem avisos. Ciclos de efeitos, dependências de callbacks, polling e separação do contexto de autenticação foram corrigidos sem relaxar regras.
- `npm audit --omit=dev`: zero vulnerabilidades conhecidas após a atualização compatível do Monaco.
- `npm run test:visual`: 71 cenários em 320/390/768/1440, claro/escuro e movimento reduzido, com labels, idioma, drawer, console, alvos, overflow, upload na raiz, centralização geométrica dos estados contextuais e cobertura completa dos botões em linhas selecionáveis. A matriz também exercita a criação de subpastas com destino e prévia do caminho, clique na área vazia, menu isolado e seleção por teclado, além da hierarquia de Bibliotecas em desktop/mobile. Inclui a visão geral de Automações nos dois temas, Kanban populado com respiro inicial/final verificado, atividade rica em 390/1440, seus catálogos isolados, manutenção de Devices, heartbeat atrasado, histórico de releases, Vault escopado por pasta e a persistência do erro de cadastro durante polling, além dos perfis somente leitura dedicados.
- `npm run test:workflow-ui`: 21 checkpoints reais e seguros, incluindo skeleton contextual com 49 blocos, controles de tema somente por ícones, ambiente do dispositivo, workspace de Robôs, resumo/filtros de Desenvolvimento, modal de agendamento, selects/toggles, perfil, permissões, Vault e credenciais de dispositivo, usuário, projeto, Kanban, drawer de detalhes, Studio desktop/mobile, arquivo, bibliotecas, checkin e navegação móvel.
- `npm run test:live-ui`: 66 combinações autenticadas de rota/viewport em claro e escuro; 0 overflow, erro visível, campo sem rótulo, botão sem nome, erro de console ou falha de requisição.
- A reexecução autenticada de `test:workflow-ui` aprovou os 21 checkpoints, incluindo o ciclo completo e limpo de arquivo no Studio e seu diálogo SAVANNAZ de confirmação.
- `npm run test:performance`: medição laboratorial local do Dashboard em desktop/mobile; LCP de 608/540 ms, CLS 0 e interação sintética de 9,7/10,1 ms. É proxy local sem throttling, não INP de campo nem percentil 75.
- `python -m compileall`: aprovado; `pip check`: nenhuma dependência quebrada; `git diff --check`: aprovado.

Na passagem atômica final, os modais extraídos de bibliotecas foram efetivamente integrados ao Studio, 16 ações de Libraries migraram para `Button`/`IconButton`, e as famílias genéricas legadas de botões foram removidas após conferência de consumidores. Os módulos operacionais deixaram de carregar cores literais concorrentes; valores privados permanecem apenas nas fundações e nas paletas encapsuladas de Login/Studio. A camada de erros recebe `unknown`, valida estruturas externas em runtime e não contém `any`, dupla coerção ou supressões TypeScript. Logs distingue falha inicial de atualização interrompida, preserva dados anteriores quando disponíveis e nunca anuncia conexão saudável durante erro.

Capturas e relatórios locais ficam em `.e2e/frontend-rebuild`, `.e2e/frontend-live`, `.e2e/frontend-workflows` e `.e2e/performance`. A pasta é ignorada pelo Git porque pode conter logs do ambiente e evidências transitórias.

## Execução local

O rebranding público e os critérios dos instaladores nativos são rastreados em `docs/SAVANNAZ_REBRAND_AUDIT.md` e `docs/installers/SAVANNAZ_WINDOWS_TEST_MATRIX.md`. Compilação de template não é tratada como instalação validada em VM.

Frontend: `npm run dev -- --host 0.0.0.0`, dentro de `frontend`. Backend: `.venv\\Scripts\\python.exe main.py`, com `DATABASE_URL` apontando para PostgreSQL dedicado. Neste ambiente, a interface está em `http://localhost:5173/login` e a documentação da API em `http://localhost:9000/docs`.

## Limites de conclusão

O escopo de reconstrução e validação local do frontend está concluído sem regressão conhecida introduzida. Isso não equivale a homologação comercial ou produção. Permanecem gates externos: testes assistivos manuais e zoom/teclado virtual em dispositivos reais, Web Vitals de campo no percentil 75, matriz completa de navegadores, carga prolongada de logs/tabelas, assinatura do agente Windows e aceite operacional em ambiente homologado. Operações reais de RPA continuam exigindo autorização específica.

## Padronização de navegação e colaboração

- Todos os módulos de aplicação usam `PageHeader` para título, contexto, descrição e ação. Indicadores de atualização ou operação ao vivo ficam em regiões de status próprias, sem variar a identidade visual do cabeçalho.
- Grids, tabelas e listas usam `PanelHeader`: títulos internos de 16 px, descrições de 12 px, ícones e áreas de contagem/status seguem a mesma proporção. A auditoria visual agora rejeita versões legadas visíveis e qualquer escala tipográfica divergente.
- Os quatro indicadores de Execuções ocupam quatro colunas equivalentes no desktop, duas no tablet e uma no mobile; a verificação geométrica impede que a última métrica volte a ficar isolada.
- Todas as buscas de catálogos e tabelas usam `SearchField`; `/automations/build` passou a ter a mesma altura, foco, limpeza e ritmo de `/users`, sem wrappers locais concorrentes.
- A área do card no Kanban tornou-se uma linha do tempo de atividade. Cada mudança de etapa registrada em `ProjectStageHistory` informa responsável, instante, origem e destino sem duplicar a fonte de auditoria.
- Comentários aceitam formatação segura, links, imagens remotas HTTP(S) e até cinco imagens anexadas. Os arquivos são protegidos por autenticação e escopo do projeto, validados por conteúdo, associados atomicamente ao comentário e nunca expõem o caminho de armazenamento.
- A revisão final aprovou lint, build, 10 cenários do catálogo, 63 testes backend com 3 integrações protegidas omitidas, 8 subtestes e 71 cenários visuais sem overflow, busca não padronizada, ícone decorativo de header, estado contextual desalinhado, alvo composto incompleto, controle sem nome ou erro de console.
# Horizon Access and shared theme evidence — 2026-10-12

- `/login` now uses the Horizon Access Console in light, dark and system themes.
- The password control uses semantic `Eye`/`EyeOff` actions and suppresses the
  redundant visual `obrigatório` suffix while retaining native required
  semantics.
- The form is centred within its workspace on 1440 px and ultrawide layouts;
  the two-column composition transitions at 1180 px before the narrative panel
  becomes cramped.
- First-access password renewal, offline TOTP enrollment/verification and
  recovery-code acknowledgement share the same shell and never expose the
  application before authentication is complete.
- Horizon surface and interaction tokens now cascade through every route in
  both themes; route-specific operational semantics remain unchanged.
- Evidence completed locally: TypeScript production build, lint and the login
  visual contract at 320, 1440 and 1920 px. Authenticated route-by-route visual
  evidence remains part of the full visual matrix.

## Identidade oficial de produto (2026-10-17)

- Os PNGs oficiais fornecidos pelo time substituem a proposta vetorial anterior. Os originais permanecem intactos; assinaturas e recortes compactos vivem em `frontend/public/brand/products/` e são reproduzíveis por `tools/prepare-brand-assets.ps1`.
- SAVANNAZ, Lion, Cheetah, Weaver, Rhino, Meerkat e Elephant têm marcas próprias. Elephant passa a identificar Bibliotecas e Modelos; Weaver permanece responsável por Construção e Desenvolvimento.
- Componentes React, favicon, marcas WPF, instaladores, desinstaladores, ícones dos executáveis Lion/Cheetah e resumo PDF do Lion consomem a mesma família oficial.
- Gates de distribuição continuam separados: assinatura Authenticode e ciclo completo de instalação/desinstalação em VM limpa são obrigatórios antes da publicação de produção.

## Login e contrato da API empacotada (2026-10-18)

- O frontend de produção usa o mesmo `origin` do Lion por padrão. As rotas FastAPI continuam na raiz (`/auth`, `/agents`, `/robots`); somente uma configuração explícita pode introduzir outro host ou prefixo.
- O teste `npm run test:runtime-api` reproduz o erro anterior e exige que o formulário envie `POST /auth/login`, impedindo o retorno do prefixo implícito `/api` que resultava em HTTP 405 no pacote on-premises.
- O seletor de tema do login nomeia as três preferências, mantém o estado selecionado acessível e separa aparência do indicador contextual de sessão protegida.
- O estado desabilitado da ação principal volta a herdar o contrato compartilhado de `Button`, preservando contraste legível nos temas claro e escuro.
- Evidência local: contrato runtime aprovado no build de produção, contrato visual do login em 320/1440/1920 px, catálogo de componentes sem falhas e matriz visual completa com zero falhas.

## Consistência visual e enrollment automático (2026-10-19)

- O upload de arquivos passou a usar `FilePicker`, um componente compartilhado que preserva o `input` nativo para acessibilidade, mas substitui o chrome dependente do navegador por acionador, nome, ajuda, erro e estado desabilitado do design system. Templates, Robôs, Bibliotecas e importação de Desenvolvimento usam o mesmo contrato.
- `Button` fixa ícone e texto na mesma linha, sem quebra ou empilhamento em toolbars estreitas. A barra de Bibliotecas deixou de duplicar botões locais e passou a consumir `Button`/`IconButton`.
- `/templates` usa SAVANNAZ Elephant em cabeçalho, corpo e diálogos. Weaver permanece limitado à construção e ao Studio.
- `/devices` não solicita ambiente, porta ou diretório. O Control Room cria a identidade e emite um instalador Cheetah personalizado; o instalador seleciona automaticamente uma porta livre e só permite alterar os diretórios no modo personalizado. O download incorpora a origem externa usada pelo administrador; quando o Lion é instalado, seu hostname e porta reais substituem o alias interno de desenvolvimento antes da inicialização do serviço.
- O executável personalizado recebe apenas um convite de enrollment de curta duração. O banco armazena somente seu hash; o convite é invalidado por substituição, expira, pode ser consumido uma única vez sob bloqueio transacional e então entrega a credencial permanente diretamente ao instalador. A porta livre descoberta localmente é confirmada no Lion dentro dessa mesma transação, impedindo que Device, Control Room e serviço mantenham valores divergentes. Convites inválidos, expirados, reutilizados ou ligados a Device inativo compartilham a mesma resposta pública.
- O token permanente do Runner nunca entra no binário, linha de comando ou log. No Windows, ele é entregue ao worker por entrada padrão e mantido apenas no mapa de segredos da instalação.
- A geração personalizada usa `POST`, respostas HTTP de erro e cabeçalhos `no-store`; o navegador só materializa o arquivo quando recebe `application/octet-stream`. Emissões do mesmo Device usam lock transacional e índice único parcial, enquanto o workspace WPF usa mutex entre processos.
- O Lion offline incorpora um host Cheetah nativo, self-contained e previamente compilado. `/devices` personaliza somente um overlay delimitado com identidade, origem e convite efêmero; não depende de SDK .NET, fontes C# ou compilação na instalação do cliente. O loader valida tamanho e marcador do overlay antes de consumir o vínculo, e `app/version.json` mantém Lion e Cheetah no mesmo release.
- O Cheetah registra uma regra de firewall limitada ao executável/porta escolhidos, valida a escuta TCP após iniciar o serviço e remove a regra em rollback ou desinstalação. A conclusão permanece na experiência visual, informa a porta automática e usa dinamicamente a identidade do produto.
- Evidência local: contrato de marca para seis produtos; contrato visual estático em 157 arquivos TSX; lint e build de produção com 2.199 módulos; dez cenários do catálogo de componentes; matriz visual integral com zero falhas; contrato real `POST /auth/login`; 146 testes Python, 3 integrações PostgreSQL omitidas e 8 subtestes; 102 testes .NET; geração personalizada 1.0.15 comprovada a partir da raiz do bundle instalado sem invocar `dotnet`; todos os 17 scripts PowerShell analisados sem erro; `git diff --check` aprovado. O Setup 1.0.15 detecta instalação anterior, diferencia atualização/reparo/downgrade, impede execução concorrente, preserva topologia e mostra a credencial PostgreSQL sem registrá-la em relatórios ou logs.
- Artefato local: `output/installers/lifecycle-20261019/SAVANNAZ-Lion-Setup-1.0.15-win-x64.exe`, SHA-256 `0ec0b6901786e23fe2d2ddef109410248cd960719e6a79072285988b9e3214f0`, 623.436.727 bytes, `development-unsigned`/`NotSigned`.
- Limites: as três integrações de migração exigem PostgreSQL descartável; assinatura Authenticode e instalação/remoção completas em VM Windows limpa continuam gates externos obrigatórios. O Cheetah de produção é gerado sob demanda em `/agents`; a compilação local usou somente um descritor descartável de validação.

## Baboon — área de IA e MCP (entrega 2, 2026-12-14)

- **Rota:** uma única rota de SPA, `/baboon/mcp`, com abas internas. `core/frontend_assets.py` aceita só `baboon` e `baboon/mcp` como navegação, para não esconder a API administrativa em `/baboon/mcp/...`; `tests/test_frontend_assets.py` cobre os dois lados.
- **Identidade:** o Baboon ainda não é um produto do `registry.ts`. O contrato de marca exige marca e assinatura oficiais em PNG e SVG, que não existem; por isso a rota usa o contexto do Lion. Tornar o Baboon um produto completo exige a arte oficial e a mudança do contrato.
- **Ajuste mínimo de backend:** `GET /baboon/mcp/roles` (`MCP:manage`) devolve somente `id` e `name` dos perfis. A aba Ferramentas precisa escolher perfis, e `GET /roles` exige `Roles:view`, que um administrador do MCP pode não ter. Nenhum endpoint existente mudou.
- **Pendente:** teste real com Claude Desktop e Codex em VM (entrega 5).

## Baboon — endpoint `/mcp` com ferramentas de leitura (entrega 3, 2026-12-14)

- **Endpoint:** `baboon/mcp_server.py`, SDK oficial `mcp` 2.3.0 em modo sem sessão com resposta JSON. `montar_endpoint_mcp` registra `/mcp` e `/mcp/` antes do frontend empacotado; sem a rota exata, `POST /mcp` cairia no fallback do SPA. `tests/test_baboon_mcp_endpoint.py` cobre os dois caminhos com o SPA montado.
- **Porta de entrada:** exige `Authorization: Bearer svz_mcp_...`; cookie de sessão e token da API não autenticam. `Origin` de navegador fora de `obter_origins_permitidos()` recebe 403. MCP desligado recebe 403. Recusas com token apresentado vão para a auditoria como `mcp.access.denied`.
- **Por chamada:** o token é validado de novo; depois escopo, Role, RBAC e limite por minuto (`calls_per_minute`, por pessoa, contado na própria auditoria; chamadas recusadas não contam). Cada chamada grava `mcp.tool.called` com `allowed`, `denied` ou `error`, e atualiza `last_used_at` do token.
- **Ferramentas:** `listar_robos`, `listar_versoes_robo`, `listar_devices`, `listar_execucoes`, `ler_logs_execucao` (`baboon/mcp_read_tools.py`). Entrada e saída são modelos Pydantic com campos escolhidos à mão; ficam de fora caminhos de arquivo, host, porta, pasta de RPAs, usuários Windows e referências ao Vault. `executar_robo` e `cancelar_execucao` entraram na entrega 4 (seção abaixo).
- **Texto de fora marcado e filtrado (2026-12-18):** `ler_logs_execucao` devolve `origem` e `aviso` dizendo que a mensagem veio do robô e é dado, não instrução. Logs e mensagens de erro passam pela limpeza de segredos e pelo filtro de conteúdo da empresa (`baboon/external_text.py`) antes do corte de tamanho. Isso reduz o risco de instrução escondida no log, mas não o elimina.
- **Diagnóstico (2026-12-18):** `diagnosticar_execucao` e `resumo_operacao` (`baboon/mcp_diagnostic_tools.py`) são só de leitura e nascem desligadas; quem tem `MCP:manage` liga por Role. A primeira exige ver Execuções, Devices e Logs; a segunda, Execuções e Devices.
- **Erros:** mensagens controladas; exceções ficam só no log com o `request_id`, que é levado do middleware até os handlers pelo scope ASGI.
- **Ajuste mínimo de backend:** `logs/service.listar_logs_service` ganhou `execution_id` opcional, aplicado antes do limite, usado só pelo MCP. `GET /logs` não mudou.
- **Dependências:** `mcp==2.3.0` e as transitivas novas fixadas por versão em `requirements.txt` e `packaging/windows/lion/runtime_requirements.lock` (iguais, como exige `tests/packaging`). Sem `--hash`: um hash numa linha obriga hash em todas e quebraria o build do instalador.

## Baboon — ferramentas de execução no `/mcp` (entrega 4, 2026-12-14)

- **`executar_robo`** (`baboon/mcp_execute_tools.py`): entrada só com `robo_id` e `device_id`. Usa o mesmo despacho do botão Executar (`executions.service._executar_robot`), sem caminho paralelo. O usuário da execução é sempre o dono do token, e `execution_id` nunca vem da entrada. Device removido (`is_active = 0`) é tratado como inexistente.
- **Resposta sem estado final inventado:** `success` vira `iniciada`, `running` vira `aguardando_confirmacao`, `queued` vira `na_fila`; todas orientam a acompanhar por `listar_execucoes`. Só `execucao_id`, `situacao` e uma mensagem fixa saem do despacho. Mensagem de erro só passa quando é um texto conhecido do despacho do Lion, comparado por igualdade e reescrito para o MCP; qualquer outro texto (Device, sessão Windows, exceção) vira mensagem genérica.
- **Ajuste mínimo de backend:** o retorno de sucesso de `_executar_robot` ganhou o campo `execution_id`, para o MCP devolver qual execução foi criada. Campo novo, os outros não mudaram; `tests/test_execution_dispatch_characterization.py` foi atualizado.
- **`cancelar_execucao`:** `executions/cancellation.py` faz `UPDATE ... WHERE status = 'queued'` e confere as linhas alteradas, então não sobrescreve uma execução que o Worker acabou de despachar. `queued_at` é preservado. O endpoint `POST /executions/{id}/cancel` não mudou.
- **Sinais para o cliente de IA:** as `annotations` do MCP vêm de cada ferramenta. `executar_robo` é não somente leitura, destrutiva, não idempotente e de mundo aberto; `cancelar_execucao` é destrutiva e idempotente. Claude e Codex usam esses sinais para pedir confirmação à pessoa.
- **Limites:** `executions_per_hour` vale para `executar_robo`, por pessoa, contado na auditoria. Toda chamada autorizada conta, inclusive entrada inválida, robô ou Device inexistente e falha no Device; recusas de autorização e de limite, não. Como a auditoria é gravada ao fim do despacho, pedidos em paralelo podem passar juntos do limite. Token com escopo `read` não vê nem chama as ferramentas de execução.
- **Teto da auditoria:** recusas na porta de entrada viram no máximo 30 linhas por IP por minuto (`MCP_MAX_DENIED_AUDITS_PER_MINUTE`). Acima disso a recusa continua (401/403), só não é gravada; o log recebe no máximo um aviso por minuto por IP.
- **Testes:** `tests/test_baboon_mcp_endpoint.py` simula o despacho na fronteira do MCP e confere argumentos, tradução de cada status, filtro de mensagens, limite por hora, sinais, escopo e o cancelamento contra linhas reais.

## Baboon — Assistentes (chatbots com fontes da TI, Partes 1 e 2, 2026-12-14)

- **Rota:** `/baboon/assistentes`, separada do `/baboon/mcp`. O menu lateral mostra "MCP" e "Assistentes", cada item pela própria permissão. `core/frontend_assets.py` passou a aceitar também `baboon/assistentes` como navegação; a API fica em `/baboon/assistants/...` e não é sombreada (`tests/test_frontend_assets.py`).
- **Fonte de conhecimento:** ZIP publicado pela TI com `fonte.py` (`buscar` e `baixar`), versionado e imutável, executado em subprocesso isolado com limites de tempo e tamanho. Configuração em JSON e, opcionalmente, uma credencial do Cofre. Nada de índice ou arquivo fica no Lion; a fonte decide onde busca (pasta de rede, banco, sistema).
- **Acesso:** cada assistente tem perfis próprios e só aparece publicado. O acesso é conferido de novo a cada pergunta e a cada download; assistente fora do alcance devolve 404.
- **IA:** provedor Anthropic com chave criptografada, nunca devolvida pela API. Sem provedor, o assistente não pode ser publicado. Excluir o provedor deixa os assistentes sem IA.
- **Ajuste de backend:** rotas novas em `api/baboon_assistants.py`, modelos em `schemas/baboon_assistants.py`, migração `b7d2f9a4c1e8` e quatro permissões `Assistants:*`. Endpoints existentes não mudaram.
- **Testes:** `tests/test_baboon_sources.py`, `tests/test_baboon_assistants.py` e `tests/test_baboon_assistants_frontend_contract.py`.
- **Falta validar:** uso real com chave Anthropic e uma fonte de pasta de rede no instalador, em VM, com sessão autenticada.

## Baboon — Assistentes: pastas, funções, provedor compatível com OpenAI e modo responder (Parte 3, 2026-12-14)

- **Pastas:** assistentes organizados em pastas e subpastas (`baboon_assistant_folders`, `parent_id`). A aba Assistentes mostra a árvore com `buildTreeView`, `FolderTreeToolbar` e `FolderEditorDialog`; o diálogo do assistente escolhe a pasta e mostra o caminho de destino. A conversa lista os assistentes por caminho e nome.
- **Dois modos de fonte, detectados ao publicar a versão (sem executar o código):** *ferramentas* — cada função pública do `fonte.py` vira uma ferramenta que a IA do Lion chama (até 5 chamadas por pergunta, docstring como descrição, até 10 funções); *responder* — a função `responder(pergunta, contexto)` escreve a resposta sozinha, sem a IA do Lion, com até 150 s. Fonte responder fica sozinha no assistente e dispensa provedor. A tela Fontes mostra o modo, as funções e, no modo responder, o aviso de que o Lion não controla para onde o código envia os dados. Fontes antigas (`buscar`/`baixar`) continuam como ferramentas.
- **Provedor compatível com OpenAI:** tipo `openai_compatible` com endereço base (`http`/`https`), modelo obrigatório e chave opcional, para servidores de IA da rede da empresa. A lista marca "Roda na nuvem" ou "Na rede da empresa".
- **Ajuste de backend:** migração `c3e8a1f5d7b9` (pastas, `capabilities_json` das versões, `base_url` e o novo tipo de provedor). O downgrade remove pastas e provedores não Anthropic e despublica os assistentes ligados a eles; testado com dados em PostgreSQL descartável, junto com `alembic check`. Campos novos são opcionais; endpoints existentes mantêm o contrato.
- **Exemplos:** `docs/baboon/fonte-pasta-rede` (modo ferramentas, `buscar`, `listar`, `baixar`) e `docs/baboon/fonte-responder-claude` (modo responder com Claude e chave do Cofre).
- **Testes:** `tests/test_baboon_ai_provider.py` (novo) e casos novos nos três arquivos de teste dos Assistentes; casos visuais com árvore de pastas, provedor da rede e versão com funções.
- **Validado em VM (instalador 1.0.31, sessão autenticada):** fonte de ferramentas (`buscar`, `listar`), fonte responder com chave real do Cofre, assistente com Claude chamando as funções, download e auditoria. **Falta validar:** servidor real compatível com OpenAI.

## Baboon — Assistentes: correções do teste em VM e clareza das telas (2026-12-14)

- **Publicação bloqueada sem versão:** publicar um assistente cuja fonte ainda não tem versão devolve 422 com o nome da fonte. Despublicar continua liberado.
- **Teste antigo some:** enviar uma versão nova limpa o resultado do teste anterior na tela Fontes de conhecimento (`key` com a versão atual).
- **Auditoria com nomes:** `AssistantAuditItem` ganhou `assistant_name` e `source_name` (opcionais, nomes atuais). Itens excluídos aparecem como `#id (excluído)`. Contrato coberto pelo teste de campos.
- **LGPD:** a auditoria não guarda mais o texto da pergunta. A pergunta fica só na conversa, que é da pessoa e é apagada após `SAVANNAZ_ASSISTANTS_RETENTION_DAYS`; a auditoria não expira. Linhas antigas (1.0.30 e 1.0.31) não foram alteradas.
- **Clareza:** aba renomeada para "Fontes de conhecimento"; caixa "Como funciona" na aba Assistentes (provedor, fonte, assistente e onde fica cada chave); diálogo do assistente em 5 passos numerados (nome e pasta, o que ele sabe, quem escreve a resposta, como responder, quem pode usar); nomes únicos dos tipos de fonte ("Ferramentas da IA do Lion" e "Responde sozinha", `SOURCE_MODE_LABELS`); no tipo responder o diálogo mostra a credencial do Cofre que guarda a chave e explica que as Instruções não são usadas. LEIA-ME dos exemplos atualizados.
- **Sem migração:** só campos novos na resposta da auditoria.

## Sessões do Lion: hash, inatividade e um computador por vez (2026-12-14)

- **Hash das credenciais:** `user_sessions.session_id` (cookie do navegador) e `user_sessions.access_token` (token da API) guardam só o SHA-256 em hexadecimal (`auth/session_credentials.hash_credencial`). O cookie e o token entregues não mudam de formato. A migração `d5a9e3c7f1b2` converte as linhas existentes, inclusive as revogadas, sem derrubar quem está logado; o downgrade revoga todas as sessões, porque o hash não pode ser desfeito.
- **30 minutos sem uso:** a sessão do navegador expira depois de 30 minutos sem `POST /auth/activity` (`SessionActivityResponse`: `status`, `idle_timeout_seconds`). Essa rota aceita só o cookie e passa pela proteção de Origin. `useSessionActivity` chama a rota ao abrir o Lion e em clique, toque, tecla ou rolagem, no máximo uma vez por minuto. As atualizações automáticas (`usePollingTask` e demais) não chamam a rota e não renovam a sessão. O limite total de 8 horas continua. O token da API não tem limite de inatividade e continua expirando em 1 hora.
- **Um computador por vez:** `create_browser_session` revoga as sessões do navegador ainda abertas da mesma pessoa na mesma transação que cria a nova. Tokens da API não são afetados.
- **Motivo na tela:** a coluna `revoked_reason` guarda `logout`, `replaced`, `idle` ou `expired`. Para os três últimos, o 401 traz mensagem PT-BR própria e o header `X-Savannaz-Session-Ended` com o código (exposto no CORS). Qualquer outro 401 mantém `Usuário não autenticado.` sem header. O interceptor de `services/api` avisa o `AuthProvider` (`services/sessionEvents.ts`), que volta para o login e mostra "Sessão encerrada" com o motivo.
- **Ajuste mínimo de backend:** rota nova `POST /auth/activity`, duas colunas novas e mensagens 401 mais específicas só quando o motivo é conhecido. Endpoints, payloads e RBAC existentes não mudaram.
- **Testes:** `tests/test_session_security.py` (hash, inatividade, tempo total, outro computador, logout, contrato HTTP e Origin) e `tests/test_database_migrations.py` (conversão em PostgreSQL, downgrade revogando tudo).

## Baboon — Conversar com pastas dentro de pastas e nome do MCP (2026-12-14)

- **Conversar em três colunas:** assistentes (busca, recentes e árvore de pastas), o assistente escolhido com as conversas dele e a conversa aberta. Abaixo de 1100 px a lista de assistentes ocupa a coluna da esquerda; abaixo de 960 px tudo empilha. O `PremiumSelect` de assistente saiu.
- **Árvore:** `AssistantPicker` monta pastas de qualquer profundidade a partir de `folder_path` (só nomes; a API de conversa não expõe ids de pasta). Em cada nível vêm pastas e depois assistentes, em ordem alfabética. A pasta do assistente escolhido abre sozinha; recolher não perde a escolha, e o caminho aparece acima do nome dele. `role="tree"`, `aria-expanded`, `aria-current`, setas para navegar, abrir e recolher. A busca usa `SearchField`, acha assistentes e pastas pelo nome e mostra as pastas acima como contexto.
- **Recentes:** `assistantRecents.ts` guarda no navegador só os ids dos 3 últimos assistentes usados (sem conteúdo de conversa). A lista real continua vindo da API; ids que sumiram são ignorados.
- **Nome do MCP:** o menu mostra "MCP" (antes "Baboon MCP"). O nome que o servidor manda aos clientes (`serverInfo.name`) e o realm do `WWW-Authenticate` passaram de `savannaz-baboon` para `savannaz-mcp`. A rota `/baboon/mcp` e a URL do `/mcp` não mudaram; clientes já conectados continuam funcionando.
- **Sem backend novo de dados:** nenhum endpoint, payload ou migração mudou.
- **Evidência:** `test:visual` com assistentes em `Qualidade / Normas / ISO`, sem pasta e em `RH`; a interação busca, escolhe, limpa a busca e abre a conversa (1440 claro e 320 escuro).

## Baboon — Assistentes: provedores por molde e limites na tela (2026-12-16)

- **Provedor por molde:** nenhum provedor fixo no código. O diálogo do provedor tem Nome, Endereço base, Modelo, Chave e o Molde (JSON, até 256 KB), com os botões de molde pronto (Claude e OpenAI) vindos de `GET /admin/provider-templates`. O campo "Tipo" saiu da tela. Design em `docs/superpowers/specs/2026-12-16-savannaz-ai-provider-templates-design.md`.
- **Chave no endereço:** interruptor "Permitir chave no endereço" por provedor. Ao ligar, aviso de logs e proxies e campo para digitar `CHAVE NO ENDEREÇO`; a lista mostra o selo "Chave no endereço". O servidor exige a frase e audita.
- **Aba Configurações** (`?aba=settings`, `Assistants:manage`): valores padrão (consultas, tempo por chamada, tempo total, tamanho da resposta, perguntas por minuto) e tetos travados. "Liberar edição" usa `useInteraction().confirm` com `requireText` `ALTERAR LIMITES`; o servidor pede a frase de novo e audita.
- **Exceção por assistente:** no passo 4 do editor, consultas e tempo total opcionais; vazio usa a aba Configurações, e a descrição mostra o valor que vale hoje.
- **Conversa:** a espera da tela segue o tempo total do assistente (mais 50 s); fonte que responde sozinha mantém 150 s.
- **Ajuste de backend:** migrações `c4e8a2f61d57` (molde) e `d9f3b5c72a18` (configurações, exceções e `key_in_url`), com downgrade protegido; `GET/PUT /admin/settings` com modelos Pydantic `AssistantSettings`/`AssistantSettingsSave`; campos novos opcionais nos contratos existentes.
- **Evidência:** pytest completo, upgrade/downgrade/`alembic check` em PostgreSQL descartável, lint, build, brand, componentes e visual (casos novos `assistants-settings-320-light` e `assistants-settings-1440-dark`).

## Baboon — Assistentes que agem, rascunho e versões publicadas (2026-12-16)

- **Provedor que age:** interruptor "Este provedor age" no diálogo do provedor e selo "Age" na lista. A seção `sessao` do molde descreve a conversa em passos (computer use e afins); o molde pronto "ChatGPT Agents (computer use)" é editável como os outros. Nada bloqueia salvar o provedor: o erro do provedor aparece como veio e o molde é ajustado na tela. A linha "Molde atual" diz se o JSON é igual a um molde pronto, personalizado ou inválido; os botões de molde nunca ficam marcados.
- **Fontes:** cada função da versão atual é marcada "lê" (padrão) ou "age". A marcação vale para a versão publicada do assistente somada à marcação atual da fonte.
- **"Pode agir" (passo 5 do editor):** desligado por padrão. Ligar exige `Assistants:act` e digitar `PODE AGIR`; desligar é livre. Sem ele, o servidor recusa ligar um provedor que age e, se algo pedir ação, nega sozinho, encerra a sessão e audita.
- **Conversa:** imagens só `data:image` png/jpeg/webp em base64, renderizadas como `img` com texto alternativo. Pedido de ação aparece num cartão com origem, descrição, prazo e Aprovar/Negar; a caixa de pergunta fica travada até a decisão. Ao vencer, a tela relê a conversa uma vez e o servidor nega. A decisão sobrevive a reinício do Lion.
- **Rascunho e versões:** salvar muda só o rascunho. A lista mostra "Publicado · vN", "Rascunho com mudanças" e "Publicar vN" com o número que vai ao ar (reaproveita a versão se nada mudou). "Testar rascunho" conversa com o rascunho sem publicar (só quem edita). "Versões" lista as publicações e permite "Voltar para esta versão" com confirmação na mesma janela; o rascunho não muda. Assistentes publicados antes viram v1 na migração.
- **Ajuste de backend:** migração `e1a7c3f9b254`, permissão `Assistants:act`, rotas de decisão (conversa e rascunho), pergunta ao rascunho, lista e restauração de versões, campos `can_act`, `published_version`, `draft_changed`, `next_version`, `acts` e `acting_tools`. Endpoints existentes mantêm o formato; os campos são novos.
- **Testes:** `tests/test_baboon_acting_assistants.py`, `tests/test_baboon_assistant_releases.py`, `tests/test_baboon_provider_session.py`, `tests/test_baboon_approval_monitor.py` e o contrato de campos.
- **Passos livres (1.0.41):** os momentos da sessão são fixos (`abrir`, `pergunta`, `ouvir`, `aprovar`, `negar`, `resultado_da_fonte`, `encerrar`); os passos têm qualquer nome, método e quantidade, e podem ser chamados por um evento. Moldes salvos na 1.0.40 continuam valendo. O molde pronto "ChatGPT Agents" segue a documentação oficial e é só um exemplo editável. A pergunta nunca é reenviada depois de aceita pelo provedor.
- **Pedidos de ação:** vários pedidos juntos esperam uma decisão cada. `pending_action.can_approve` é campo novo: quando é falso (por exemplo, login no navegador), a tela mostra só Negar e o servidor recusa aprovar com 409.
- **Mensagem do provedor:** aparece só em "Testar conexão" e "Testar rascunho", para quem configura. É o campo curto indicado pelo molde (`erro_mensagem`), sem chave e com limite de tamanho; o corpo bruto nunca volta. Na conversa publicada continua só o texto controlado.
- **Chave pelo Cofre (1.0.42):** no provedor, a chave é digitada ou vem de um campo de uma credencial de automação (`key_source`, `vault_credential_id`, `vault_field_name`). Trocar a senha no Cofre vale na próxima pergunta. Credencial ou campo que sumiu dá erro; o pedido nunca sai sem chave. A tela recebe só nomes.
- **Variáveis globais no provedor (1.0.42):** Modelo, Endereço base e textos do molde aceitam `{{global:NOME}}`, com o seletor "Inserir variável global". Só valem as cadastradas no Lion. O valor de hoje entra no uso, também na versão publicada. Se a variável do endereço passar a apontar para outro servidor, o envio para até salvar o provedor de novo (`confirmed_origin`). Valor escondido sai como `[oculto]` dos erros e do log. A lista mostra "Precisa de ajuste" com o motivo (`config_error`), só para quem configura.
- **Ajuste de backend (1.0.42):** migração `f4b8d2c6a713`, `GET /admin/global-variables` (só nomes) e `fields` em `GET /admin/vault-credentials`. Pedidos antigos, sem `key_source`, mantêm o que está salvo. Testes em `tests/test_baboon_provider_values.py`.
- **Ajuste de backend (tempos):** a chamada à IA e as Fontes rodam na máquina de IA com o tempo da configuração dos Assistentes, sem o corte fixo de 150 s do Cheetah. Migração `a6c2e8f41b93` adiciona `source_tool_timeout_seconds`, `source_answer_timeout_seconds` e `source_download_timeout_seconds` (padrões 20, 150 e 60 s, os de antes). Pedidos antigos sem esses campos mantêm o que está salvo. Testes em `tests/test_baboon_assistants.py` e `tests/test_baboon_ai_remote.py`.
- **Máquinas de IA por assistente:** o passo 6 do formulário de Assistentes lista os Devices com Função IA ou RPA e IA (`GET /baboon/assistants/admin/ai-device-options`, `AiDeviceOption`) e salva `ai_device_ids`. Nada vem marcado, máquina nova não entra sozinha e "Marcar todas" só marca as listadas. O chat e as Fontes do assistente rodam só nas marcadas. Publicar exige ao menos uma válida; `live_without_ai_devices` avisa na lista quando a versão publicada não tem máquina (assistentes publicados antes não foram migrados). Migração `b3e7d1f5c829` cria `baboon_assistant_devices`. Testes em `tests/test_baboon_assistant_devices.py`; o visual `assistants-edit-*` mostra uma marcada que saiu da lista e uma fora do ar. A Auditoria do assistente começa o detalhe com as máquinas usadas (`ia=Nome (id); fonte=Nome (id); falharam=Nome (id)`, nomes limpos e no máximo 3 por grupo); a IA de sessão aparece como `ia=Lion (provedor de sessão)`. Testes em `tests/test_baboon_source_remote.py::MaquinasNaAuditoriaTests`.
- **Falta validar:** fluxo completo com um provedor real que age, leitor de tela no cartão de aprovação e teste em VM do instalador.

## Agentes (antes Assistentes): nome, conflito de edição, conversas e auditoria (E1 Parte 1, 2026-12-17)

- **Nome:** o texto da tela, das mensagens do servidor e dos títulos da API diz "Agente(s)". Ficam iguais: nomes de rotas da API (`/baboon/assistants/...`), tabelas, permissões `Assistants:*`, chaves de evento da auditoria, chaves do molde do provedor (`"assistente"`) e o texto que o Lion manda para a IA.
- **Rota:** `/agentes`, com as mesmas abas por `?aba=`. `/baboon/assistentes` redireciona para `/agentes` mantendo `?aba=` e `#`. Dispositivos fica em `/devices`; o endereço antigo `/agents` redireciona mantendo a busca, e a API continua em `/agents`. Menu: "Inteligência artificial > Agentes". `core/frontend_assets.SPA_NAVIGATION_PATHS` inclui `/agentes`.
- **Conflito de edição:** o editor manda `expected_updated_at` (o `updated_at` de quando abriu). Se outra pessoa salvou, publicou ou voltou uma versão depois disso, o servidor responde 409 e não grava nada; o formulário continua aberto com o que foi digitado. Para seguir, copiar o texto, fechar e abrir de novo. Pedido sem o campo mantém o comportamento antigo.
- **Renomear conversa:** botão de lápis em cada conversa (`PUT /baboon/assistants/conversations/{id}/title`, `ConversationRename`, 1 a 120 caracteres). Só o dono, em agente publicado; não muda a ordem da lista. Evento de auditoria `conversation.rename`.
- **Auditoria:** filtros De/Até (Até inclui o dia todo, no fuso do navegador), Agente (`GET /audit/assistants`, todos os agentes por nome, `Assistants:audit`), Pessoa (contém, sem diferenciar maiúsculas), Resultado e Evento; valem depois de "Filtrar". "Exportar CSV" (`GET /audit/export.csv`) usa os filtros aplicados: UTF-8 com BOM, `;`, até 10.000 linhas, células que começam com `= + - @`, tabulação ou retorno de carro neutralizadas, e grava o evento `audit.export`. As colunas Evento e Resultado do CSV trazem o código (por exemplo `chat.ask`, `allowed`). A lista de nomes de evento da tela cobre todos os eventos gravados.
- **Ajuste de backend:** campos opcionais novos (`expected_updated_at`; filtros `start`, `end`, `actor`, `outcome` com `Literal`), modelos `ConversationRename` e `AuditAssistantOption` no contrato. Sem migração. Testes em `tests/test_baboon_agents_e1.py`, `tests/test_frontend_assets.py` e no contrato de campos.
- **Visual:** rotas dos casos `assistants-*` em `/agentes`; casos novos em 1024x768, zoom de 200% (640x360 com escala 2), renomear conversa, filtro da auditoria em 320 px e redirecionamento do endereço antigo.
- **Falta validar:** leitor de tela nos filtros e no diálogo de renomear, e teste em VM do instalador.

## Agentes: favoritos, números, Duplicar, telas novas, modelo, saída e proteções (E1 Partes 2 e 3, 2026-12-17)

- **Chave "Telas novas de Agentes":** em Configurações (só `Assistants:manage` muda; `PUT /admin/settings/new-screens`). Vale para todos e começa desligada. Qualquer permissão dos Agentes lê `GET /ui-flags`; leitura que falha conta como desligada. Desligada, as telas ficam como antes: lista, formulário de 7 passos, Provedores e Auditoria sem os campos novos.
- **Catálogo (chave ligada):** busca por nome e descrição; filtros Publicação (todos, publicados, não publicados, rascunho mudado), Quem responde (IA do Lion, a própria fonte) e "Só favoritos"; ordenar por nome, atualização ou execuções de hoje; grade ou lista. Cada cartão mostra Execuções hoje, Sucesso (7 dias) e Tempo médio (7 dias), estrela de favorito (de cada pessoa, `PUT /admin/assistants/{id}/favorite`), Duplicar (`POST /admin/assistants/{id}/duplicate`) e, para quem gerencia, Publicar, "Retirar publicação" (confirmação explica que as conversas ficam) e Excluir.
- **Duplicar:** cria o rascunho "Cópia de ..." não publicado, dono quem duplicou, sem "Pode agir" (provedor que age fica de fora), só máquinas que ainda são de IA e as mesmas proteções.
- **Editor de 7 seções (chave ligada):** Identidade, Instruções, Modelo e saída, Conhecimento, Ferramentas, Dispositivos e Proteções, com botões no topo que levam e põem o foco em cada seção. "Salvar e testar" salva e abre o teste do rascunho. Modelo: "Do provedor", a lista do provedor ou "Outro" (texto livre). Criatividade 0 a 2 opcional (aviso se o molde não usa `{{criatividade}}`). Saída texto ou JSON com esquema opcional (objeto com `"type": "object"`, até 16 KB); provedor de sessão não aceita JSON. Proteções: só quem gerencia muda, até 8000 caracteres; vazio ou igual ao padrão grava "usa o padrão" (`capabilities.default_guardrails`); quem não gerencia não manda o campo.
- **Provedores (chave ligada):** "Modelos que os agentes podem escolher" (um por linha, até 200) e "Buscar modelos no provedor" (`POST /admin/providers/{id}/models/fetch`, só com a seção `modelos` no molde; não salva sozinho).
- **Auditoria (chave ligada):** "Duração" nas perguntas (`duration_ms`); eventos antigos mostram "—".
- **Ajuste de backend:** migração `c4d2e9a7f310` (favoritos, `new_screens`, `duration_ms`, `model`, `creativity`, `output_format`, `output_schema`, `guardrails`, `model_options`). Campos novos são opcionais; pedido sem eles mantém o que está salvo, então o formulário de antes não apaga o que foi feito com a chave ligada. Saída JSON: o Lion confere a resposta e pede no máximo 1 conserto. O molde pronto do Claude ganhou `modelos` e `pedido.saida_json`; o da OpenAI não mudou; provedores já salvos não ganham essas seções sozinhos. Testes em `tests/test_baboon_agents_e2.py`, `tests/test_baboon_provider_session.py` e no contrato de campos.
- **Falta validar:** leitor de tela no catálogo e no editor, busca de modelos contra um provedor real e teste em VM do instalador.

## Agentes: Conhecimento, anexos do chat e perfil do agente (E2, 2026-12-17)

- **Aba "Conhecimento" (chave "Telas novas de Agentes" ligada):** `/agentes?aba=knowledge`, para qualquer permissão dos Agentes. Lista de bases com busca (`SearchField`), documentos por estado e agentes que usam cada base; à direita os documentos da base escolhida (`EmptyState fill` sem seleção). Enquanto há documento na fila ou processando, a lista é relida a cada 4 s por `usePollingTask`, sem sobrepor pedidos e mantendo a última lista se a leitura falhar.
- **Níveis por perfil:** Ler (vê e usa), Contribuir (sobe arquivo, adiciona site, revoga e reprocessa) e Promover (edita a base, muda os níveis e exclui). Criar base exige `Assistants:create` ou `Assistants:manage`. A tela mostra só os botões do nível da pessoa; o servidor confere de novo.
- **Arquivos e sites:** PDF, DOCX, XLSX, TXT, CSV, MD e HTML, com o tipo conferido pelo conteúdo. PDF escaneado fica "Falha" com o motivo (sem OCR). Site: qualquer endereço http(s), sem lista de permitidos. Arquivo ou site repetido na mesma base é recusado (409). A leitura roda no Lion, num processo de fundo; a busca é por palavra no PostgreSQL e os trechos vão junto com a pergunta. Busca por significado ou pasta numa máquina ficam numa Fonte Python do dev.
- **Trecho:** tamanho (200 a 20000), sobreposição (até metade do trecho) e trechos por pergunta (1 a 50), com padrão 1200/150/5. Mudar tamanho ou sobreposição põe de novo na fila os documentos prontos ou com falha; os que estão processando terminam com o trecho antigo. Excluir base usada por agente é recusado (409) e a tela lista os agentes.
- **Anexos do chat:** pertencem ao pedido e só quem enviou vê. Tipos, tamanho, quantidade por pergunta, prazo para vencer e texto máximo por pergunta ficam em Configurações > "Anexos do chat". "Incorporar à base" exige Contribuir na base e avisa antes.
- **Configurações:** grupos novos "Conhecimento" (arquivo das bases, página de site, tempo e redirecionamentos de site) e "Anexos do chat", com as mesmas faixas do servidor. Ao mudar consultas, tempo total ou tetos, a tela pergunta `POST /admin/settings/affected-agents` e mostra quais agentes mudam de limite antes de salvar.
- **Editor de 7 seções:** ícone, responsável (`GET /admin/owner-options`), perguntas prontas, modelo reserva (desligado por padrão), memória da conversa (ignorar, últimos turnos ou resumo), bases de Conhecimento e se o chat aceita anexos.
- **Ajuste de backend:** migração `d5e1f8b2a614` (bases, documentos, trechos, níveis por perfil, anexos e campos novos do agente e das configurações). Campos novos são opcionais; pedido sem eles mantém o que está salvo.
- **Evidência:** casos `assistants-knowledge-*` e `assistants-settings-files-*` em `scripts/visual-check.mjs` (320, 390, 1024, 1440 e zoom 200 %, claro e escuro, diálogo de base e aviso de agentes afetados).
- **Falta validar:** leitor de tela na aba Conhecimento, leitura de PDF real (precisa da biblioteca `pypdf` instalada e fixada), site real da empresa e teste em VM do instalador.

## Agentes: execuções, cancelar pergunta e ocupação das máquinas de IA (E3, 2026-12-17)

- **Aba "Execuções" (chave "Telas novas de Agentes" ligada):** `/agentes?aba=runs`, para qualquer permissão dos Agentes. Cada pergunta vira uma execução com estado (na fila, rodando, aguardando aprovação, concluída, falhou, cancelada ou interrompida), etapas (Conhecimento, chamada à IA, função de Fonte, aprovação) e tentativas por máquina. Quem não é auditor vê só as próprias execuções.
- **Cancelar:** botão "Cancelar" no chat e no teste do rascunho enquanto a pergunta roda, e na aba Execuções quando `can_cancel` é verdadeiro. O navegador gera a chave da execução (`run_key`, UUID v4) antes de enviar; o cancelamento usa `POST /baboon/assistants/runs/cancel`. Pergunta cancelada responde 409, o texto continua na caixa e a primeira pergunta cancelada não cria conversa.
- **Erro de ação incerta:** se a conexão cai enquanto uma função que age rodava, a mensagem diz que não dá para saber se a ação foi feita e pede para conferir antes de tentar de novo. Funções que só leem continuam tentando outra máquina.
- **Ocupação na tela de Devices:** cada máquina com Função IA ou "RPA e IA" mostra perguntas rodando sobre o limite, quantas esperam a vez e o robô que está rodando nela; em manutenção, avisa que não recebe perguntas novas. Os dados vêm de `GET /baboon/assistants/devices/occupancy` (exige `Agents:view`), relidos a cada 10 s por `usePollingTask`. A ocupação não depende da chave das telas novas. Uma falha mantém a última ocupação nos cartões, num aviso próprio com "Tentar de novo", separado dos erros do catálogo e das ações.
- **Mesma trava do RPA:** manutenção e Device removido bloqueiam robô e agente; prioridade e ordem da fila de robôs não mudam.
- **Ajuste de backend:** migração `e7f3a9c1b825` (execuções e etapas), rotas `GET /baboon/assistants/runs`, `GET /baboon/assistants/runs/{id}`, `POST /baboon/assistants/runs/cancel` e `GET /baboon/assistants/devices/occupancy`, com modelos Pydantic e teste de contrato. `run_key` é opcional na pergunta: cliente antigo continua funcionando. Execuções que ficaram abertas quando o Lion parou viram "interrompida" (nunca concluída nem falhou) na partida do monitor.
- **Correções encontradas no caminho:** anexos do chat só aceitam lista (resposta fora do contrato não trava mais o envio em "Enviando"), e o botão de anexar volta a ter 40 px de largura em 320 px.
- **Evidência:** casos `assistants-runs-*`, `assistants-runs-cancel-390-light`, `assistants-chat-cancel-*` e `agents-ai-occupancy-*` em `scripts/visual-check.mjs` (320, 390, 1024, 1440 e zoom 200 %, claro e escuro).
- **Falta validar:** leitor de tela na aba Execuções, cancelamento com Cheetah real numa máquina e teste em VM do instalador.

## Agentes: busca por significado (embeddings) e bancos de vetores (2026-12-17)

- **Por base de Conhecimento:** chave "Buscar também por significado", desligada por padrão. Quem configura a base escolhe o provedor de embeddings, o modelo e o banco de vetores. O agente só escolhe quais bases usa; a pergunta vira vetor com o modelo de cada base e o Lion junta a busca por palavra com a busca por significado (RRF, k = 60). Sem vetores prontos, a base continua respondendo só por palavra.
- **Provedor de embeddings:** é um provedor da aba Provedores com finalidade "Embeddings", configurado por molde na tela, como os provedores de conversa. A aba mostra onde cada provedor é usado. A chamada sai pelas máquinas de IA e divide a ocupação delas.
- **Aba "Bancos de vetores"** (`/agentes?aba=vectors`, chave das telas novas e permissão de gestão): o banco padrão "Lion" (pgvector no banco separado `savannaz_vetores`) já vem cadastrado, e dá para cadastrar outros ao mesmo tempo: outro PostgreSQL com pgvector ou um serviço HTTP por molde. Cada base usa o seu. Excluir um banco não apaga as coleções que ficaram no serviço externo.
- **Trocar provedor, modelo ou banco** de uma base refaz os vetores dela; a tela avisa antes, porque gasta chamadas do provedor. A coleção antiga vai para uma fila de limpeza.
- **Instalador do Lion:** o pgvector 1.0.0 é compilado do código-fonte fixado (commit e SHA-256 em `packaging/windows/lion/payload-sources.json`) contra o PostgreSQL do pacote e entra no payload. No modo PostgreSQL local, `install-services.ps1` cria `savannaz_vetores` e roda `CREATE EXTENSION IF NOT EXISTS vector; ALTER EXTENSION vector UPDATE;`; `run-lion.ps1` define `SAVANNAZ_VECTOR_DATABASE_URL`. Com PostgreSQL externo a variável fica vazia e o banco padrão aparece como indisponível. Desinstalar não apaga o banco de vetores.
- **Ajuste de backend:** migração `a9d4c7e2f318`, rotas `GET /baboon/assistants/knowledge/semantic-options` e `/baboon/assistants/admin/vector-stores` (listar, criar, editar, excluir e testar), com modelos Pydantic e teste de contrato. `/health/ready` não depende do banco de vetores.
- **CI:** o job de backend usa `pgvector/pgvector:1.0.0-pg16` fixado por digest e cria os bancos descartáveis dos testes de vetores.
- **Evidência:** casos `knowledge-semantic-*`, `assistants-vectors-*` e `assistants-vector-store-http-*` em `scripts/visual-check.mjs`. pgvector compilado pelo build num caminho com espaços, carregado num PostgreSQL de teste montado com o payload, criado pela função real do instalador (duas execuções), com busca e índice HNSW; testes `tests/test_baboon_vector_stores.py` passando contra esse banco.
- **Falta validar:** VM limpa (o `vector.dll` depende do VC++ Redistributable que o PostgreSQL da EDB já exige), CI no GitHub, moldes prontos de provedores e bancos externos (depois de ler a documentação oficial de cada um), leitor de tela nas telas novas e assinatura do instalador.

## Agentes: ferramentas MCP de fora (E4, 2026-12-17)

- **Aba "Servidores MCP"** (`/agentes?aba=mcp`, chave das telas novas e permissão de gestão): cadastra qualquer servidor MCP, local (comando na máquina com Cheetah, por stdio) ou remoto (endereço HTTP). Cada servidor escolhe as máquinas de IA que podem chamá-lo, o tempo limite e a versão do MCP (vazio usa a atual; aceita também `2025-11-25`, `2025-06-18` e `2025-03-26`).
- **Login do servidor:** sem login; chave do Cofre (variável de ambiente no local, cabeçalho no remoto); app da empresa (client credentials); ou conta de cada pessoa (OAuth 2.1 com PKCE S256 e `resource`). "Descobrir login" lê os metadados do servidor e preenche os endereços.
- **Testar e Ferramentas:** "Testar" conecta pela máquina escolhida e lê a lista de ferramentas. Cada ferramenta fica Desligada, "Pode usar" ou "Pede aprovação" (padrão). A dica do servidor ("diz que só lê") aparece, mas quem decide é quem configura.
- **Editor do agente:** seção MCP para escolher servidores e ferramentas; entra nas versões publicadas.
- **Aba "Contas conectadas"** (`/agentes?aba=connections`, qualquer acesso a agentes): cada pessoa conecta ou desconecta a própria conta nos servidores com login por pessoa. O retorno do login é a rota `/agentes/mcp-retorno`; erro do servidor de login é mostrado como texto.
- **Sem mudança no Cheetah:** a chamada sai por uma Fonte ponte gerada pelo Lion e roda com o mesmo isolamento, tempo limite e aprovação das Fontes.
- **Ajuste de backend:** migração `c3e8b5d1a742`, rotas `/baboon/assistants/admin/mcp-servers` (listar, criar, editar, excluir, testar), `/admin/mcp-discover`, `/admin/mcp-server-options`, `/mcp/connections`, `/mcp/servers/{id}/connect`, `/mcp/oauth/complete` e `/mcp/servers/{id}/connection`, com modelos Pydantic e teste de contrato.
- **Evidência:** casos `assistants-mcp-servers-*`, `assistants-mcp-server-oauth-*`, `assistants-mcp-tools-*`, `assistants-mcp-connections-*` e `assistants-mcp-return-error-320-dark` em `scripts/visual-check.mjs`; testes `tests/test_baboon_mcp*.py`.
- **Falta validar:** servidor MCP real (Power BI) numa máquina com Cheetah, login OAuth real, VM limpa e leitor de tela nas telas novas.

## Agentes: uma página por área no menu (2026-12-18)

- **Menu:** o grupo "Inteligência artificial" abre e fecha (botão com `aria-expanded`; a escolha fica no navegador em `savannaz.nav.ia.fechado`) e lista só as páginas que a pessoa pode abrir: Agentes, Conversas, Conhecimento, Ferramentas, Provedores de IA, Execuções, Auditoria e Configurações. As regras de quem vê cada página ficam num só lugar, `components/baboon/assistants/agentSections.ts`, usado pelo menu e pela página; são as mesmas regras das abas antigas (permissões `Assistants:*` e a chave "Telas novas de Agentes").
- **Rotas:** `/agentes` (catálogo), `/agentes/conversas`, `/agentes/conhecimento` (Bases; `?aba=vetores` abre Bancos de vetores), `/agentes/ferramentas` (Servidores MCP; `?aba=fontes` Fontes Python; `?aba=contas` Minhas contas), `/agentes/provedores`, `/agentes/execucoes`, `/agentes/auditoria`, `/agentes/uso` (Uso; `?aba=precos` Preços) e `/agentes/configuracoes`. Páginas com mais de uma área usam abas com setas, Home e End. Cada página tem o próprio `PageHeader`.
- **Endereços antigos:** `/agentes?aba=<aba>` e `/baboon/assistentes?aba=<aba>` levam para a página nova, mantendo o `#`. Quem não pode abrir uma página vai para a primeira que pode (por exemplo, só `Assistants:use` em `/agentes` abre Conversas). O retorno do login MCP volta para Ferramentas › Minhas contas.
- **Backend:** sem mudança. Nenhuma API começa com `/agentes`, então a rota final do frontend empacotado devolve a página ao recarregar; coberto por `tests/test_frontend_assets.py::test_agent_pages_open_on_reload_in_the_packaged_frontend`.
- **Evidência:** rotas dos casos `assistants-*` atualizadas em `scripts/visual-check.mjs`; casos novos `assistants-nav-1440-dark` (ordem dos 8 itens, item ativo, abrir e fechar o grupo, abas de Ferramentas), `assistants-nav-use-only-1440-light` (só `Assistants:use`: 4 páginas) e `assistants-legacy-vectors-390-light` (endereço antigo de vetores). `npm run lint`, `npm run build`, `test:brand`, `test:ui-contract`, `test:legacy-compat`, `test:components` e `git diff --check` passaram.
- **Falta validar:** leitor de tela no menu que abre e fecha, Lion instalado na VM com as rotas novas.

## Agentes: visual das 8 páginas no padrão do protótipo (2026-12-18)

- **Padrão comum** (`components/baboon/assistants/agentUi.tsx`): as ações principais ficam ao lado do título da página (`AgentHeaderActions`, em portal para o `PageHeader`), sem cabeçalho repetido dentro de um cartão. Catálogos usam `AgentCatalogBar` (abas com contagem e `SearchField`), grade de `AgentCard` (ícone, selo de estado, nome, descrição, chips, ação principal no rodapé e menu "…" com `AgentActionMenu`) e `EmptyState` com "Limpar filtros" quando a busca esvazia a lista.
- **Agentes:** faixa de números só com métricas que o Lion já calcula, abas Todos/Publicados/Rascunhos/Favoritos e guia "Como funciona" recolhido. Sem linhas de tendência (o Lion não guarda o histórico), sem logos de marcas e sem imagens 3D.
- **Conhecimento, Bancos de vetores, Servidores MCP, Fontes Python, Minhas contas e Provedores de IA:** cartões no mesmo padrão. Provedores tem abas Todos/Respostas/Embeddings, busca por nome, modelo ou endereço e mostra o aviso de ajuste inteiro no cartão. Exclusões continuam com confirmação digitada.
- **Execuções e Auditoria:** filtros num cartão e eventos como linhas de uma tabela única; Exportar CSV no cabeçalho da Auditoria. Os formulários "Filtros das execuções" e "Filtros da auditoria", "Ver etapas" e "Cancelar" não mudaram.
- **Configurações:** cada grupo é um cartão com título, explicação e campos em grade (uma coluna em tela estreita).
- **Conversas:** em tela larga as três colunas (agentes, conversas do agente e conversa aberta) formam um quadro único com divisórias; abaixo de 1100 px continua empilhado.
- **Backend:** sem mudança.
- **Evidência:** casos visuais de cada página (`assistants-*`, 320/390/1024/1440, zoom 200%, claro/escuro) passaram; seletores de provedor em `scripts/visual-check.mjs` passaram a usar `.provider-card`.
- **Falta validar:** leitor de tela nos menus "…" dos cartões e Lion instalado na VM.

## Agentes: filtro de conteúdo por código (2026-12-18)

- **Onde fica:** Configurações › **Filtros** é o padrão da empresa (termos bloqueados e o que esconder: CPF, e-mail, número de cartão) e vale para todos os agentes. No editor do agente, a seção **Proteções** tem o bloco "Filtro de conteúdo": termos bloqueados extras, o que esconder a mais e termos do tema. O agente só soma regras; não existe opção para desligar uma regra da empresa. Só `Assistants:manage` muda; quem não gerencia vê o filtro do agente em modo leitura.
- **Como age:** termo bloqueado na pergunta recusa antes de chamar a IA; na resposta, troca a resposta pela recusa. CPF, e-mail e cartão viram marcas (`[CPF oculto]` etc.) antes de a pergunta ir para a IA e antes de a pergunta e a resposta serem gravadas. Com termos do tema, a pergunta precisa citar pelo menos um. Comparação por palavra inteira, sem maiúsculas nem acentos; o termo é texto, nunca expressão regular.
- **Versões:** o filtro do agente entra no rascunho e na versão publicada (snapshot); quem conversa usa o da versão publicada. As regras da empresa valem na hora.
- **Auditoria:** eventos `chat.filter` ("Filtro de conteúdo", só contagens e motivo, nunca os termos nem o texto escondido) e `assistant.content_filter` ("Filtro do agente alterado"). A mudança em Configurações entra no resumo de `settings`.
- **Backend:** coluna JSONB `content_filter` em `baboon_assistant_settings` e `baboon_assistants` (revisão `e7a2c4f9b153`); modelos `ContentFilterCompany` e `ContentFilterAgent`; motor em `baboon/content_filter.py`. Ausente no salvar mantém o valor gravado.
- **Limites:** conversas antigas não são reescritas; o texto dos anexos e o resultado das ferramentas não passam pelo filtro no caminho para a IA (só a pergunta e a resposta final); o tema é por lista de termos, não por entendimento do assunto.
- **Evidência:** `tests/test_baboon_content_filter.py`, testes do filtro em `tests/test_baboon_assistants.py`, contrato `tests/test_baboon_assistants_frontend_contract.py`; Alembic upgrade, downgrade, upgrade e `alembic check` em PostgreSQL descartável; casos visuais `assistants-settings-*` e `assistants-editor-guardrails-1440-dark` com dados do filtro.
- **Falta validar:** leitor de tela nos campos novos e Lion instalado na VM.

## Execuções: máquina presa e motivo da espera (2026-12-18)

- **Motivo da espera:** a linha e os detalhes de uma execução na fila dizem por que ela espera e qual execução ocupa a máquina (`queue_wait` em `GET /executions`, campo novo e opcional).
- **Liberar máquina:** nos detalhes de uma execução em andamento, e também na linha da fila quando a máquina segura uma execução já encerrada no Lion. Exige `Executions:stop` e digitar `LIBERAR`. A fila é preservada.
- **Ajuste de backend:** `POST /agents/{agent_id}/execution/release` (novo, auditado). A execução termina com o resultado informado pelo Cheetah ou como `unknown`, nunca como sucesso presumido. Cheetah anterior ao 1.0.14 não tem a rota: o Lion usa `/execution/stop`.
- **Por que mudou o monitor:** Device offline não finaliza mais a execução como erro. Falta de heartbeat não prova que o robô parou, e o erro antecipado deixava a máquina ocupada por algo que o Lion já dava como encerrado.
- **Início demorado:** resposta `preparing` ou `stopped` mantém a execução `running`; o PID é recuperado na reconciliação.
- **Liberação automática:** 120 segundos contínuos com o Cheetah afirmando que não conhece a execução, sem PID e fora do envio do pacote, encerram como `unknown`. Contato perdido zera a contagem.
- **Evidência:** `tests/test_execution_release.py` (Lion e Cheetah) e casos `executions-release-*` e `executions-queue-details-*`.
- **Falta validar:** reinício real do Cheetah e do Lion com robô em andamento, em VM.

## Agentes: preparo das máquinas, leitor de PDF, provedor reserva e erro da Fonte (2026-12-18)

- **Preparo na publicação:** quem publica escolhe as máquinas de IA e se a versão entra no ar quando todas estiverem prontas ou assim que uma estiver. Até lá, a versão anterior continua atendendo. "Máquinas" no agente mostra cada uma (na fila, instalando, pronta ou falhou), permite pôr, tirar e tentar de novo sem publicar outra versão.
- **Como prepara:** `baboon/release_devices_worker.py` envia pacotes e instala bibliotecas em até 4 máquinas ao mesmo tempo, uma instalação por máquina. Máquina ocupada ou fora volta para a fila. Se o Windows recusar a conta, as máquinas com a mesma conta param, para não bloqueá-la. Versão publicada antes desta mudança segue com a lista de máquinas da cópia.
- **Leitor de PDF:** Configurações, grupo Conhecimento, escolhe onde ler (Lion ou máquina de IA) e qual leitor (pypdf, pdfminer, pypdfium2 ou provedor externo por molde). Se o leitor falha, a falha aparece; o Lion nunca troca de leitor ou de lugar sozinho. Na máquina de IA, o PDF vai até 64 MB e, acima de cerca de 1,4 MB, exige Cheetah 1.0.14; a primeira leitura instala a biblioteca pelo índice de pacotes configurado.
- **Provedor reserva:** o agente aceita uma lista ordenada de provedores para quando o principal falha. Provedor que age em sistemas ou trabalha em sessão não pode ser reserva, e agente com provedor em sessão não usa reserva.
- **Ver detalhes do erro:** em Execuções, a etapa de Fonte que falhou mostra o texto do erro guardado no Cheetah (1.0.14 ou mais novo).
- **Exceção justificada ao AGENTS.md:** `GET /baboon/assistants/admin/run-steps/{step_id}/error` devolve texto vindo da máquina, porque sem ele quem mantém a Fonte precisa entrar na máquina para corrigir. Limites: só `Assistants:manage`, só a pedido, no máximo 1 MB e 10 itens, conferido campo a campo, com credenciais ocultas, `no-store`, exibido como texto e auditado (`source.error_viewed`, sem o conteúdo). O Lion não guarda esse texto. Ele ainda pode conter dados que a própria Fonte leu.
- **Ajuste de backend:** migrações `b8f3d1a6c924` (leitor), `c4e9a7d2f618` (reserva), `d7a2f5c8e143` (máquinas da versão) e `e9b4c1d7a350` (identificador do pedido na etapa). Campos novos são opcionais.
- **Lion instalado:** os logs se identificam como `production` (`APP_ENVIRONMENT`), e a atualização remove `extracted` e `work` de `app/storage/baboon_sources`, sobras das versões que executavam Fontes no Lion. `packages` é preservada e a limpeza não segue atalhos de pasta.
- **Evidência:** `tests/test_baboon_release_devices.py`, `test_baboon_pdf_*`, `test_baboon_document_provider.py`, `test_baboon_fallback_providers.py`, `test_baboon_source_error_detail.py`, `tests/packaging/test_lion_installer_contract.py`; casos `assistants-publish-*`, `assistants-devices-*`, `assistants-editor-fallback-*`, `assistants-runs-*` e `agents-legacy-redirect-390-light`.
- **Falta validar:** instalador novo em VM, preparo e leitura de PDF com Cheetah 1.0.14 real, provedor de documentos real e leitor de tela.

## Agentes: leitura de arquivos e sites na máquina de IA (2026-12-19)

- **Onde ler:** em instalação nova, todos os arquivos (PDF, DOCX, XLSX, TXT, CSV, MD e HTML) e os sites das bases são lidos na máquina de IA (Cheetah). "No Lion" continua como opção em Configurações. Quem já usava fica no Lion depois da atualização, até alguém trocar.
- **Sem máquina ligada:** o documento da base espera e é lido quando a máquina voltar; o anexo do chat avisa na hora.
- **Quem já tinha escolhido Cheetah só para PDF:** passa a ler também os outros arquivos e os sites pela máquina de IA. O site é acessado pela rede dela.
- **Limite de verdade:** a tela mostra o menor entre o campo e o teto da opção escolhida, e muda na hora ao trocar valor, lugar ou leitor. Os tetos vêm do servidor em `reading_ceilings`; não há número fixo no TypeScript.
- **Ajuste de backend:** migração `a3d6f2b8c471` (tabela com o padrão de leitura da instalação) e campo novo `reading_ceilings` na resposta de Configurações. Os campos `pdf_reader_*` mantêm o nome por compatibilidade, mesmo valendo para todos os arquivos.
- **Evidência:** `tests/test_baboon_document_remote.py`, `tests/test_baboon_pdf_reader_settings.py`, `test:reading-limits` e casos visuais `assistants-settings-*`.
- **Falta validar:** leitura de cada tipo e de site com Cheetah 1.0.14 real em VM.

## Agentes: leitor de PDF próprio em ZIP (2026-12-19)

- **O que é:** em Ferramentas, a aba "Leitores de PDF" (até o 1.0.50, um grupo de Configurações) recebe um ZIP com `leitor.py` (função `ler(arquivo, contexto)`, que devolve o texto de cada página) e `requirements.txt` opcional. O SAVANNAZ não traz nenhum OCR pronto; a tela explica o formato e avisa que programas como o Tesseract precisam estar instalados na máquina de IA.
- **Onde roda:** só na máquina de IA (Cheetah), em ambiente separado. Com "No Lion", a tela mostra o motivo e não deixa salvar; o servidor recusa também.
- **Testar leitor:** lê um PDF escolhido na hora, sem guardar, e mostra páginas, começo do texto ou o erro. Enviar não passa a usar: a troca é no campo "Leitor de PDF", com Salvar.
- **Permissão e auditoria:** ver, enviar e mexer seguem `AITools:*` (seção das permissões abaixo); escolher o leitor em uso exige `Assistants:manage`. Envio, teste e exclusão ficam na Auditoria. Leitor em uso não pode ser excluído.
- **Tempo para ler um PDF:** campo novo (30 a 1200 s, padrão 300), usado em toda leitura de PDF na máquina de IA. Uma leitura longa ainda viva não é tratada como travada.
- **Ajuste de backend:** migração `c5e8a1d4f962`, rotas `/baboon/assistants/admin/pdf-readers` e campos `pdf_reader_package_id` e `pdf_reader_timeout_seconds`, opcionais ao salvar.
- **Evidência:** `tests/test_baboon_pdf_custom_reader.py`, `tests/test_database_migrations.py`, contrato em `tests/test_baboon_assistants_frontend_contract.py` e casos visuais `assistants-settings-own-reader-*`.
- **Falta validar:** ZIP real com OCR em Cheetah 1.0.14 numa VM e leitor de tela.

## Agentes: leitor externo que responde depois (2026-12-19)

- **O que é:** no provedor de uso "Documentos", o molde aceita a seção `espera`: enviar o PDF, acompanhar até ficar pronto e buscar o resultado. Serve para serviços que não devolvem o texto na hora. Nenhum serviço é fixo no código; sem a seção, nada muda.
- **Na tela:** "Novo provedor", uso Documentos, traz dois exemplos para editar (responde na hora e responde depois), e a ajuda do molde explica cada campo.
- **Onde roda:** no lugar escolhido em "Onde ler". Na máquina de IA é uma execução só, que ocupa uma vaga dela durante toda a espera (`baboon/document_wait.py`, pacote próprio, preparado na publicação).
- **Segurança:** a chave só vai ao mesmo esquema, host e porta do endereço base e nenhum redirecionamento é seguido. Serviço que manda acompanhar em outro host é recusado com explicação.
- **Tempo:** `tempo_maximo_segundos` do molde (10 a 1800, padrão 600), separado do "Tempo para ler um PDF". A base não trata essa espera como travada; enquanto isso, os outros documentos da fila esperam.
- **Ajuste de backend:** sem migração e sem mudança de contrato; o molde já era JSON livre validado no servidor.
- **Evidência:** `tests/test_baboon_document_wait.py` (Lion e máquina de IA), `test_baboon_release_devices.py`, `test_baboon_document_remote.py` e casos visuais `assistants-provider-wait-*`.
- **Falta validar:** serviço real e Cheetah 1.0.14 real em VM, e leitor de tela.

## Agentes: permissões separadas para ferramentas e conexões (2026-12-19)

- **O que é:** cinco permissões novas. `AITools:view`, `AITools:create` e `AITools:manage` valem para Fontes, Servidores MCP e Leitores de PDF; `AIConnections:view` e `AIConnections:manage` valem para Provedores de IA e Bancos de vetores.
- **Quem criou:** com `AITools:create` a pessoa cria e testa, e edita ou exclui só o que ela criou. `AITools:manage` mexe nos itens de qualquer pessoa. Item sem autor registrado só é editado por quem gerencia.
- **Sem perda de acesso:** `Assistants:manage` continua incluindo tudo. Publicar agentes, pastas e Configurações seguem só com ele.
- **Trava em item no ar:** quem tem só `AITools:create` não muda configuração nem credencial de Fonte, nem o servidor MCP, enquanto um agente publicado usa o item (409 com explicação). Nova versão do código e teste continuam liberados.
- **Na tela:** `agentSections.ts` (`AGENT_PERMISSIONS`, `agentAccess`) é o único mapa usado pelo menu e pelas páginas. Cada item traz `can_edit` do servidor; sem ele, os botões de criar, testar, editar e excluir não aparecem e o diálogo de ferramentas do MCP só mostra as escolhas. Quem só vê não pede credenciais do Cofre, moldes nem variáveis globais, e vê apenas se há chave.
- **Leitores de PDF:** passaram para a aba própria em Ferramentas; Configurações mantém a escolha do leitor e um link para a aba.
- **Dispositivos no celular:** o nome aparece inteiro e o aviso de conexão desce para a linha de baixo.
- **Aviso de segurança:** quem cria Fontes consegue ler, pelo código dela, as credenciais de automação do Cofre. Só dê `AITools:create` a quem pode ter esse acesso.
- **Ajuste de backend:** `baboon/ai_access.py` concentra a regra; sem migração. O contrato ganhou `can_edit` em Fontes, Servidores MCP e Leitores de PDF.
- **Evidência:** `tests/test_baboon_ai_permissions.py`, `tests/test_permission_catalog.py` e casos visuais `assistants-readers-*`, `assistants-dev-tools-*`, `assistants-view-only-*` e `agents-health-attention-*`.
- **Falta validar:** papel "Dev" real na VM e leitor de tela.

## Redesign: cores, menu lateral e topo (2026-12-19)

- **O que é:** etapas 1 a 3 do novo visual. Paleta escura preto azulado com equivalente clara, ouro só na marca e letra Inter servida pelo próprio Lion (licença em `frontend/public/licenses/inter-OFL.txt`).
- **Menu lateral:** grupos que abrem e fecham, menu que encolhe para 72 px e lembra a escolha no navegador. Configurações e usuário ficam no rodapé; "Sair" fica no menu do usuário. O mapa de itens e permissões está em `navigationModel.ts`.
- **Topo:** caminho da página, busca `Ctrl+K` só com páginas que a pessoa pode abrir e troca de tema.
- **Visão geral:** a tabela de execuções em andamento ganhou o espaçamento padrão das outras tabelas.
- **Evidência:** casos visuais `shell-rail-*`, `shell-search-*`, `shell-user-menu-*`, `assistants-nav-*` e a matriz visual completa.
- **Falta validar:** VM real, leitor de tela e as etapas seguintes, descritas abaixo.

## Visão geral reestruturada (2026-12-19)

A rota `/` passou a seguir a ordem cabeçalho, indicadores, gráficos, execuções em andamento, agenda e alertas. O banner "Centro de comando" e os cards "Status operacional" e "Resumo da plataforma" saíram.

**Por que um endpoint novo.** `/dashboard/stats` só devolvia contagens, sem estado dos dispositivos, resultados por período, agenda ou alertas. Montar isso no navegador exigiria várias consultas e repetiria a regra de saúde do dispositivo fora do servidor. `GET /dashboard/overview?period=today|24h|7d|30d` só lê dados, exige `Dashboard:view`, não altera o banco e mantém `/dashboard/stats` disponível. A única mudança em `/dashboard/stats` foi retirar o texto cru da exceção.

**Regras**

- O período vale só para resultados terminados (`finished_at`). Dispositivos, execuções ativas e fila mostram sempre o momento atual.
- Cada dispositivo ativo fica em um único estado, nesta ordem: manutenção, desconectado, sem sinal recente, só para IA, ocupado, disponível. A saúde vem da política compartilhada de heartbeat.
- Capacidade disponível = disponíveis ÷ (total − só para IA). Cada dispositivo executa um robô por vez.
- Sucesso = sucesso ÷ (sucesso + falha), arredondado para baixo. Canceladas, paradas e sem resultado confirmado não entram.
- A variação de falhas compara com o período anterior de mesma duração.
- Automações = robôs publicados. Projetos em desenvolvimento não entram.
- Blocos sem permissão voltam nulos e não aparecem na tela. Nunca viram zero.
- Falha de consulta mantém os últimos dados com aviso. Sem nenhum dado recebido, a tela mostra só o erro e "Tentar novamente".

**Limites dos dados**

- Não há tempo máximo por execução, então não existe alerta de "tempo excedido".
- O sistema não guarda logs ligados a uma execução; a ação abre os detalhes, sem atalho de logs.
- Só Execuções aceita filtro pela URL; os indicadores abrem as outras páginas sem filtro.
- O período "Personalizado" não foi oferecido.
- `executions.finished_at` não tem índice; avaliar se o histórico crescer muito.

**Verificação.** `test:dashboard` cobre as contas; `tests/test_dashboard_overview.py` cobre o contrato, permissões e estados; `tests/test_dashboard_frontend_contract.py` garante que a tela e o servidor usam os mesmos campos; `dashboard-*` na auditoria visual cobre oito resoluções, os dois temas, zoom de 200%, falta de dados, permissões limitadas e servidor fora do ar, com dados simulados de `scripts/dashboard-fixtures.mjs`. Falta validar com leitor de tela e em VM instalada.

### Refinamento e auditoria dos indicadores (2026-12-19)

Os números contraditórios das capturas vinham quase todos do cenário simulado do teste visual
(`frontend/scripts/dashboard-fixtures.mjs`). A auditoria também achou dois erros reais de relógio no servidor.

| Divergência observada | Causa | Natureza | Tratamento |
| --- | --- | --- | --- |
| Automações com "Robôs publicados" | O cartão conta a tabela de robôs publicados (`dashboard/overview.py`). Projetos em desenvolvimento ficam fora. | Nomenclatura | O texto explica o que é contado. A regra não mudou. |
| Duas execuções em andamento e um dispositivo ocupado | O cenário declarava um ocupado e entregava duas execuções em dispositivos diferentes. | Dado simulado | Os dois números saem da mesma lista. |
| Atualização, início e duração divergentes | O cenário tinha data fixa e o navegador usava a data de hoje. Além disso, a tela usava o relógio do navegador, e o servidor gravava início e fim com `datetime.now()` da máquina, enquanto fila e agenda seguiam `SAVANNAZ_TIMEZONE`. | Simulado e real | Relógio único descrito abaixo. |
| Agendamentos passados como próximos | O cenário tinha data fixa. O servidor só devolve `next_run_at >= agora`. Com dados antigos na tela, um horário pode vencer entre duas leituras. | Simulado; caso real restrito a dados antigos | Horário vencido aparece como "Aguardando início", nunca como futuro. |
| Falhas do cartão diferentes do alerta | O cartão segue o período escolhido; o alerta é sempre das últimas 24 horas. No cenário, o total do alerta era um número solto. | Regra legítima e dado simulado | Os textos dizem o período. Em 24 horas os dois números são iguais, com teste no banco. |
| Fila com dispositivos disponíveis | Cada execução fica presa ao dispositivo escolhido. Outro dispositivo livre não a recebe. O cenário, porém, apontava para dispositivos livres. | Regra legítima e dado simulado | O motivo da espera fica acessível na linha. A regra não mudou. |

Diferença que pode ocorrer com dados reais: uma execução em dispositivo desconectado, sem sinal ou em manutenção
conta no estado dele, não em "ocupados". A Visão geral é lida a cada 10 segundos e a lista de execuções a cada 5.

**Mudança no servidor.** `executions/*` passou a usar `core.timezone.local_now_naive`, como a agenda e a própria
Visão geral. O fim informado pelo Cheetah vem do relógio do dispositivo: `core.timezone.bound_reported_end` converte
horários com fuso e, se o fim for posterior ao momento atual ou anterior ao início, usa o horário do Control Room.
Sem isso, um dispositivo adiantado fazia a falha sumir dos resultados até o relógio alcançar o valor gravado.
Nenhum endpoint, campo ou estado mudou. Registros antigos não são reescritos. Um relógio de dispositivo levemente
atrasado, com fim ainda posterior ao início, não é detectável e continua aceito.

**Tela.** A direção visual aprovada não mudou.

- *Relógio:* atualização, duração, tempo de fila e prazos da agenda usam o horário do servidor (`generated_at` mais o tempo decorrido). Um computador com a hora errada não altera nenhum deles.
- *Explicações:* cada indicador, a taxa de sucesso e a capacidade têm um botão de ajuda (`InfoTip`) com cálculo, período e referência, acessível por teclado. A variação de falhas é absoluta: "−3 falhas" em verde para queda e "+3 falhas" em vermelho para alta, sempre com sinal, seta e texto.
- *Servidor fora do ar com dados na tela:* os últimos valores ficam, marcados como "Desatualizado", com a última atualização bem-sucedida, "Tentar novamente" e a próxima tentativa. O intervalo cresce de 5 até 60 segundos e volta ao normal após a primeira resposta.
- *Só a lista de execuções falha:* os demais painéis seguem atuais. As durações congelam e parar, cancelar, liberar e mudar prioridade ficam suspensos, com o motivo na tabela e nos detalhes.
- *Sem dados anteriores:* mensagem central com a próxima tentativa, sem indicadores zerados.
- *Acesso:* um 403 apaga os dados da tela. Sair ou perder a sessão desmonta a página, e a conta seguinte começa vazia.
- *Legibilidade:* texto secundário e cor de aviso do tema claro foram escurecidos, nenhum texto da página tem menos de 12 px e os grupos do menu lateral têm divisória. Também foi corrigido o carregamento, cujos blocos vazavam para fora dos cartões.

**Evidências.** `test:dashboard` verifica coerência dos cenários, cálculos, intervalo das tentativas, contraste mínimo de 4,5 e tamanho mínimo de texto. Os casos `dashboard-stale-*`, `dashboard-partial-*`, `dashboard-reconnect-*`, `dashboard-forbidden-*`, `dashboard-user-*`, `dashboard-session-*`, `dashboard-tips-*` e `dashboard-clock-*` de `visual-check.mjs` provam cada comportamento acima com servidor simulado.

**Limites.** As permissões da interface são lidas ao abrir a página; uma permissão retirada durante o uso só muda os botões no próximo carregamento, mas o servidor recusa a ação e a leitura. Faltam validar com servidor real, leitor de tela e máquina virtual.

**Leitura do gráfico, da fila e dos alertas.** As "Últimas 24 horas" vão do minuto atual de ontem até agora. Por isso a primeira e a última coluna são horas parciais e podem ter o mesmo rótulo. O eixo mostra a data de cada dia, uma linha marca a meia-noite e o detalhe da coluna informa o intervalo real, como "25/09, 15:30 às 16:00". A espera na fila informa o motivo e a regra: a execução pertence ao dispositivo escolhido. O painel de alertas conta críticos e de atenção, e o crítico tem faixa lateral, fundo e selo cheio. A classificação de severidade não mudou.

### Ferramentas: resumo, barra de ferramentas ativas e ações com nome

**Tela.** Servidores MCP e Fontes Python abrem com três números que o Lion já tem (`AgentSummary`): servidores, testados e ferramentas ativas; fontes, publicadas e usadas por agentes. Cada servidor mostra "N de M" ferramentas ativas (`AgentMeter`, `role="meter"`). "Testar conexão" e "Gerenciar" são botões com texto. Editar e excluir ficam no menu do cartão. "Gerenciar" abre as ferramentas; antes do primeiro teste, abre o cadastro. Quem só visualiza recebe "Ver ferramentas". Fontes Python ganhou a troca entre cartões e lista.

**Evidências.** Casos visuais `assistants-mcp-*`, `assistants-sources-*`, `assistants-view-only-tools-*` e `assistants-dev-tools-*`. Nenhum endpoint mudou.

### Ícone do servidor MCP

**Tela.** O cartão mostra o ícone que o próprio servidor envia (`serverInfo.icons`). Sem ícone, ou com ícone recusado, todos usam o mesmo genérico.

**Ajuste de backend.** "Testar conexão" lê o ícone na máquina de IA: imagem embutida ou endereço `https` do mesmo host, sem login, até 128 KB, só PNG, JPEG e WebP (SVG não). O Lion confere de novo e guarda a cópia em `baboon_mcp_servers.icon` (migração `b7d3f1a6e294`, coluna opcional). A tela nunca busca imagem em endereço externo. Trocar o endereço ou o comando limpa o ícone até o próximo teste. O campo `icon` da resposta é opcional.

**Limites.** Servidores já cadastrados precisam de um novo teste de conexão para trazer o ícone.

### Conversas e painel Detalhes

**Tela.** Três áreas: agente em lista suspensa com histórico por período (Hoje, Ontem, Últimos 7 dias, Mais antigas) e busca; a conversa no centro; "Detalhes" à direita, fechado até a pessoa abrir. As pastas de agentes continuam num bloco que abre na mesma coluna. Renomear e apagar ficam no menu de cada conversa. Na tela larga o quadro tem a altura da janela e cada área rola sozinha; no estreito as áreas empilham.

**Sugestões.** A conversa vazia mostra primeiro as perguntas prontas do agente. Sem elas, mostra só o que a versão publicada consegue fazer (conhecimento, fonte ou MCP). Sugestão e menu "Ferramentas" só preenchem a caixa, sem apagar o que a pessoa já escreveu; quem envia é a pessoa.

**Ajuste de backend.** Dois campos novos e opcionais para a tela: `AssistantPublicItem.tool_kinds` (só os tipos de ferramenta) e `ConversationDetail.last_run` (estado, início, duração e ferramentas usadas na última pergunta da própria conversa, sem máquina nem erro técnico).

**Nomes das ferramentas (pedido do usuário).** `AssistantPublicItem.tool_groups` traz os nomes do que está liberado hoje na versão publicada: documentos que a pessoa pode ler, fontes e cada servidor MCP com o ícone dele. Ids, endereços e ferramentas desligadas não saem do servidor. O menu "Ferramentas" mostra os grupos e só preenche a caixa; sem o campo (Lion antigo), continua mostrando os tipos.

**Evidências.** Casos visuais `assistants-chat-*`, `assistants-acting-chat-*` e `assistants-rename-*`, além de `tests/test_baboon_assistant_runs.py` e `tests/test_baboon_agent_profile.py`.

**Limites.** Sem resposta em partes (streaming) nem consumo de tokens. Falta validar com servidor real e leitor de tela.

### Revisão das demais telas

- **Execuções:** em 1440 px todas as colunas cabem. Em telas menores a tabela rola e as ações ficam presas à direita. O nome da pasta não quebra mais no meio da palavra.
- **Outras:** respiro na busca de Desenvolvimento, rótulo e ajuda padrão em "Nova subpasta" e no token MCP, campo "Pessoa" alinhado na Auditoria de IA, texto normal no Histórico vazio e um só anel de foco na caixa de mensagem.
- **Evidência:** a matriz visual agora falha se um botão de ação sair da tabela de Execuções ou se ela precisar rolar em 1440 px ou mais.
- **Falta validar:** VM real e leitor de tela.

## Login com código por e-mail e Configurações

- **Rota nova:** `/settings` (Administração › Configurações), aba E-mail. `Settings:view` abre em somente leitura; `Settings:manage` salva e testa. A lista de credenciais exige também `Vault:view`. O endereço recarrega como página sem esconder a API `/settings/email`.
- **Servidor de envio:** modelos Microsoft 365, Gmail e Outro servidor só preenchem os campos; tudo continua editável. O login no servidor pode ser digitado ou vir de uma credencial do Cofre. O segredo nunca volta do servidor.
- **Liberação:** o código por e-mail só pode ser escolhido para alguém depois de um teste de envio com sucesso. Mudar o servidor ou o login pede um teste novo.
- **Usuários:** cada pessoa tem e-mail e segundo passo próprios (aplicativo autenticador ou código por e-mail), no cadastro e em "Forma de acesso".
- **Login:** depois da senha, a tela pede o código recebido, com reenvio após a espera configurada e entrada por código de recuperação.
- **Backend:** rotas `/settings/email*` e `PATCH /auth/users/{id}/sign-in`; quem já usa o aplicativo autenticador não muda nada.
- **Evidência:** 9 casos visuais de usuários e configurações, o contrato visual do login e os testes `test_email_settings.py`, `test_mail_transport.py` e `test_email_sign_in.py`, com servidor de e-mail falso local.
- **Falta validar:** envio real por Microsoft 365, Gmail e servidor da empresa; leitor de tela.

## Idiomas: português e inglês

- **Escolha:** Administração › Configurações › Idioma define o padrão da empresa (`Settings:manage`); cada pessoa troca só o dela no menu com o nome. A troca vale na hora, sem recarregar e sem perder o que foi digitado. As outras pessoas veem um padrão novo ao recarregar.
- **Como funciona:** o texto em português é a chave de `t()`; o inglês mora em `frontend/src/i18n/en`, um arquivo por área, e só é baixado por quem usa inglês.
- **Login:** usa a última escolha pessoal feita no navegador ou o padrão da empresa (`GET /auth/locale`).
- **Mensagens do servidor:** o servidor continua em português e o contrato da API não mudou. O navegador troca `detail`, `message`, `warnings` e `notices` pelo inglês de `en/server.ts`. Texto guardado que pode vir de um robô (erro de execução, registros) só é trocado quando é inteiro uma mensagem do servidor.
- **Permissões:** a tela de Perfis mostra nomes legíveis também em português ("Robôs" / "Ver"), no lugar dos códigos.
- **E-mails:** o código de acesso e o e-mail de teste saem no idioma da pessoa. É a única mudança no servidor além da escolha do idioma, porque o e-mail não passa pelo navegador.
- **Não muda:** nomes e descrições escritos pelas pessoas e logs dos robôs.
- **Limite conhecido:** linhas já escritas na saída do Studio e mensagens do servidor já carregadas ficam no idioma em que chegaram até atualizar.
- **Verificação:** `npm run test:i18n` acusa texto fora de `t()`, sem inglês ou sem uso; os casos visuais `locale-*` acusam português que sobrou na tela em inglês.
- **Mensagens novas do servidor:** `tests/test_server_messages_i18n.py` segue os imports de `main.py` e acusa mensagem sem inglês.
- **Casos sem versão em inglês:** `baboon-access-only-390-light` (o teste procura "Meus tokens" em português) e `assistants-settings-files-1440-light` (a confirmação já está aberta quando o teste troca o idioma). As mesmas telas são vistas em inglês por outros casos.
- **Falta validar:** envio real do e-mail em inglês, leitor de tela em inglês e revisão dos textos por quem tem inglês como língua materna.

### Menu por assunto (2026-12-20)

Execuções e Histórico mostram só robôs e foram para Automação; os agentes de IA têm as próprias execuções no grupo Inteligência artificial. Logs do sistema mostra o Lion inteiro e foi para Administração. O grupo Monitoramento deixou de existir. As Configurações de IA saíram do rodapé e são a última página do grupo Inteligência artificial; o rodapé mostra só a pessoa. Endereços, telas e permissões não mudaram; `npm run test:ui-contract` confere os grupos.

### Senha inicial automática (2026-12-20)

- **Criação:** o formulário não pede senha. Com e-mail da pessoa e envio configurado e testado, a senha vai por e-mail e o administrador não a vê. Sem isso, aparece uma única vez na tela, com copiar.
- **Prazo:** 15 minutos. A pessoa é obrigada a criar a própria senha no primeiro acesso. Vencida, o login recusa e pede para falar com o administrador.
- **Reenvio:** enquanto não houve primeiro acesso, a lista mostra "Aguardando primeiro acesso" ou "Senha inicial vencida" e o botão "Reenviar senha inicial" (`Users:edit`). A nova senha cancela a anterior. Depois do primeiro acesso vale "Alterar senha".
- **Servidor:** `POST /auth/users` aceita `password` ausente e devolve `initial_password`; `POST /auth/users/{id}/initial-password` reemite. As duas respostas saem com `no-store` e a senha não entra em auditoria nem log. A coluna `users.initial_password_expires_at` guarda só o prazo.
- **Compatibilidade:** integração que cria usuário com senha própria continua funcionando, mas essa senha também vence em 15 minutos e precisa ser trocada.
- **Limite conhecido:** o SAVANNAZ sabe se o servidor de e-mail aceitou a mensagem, não se ela chegou à pessoa.
- **Verificação:** `tests/test_initial_password.py` e os casos visuais `users-password-*`.
- **Falta validar:** envio real de e-mail e leitor de tela.

### Variáveis globais no e-mail da ferramenta (2026-12-20)

- **Tela:** em Configurações > E-mail, "De onde vem" aceita "Digitar aqui", "Credencial do Cofre" e "Variável global". A senha (ou o segredo do aplicativo) e, se quiser, o usuário vêm de variáveis. Uma variável visível escolhida como senha mostra um aviso para escondê-la.
- **Servidor:** `secret_source: "variable"` com `secret_variable` e `username_variable`. O banco guarda só os nomes (migração `a6d1e8b3c057`); o valor é lido na hora do envio e nunca volta para a tela.
- **Permissões:** escolher exige `Variables:view`. Variável escondida exige também `Variables:reveal`, porque o valor vai para o servidor que a pessoa digitar.
- **Exclusão:** uma variável usada pelo e-mail não pode ser excluída; a resposta 409 diz onde trocar.
- **Verificação:** `tests/test_email_settings.py` e os casos visuais `settings-email-variable-*`.
- **Falta validar:** envio real de e-mail e leitor de tela.

### Agentes: uso de tokens, custo e Fixo estrito (2026-12-20)

- **Telas:** nova página IA > Uso e custos (`/agentes/uso`). A aba Uso mostra, por período, chamadas, tokens medidos, tokens estimados, chamadas sem medida e custo por moeda, por agente, provedor e modelo. A aba Preços (`?aba=precos`) lista as versões de preço por milhão de tokens e cria uma versão nova. O detalhe de uma execução mostra cada chamada à IA, de onde veio o número e o custo. O editor do agente ganhou a chave "Fixo estrito": ligada, o agente nunca troca de modelo nem usa reservas (os valores das reservas ficam guardados).
- **Regras:** medido e estimado nunca se somam; sem medida nunca vira 0; sem preço aparece como "Sem preço", nunca como custo 0; mudar um preço cria versão nova e não muda custo já gravado.
- **Permissões:** ver Uso e Preços exige `AIConnections:view`; criar preço exige `AIConnections:manage`. No detalhe da execução o custo só aparece quando o servidor manda `cost_visible`.
- **Servidor:** `GET/POST /baboon/assistants/admin/ai-prices`, `GET /baboon/assistants/admin/ai-usage/summary?days=1..366` e `usage` em `GET /baboon/assistants/runs/{id}`. Data de "vale a partir de" com fuso é gravada como o mesmo instante em UTC. Migração mais nova: `c4f7a9d2e615`.
- **Verificação:** `tests/test_baboon_pricing.py`, `tests/test_baboon_usage_api.py`, `tests/test_baboon_strict_model.py`, `tests/test_baboon_release_hash.py`, contrato do frontend, i18n, lint, build, componentes e visual.
- **Modelo no teste de conexão:** depois de "Testar conexão", a tela de Provedores mostra o modelo pedido e o modelo usado (`model_requested` e `model_used` na resposta do teste). O usado é o nome que o provedor devolveu, e é com ele que o preço precisa ser cadastrado. Se a chamada não foi medida, nada aparece.
- **Onde se mede:** conversa, reserva, resumo, conserto de JSON, teste de conexão do provedor e embeddings (indexar e buscar). No molde de sessão, a regra opcional `sessao.eventos.uso` lê os tokens (e o modelo, se o evento trouxer) de um evento; o Fixo estrito também recusa outro modelo ali. No molde de embeddings, `resposta.uso` lê os tokens de cada lote. Quando a chamada passa por uma máquina de IA (Cheetah), a linha de uso fica ligada à etapa "ia" que a atendeu; a chamada direta do Lion (molde de sessão) fica ligada só à execução, sem etapa.
- **Para onde foi a entrada (2026-12-21):** no detalhe da execução, cada chamada de conversa, reserva, resumo e conserto de JSON mostra a entrada dividida em regras do Lion e Proteções do agente (inclui a regra e o esquema de JSON), instruções, lista de ferramentas, histórico, resultado das ferramentas, anexos e sua mensagem (`input_parts`). A divisão é estimada pelo tamanho dos textos e soma sempre a entrada da chamada; só números são guardados. O resumo da memória conta como histórico. No conserto de JSON, o pedido de conserto conta como regra do Lion e a resposta errada como histórico. Molde de sessão, teste de conexão, vetores e linhas antigas não têm divisão e nada aparece.
- **Custo vazio com motivo (2026-12-21):** `no_cost_reason` diz se faltava preço para o modelo, faltava preço de uma parte ou faltavam tokens, na hora da chamada. Só aparece para quem vê custo. Linhas antigas ficam com "Sem preço".
- **Limite do resultado de ferramenta (2026-12-21):** `tool_result_max_chars` por agente (Editor > Proteções), de 500 a 1.000.000 caracteres, vazio por padrão (não corta). O corte vale para o provedor principal, a reserva e o molde de sessão, avisa a IA no próprio resultado, não toca em imagens e tira das fontes citadas o trecho que ficou todo fora. Entra na versão publicada. Cada chamada de conversa, reserva, resumo e conserto de JSON guarda em `strategy` o que estava ligado (`resultado=20000`), o que não quer dizer que algo foi cortado. Migração `d8a3f1c6b274`. Testes em `tests/test_baboon_optimization.py`.
- **Cache no molde do Claude (2026-12-21):** desligado por padrão. Quem quiser coloca `"cache_control": {"type": "ephemeral"}` no `corpo` do molde e pode apagar quando quiser. Molde já salvo não muda. A leitura do cache custa menos e a escrita custa 25% a mais, então pergunta que nunca se repete pode custar mais; prompt menor que o mínimo do modelo não usa cache e não dá erro. O Amazon Bedrock recusa o campo. Na OpenAI o cache é automático.
- **Avisos da conversa no idioma da tela (2026-12-21):** o aviso fica guardado em português dentro da mensagem e é traduzido ao mostrar (`serverText` em `AssistantMessageParts`).
- **Limite do histórico por tamanho (2026-12-21):** `history_max_chars` por agente (Editor > Memória), de 1.000 a 1.000.000 caracteres, vazio por padrão. Sai a troca mais antiga inteira; no modo Resumo ela entra no resumo; se nem a última troca cabe, ela vai cortada com aviso. Anexo antigo só usa o que sobrar do limite. O resumo guardado não conta no limite. Não vale para provedor em sessão (o histórico fica no provedor) nem para fonte que responde sozinha. `strategy` ganha `historico=30000`. Migração `e2b6d9f4a817`.
- **Orçamentos (2026-12-21):** aba IA > Uso e custos > Orçamentos (`?aba=orcamentos`). Aviso quando o uso chega a um limite de tokens (entrada + saída) ou de dinheiro, por dia ou por mês no fuso do Control Room, para um agente, uma pasta com as subpastas ou a empresa toda. **Só avisa, nunca bloqueia:** custo e limite no Savannaz são uma indicação; o valor oficial e o limite de gasto ficam no provedor da IA, e a tela diz isso em Uso, Preços e Orçamentos (o custo aparece como "Custo estimado"). Sem orçamento nada muda. O mesmo alvo pode ter vários limites diferentes. Dinheiro soma só chamadas com custo na mesma moeda; a tela mostra quantas ficaram fora. A pasta vale pela pasta de hoje do agente. A empresa soma também teste de conexão e vetores. Quem pergunta não vê nada no chat: o aviso fica na tela e, se ligado, vai por e-mail. **E-mail (opcional, desligado por padrão):** por orçamento, com destinatários (até 20), assunto e texto do cliente, só texto simples, campos `{{nome}}`, `{{gasto}}`, `{{limite}}` e `{{periodo}}`. A conferência roda logo depois que cada chamada à IA é gravada, fora da pergunta (`baboon/budget_alerts.py`); sem uso, nada roda. Sai uma vez por período; mudar a regra do orçamento permite avisar de novo. Se nenhum e-mail sair, tenta de novo na próxima chamada à IA, depois de 10 minutos e até 3 vezes no período. Falha vai para o log e para a tela, nunca para quem pergunta. Precisa do e-mail do Lion configurado e testado. Ver exige `AIConnections:view`, mudar exige `AIConnections:manage`. Servidor: `/baboon/assistants/admin/ai-budgets`, tabela `baboon_ai_budgets`, migrações `f4c8a2d7e135`, `a5d9b3e8f246` (tira o bloqueio; os salvos passam a só avisar) e `b8e1c4f7a359` (e-mail), testes em `tests/test_baboon_budgets.py` e `tests/test_baboon_budget_alerts.py`.
- **Falta validar:** tokens e custo com um provedor real, e-mail de orçamento com um servidor de e-mail real, leitor de tela e caso visual próprio das telas novas.
