# Changelog da evolução SAVANNAZ

## 07/10/2026

- Introduzida a identidade Horizon Circuit em temas claro/escuro e marcas vetoriais para Lion, Cheetah, Weaver, Rhino e Meerkat.
- Shell, login, favicon, contexto de produto, navegação, cabeçalhos, buscas, painéis, estados vazios, modais, feedback e catálogo de componentes migrados para contratos compartilhados.
- Automations reorganizado em visão geral, construção, publicados e bibliotecas, preservando `/development` e `/robots` como entradas compatíveis.
- Kanban ganhou respiro lateral, movimento por mouse/teclado, auditoria por `ProjectStageHistory` e atividade com comentários ricos/anexos seguros.
- Devices passou a distinguir falha de catálogo e de mutação, bloquear envio duplicado e manter erro recuperável visível.
- Pastas de robôs, bibliotecas e Vault ganharam árvores navegáveis, pesquisa contextual, ancestrais, destinos explícitos e área clicável integral.
- PageHeader, PanelHeader, SearchField, EmptyState e modal backdrop foram propagados às rotas operacionais.
- Lion ganhou bundle, frontend empacotado, scripts de ciclo de vida e instalador Expresso/Personalizado.
- Lion e Cheetah ganharam instaladores .NET 8/WPF self-contained com shell, campos, progresso e diálogos Horizon Circuit; os templates Inno ficaram apenas como compatibilidade transitória.
- Cheetah ganhou configuração tipada, runtime Python 3.12.3 embutido/verificado e geração sem token no workspace, argumentos ou binário.
- Manifestos de build agora registram origem, versão, licença e SHA-256; logs/saídas compartilhadas redigem segredos.
- O seletor de entrada do Studio foi migrado para o `PremiumSelect`, eliminando o último controle nativo divergente no fluxo autenticado.
- A auditoria de workflow passou a validar o diálogo SAVANNAZ de exclusão em vez de depender de confirmação nativa do navegador.

## Compatibilidade preservada

- Endpoints, permissões e modelos persistidos com nomes SAVANNAZ não foram renomeados.
- Rotas antigas continuam encaminhando aos módulos consolidados.
- O envelope público de erro do download do Runner permanece `{status, message}` e o sucesso continua `FileResponse`.
- Desinstalação preserva dados por padrão; assinatura e VM são gates de release, não atalhos no código.

## Limites conhecidos

- O payload offline Lion foi montado localmente com Python 3.12.3, PostgreSQL 17 e WinSW 2.12.0 verificado. Permanecem externos: aceite formal das licenças/payloads, certificado Authenticode e VMs limpas.
- Workflows e performance autenticados foram executados com conta sintética local, sem persistir ou expor a credencial nos artefatos.
- Leitor de tela, SmartScreen, Web Vitals de campo e dispositivos reais exigem ambiente externo.
