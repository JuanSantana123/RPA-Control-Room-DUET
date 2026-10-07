# SAVANNAZ Product Experience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply Horizon Weave V2 and the SAVANNAZ product architecture consistently across the browser application.

**Architecture:** Introduce a typed brand registry and semantic theme layer, then migrate the existing shell and shared primitives before changing pages. Preserve routes and technical identifiers; public copy and metadata resolve through product-aware presentation contracts.

**Tech Stack:** React 19, TypeScript 6, Vite 8, CSS custom properties, Lucide React, Playwright Core.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-platform-rebrand-installers-design.md`

## Global Constraints

- Keep routes, RBAC resource names, API contracts, `DUET_*` variables, and operational semantics stable.
- Use original SAVANNAZ/product SVG symbols only for identity; retain Lucide for functional controls.
- Light, dark, and system themes must render without a wrong-theme flash and preserve legacy `duet-theme` preference once.
- UI copy is PT-BR; the approved English tagline is the only global English marketing line.
- No new generic UI primitive may duplicate an existing shared contract.

## Review Focus

- A stored `duet-theme=dark` migrates to `savannaz-theme=dark` without changing the visible theme.
- Product context never hides a route the current user can access or exposes one they cannot.
- Very long page titles and translated labels reflow without colliding with actions at 320 px.
- Both themes keep focus, disabled, error, warning, live, and selected states distinguishable without color alone.
- Favicon, title, login, downloadable filenames, and browser-served build contain no accidental public DUET residue.

---

### Task 1: Create the typed brand registry and original assets

**Files:**
- Create: `frontend/src/brand/types.ts`
- Create: `frontend/src/brand/registry.ts`
- Create: `frontend/src/components/brand/SavannazMark.tsx`
- Create: `frontend/src/components/brand/ProductMark.tsx`
- Create: `frontend/public/brand/savannaz-mark.svg`
- Create: `frontend/public/brand/savannaz-mark-monochrome.svg`
- Create: `frontend/public/brand/lion.svg`, `cheetah.svg`, `weaver.svg`, `rhino.svg`, `meerkat.svg`
- Replace: `frontend/public/favicon.svg`
- Modify: `frontend/src/components/brand/BrandMark.tsx`
- Test: `frontend/scripts/brand-contract.mjs`

**Interfaces:**
- Produces: `type ProductId = "lion" | "cheetah" | "weaver" | "rhino" | "meerkat"`; `PRODUCTS: Record<ProductId, ProductDefinition>`; `<SavannazMark compact tone />`; `<ProductMark product size />`.

- [ ] **Step 1:** Create `brand-contract.mjs` assertions for all five product definitions, accessible names, unique SVG paths, compact rendering, and absence of generic animal emoji; run it and expect missing-module failure.
- [ ] **Step 2:** Implement `ProductDefinition { id, name, role, description, accent, routes }` and the original Horizon Weave SVG components/assets.
- [ ] **Step 3:** Update `BrandMark` as a compatibility wrapper around `SavannazMark` so existing consumers compile during migration.
- [ ] **Step 4:** Run `node scripts/brand-contract.mjs`, `npm run lint`, and `npm run build`; expect all to pass.
- [ ] **Step 5:** Commit with message `feat: add Savannaz brand registry and symbols`.

### Task 2: Implement semantic Horizon Weave themes

**Files:**
- Modify: `frontend/src/styles/tokens.css`, `theme-overrides.css`, `motion.css`, `index.css`
- Modify: `frontend/index.html`
- Modify: `frontend/src/components/theme/ThemeProvider.tsx`
- Test: `frontend/scripts/component-audit.mjs`, `frontend/scripts/visual-check.mjs`

**Interfaces:**
- Consumes: brand registry.
- Produces: `savannaz-theme` preference with fallback migration from `duet-theme`; semantic surface/text/border/action/state tokens.

- [ ] **Step 1:** Add component-audit cases for legacy theme migration, system changes, reduced motion, focus visibility, and modal/state colors; run and verify new assertions fail.
- [x] **Step 2:** Define the light mineral and dark vegetal token sets, including Horizon Teal interaction, olive, amber, semantic states, neutral elevation, overlay, focus, selection, and density roles.
- [ ] **Step 3:** Update the inline boot script in `index.html` and `ThemeProvider` to read `savannaz-theme`, fall back once to `duet-theme`, persist the validated value, and avoid first-paint mismatch.
- [ ] **Step 4:** Replace public title, description, favicon, and theme metadata with SAVANNAZ Lion wording.
- [ ] **Step 5:** Run component audit and focused light/dark screenshots at 320, 390, 768, and 1440; inspect focus and contrast before committing.
- [ ] **Step 6:** Commit with message `feat: establish Horizon Weave themes`.

### Task 3: Make the shell product-aware

**Files:**
- Modify: `frontend/src/layouts/MainLayout.tsx`
- Modify: `frontend/src/components/navigation/Sidebar.tsx`, `Header.tsx`
- Modify: `frontend/src/App.tsx`, `frontend/src/App.css`
- Modify: `frontend/src/styles/login.css`, `frontend/src/pages/Login.tsx`
- Modify: `main.py`
- Create: `frontend/src/components/navigation/ProductContext.tsx`
- Test: `tests/test_app_metadata.py`
- Test: `frontend/scripts/component-audit.mjs`, `frontend/scripts/visual-check.mjs`

**Interfaces:**
- Consumes: `PRODUCTS`, `ProductId`, SAVANNAZ marks and tokens.
- Produces: `resolveProductForPath(pathname: string): ProductId` and a stable shell context without route changes.

- [ ] **Step 1:** Add audit cases that map every route to the expected product and verify RBAC-filtered navigation, compact sidebar, mobile drawer, keyboard focus, and long labels; run and expect failure.
- [ ] **Step 2:** Implement `resolveProductForPath` and render product name/role context in the shell without duplicating page titles.
- [ ] **Step 3:** Recompose navigation groups around user tasks while preserving direct links and all current permission checks.
- [ ] **Step 4:** Add a failing API metadata test for title `SAVANNAZ Lion API`, then update only the human-facing FastAPI title/description while preserving paths, schemas, and version behavior.
- [ ] **Step 5:** Rebrand Login and NotFound, keeping authentication behavior and redirects unchanged.
- [ ] **Step 6:** Run build, backend metadata test, component audit, and shell visual cases in both themes; inspect the actual browser-served build.
- [ ] **Step 7:** Commit with message `feat: make shell aware of Savannaz products`.

### Task 4: Normalize shared UI contracts

**Files:**
- Modify: `frontend/src/components/ui/{Button,TextField,TextAreaField,SearchField,PremiumSelect,PageHeader,PanelHeader,EmptyState,FeedbackBanner,FolderEditorDialog}.tsx`
- Modify: `frontend/src/styles/{controls,modals,interactions,refinements,skeletons}.css`
- Modify: `frontend/src/pages/ComponentLab.tsx`
- Test: `frontend/scripts/component-audit.mjs`

**Interfaces:**
- Produces: one size/variant/event contract per primitive; stable search height; standardized headers, empty states, persistent failure feedback, and modal structure.

- [ ] **Step 1:** Extend ComponentLab and component audit to cover every supported variant/state, long content, keyboard focus, loading width stability, validation association, and both themes; run and expect uncovered-state failures.
- [ ] **Step 2:** Align heights, icon/text optics, hit targets, truncation, focus, disabled/loading states, and semantic variants at each primitive source.
- [ ] **Step 3:** Make `PageHeader` the sole page-identity hierarchy and `PanelHeader` the sole grid/panel heading hierarchy; keep live status in dedicated status slots.
- [ ] **Step 4:** Make every dialog compose the shared portal/backdrop/surface contract and verify low-height scrolling plus sticky actions.
- [ ] **Step 5:** Run lint, build, component audit, keyboard checks, and 320 px reflow checks.
- [ ] **Step 6:** Commit with message `refactor: unify Savannaz interface contracts`.

### Task 5: Migrate all real pages and decompose Templates

**Files:**
- Modify: all `frontend/src/pages/*.tsx`
- Modify: domain components under `frontend/src/components/{agents,automations,dashboard,development,executions,history,libraries,logs,robots,roles,schedules,users,vault}`
- Split: `frontend/src/pages/Templates.tsx`
- Create: `frontend/src/components/templates/{TemplatesHeader,TemplatesToolbar,TemplatesGrid,TemplateDetails,TemplateEditorDialog}.tsx`
- Modify: domain CSS under `frontend/src/styles` and component style folders
- Test: `frontend/scripts/visual-check.mjs`, `workflow-audit.mjs`, `performance-audit.mjs`

**Interfaces:**
- Consumes: shared UI and product-aware shell.
- Produces: consistent page/header/search/panel/empty/modal behavior for every route, including `/templates`.

- [ ] **Step 1:** Add every real route and distinct permission/empty/error/modal state to the visual/workflow matrix; run focused cases and record current failures.
- [ ] **Step 2:** Migrate pages family by family, removing local primitive copies and unjustified icon-only page-header decoration.
- [ ] **Step 3:** Split `Templates.tsx` by header, toolbar, grid, detail, editor, and hooks while preserving its backend contract and route.
- [ ] **Step 4:** Fix mobile navigation affordance, grid balance, Kanban edge spacing, selection-panel centering, long labels, and low-height modal behavior.
- [ ] **Step 5:** Search public frontend output for mojibake, obsolete DUET copy, raw search inputs, local modal backdrops, and unshared page headings; resolve or document every result.
- [ ] **Step 6:** Run lint, build, component, visual, workflow, and performance audits; inspect screenshots before accepting references.
- [ ] **Step 7:** Commit with message `feat: apply Savannaz experience across product`.
