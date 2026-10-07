# Auditoria de rebranding e arquitetura visual SAVANNAZ

Atualizada em 07/10/2026. O inventário detalhado por componente permanece em `docs/frontend-component-audit.md`; esta matriz cobre a cadeia pública da marca e distingue implementação, aplicação e evidência.

| Camada | Origem e consumidores | Intervenção | Estado | Evidência ou limite |
|---|---|---|---|---|
| Registro da marca | `frontend/src/brand/{types,registry}.ts`; shell, login, contexto de produto | Registro tipado para Lion, Cheetah, Weaver, Rhino e Meerkat, com função e rotas explícitas | Auditada, implementada, aplicada e validada | `node scripts/brand-contract.mjs` aprovou cinco produtos e marca-mãe |
| Marca-mãe Horizon Weave | `SavannazMark.tsx`; sidebar, login, favicon e assets públicos | Símbolo vetorial próprio, wordmark e tons auto/light/dark/monochrome | Auditada, implementada, aplicada e validada | assets `public/brand/savannaz-mark*.svg`, claro/escuro na matriz visual |
| Marcas de produto | `ProductMark.tsx`, `ProductContext.tsx`; rotas operacionais | Símbolos distintos e acentos semânticos sem emojis funcionais | Auditada, implementada, aplicada e validada | contrato rejeita caminhos duplicados e emojis genéricos |
| Tokens | `styles/tokens.css`; toda a UI | Horizon Weave claro/escuro, superfícies minerais, violeta de interação, oliva/âmbar de marca, foco, densidade, raio, elevação e movimento | Auditada, implementada, aplicada e validada | catálogo 10/10 e visual 66/66; movimento reduzido incluído |
| Primitivas | `components/ui`; formulários e ações | Button, IconButton, SearchField, TextField, TextAreaField, PremiumSelect, Switch, EmptyState, FeedbackBanner, PageHeader e PanelHeader | Auditadas, implementadas e aplicadas | inventário atômico e auditoria automatizada; leitor de tela manual bloqueado |
| Composições | shell, modais, tabelas, grids, árvores e filtros | cabeçalhos, buscas, overlays, vazios e alvos compostos unificados | Auditadas, implementadas, aplicadas e validadas | nenhum campo sem label, botão sem nome, overflow, modal divergente ou alvo incompleto nos cenários executados |
| Domínios | Devices, Automations, Executions, History, Schedules, Vault, Roles, Users e Logs | produto contextual, estados assíncronos distintos, RBAC e feedback recuperável | Auditados, implementados e aplicados | cenários simulados 320/390/768/1440; workflow autenticado atual bloqueado por credencial ausente |
| Instalador Lion | `packaging/windows/lion`, `installer_tooling/windows/lion` | bundle verificável, Expresso/Personalizado, scripts de preflight, banco, serviços, saúde, backup e rollback | Implementado; validação de fonte concluída | template compila sintaticamente; VM, payload offline, Inno 7 e assinatura bloqueados |
| Instalador Cheetah | `packaging/windows/cheetah`, `installer_tooling/windows/cheetah` | template estático, configuração tipada, token fora do script, runtime 3.12.3 embutido e verificado | Implementado; validação de fonte concluída | template compila; bootstrap real passou; VM/Inno 7/assinatura bloqueados |

## Resíduos classificados

- `DUET` em comentários, nomes de variáveis de compatibilidade, permissões, banco e protocolos internos é identificador técnico preservado para não quebrar integrações.
- `frontend/public/duet-mark.svg` e `BrandMark.tsx` são shims de compatibilidade; a interface pública renderiza `SavannazMark`.
- “DUET Studio” em comentários e contratos históricos não define a marca pública atual.
- Não foram encontrados emojis de identidade, assets de exemplo Vite/React ou texto público principal usando a marca anterior dentro do conjunto coberto pelo contrato.

## Critério de conclusão

Uma família só é validada quando a origem foi corrigida, consumidores foram migrados e uma evidência executada existe. Código compilado não prova instalação; screenshot gerada não substitui inspeção; permissões visuais não substituem autorização do servidor. Gates externos permanecem explicitamente bloqueados.
