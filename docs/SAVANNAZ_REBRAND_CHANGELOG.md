# Changelog da evolução SAVANNAZ

## 07/10/2026

- Introduzida a identidade Horizon Weave em temas claro/escuro e marcas vetoriais para Lion, Cheetah, Weaver, Rhino e Meerkat.
- Shell, login, favicon, contexto de produto, navegação, cabeçalhos, buscas, painéis, estados vazios, modais, feedback e catálogo de componentes migrados para contratos compartilhados.
- Automations reorganizado em visão geral, construção, publicados e bibliotecas, preservando `/development` e `/robots` como entradas compatíveis.
- Kanban ganhou respiro lateral, movimento por mouse/teclado, auditoria por `ProjectStageHistory` e atividade com comentários ricos/anexos seguros.
- Devices passou a distinguir falha de catálogo e de mutação, bloquear envio duplicado e manter erro recuperável visível.
- Pastas de robôs, bibliotecas e Vault ganharam árvores navegáveis, pesquisa contextual, ancestrais, destinos explícitos e área clicável integral.
- PageHeader, PanelHeader, SearchField, EmptyState e modal backdrop foram propagados às rotas operacionais.
- Lion ganhou bundle, frontend empacotado, scripts de ciclo de vida e instalador Expresso/Personalizado.
- Cheetah ganhou template determinístico, configuração tipada, runtime Python 3.12.3 embutido/verificado e geração delegada sem token no `.iss`.
- Manifestos de build agora registram origem, versão, licença e SHA-256; logs/saídas compartilhadas redigem segredos.

## Compatibilidade preservada

- Endpoints, permissões e modelos persistidos com nomes SAVANNAZ não foram renomeados.
- Rotas antigas continuam encaminhando aos módulos consolidados.
- O envelope público de erro do download do Runner permanece `{status, message}` e o sucesso continua `FileResponse`.
- Desinstalação preserva dados por padrão; assinatura e VM são gates de release, não atalhos no código.

## Limites conhecidos

- O payload offline Lion foi montado localmente com Python 3.12.3, PostgreSQL 17 e WinSW 2.12.0 verificado. Permanecem externos: aceite formal das licenças/payloads, Inno Setup 7, certificado Authenticode e VMs limpas.
- Workflows/performance autenticados desta passagem não rodaram sem `SAVANNAZ_TEST_ADMIN_PASSWORD`.
- Leitor de tela, SmartScreen, Web Vitals de campo e dispositivos reais exigem ambiente externo.
