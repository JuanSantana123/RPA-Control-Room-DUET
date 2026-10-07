# Diagnóstico dos instaladores SAVANNAZ

| Sintoma | Verificação segura | Ação |
|---|---|---|
| porta em uso | `Get-NetTCPConnection -LocalPort <porta>` em console administrativo | identifique o proprietário; escolha porta livre, não finalize processo desconhecido |
| Lion não fica ready | serviço, Event Viewer, `health.ps1` e conexão PostgreSQL | corrija causa; mantenha dados e snapshot; não aumente timeout para esconder falha |
| PostgreSQL externo falha | DNS, TLS, credencial sintética e permissão de schema | ajuste servidor/CA/permissão antes de instalar serviços |
| Cheetah não aparece | URL resolvível, HTTPS, relógio, serviço e firewall de saída | corrija conectividade e reinscreva somente após confirmar token |
| runtime inválido | versão, arquitetura e SHA-256 de `runtime\python\python.exe` | não execute; obtenha novo instalador aceito |
| provider de sessão falha | script de registro e Event Viewer, sem exportar credenciais | rode rollback do provider e mantenha o Runner indisponível |
| upgrade incompleto | versão de binários/config, serviços e readiness | execute rollback; não migre dados novamente sem verificar revisão |
| SmartScreen/assinatura | `Get-AuthenticodeSignature` e cadeia do certificado | não ignore em produção; use pacote oficial assinado |

## Coleta de evidência

Registre horário UTC, versão, SHA-256, sistema, etapa, código estruturado e request ID. Antes de compartilhar, remova senhas, tokens, cookies, URLs com credenciais, conteúdo do Vault, nomes pessoais e caminhos desnecessários. Nunca anexe `config.json` do Cheetah.

## Recuperação segura

Pare serviços, preserve um backup verificável, trabalhe sobre cópia e mantenha o artefato anterior até o aceite. A desinstalação não é procedimento de reparo de banco. Se rollback ou integridade falhar, interrompa a liberação e escale com o pacote redigido.
