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
| `/agents` | `Agents:view/create/edit/delete/bootstrap`; dispositivos, cadastro, disponibilidade, saúde, ambiente, download e exclusão | `/agents`, `/agents/{id}/availability`, `/display`, `/environment`, `/download` | Reconstruída e integrada; ganhou busca, filtros, indicadores de capacidade/atenção, saúde derivada do heartbeat, atualização sem sobreposição e manutenção com motivo obrigatório. Cada mutação usa sua capacidade específica; leitura preserva saúde, manutenção e configuração sem expor switches, bootstrap ou comandos administrativos. Falhas de refresh preservam dados úteis; a pausa é atômica com a reserva. Cards, ações e estados foram validados em 390/768/1440 e nos dois temas. |
| `/automations/overview` | Entrada do ciclo; prioridades, capacidade, continuidade e atalhos conforme RBAC | projetos ativos, robôs da raiz, pastas e Devices disponíveis | Nova visão geral com payloads externos estreitados em runtime, requisições paralelas somente para domínios permitidos, skeleton contextual, falha parcial recuperável e atualização que preserva dados anteriores. Projetos recentes abrem diretamente o Studio. |
| `/automations/build` (`/development` compatível) | `Development:view`; projetos, busca, criação, Kanban e ciclo de aprovação | `/development/projects`, `/workflow/board`, preview/publish | Área de Construção do módulo. Mantém resumo, filtros e alternância entre Projetos, Kanban e Lixeira. A criação virou fluxo guiado e focado: ao abrir, métricas, filtros e grade cedem espaço ao formulário sem perder o estado do domínio; a ação por URL permite entrada direta e responsiva. |
| `/development/:projectId/studio` | Edição; checkout/checkin, explorer, Monaco, terminal, arquivos e bibliotecas | `/workspace/*`, `/checkout`, `/checkin`, bibliotecas, WebSocket | Reconstruída; desktop e 390 px validados. Checkout, arquivo temporário, salvar, excluir e checkin exercitados; terminal real não acionado. |
| `/automations/catalog/robots` (`/robots` compatível) | `Robots:view/create/delete`, `Executions:execute`, `Development:create`; árvore hierárquica, cards, upload/download, releases e ações | `/robot-folders`, `/robots/*`, `/versions`, execução, abrir como projeto | Catálogo operacional isolado de Bibliotecas. A árvore de pastas é ordenada e pesquisável, mantém ancestrais visíveis, oferece expansão global, ação rápida de subpasta e seleção acessível; criação escolhe o pai, antecipa o caminho e usa editor portaled com backdrop no viewport inteiro. Mantém métricas, breadcrumb navegável, busca, ordenação, grade/lista, upload direto, histórico, autoria, origem, hash e dependências de cada release; a Raiz aceita upload sem pasta artificial. |
| `/automations/catalog/libraries` | `Libraries:view`; árvore, busca, versões, publicação e vínculos | `/libraries/tree`, versões e dependências | Catálogo compartilhado em rota própria, carregado somente quando acessado. A gestão hierárquica compartilha toolbar e editor de pasta com Publicados: ordenação natural, busca com ancestrais, expansão/recolhimento, criação rápida, destino inline e prévia completa do caminho. Modais são portaled para o `body`, cobrem o viewport e preservam foco, permissões exatas e modo somente leitura. |
| `/executions` | `Executions:view/execute/stop/cancel`; resumo, filtros, detalhes, polling e fila | `/executions`, `/priority`, `/cancel`, `/execution/stop` | Reconstruída; leitura/polling, vazio e layouts validados. A fila expõe posição por dispositivo, tempo de espera, prioridade e janela de atenção; prioridade, cancelamento e parada aparecem somente com suas permissões exatas. O modal somente leitura substitui o seletor por um resumo estático e preserva diagnóstico/cópia. Operações reais não foram acionadas. |
| `/history` | `History:view`; pesquisa, situação, resultado e rastreabilidade | `/executions/history` | Reconstruída com pesquisa multicoluna, filtro padronizado de situação, contagem visível/total, recuperação de vazio e badge de status compartilhado. A tabela preserva todas as colunas por rolagem interna e teve os índices de largura corrigidos para a estrutura real de dez colunas. |
| `/schedules` | `Schedules:view/create/edit/delete`; pesquisa, situação, lista, formulário, status e exclusão | `/schedules`, `/options`, `/status` | Reconstruída e integrada com busca por robô/Device/tipo/ID, filtro de situação, contagem e vazio recuperável. O modal é portaled, responsivo e dividido por intenção, com skeleton de opções, erro recuperável, preservação do rascunho, validação antes do envio, foco/rolagem contidos e ações sempre alcançáveis. Criação, edição/status e exclusão são independentes; leitura conserva agenda e política de atraso sem comandos proibidos. Gravação exige robô publicado e não foi disparada. |
| `/logs` | `Logs:view`; atualização, falha parcial, níveis, vazio e timestamp | `GET /logs?limit=500` | Módulos ausentes restaurados; página reconstruída e integrada. Conteúdo permanece texto, sem HTML injetado. |
| `/vault` | `Vault:view/create/edit/delete` e `DeviceCredentials:view/create/edit/delete`; pastas, credenciais e credenciais de dispositivo | `/vault/folders`, `/vault/credentials`, device credentials | Reconstruída com capacidades de mutação derivadas do RBAC exato: usuários de leitura mantêm busca, atualização e cópia de valores públicos, recebem contexto “Somente leitura” e não veem ações proibidas. Credenciais de automação são consultadas no servidor pela pasta selecionada, descartam respostas obsoletas, preservam dados no refresh da mesma pasta e pesquisam somente metadados não secretos. Formulários, vazios e layouts foram validados; segredos não foram criados, lidos nem alterados. |
| `/roles` | `Roles:view/create/edit/delete`; criação, busca, permissões, contagens e exclusão | `/roles`, `/roles/permissions`, `/roles/{id}/permissions` | Reconstruída com busca por nome/descrição/ID, contagem filtrada e capacidades independentes. Leitura permite consultar o catálogo e as permissões efetivas em switches bloqueados; criação, salvamento e exclusão só aparecem com autorização correspondente. O salvamento agora possui busy real e bloqueia repetição. Nenhum perfil real foi alterado. |
| `/users` | `Users:view/create/edit/delete`; busca, situação, criação, perfis, senha, status e exclusão | `/auth/users`, `/roles`, `/password`, `/status` | Reconstruída com busca combinada, filtro padronizado de situação, recuperação de vazio e sessão/permissões vindas exclusivamente do `AuthProvider`, sem segunda consulta concorrente a `/auth/me`. Leitura mantém identidade, perfis e situação; criação, edição de perfis, senha, status e exclusão respeitam capacidades exatas. Nenhuma conta real foi alterada. |
| `*` | Estado 404 autenticado e retorno | Nenhuma | Implementada e compilada. |

Cobertura verificável: 15 entradas funcionais e o estado 404 inventariados; 15 entradas reconstruídas; 15 conectadas aos contratos existentes. Ações que poderiam executar robôs, publicar pacotes, cancelar trabalho, alterar segredos ou comprometer a conta administrativa foram deliberadamente excluídas da execução, mas seus controles e contratos foram preservados.

## Estados, acessibilidade e responsividade

- Reflow dedicado em 390, 768 e 1440 px; base compartilhada também verificada em 320 px. Tabelas operacionais viram cartões rotulados no celular, sem perder ações essenciais.
- Tema claro, escuro e sistema; superfícies, formulários, tabelas, modais, Studio e estados vazios cobertos nos dois temas.
- Skip link, landmarks, títulos, labels programáticos, foco visível, `role=status`/`role=alert`, Escape no drawer, semântica de botões e preferência por movimento reduzido.
- Estados de sessão, módulos, envio, vazio, erro, sucesso, 404 e falhas parciais preservados. O servidor continua autoridade para autorização.
- O Dashboard ganhou um Centro de Comando responsivo com disponibilidade calculada, capacidade operacional e atalhos contextuais, usando exclusivamente dados e permissões já retornados pelo backend.
- Os 21 pontos com `select` usam `PremiumSelect`: combobox/listbox com portal, navegação por teclado, seleção marcada, reposicionamento no viewport e integração preservada com os handlers existentes. Checkboxes funcionais são apresentados como toggles animados. A auditoria de workflows falha se esses controles regredirem para aparência nativa não padronizada.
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
- `npm run test:live-ui`: 66 combinações (11 rotas × 3 larguras × 2 temas) contra backend real, verificando acesso direto, título, tema, campos/botões nomeados, erros visíveis, rede, console e overflow.
- `npm run test:workflow-ui`: 21 checkpoints reais e seguros, incluindo skeleton contextual com 49 blocos, controles de tema somente por ícones, ambiente do dispositivo, workspace de Robôs, resumo/filtros de Desenvolvimento, modal de agendamento, selects/toggles, perfil, permissões, Vault e credenciais de dispositivo, usuário, projeto, Kanban, drawer de detalhes, Studio desktop/mobile, arquivo, bibliotecas, checkin e navegação móvel.
- A reexecução autenticada de `test:workflow-ui` nesta passagem ficou bloqueada pela ausência de `SAVANNAZ_TEST_ADMIN_PASSWORD`; nenhuma credencial foi inferida ou persistida. A validação desta rodada usa os 71 cenários isolados, o catálogo e as evidências reais já registradas acima.
- `npm run test:performance`: medição laboratorial local do Dashboard em desktop/mobile; LCP de 1116/588 ms, CLS 0 e interação sintética de 13,6/11,2 ms. É proxy local sem throttling, não INP de campo nem percentil 75.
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
