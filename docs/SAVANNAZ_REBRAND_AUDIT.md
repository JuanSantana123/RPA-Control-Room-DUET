# Auditoria de rebranding e arquitetura visual SAVANNAZ

Atualizada em 07/10/2026. O inventário detalhado por componente permanece em `docs/frontend-component-audit.md`; esta matriz cobre a cadeia pública da marca e distingue implementação, aplicação e evidência.

| Camada | Origem e consumidores | Intervenção | Estado | Evidência ou limite |
|---|---|---|---|---|
| Registro da marca | `frontend/src/brand/{types,registry}.ts`; shell, login, contexto de produto | Registro tipado para Lion, Cheetah, Weaver, Rhino, Meerkat e Elephant, com função e rotas explícitas | Auditada, implementada, aplicada e validada | `node scripts/brand-contract.mjs` aprovou seis produtos e marca-mãe |
| Marca-mãe SAVANNAZ | `SavannazMark.tsx`; sidebar, login, favicon e assets públicos | PNG oficial preservado, recorte compacto e wordmark responsivo | Auditada, implementada, aplicada e validada | assets `public/brand/products/savannaz-*`, claro/escuro na matriz visual |
| Marcas de produto | `ProductMark.tsx`, `ProductContext.tsx`; rotas operacionais | PNGs oficiais com variantes de assinatura e marca compacta | Auditada, implementada, aplicada e validada | contrato verifica os doze arquivos oficiais, assinatura PNG e ausência de placeholders |
| Tokens | `styles/tokens.css`; toda a UI | Horizon Circuit claro/escuro, superfícies minerais, Horizon Teal de interação, oliva/âmbar de marca, foco semântico, elevação neutra, seleção, densidade, raio e movimento | Auditada, implementada e aplicada | contrato de marca bloqueia resíduos roxos e sombras coloridas; auditorias visual e de componentes devem ser reexecutadas após cada alteração transversal |
| Primitivas | `components/ui`; formulários e ações | Button, IconButton, SearchField, TextField, TextAreaField, PremiumSelect, Switch, EmptyState, FeedbackBanner, PageHeader e PanelHeader | Auditadas, implementadas e aplicadas | inventário atômico e auditoria automatizada; leitor de tela manual bloqueado |
| Composições | shell, modais, tabelas, grids, árvores e filtros | cabeçalhos, buscas, overlays, vazios e alvos compostos unificados | Auditadas, implementadas, aplicadas e validadas | nenhum campo sem label, botão sem nome, overflow, modal divergente ou alvo incompleto nos cenários executados |
| Domínios | Devices, Automations, Executions, History, Schedules, Vault, Roles, Users, Logs e Studio | produto contextual, estados assíncronos distintos, RBAC, feedback recuperável e controles compartilhados | Auditados, implementados, aplicados e validados localmente | 66 combinações autenticadas de rota/viewport e 21 checkpoints de workflow; 0 falhas |
| Instalador Lion | `installers/src/Savannaz.Lion.Setup`, `installer_tooling/windows/lion` | WPF Horizon Circuit, bundle verificável, Expresso/Personalizado, portas, PostgreSQL local/externo, serviços, saúde e rollback | Implementado, empacotado e validado localmente | payload offline completo; candidato nativo single-file; VM e assinatura continuam gates de release |
| Instalador Cheetah | `installers/src/Savannaz.Cheetah.Setup`, `installer_tooling/windows/cheetah` | WPF Horizon Circuit, inscrição interativa, configuração tipada, token protegido e runtime 3.12.3 verificado | Implementado, empacotado e validado localmente | candidato nativo single-file sem token no builder/CLI/binário; VM e assinatura continuam gates de release |

## Resíduos classificados

- `SAVANNAZ` em comentários, nomes de variáveis de compatibilidade, permissões, banco e protocolos internos é identificador técnico preservado para não quebrar integrações.
- `frontend/public/savannaz-mark.svg`, `frontend/public/brand/*.svg` e `BrandMark.tsx` são shims de compatibilidade; a interface pública renderiza os PNGs oficiais por meio de `SavannazMark` e `ProductMark`.
- “SAVANNAZ Studio” em comentários e contratos históricos não define a marca pública atual.
- Não foram encontrados emojis de identidade, assets de exemplo Vite/React ou texto público principal usando a marca anterior dentro do conjunto coberto pelo contrato.

## Critério de conclusão

Uma família só é validada quando a origem foi corrigida, consumidores foram migrados e uma evidência executada existe. Código compilado não prova instalação; screenshot gerada não substitui inspeção; permissões visuais não substituem autorização do servidor. Gates externos permanecem explicitamente bloqueados.
