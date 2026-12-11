# Guia do operador — SAVANNAZ Lion

## Antes de instalar

Use Windows x64, uma conta com privilégios administrativos e pelo menos 2 GB livres além dos dados esperados. Com PostgreSQL local, instale antes o Microsoft Visual C++ Redistributable 2015-2022 x64 (`winget install Microsoft.VCRedist.2015+.x64`); sem ele, a instalação para em `Falha ao inicializar PostgreSQL local.` O bundle é offline e precisa conter Python, wheels, WinSW e PostgreSQL homologados; o instalador recusa um payload incompleto antes de alterar a máquina.

O executável é um host .NET 8/WPF self-contained com interface Horizon Circuit escura. Campos, progresso, validações e diálogos seguem o design system SAVANNAZ; o UAC é o único prompt nativo esperado.

Uma liberação de produção deve ter assinatura Authenticode confiável e hash conferido contra o manifesto de release. Artefatos locais marcados como `development-unsigned` servem apenas para homologação controlada.

## Instalação Expressa

Escolha **Expressa**, revise os valores e decida se quer informar ou gerar as senhas iniciais do superadministrador e do PostgreSQL local. O instalador:

- usa `C:\Program Files\Savannaz\Lion`;
- cria e gerencia um PostgreSQL local;
- prefere a porta `9000` para o Lion e `5432` para o PostgreSQL;
- seleciona automaticamente a primeira porta livre em `9000–9099` e `5432–5531` quando uma preferencial estiver ocupada;
- mostra os valores efetivos na conclusão e no PDF.

Se uma porta ficar ocupada entre a revisão e o preflight, o coordenador recalcula e tenta novamente no máximo três vezes. A troca automática acontece somente antes de qualquer mutação persistente.

## Instalação Personalizada

A experiência Personalizada permite definir destino, portas, PostgreSQL local ou externo e o superadministrador inicial. O destino deve ser absoluto, estar em volume local fixo, ter um ancestral gravável e conservar pelo menos 2 GB livres. Caminhos com espaços e caracteres em português são suportados.

Portas escolhidas manualmente nunca são alteradas pelo instalador. Em caso de conflito, corrija o valor ou encerre o processo que usa a porta. Para PostgreSQL externo, valide TLS, autenticação, criação/alteração de schema e espaço de rollback antes de instalar os serviços.

## Conclusão e resumo técnico

Uma instalação saudável produz dois registros sanitizados:

- manifesto protegido: `%ProgramData%\Savannaz\Lion\install\installation-summary.json`;
- PDF: `<diretório efetivo>\SAVANNAZ-Lion-Installation-Summary.pdf`.

O PDF contém versão, modo, diretório, URL, portas preferenciais e efetivas, banco, usuários criados, serviços, saúde, ambiente, duração, referência e hash SHA-256 do manifesto. Senhas, tokens, chaves, connection strings e arquivos de segredo não fazem parte do modelo, manifesto, PDF ou diagnóstico.

Guarde as credenciais iniciais exibidas na tela final em um local seguro. Com senha de superadministrador gerada pelo instalador, o primeiro acesso exige a troca da senha e a configuração do 2FA.

Na tela final, **Abrir SAVANNAZ Lion** aceita somente a URL local efetiva; **Abrir pasta** aceita somente o diretório efetivo; e **Abrir resumo** aceita somente um PDF existente dentro desse diretório.

Se o Lion e o banco estiverem saudáveis, mas o PDF falhar, a instalação não é revertida. O estado muda para **resumo pendente**, **Finalizar** permanece desabilitado e **Gerar resumo novamente** recria o documento a partir do manifesto protegido.

## Ciclo de vida e reparo

1. O preflight verifica arquitetura, elevação, disco e portas antes da mutação.
2. A configuração é gravada em `%ProgramData%\Savannaz\Lion\config` com ACL para SYSTEM e Administradores.
3. O PostgreSQL local, quando escolhido, inicia antes de `SavannazLion`.
4. A saúde é consultada por até 90 segundos; uma falha de serviço aciona rollback e preserva dados.
5. Reparos podem reutilizar portas ocupadas somente quando a instalação e os serviços SAVANNAZ gerenciados comprovarem sua propriedade.

Após instalar, confirme `/health/live`, `/health/ready`, login e versão da interface. Um F5 normal deve manter a versão publicada; não aceite procedimentos que dependam de limpar cache.

## Backup, upgrade e desinstalação

Faça backup antes de upgrade. Preserve configuração, repositório, anexos e banco, e mantenha o snapshot binário/configuracional até a nova versão passar readiness.

A opção padrão de desinstalação remove serviços e binários e preserva dados. Remover todo o diretório `%ProgramData%\Savannaz` exige escolha explícita e backup verificado. Consulte `SAVANNAZ_TROUBLESHOOTING.md` antes de apagar dados manualmente.
