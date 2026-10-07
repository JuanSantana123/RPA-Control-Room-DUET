# Matriz de qualificação dos instaladores SAVANNAZ

Esta matriz separa contrato de fonte, compilação, execução local e ciclo de vida em VM. Um item só recebe `aprovado` quando a evidência correspondente existe; `bloqueado` e `não executado` nunca são promovidos a sucesso.

## Pré-condições

- Windows 10 22H2 e Windows 11 24H2 x64 limpos, cada caso iniciado de snapshot conhecido.
- Artefatos Lion e Cheetah com SHA-256 registrado e assinatura Authenticode válida para uma liberação de produção.
- Apenas dados e credenciais sintéticos.
- Driver de VM autorizado em `SAVANNAZ_VM_CASE_DRIVER`; a matriz se recusa a executar mutações sem `VmSnapshotId`.
- Logs coletados depois de uma busca por token, senha, caminhos de build e exceções brutas.

## Casos obrigatórios

| Caso | Lion | Cheetah | Critério de aprovação | Estado nesta estação |
|---|---|---|---|---|
| Instalação interativa limpa | Expresso e personalizado | Inscrição | serviços prontos, UI/Runner saudável | Bloqueado: sem VM limpa |
| Instalação silenciosa suportada | parâmetros documentados | configuração protegida | sem prompt e sem segredo em processo/log | Bloqueado: sem VM limpa |
| Porta ocupada | HTTP e PostgreSQL | porta do Runner | falha antes de mutação e alternativa segura | Bloqueado: sem VM limpa |
| Sem internet | banco local | runtime embutido | instalação completa usando apenas bundle | Payloads locais completos; ciclo instalado bloqueado sem VM limpa |
| Caminho não ASCII | app/dados | app/robôs | instalação, restart e atualização funcionam | Bloqueado: sem VM limpa |
| Usuário padrão | recusa orientada | recusa orientada | elevação explícita, sem instalação parcial | Bloqueado: sem VM limpa |
| Banco externo | TLS, auth e schema | n/a | falha antecipada ou migração concluída | Bloqueado: sem PostgreSQL de teste |
| Reinício | API, banco e UI | serviço e inscrição | inicialização automática e readiness | Bloqueado: sem VM limpa |
| Reparo | binários/configuração | serviço/runtime | dados e identidade preservados | Bloqueado: sem VM limpa |
| Upgrade | migração e snapshot | troca atômica | versão converge sem perda de dados | Bloqueado: sem versão anterior assinada |
| Falha injetada/rollback | migração/serviço | registro/serviço | anterior restaurada, dados intactos | Bloqueado: sem VM limpa |
| Desinstalação | preserva dados por padrão | preserva robôs/logs | serviço removido, dados conforme escolha | Bloqueado: sem VM limpa |
| Assinatura/SmartScreen | Lion | Cheetah | cadeia confiável e reputação observada | Bloqueado: certificado não provisionado |

## Uso seguro

O modo padrão é somente inventário e produz resultados `not-run`:

```powershell
.\packaging\windows\tests\Invoke-SavannazInstallerMatrix.ps1 `
  -LionInstaller .\dist\SAVANNAZ-Lion.exe `
  -CheetahInstaller .\dist\SAVANNAZ-Cheetah.exe `
  -OutputDirectory .\.e2e\installer-matrix
```

O modo `-Execute` deve ser chamado exclusivamente pelo orquestrador da VM com um snapshot identificável. A saída é `savannaz-installer-matrix.json`; logs externos devem ser redigidos antes do arquivamento.

## Evidência local disponível

- Testes unitários dos manifestos, hashes, redação, bundle, configuração e envelopes de API.
- Parser do Windows PowerShell 5.1 para scripts de ciclo de vida.
- Compilação real de candidatos `unsigned-dev` dos dois templates com Inno Setup 6.7.1 instalado localmente.
- Bundle Lion offline completo com Python 3.12.3, dependências da API, PostgreSQL 17 e WinSW 2.12.0; manifesto e hashes conferidos localmente.
- Execução isolada do bootstrap Cheetah confirmando Python 3.12.3, AMD64 e SHA-256 esperado.
- Candidato Cheetah solicita o token no destino, em campo mascarado; a busca binária confirmou ausência do valor sintético usado pelo builder.

Essas evidências não substituem a matriz em VM e não autorizam distribuição de produção sem Inno Setup 7, aceite formal dos payloads/licenças e assinatura.
