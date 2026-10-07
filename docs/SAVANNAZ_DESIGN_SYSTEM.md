# SAVANNAZ — sistema de interface

## Fundamentos

O sistema usa Inter/Segoe UI por disponibilidade local, escala de 12 a 30 px, espaçamento em múltiplos de 4 px, raios de 6/10/14/20 px e controles de 34/40/46 px. `tokens.css` é a única origem para superfícies, texto, bordas, ação, estado, foco, elevação, densidade e movimento.

Temas claro e escuro preservam hierarquia, não apenas invertem cores. `data-theme="dark"` resolve o escuro; a preferência “sistema” acompanha `prefers-color-scheme`. `prefers-reduced-motion` zera as transições sem remover feedback de estado.

## Contratos dos componentes

- `Button` e `IconButton`: ação real, `type` explícito, busy sem deslocamento, foco visível e nome acessível.
- `SearchField`: toda busca de catálogo ou grid; ícone, limpeza, altura e label padronizados.
- `TextField`/`TextAreaField`: label persistente, ajuda/erro associados e rascunho preservado em falha recuperável.
- `PremiumSelect`: combobox/listbox com portal e teclado; não usar select visual paralelo.
- `PageHeader`: identidade da rota, descrição e ação principal. Estado “ao vivo” pertence ao conteúdo operacional.
- `PanelHeader`: título interno de 16 px, descrição de 12 px, ícone opcional e slot de ações/status.
- `EmptyState fill`: estados de seleção dentro de painéis altos; centraliza o conjunto completo nos dois eixos.
- `FeedbackBanner`: erro persistente, ação de recuperação e descarte explícito; polling bem-sucedido não apaga falha de mutação.
- Modais: portal em `document.body`, `ui-modal-backdrop`, `ui-modal-surface`, foco contido/devolvido, Escape e conteúdo externo `inert`.
- Árvores: `tree/treeitem/group`, expansão e seleção independentes, linha primária ocupando toda a área clicável e setas do teclado.

## Composições operacionais

Tabelas mantêm informação essencial e rolagem interna; mobile pode usar cartões rotulados. Kanban mantém respiro nas extremidades, rolagem horizontal deliberada e movimento acessível por menu/teclado. Comentários e mudanças de etapa formam uma linha do tempo única; HTML é sanitizado e anexos são autenticados e escopados.

## Estado e dados

Estado local de interação permanece no componente; servidor usa hooks/serviços. Carregamento inicial, atualização, vazio, erro inicial e erro com dados anteriores são estados diferentes. Mutações não são repetidas automaticamente; aceite, início e conclusão de uma automação nunca são fundidos.

## Acessibilidade e responsividade

Objetivo: WCAG 2.2 AA. HTML nativo é preferido; ARIA só acompanha comportamento real. O mínimo de reflow é 320 px, com matriz principal em 390, 768 e 1440 px, claro/escuro, baixa altura e movimento reduzido. Alvos não devem ter áreas visuais mortas; truncamento precisa manter acesso ao conteúdo.

## Verificação necessária

Mudanças compartilhadas executam `npm run lint`, `npm run build`, `npm run test:components` e `npm run test:visual`. A automação mede estrutura, geometria e regressões, mas leitor de tela, zoom e dispositivos reais continuam gates manuais.
