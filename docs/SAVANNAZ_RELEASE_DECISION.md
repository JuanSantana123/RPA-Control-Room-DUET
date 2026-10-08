# Decisão de release SAVANNAZ

Data: 07/10/2026  
Decisão: **NOT READY para distribuição de produção**  
Qualificação interna: **candidato de fonte aprovado com limitações externas documentadas**

## Fundamento

A aplicação, o design system e os pipelines de empacotamento passaram nas verificações locais executáveis. O payload offline do Lion foi montado e verificado, e os dois instaladores nativos self-contained foram publicados. Ainda não podem receber aceite irrestrito: faltam aceite formal de licenças/payloads, certificado Authenticode e evidência de ciclo de vida em VMs limpas. Pacote não assinado não é release de produção.

## Critérios e evidências

| Critério | Estado | Evidência/ação |
|---|---|---|
| identidade Horizon Circuit e cinco produtos | Aprovado | contrato de marca, assets e inspeção claro/escuro |
| componentes, rotas, responsividade e estados | Aprovado no ambiente simulado | catálogo 10/10; visual 71/71 reexecutado integralmente no estado final |
| lint, TypeScript e build | Aprovado | zero avisos; build com 2.197 módulos |
| contratos backend e packaging | Aprovado | 91 testes, 3 skips protegidos, 8 subtestes |
| páginas e workflow autenticados | Aprovado no ambiente sintético dedicado | 66 combinações rota/viewport e 21 checkpoints de fluxo, sem falhas |
| performance local | Aprovada como proxy | LCP 608/540 ms, CLS 0, interação sintética 9,7/10,1 ms em desktop/mobile |
| migração PostgreSQL descartável atual | Bloqueado nesta passagem | provisionar banco dedicado e executar upgrade/downgrade/check |
| Lion offline | Aprovado localmente | Python 3.12.3, dependências, PostgreSQL 17 e WinSW 2.12.0 presentes com manifesto/hash; aceite formal permanece externo |
| publicação nativa | Aprovada localmente | .NET 8 WPF, `win-x64`, self-contained e single-file para Lion/Cheetah |
| assinatura/SmartScreen | Bloqueado | provisionar certificado autorizado e pipeline de assinatura |
| ciclo de vida Windows | Bloqueado | executar `Invoke-SavannazInstallerMatrix.ps1` em snapshots limpos |
| acessibilidade assistiva e dispositivos reais | Bloqueado | homologação humana com leitor de tela, zoom e teclado virtual |

## Regressões

Não ficou regressão nova conhecida nas verificações executadas. Durante a qualificação, foram encontrados e corrigidos: colisão do pacote de testes com `packaging`, nove avisos de efeitos/ref do React, bloqueio de `npm ci` causado pelo Vite aberto, automação de exclusão ainda baseada em confirmação nativa e o último `select` visual nativo do Studio. O servidor foi reiniciado e os checks afetados passaram.

## Riscos preexistentes ou externos

1. **Release engineering:** owner Plataforma — aceitar payloads offline e licenças, publicar SBOM/hash e promover o mesmo commit validado.
2. **Segurança:** owner Segurança — assinar Lion/Cheetah, validar cadeia, revogação e logs sem segredo.
3. **QA Windows:** owner Qualidade — executar matriz fresh/dirty, repair, upgrade, rollback e uninstall em Windows 10/11.
4. **Banco:** owner DBA — validar PostgreSQL local/externo, TLS, migração, backup/restore e persistência.
5. **Acessibilidade:** owner UX/QA — executar leitor de tela e zoom 200% em hardware real.

## Identificação do candidato

- Fonte do candidato: branch `codex/savannaz-implementation`; o commit publicado deve ser o mesmo usado para repetir os hashes e a matriz em VM.
- Runtime Cheetah `python.exe`: `15b41a488c356c0e331facdea6c836a6cec021f12d5fde9844e7ca4a1aa0361a`.
- Candidato Lion nativo: `a3c48725b78a46572b8e824dc2eb1ed9a0214f46306bc0d25719b2b2099a3d9c`.
- Candidato Cheetah nativo: `35265b8426795f4e07def56fbd835007b6aafb822b01910ee2e8971241953663`.
- Não existe hash de instalador de release: os executáveis locais são deliberadamente não assinados e não são publicáveis como produção.

A decisão muda para `ready-with-documented-limitations` somente depois que todos os gates de instalador e VM forem executados; assinatura ausente sempre mantém o estado `not-ready` para produção.
