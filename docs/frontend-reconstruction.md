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
| `/` | `Dashboard:view`; indicadores, saúde, resumo, loading/erro/vazio | `/dashboard/stats`, `/executions` | Reconstruída e integrada; desktop/tablet/mobile e ambos os temas validados. |
| `/agents` | `Agents:view/create/edit/delete/bootstrap`; dispositivos, cadastro, disponibilidade, saúde, ambiente, download e exclusão | `/agents`, `/agents/{id}/availability`, `/workload-role`, `/execution-credential`, `/display`, `/environment`, `/download`, `/vault/device-credentials` | Reconstruída e integrada; ganhou busca, filtros, indicadores de capacidade/atenção, saúde derivada do heartbeat, atualização sem sobreposição e manutenção com motivo obrigatório. Cada mutação usa sua capacidade específica; leitura preserva saúde, manutenção e configuração sem expor switches, bootstrap ou comandos administrativos. Falhas de refresh preservam dados úteis; a pausa é atômica com a reserva. Cards, ações e estados foram validados em 390/768/1440 e nos dois temas. Cada card mostra a Credencial Windows de execução (somente o ID vindo de `execution_credential_id`; nunca segredo) e, com `Agents:edit` + `DeviceCredentials:view`, permite associá-la via `PATCH /agents/{id}/execution-credential`; `status: error` com HTTP 200 é tratado como falha. Fluxo Associar → escolher → Salvar verificado em navegador contra o build empacotado com API simulada; a execução real na VM permanece pendente. Cada card mostra a Função (RPA, IA ou RPA e IA); com `Agents:edit` ela muda via `PATCH /agents/{id}/workload-role`, com aviso de lentidão do chat em "RPA e IA". O servidor recusa tirar RPA de um Device com robô na fila, em execução ou com agendamento ativo, e nenhum seletor, agendamento, fila ou reserva envia robô a um Device só de IA. Lint, build e auditorias passaram; a validação da tela em navegador e na VM permanece pendente. |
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
| `/users` | `Users:view/create/edit/delete`; busca, situação, criação, perfis, senha, status e exclusão | `/auth/users`, `/roles`, `/password`, `/status` | Reconstruída com busca combinada, filtro padronizado de situação, recuperação de vazio e sessão/permissões vindas exclusivamente do `AuthProvider`, sem segunda consulta concorrente a `/auth/me`. Leitura mantém identidade, perfis e situação; criação, edição de perfis, senha, status e exclusão respeitam capacidades exatas. Nenhuma conta real foi alterada. |
| `/baboon/assistentes` (`/baboon` abre aqui quando a pessoa tem só permissões `Assistants:*`) | `Assistants:use` (Conversar), `Assistants:create` (criar e editar os próprios assistentes), `Assistants:manage` (todos os assistentes, publicar, Fontes e Provedores de IA), `Assistants:audit` (Auditoria); abas por `?aba=` | `/baboon/assistants/available`, `/conversations`, `/files/{id}`, `/admin/capabilities`, `/admin/assistants`, `/admin/roles`, `/admin/sources`, `/admin/source-options`, `/admin/providers`, `/admin/provider-options`, `/admin/vault-credentials`, `/audit` | Chatbots dos Assistentes (Parte 1 + 2). A chave da IA é só escrita (a tela mostra apenas se existe); provedor na nuvem gera aviso no cadastro do provedor e do assistente. Excluir fonte, provedor e assistente exige digitar o nome. Contrato de campos e de rotas em `tests/test_baboon_assistants_frontend_contract.py`; oito casos visuais `assistants-*` (320/390/1440, claro/escuro, conversa aberta, edição e versões da fonte). |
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
- `/agents` não solicita ambiente, porta ou diretório. O Control Room cria a identidade e emite um instalador Cheetah personalizado; o instalador seleciona automaticamente uma porta livre e só permite alterar os diretórios no modo personalizado. O download incorpora a origem externa usada pelo administrador; quando o Lion é instalado, seu hostname e porta reais substituem o alias interno de desenvolvimento antes da inicialização do serviço.
- O executável personalizado recebe apenas um convite de enrollment de curta duração. O banco armazena somente seu hash; o convite é invalidado por substituição, expira, pode ser consumido uma única vez sob bloqueio transacional e então entrega a credencial permanente diretamente ao instalador. A porta livre descoberta localmente é confirmada no Lion dentro dessa mesma transação, impedindo que Device, Control Room e serviço mantenham valores divergentes. Convites inválidos, expirados, reutilizados ou ligados a Device inativo compartilham a mesma resposta pública.
- O token permanente do Runner nunca entra no binário, linha de comando ou log. No Windows, ele é entregue ao worker por entrada padrão e mantido apenas no mapa de segredos da instalação.
- A geração personalizada usa `POST`, respostas HTTP de erro e cabeçalhos `no-store`; o navegador só materializa o arquivo quando recebe `application/octet-stream`. Emissões do mesmo Device usam lock transacional e índice único parcial, enquanto o workspace WPF usa mutex entre processos.
- O Lion offline incorpora um host Cheetah nativo, self-contained e previamente compilado. `/agents` personaliza somente um overlay delimitado com identidade, origem e convite efêmero; não depende de SDK .NET, fontes C# ou compilação na instalação do cliente. O loader valida tamanho e marcador do overlay antes de consumir o vínculo, e `app/version.json` mantém Lion e Cheetah no mesmo release.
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
