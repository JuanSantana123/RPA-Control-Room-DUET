# Matriz de qualificação dos instaladores SAVANNAZ

Esta matriz separa contrato de fonte, publicação nativa, inspeção local e ciclo de vida em VM. Um item só recebe `aprovado` quando sua evidência existe; `bloqueado` e `não executado` nunca são promovidos a sucesso.

## Arquitetura qualificada

- Lion e Cheetah usam hosts .NET 8/WPF `win-x64`, self-contained e single-file.
- A experiência visível é Horizon Circuit escura, sem `MessageBox`, chrome ou assistente padrão do Windows.
- O shell compartilhado mantém rodapé acessível, rolagem interna, foco de teclado, nomes acessíveis e movimento reduzido.
- Lion oferece instalação Expressa sem preenchimento e Personalizada com destino, portas e PostgreSQL local/externo.
- A Expressa prefere Lion `9000` e PostgreSQL `5432`, procura alternativas determinísticas em `9000–9099` e `5432–5531` e limita conflitos tardios a três tentativas.
- A Personalizada valida volume local fixo, escrita e 2 GB livres; portas escolhidas pelo operador nunca são trocadas automaticamente.
- Conclusão exige manifesto protegido e `SAVANNAZ-Lion-Installation-Summary.pdf` válido. Uma falha isolada de relatório entra em recuperação sem reverter serviços saudáveis.
- Cheetah usa o convite de uso único do Lion para descobrir o endereço e a identidade do dispositivo, seleciona uma porta local livre e usa o runtime embarcado.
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
| porta ocupada | HTTP e PostgreSQL | porta local | Expressa informa alternativa antes de mutação; Personalizada preserva escolha | Validado no contrato; VM bloqueada |
| destino personalizado | caminho local com espaços e acentos | n/a | volume fixo, escrita e capacidade validados | Validado em unidade; VM bloqueada |
| resumo de instalação | manifesto + PDF no destino efetivo | n/a | PDF reabre, não contém segredos e Finish só habilita após validação | Validado sinteticamente; VM bloqueada |
| falha do PDF | serviços saudáveis | n/a | estado pendente, sem rollback, retentativa pelo manifesto | Validado em unidade; VM bloqueada |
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

## Evidência local de 10/10/2026

- 91 testes .NET aprovados: 14 Core, 20 UI, 48 Lion e 9 Cheetah.
- 33 contratos Python de packaging aprovados.
- Parser PowerShell: zero erros nos workers nativos e scripts de ciclo de vida.
- Build frontend: 2.197 módulos, concluído.
- Shell WPF renderizado em 1.000 × 700 e inspecionado manualmente; marcas oficiais SAVANNAZ/Lion, campos, escolhas, ações e rodapé permanecem legíveis e visíveis.
- Lion nativo: 262.730.545 bytes, SHA-256 `03243cb8f5df5d0d519daf922a5acc6280119e7306fa7c0f6bfd7585440c1a7d`, `NotSigned`, versão de arquivo `1.0.0.0`.
- Regressão Expressa coberta: o plano força PostgreSQL local gerenciado (`local`, loopback e TLS externo desabilitado), mesmo quando o rótulo amigável é capturado pela interface. Worker, streams e scripts PowerShell preservam UTF-8 no Windows PowerShell 5.1.
- O plano Expressa inclui o marcador secreto vazio `databasePassword`; o worker recebe um contrato completo e a senha aleatória continua sendo gerada somente no estágio protegido de configuração do banco.
- WinSW 2.12: comando `test` aprovado com a política `roll-by-size`; configurações temporais sem `pattern` são bloqueadas pelo builder.
- Cheetah nativo: 202.232.508 bytes, SHA-256 `5c60e66e767fe463baa51883e8603370fc7ac4d7cffa69e599f80ce6554f2d13`, `NotSigned`.
- PDF sintético: uma página, 83.961 bytes, SHA-256 `c1634055f6c926fe5de6767337b0384843abe475a3369dfa832c8674ae39ce80`; reaberto, texto extraído, valores secretos sintéticos ausentes e todas as páginas inspecionadas visualmente.
- Matriz local dry-run: artefatos PE/produto/versão/hash/assinatura reconhecidos e 17 casos registrados como `not-run`, sem executar serviços nem alterar a estação.

Essas evidências aprovam código, publicação e composição local; não substituem a matriz em VM nem autorizam distribuição de produção sem assinatura.
