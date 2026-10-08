# Guia do operador — SAVANNAZ Lion

## Antes de instalar

Use Windows x64 com privilégios administrativos, 2 GB livres além dos dados esperados e portas liberadas. Uma liberação oficial deve possuir assinatura Authenticode válida e hash conferido contra o manifesto. O bundle offline precisa conter Python, wheels, WinSW e PostgreSQL aceitos; o instalador recusa release incompleta.

O executável é um host .NET 8/WPF self-contained com interface Horizon Circuit escura. Campos, progresso, validações e diálogos usam o design system SAVANNAZ; UAC é o único prompt nativo esperado. O rodapé permanece fixo enquanto apenas o conteúdo central rola.

## Modos

- **Expressa:** porta HTTP 9000, PostgreSQL local gerenciado e diretórios padrão em Program Files/ProgramData.
- **Personalizada:** porta HTTP, banco local ou PostgreSQL externo, diretórios e conta de serviço. Credenciais de banco não aparecem no resumo nem na linha de comando.

Para banco externo, valide TLS, autenticação, criação/alteração de schema e espaço de rollback antes de instalar serviços. Não use conta de superusuário na operação diária.

## Ciclo de vida

1. O preflight verifica x64, elevação, disco e portas antes da mutação.
2. A configuração é escrita em `%ProgramData%\Savannaz\Lion\config` com ACL para SYSTEM/Administradores.
3. PostgreSQL local, quando escolhido, inicia antes de `SavannazLion`.
4. A saúde é consultada por até 90 segundos; falha aciona limpeza/rollback e preserva dados.

Após instalação, abra o atalho e confirme `/health/live`, `/health/ready`, login e versão da UI. Um F5 normal deve manter a mesma versão; não aceite procedimentos que dependam de limpar cache.

## Backup, upgrade e recuperação

Execute backup antes de upgrade. Preserve configuração, repositório, anexos e banco. O upgrade deve manter snapshot binário/configuracional até a nova versão passar readiness. Em falha, pare o serviço, restaure snapshot e valide o banco antes de liberar usuários.

## Desinstalação

O padrão remove serviços/binários e preserva dados. Remoção de `%ProgramData%\Savannaz\Lion` exige escolha explícita e backup verificado. Consulte `SAVANNAZ_TROUBLESHOOTING.md` antes de apagar dados manualmente.
