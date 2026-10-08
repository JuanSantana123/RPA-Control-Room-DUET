# Matriz de qualificação dos instaladores SAVANNAZ

Esta matriz separa contrato de fonte, publicação nativa, inspeção local e ciclo de vida em VM. Um item só recebe `aprovado` quando sua evidência existe; `bloqueado` e `não executado` nunca são promovidos a sucesso.

## Arquitetura qualificada

- Lion e Cheetah usam hosts .NET 8/WPF `win-x64`, self-contained e single-file.
- A experiência visível é Horizon Circuit escura, sem `MessageBox`, chrome ou assistente padrão do Windows.
- O shell compartilhado mantém rodapé acessível, rolagem interna, foco de teclado, nomes acessíveis e movimento reduzido.
- Lion oferece instalação Expressa ou Personalizada, portas e PostgreSQL local/externo.
- Cheetah solicita URL, identidade, porta, runtime e token em campo protegido.
- Segredos seguem por `stdin`; não entram no comando, no workspace do builder nem no executável gerado. O token operacional do Cheetah é persistido somente no `config.json` final protegido por ACL, pois o serviço precisa dele para se autenticar.
- Templates Inno permanecem apenas como caminho transitório de compatibilidade e não definem a interface nativa.

## Pré-condições da matriz destrutiva

- Windows 10 22H2 e Windows 11 24H2 x64 limpos, com cada caso iniciado de snapshot conhecido.
- Artefatos Lion e Cheetah com SHA-256 registrado e assinatura Authenticode confiável para produção.
- Somente dados e credenciais sintéticos.
- Driver autorizado em `SAVANNAZ_VM_CASE_DRIVER`; a matriz recusa mutações sem `VmSnapshotId`.
- Logs inspecionados por token, senha, caminho de build e exceção bruta antes de arquivamento.

## Casos obrigatórios

| Caso | Lion | Cheetah | Critério de aprovação | Estado nesta estação |
|---|---|---|---|---|
| instalação limpa | Expressa e Personalizada | inscrição | serviços prontos, UI/Runner saudável | Bloqueado: sem VM limpa |
| máquina com versão existente | detecção/upgrade | detecção/reparo | nenhuma sobreposição silenciosa | Bloqueado: sem VM limpa |
| instalação silenciosa suportada | configuração protegida | configuração protegida | sem prompt e sem segredo em processo/log | Bloqueado: sem VM limpa |
| porta ocupada | HTTP e PostgreSQL | porta local | falha antes de mutação e alternativa segura | Validado no contrato; VM bloqueada |
| sem internet | banco local | runtime embutido | instalação completa usando apenas payload | Payloads completos; instalação bloqueada sem VM |
| caminho não ASCII | app/dados | app/robôs | instalação, restart e atualização funcionam | Bloqueado: sem VM limpa |
| usuário padrão/elevação | recusa orientada | recusa orientada | UAC explícito e nenhuma instalação parcial | Manifestos validados; VM bloqueada |
| banco externo | TLS, autenticação, schema | n/a | falha antecipada ou migração concluída | Bloqueado: sem PostgreSQL externo de teste |
| reinício | API, banco e UI | serviço e inscrição | inicialização automática e readiness | Bloqueado: sem VM limpa |
| reparo | binários/configuração | serviço/runtime | dados e identidade preservados | Bloqueado: sem VM limpa |
| upgrade | migração e snapshot | troca atômica | versão converge sem perda de dados | Bloqueado: sem versão anterior assinada |
| falha injetada/rollback | migração/serviço | provider/serviço | componentes novos revertidos; dados preservados | Contrato validado; VM bloqueada |
| desinstalação | preserva dados | preserva robôs/logs | serviço removido e dados conforme escolha | Bloqueado: sem VM limpa |
| assinatura/SmartScreen | Lion | Cheetah | cadeia confiável e reputação observada | Bloqueado: certificado não provisionado |

## Uso seguro

O modo padrão apenas inventaria os executáveis e produz resultados `not-run`:

```powershell
.\packaging\windows\tests\Invoke-SavannazInstallerMatrix.ps1 `
  -LionInstaller .\dist\SAVANNAZ-Lion-Setup-1.0.0-win-x64.exe `
  -CheetahInstaller .\dist\SAVANNAZ-Cheetah-Setup-1.0.0-win-x64.exe `
  -OutputDirectory .\.e2e\installer-matrix
```

O relatório schema 2 valida cabeçalho PE, nome de produto, versão, tamanho, SHA-256, assinatura e tipo `native-self-contained-win-x64`. `-Execute` é exclusivo do orquestrador de VM com snapshot identificável.

## Evidência local de 08/10/2026

- 39 testes .NET aprovados: 14 Core, 10 UI, 6 Lion e 9 Cheetah.
- 25 contratos Python de packaging aprovados.
- Parser PowerShell: zero erros nos workers nativos e scripts de ciclo de vida.
- Build frontend: 2.197 módulos, concluído.
- Shell WPF renderizado em 1.000 × 700 e inspecionado manualmente; marcas oficiais SAVANNAZ/Lion, campos, escolhas, ações e rodapé permanecem legíveis e visíveis.
- Lion nativo: 260.349.610 bytes, SHA-256 `964e1cd496fa00915549ace08cd36f3c6985fb1f3781ffc3cff50083f2f4b817`, `NotSigned`.
- Cheetah nativo: 202.231.484 bytes, SHA-256 `26bcb54cd2c9f07c0b3cb5df693982d443518cd8c432b85e5de3a64a25d2c446`, `NotSigned`.
- Matriz local dry-run gerada sem executar serviços nem alterar a estação.

Essas evidências aprovam código, publicação e composição local; não substituem a matriz em VM nem autorizam distribuição de produção sem assinatura.
