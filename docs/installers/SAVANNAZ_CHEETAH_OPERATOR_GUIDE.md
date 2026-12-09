# Guia do operador — SAVANNAZ Cheetah

## Pré-requisitos

Windows x64, privilégio administrativo e acesso ao endpoint do Lion. Fora de loopback/rede privada, o Control Room deve usar HTTPS. Uma liberação oficial exige hash publicado e assinatura Authenticode confiável.

O Cheetah leva Python 3.12.3 embutido; não instale Python global nem altere PATH. O bootstrap confirma versão, AMD64 e SHA-256 antes de registrar o serviço.

O executável é um host .NET 8/WPF self-contained. A janela Horizon Circuit, seus campos, mensagens e diálogos são próprios; UAC é o único prompt nativo esperado. Navegação, foco e ações principais permanecem acessíveis sem depender de mouse.

## Instalação e inscrição

No Lion, abra **Dispositivos** e selecione **Preparar novo dispositivo**. Abra o instalador baixado no Windows de destino antes que o convite expire. O convite de uso único informa ao instalador a identidade do dispositivo e o endereço do Control Room. O assistente escolhe uma porta local livre.

O Lion entrega o token operacional ao Cheetah durante a inscrição. O serviço o armazena no `config.json` protegido por ACL. Transfira o instalador por canal autorizado e mantenha o arquivo de configuração protegido.

O assistente instala Runner, serviço, broker, provider de credenciais, SDK e runtime; protege a configuração; registra/atualiza `SAVANNAZAgentService`; inicia e aguarda a conexão. Confirme no Lion a identidade, ambiente, heartbeat, disponibilidade e versão antes de habilitar trabalho.

## Operação

- “Reparar Cheetah” repõe binários sem trocar identidade.
- “Reinscrever Runner” só deve ser usado após rotação/revogação controlada do token.
- Diagnósticos não devem conter token, credencial Windows, segredo do Vault ou caminho interno sensível.
- Manutenção impede novas reservas, mas não deve ser usada para encerrar trabalho já em execução.

## Upgrade e remoção

Pare/atualize/inicie o serviço de forma atômica e preserve `robots`, logs e diagnóstico. A desinstalação remove serviço e provider, mas dados operacionais permanecem por padrão. Revogue o Runner no Lion se a máquina sair de operação.
