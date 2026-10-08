# Evidência de qualificação SAVANNAZ

Data: 07/10/2026. Alvo: branch `codex/savannaz-implementation`, checkout isolado. Evidências transitórias ficam em `.e2e` e não são versionadas por poderem conter dados do ambiente.

## Fonte e frontend

| Verificação | Resultado | Evidência |
|---|---|---|
| instalação determinística | Aprovada | `npm ci`: 112 pacotes, 0 vulnerabilidades; foi necessário parar/reiniciar o Vite que mantinha um binding nativo aberto |
| dependências de produção | Aprovada | `npm audit --omit=dev`: 0 vulnerabilidades conhecidas |
| lint | Aprovada | `npm run lint`: 0 erros e 0 avisos após corrigir efeitos síncronos e ownership da ref do Studio |
| TypeScript/build | Aprovada | 2.195 módulos; chunks de Studio/Automations separados; maior chunk gzip observado: RobotStudio 107,27 kB |
| marca | Aprovada | cinco produtos, marca-mãe, símbolos únicos, Horizon Teal sem resíduos roxos, elevação neutra e seleção semântica |
| catálogo | Aprovada | 10 cenários em 320/390/768/1440, claro/escuro, sistema e movimento reduzido; 0 falhas |
| matriz visual | Aprovada | 71 cenários, 0 falhas, reexecutados integralmente após o refinamento de lint |
| inspeção visual manual | Aprovada na amostra | Dashboard 1440 escuro, Kanban 390 escuro/1440 claro, Bibliotecas 390 escuro e modal de agenda 768 claro revisados |
| workflow/performance autenticados | Bloqueada | `SAVANNAZ_TEST_ADMIN_PASSWORD` ausente; nenhuma credencial foi inferida |

A inspeção confirmou hierarquia consistente, quatro métricas sem lacuna, respiro do Kanban, adaptação mobile, modal com backdrop integral/rodapé alcançável e árvore contextual em tema escuro. Não substitui leitor de tela nem homologação com dados reais.

## Backend e contratos

- `python -m compileall -q .`: aprovado.
- `pytest -q`: 63 testes aprovados, 3 integrações PostgreSQL omitidas por proteção e 8 subtestes aprovados.
- Contratos de packaging cobrem manifesto/hash, redação aninhada, bundle Lion, frontend empacotado, Lion, Cheetah, URL/TLS, runtime, token fora do script e envelope do endpoint.
- Migração PostgreSQL descartável não foi reexecutada nesta passagem; evidência anterior da revisão `a2d7c9e41b06` permanece histórica, não atual.

## Instaladores

| Evidência | Lion | Cheetah |
|---|---|---|
| template e arte nativa | Aprovados | Aprovados |
| candidato local | `SAVANNAZ-Lion-1.0.0-x64-unsigned-dev.exe`, compilado | `SAVANNAZ-Cheetah-QA-Local-unsigned-dev-9ba7742a.exe`, compilado |
| build de release | Bloqueado: exige Inno Setup 7, aceite formal e assinatura | Bloqueado: exige Inno Setup 7 e assinatura |
| runtime no destino | bundle offline completo; imports críticos executados | Python 3.12.3 AMD64 executado e SHA-256 validado |
| segredo fora de `.iss`/CLI | senha solicitada no destino e persistida com ACL | token solicitado no destino; não entra no workspace de build nem no binário |
| assinatura | Bloqueada | Bloqueada |
| VM limpa/ciclo de vida | Bloqueada | Bloqueada |

Os executáveis compilados com Inno 6 são candidatos funcionais de desenvolvimento, `NotSigned`, e não são release. Lion: 54.055.953 bytes, SHA-256 `b03c8ea5cdac78046f4341e03f83b1e643e214d07273f55dfb2bdbb92705c3ad`. Cheetah: 25.668.042 bytes, SHA-256 `2576bb092fa6162a1e8fcd0f99ee7382d790d2492cc62a08cc7c18c4472e4f18`. Nenhuma instalação ou mutação de serviços foi disparada nesta estação.

## Limites manuais não executados

- leitor de tela, zoom 200%, teclado virtual e dispositivos físicos;
- Chrome/Edge/Firefox em matriz suportada e Web Vitals de campo p75;
- publicação/execução/cancelamento de robôs e alteração de segredos reais;
- PostgreSQL externo com TLS e permissões representativas;
- reinício, reparo, upgrade, falha injetada, rollback e desinstalação em VM limpa;
- assinatura Authenticode, cadeia de confiança e reputação SmartScreen.

Nenhum desses itens é marcado como aprovado por inferência.
