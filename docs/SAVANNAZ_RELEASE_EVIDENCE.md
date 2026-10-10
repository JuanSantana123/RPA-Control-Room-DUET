# Evidência de qualificação SAVANNAZ

Data: 10/10/2026. Alvo: branch `codex/savannaz-implementation`, checkout isolado. Evidências transitórias ficam em `.e2e` e não são versionadas por poderem conter dados do ambiente.

## Fonte e frontend

| Verificação | Resultado | Evidência |
|---|---|---|
| instalação determinística | Aprovada | `npm ci`: 112 pacotes, 0 vulnerabilidades; foi necessário parar/reiniciar o Vite que mantinha um binding nativo aberto |
| dependências de produção | Aprovada | `npm audit --omit=dev`: 0 vulnerabilidades conhecidas |
| lint | Aprovada | `npm run lint`: 0 erros e 0 avisos após corrigir efeitos síncronos e ownership da ref do Studio |
| TypeScript/build | Aprovada | 2.197 módulos; chunks de Studio/Automations separados; maior chunk gzip observado: aplicação 107,57 kB |
| marca | Aprovada | cinco produtos, marca-mãe, símbolos únicos, Horizon Teal sem resíduos roxos, elevação neutra e seleção semântica |
| catálogo | Aprovada | 10 cenários em 320/390/768/1440, claro/escuro, sistema e movimento reduzido; 0 falhas |
| matriz visual | Aprovada | 71 cenários, 0 falhas, reexecutados integralmente após o refinamento de lint |
| inspeção visual manual | Aprovada na amostra | Dashboard 1440 escuro, Kanban 390 escuro/1440 claro, Bibliotecas 390 escuro e modal de agenda 768 claro revisados |
| páginas autenticadas | Aprovada | 66 combinações rota/viewport em claro e escuro; 0 overflow, erro visível, campo sem rótulo, botão sem nome, erro de console ou falha de requisição |
| workflow autenticado | Aprovada | 21 checkpoints reais e seguros; criação/edição/exclusão no Studio, check-in, modais, Kanban, Vault, perfis, usuários e navegação móvel; 0 falhas |
| performance local | Aprovada como proxy laboratorial | Dashboard: LCP 608 ms desktop/540 ms mobile, CLS 0 e interação sintética 9,7/10,1 ms; sem throttling, não equivale a INP de campo |

A inspeção confirmou hierarquia consistente, quatro métricas sem lacuna, respiro do Kanban, adaptação mobile, modal com backdrop integral/rodapé alcançável e árvore contextual em tema escuro. Não substitui leitor de tela nem homologação com dados reais.

Na revalidação de 08/10, lint, build, catálogo e matriz visual foram executados novamente. Workflow e performance autenticados permanecem como evidência histórica de 07/10; a nova tentativa foi bloqueada corretamente pela ausência de `SAVANNAZ_TEST_ADMIN_PASSWORD`, sem criação ou exposição de credenciais para contornar o gate.

## Backend e contratos

- `python -m compileall -q .`: aprovado.
- `.venv\Scripts\python.exe -m pytest -q`: 97 testes aprovados, 3 integrações protegidas omitidas e 8 subtestes aprovados.
- Contratos de packaging cobrem manifesto/hash, redação aninhada, bundle Lion, frontend empacotado, Lion, Cheetah, URL/TLS, runtime, token fora do script e envelope do endpoint.
- Migração PostgreSQL descartável não foi reexecutada nesta passagem; evidência anterior da revisão `a2d7c9e41b06` permanece histórica, não atual.

## Instaladores

| Evidência | Lion | Cheetah |
|---|---|---|
| host e arte nativa | WPF Horizon Circuit com marcas oficiais SAVANNAZ/Lion | WPF Horizon Circuit com marcas oficiais SAVANNAZ/Cheetah |
| contraste e interação | Rótulos e estados do botão primário AA verificados | Compartilha o mesmo contrato visual e interativo verificado |
| candidato local | `SAVANNAZ-Lion-Setup-1.0.0-win-x64.exe` | `SAVANNAZ-Cheetah-Setup-1.0.0-win-x64.exe` |
| publicação nativa | Aprovada: .NET 8, self-contained, single-file | Aprovada: .NET 8, self-contained, single-file |
| runtime no destino | bundle offline completo; imports críticos executados | Python 3.12.3 AMD64 executado e SHA-256 validado |
| segredo fora do builder/CLI | senha solicitada no destino e entregue ao worker por `stdin` | token solicitado no destino; não entra no workspace de build, argumentos ou binário |
| assinatura | Bloqueada | Bloqueada |
| VM limpa/ciclo de vida | Bloqueada | Bloqueada |

Os executáveis nativos são candidatos funcionais locais, `NotSigned`, e não são release. Lion: 262.730.545 bytes, SHA-256 `03243cb8f5df5d0d519daf922a5acc6280119e7306fa7c0f6bfd7585440c1a7d`. Cheetah: 202.232.508 bytes, SHA-256 `5c60e66e767fe463baa51883e8603370fc7ac4d7cffa69e599f80ce6554f2d13`. A matriz dry-run confirmou PE, produto, versão, hash e estado de assinatura; nenhuma instalação ou mutação de serviços foi disparada nesta estação. O fluxo Expressa foi revalidado para preservar PostgreSQL local gerenciado, fornecer ao worker o contrato completo de segredos opcionais e impedir que o rótulo visual seja interpretado como modo externo; streams, worker extraído e scripts do bundle também foram qualificados em UTF-8 para Windows PowerShell 5.1. O bootstrap local do PostgreSQL também foi reproduzido com segredo sintético: `initdb` concluiu com código 0 e o cluster de teste foi removido. O WinSW 2.12 executou o comando `test` com a configuração de logging empacotada e retornou código 0; o builder agora rejeita políticas temporais sem `pattern` antes da publicação. O fluxo de reparo reconhece somente portas vinculadas aos serviços SAVANNAZ da mesma instalação, prepara esses serviços antes da atualização, preserva o cluster existente e mantém a credencial local quando nenhuma substituição é solicitada. O contrato automatizado verifica a concessão temporária ao SID atual e a revogação no bloco `finally`.

## Limites manuais não executados

- leitor de tela, zoom 200%, teclado virtual e dispositivos físicos;
- Chrome/Edge/Firefox em matriz suportada e Web Vitals de campo p75;
- publicação/execução/cancelamento de robôs e alteração de segredos reais;
- PostgreSQL externo com TLS e permissões representativas;
- reinício, reparo, upgrade, falha injetada, rollback e desinstalação em VM limpa;
- assinatura Authenticode, cadeia de confiança e reputação SmartScreen.

Nenhum desses itens é marcado como aprovado por inferência.
