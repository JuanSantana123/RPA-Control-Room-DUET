# Decisão de release SAVANNAZ

Data: 07/10/2026  
Decisão: **NOT READY para distribuição de produção**  
Qualificação interna: **candidato de fonte aprovado com limitações externas documentadas**

## Fundamento

A aplicação, o design system e os pipelines de empacotamento passaram nas verificações locais executáveis. O payload offline do Lion foi montado e verificado, e candidatos locais dos dois instaladores foram compilados. Ainda não podem receber aceite irrestrito: faltam aceite formal de licenças/payloads, Inno Setup 7 provisionado, certificado Authenticode e evidência de ciclo de vida em VMs limpas. Pacote não assinado não é release de produção.

## Critérios e evidências

| Critério | Estado | Evidência/ação |
|---|---|---|
| identidade Horizon Weave e cinco produtos | Aprovado | contrato de marca, assets e inspeção claro/escuro |
| componentes, rotas, responsividade e estados | Aprovado no ambiente simulado | catálogo 10/10; visual 71/71 reexecutado integralmente no estado final |
| lint, TypeScript e build | Aprovado | zero avisos; build com 2.195 módulos |
| contratos backend | Aprovado | 63 testes, 3 skips protegidos, 8 subtestes |
| workflow/performance autenticados | Bloqueado | fornecer conta sintética via `SAVANNAZ_TEST_ADMIN_PASSWORD` |
| migração PostgreSQL descartável atual | Bloqueado nesta passagem | provisionar banco dedicado e executar upgrade/downgrade/check |
| Lion offline | Aprovado localmente | Python 3.12.3, dependências, PostgreSQL 17 e WinSW 2.12.0 presentes com manifesto/hash; aceite formal permanece externo |
| compilador de release | Bloqueado | Inno Setup 7.1.0 está disponível oficialmente, mas instalação/licença não foi assumida |
| assinatura/SmartScreen | Bloqueado | provisionar certificado autorizado e pipeline de assinatura |
| ciclo de vida Windows | Bloqueado | executar `Invoke-SavannazInstallerMatrix.ps1` em snapshots limpos |
| acessibilidade assistiva e dispositivos reais | Bloqueado | homologação humana com leitor de tela, zoom e teclado virtual |

## Regressões

Não ficou regressão nova conhecida nas verificações executadas. Durante a qualificação, foram encontrados e corrigidos: colisão do pacote de testes com `packaging`, nove avisos de efeitos/ref do React e bloqueio de `npm ci` causado pelo Vite aberto. O servidor foi reiniciado e os checks afetados passaram.

## Riscos preexistentes ou externos

1. **Release engineering:** owner Plataforma — aceitar payloads offline e licenças, compilar com Inno 7 e publicar SBOM/hash.
2. **Segurança:** owner Segurança — assinar Lion/Cheetah, validar cadeia, revogação e logs sem segredo.
3. **QA Windows:** owner Qualidade — executar matriz fresh/dirty, repair, upgrade, rollback e uninstall em Windows 10/11.
4. **Banco:** owner DBA — validar PostgreSQL local/externo, TLS, migração, backup/restore e persistência.
5. **Acessibilidade:** owner UX/QA — executar leitor de tela e zoom 200% em hardware real.

## Identificação do candidato

- Fonte do candidato: branch `codex/savannaz-implementation`; o commit publicado deve ser o mesmo usado para repetir os hashes e a matriz em VM.
- Runtime Cheetah `python.exe`: `15b41a488c356c0e331facdea6c836a6cec021f12d5fde9844e7ca4a1aa0361a`.
- Candidato Lion `unsigned-dev`: `b03c8ea5cdac78046f4341e03f83b1e643e214d07273f55dfb2bdbb92705c3ad`.
- Candidato Cheetah `unsigned-dev`: `2576bb092fa6162a1e8fcd0f99ee7382d790d2492cc62a08cc7c18c4472e4f18`.
- Não existe hash de instalador de release: os executáveis locais são deliberadamente não assinados e não são publicáveis como produção.

A decisão muda para `ready-with-documented-limitations` somente depois que todos os gates de instalador e VM forem executados; assinatura ausente sempre mantém o estado `not-ready` para produção.
