# SAVANNAZ Release Verification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prove the integrated SAVANNAZ application and installers meet the approved functional, visual, compatibility, security, and operational contracts.

**Architecture:** Generate evidence from source checks, the production browser build, backend integration, database migrations, and clean installed artifacts. Keep evidence classes separate and publish an explicit release decision with blocked boundaries.

**Tech Stack:** npm/Vite/Oxlint, Playwright Core, pytest, Alembic/PostgreSQL, PowerShell, Inno Setup, Windows VMs, SHA-256/signature tools.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-platform-rebrand-installers-design.md`

## Global Constraints

- Passing tests do not replace manual visual inspection.
- Source validation does not prove installed-artifact behavior.
- No blocked, credential-dependent, signing-dependent, or production-only check may be represented as passed.
- Evidence contains synthetic data and redacted logs only.
- Existing and newly introduced findings are reported separately.

## Review Focus

- Normal browser refresh serves the current SAVANNAZ build without cache-clearing instructions.
- API and UI versions agree after install, restart, repair, and upgrade.
- Both themes cover error, warning, skeleton, empty, overlay, chart/log, and focus states.
- Read-only users retain useful visibility while mutation controls remain absent and server authorization still rejects direct attempts.
- Backup/restore and uninstall preserve user data, configuration ownership, and audit history.

---

### Task 1: Complete the atomic inventory and public-brand audit

**Files:**
- Create: `docs/SAVANNAZ_REBRAND_AUDIT.md`
- Modify: `docs/frontend-component-audit.md`, `docs/frontend-reconstruction.md`
- Modify: `AGENTS.md`
- Test: `frontend/scripts/brand-contract.mjs`

**Interfaces:**
- Produces: matrix with source, consumers, variants/states, intervention, migration, evidence, and status (`audited`, `implemented`, `applied`, `validated`, `blocked`).

- [ ] **Step 1:** Inventory tokens → primitives → compositions → domain components → layouts → routes, including page-local implementations and overrides.
- [ ] **Step 2:** Search built/public content for `DUET`, old marks, Vite/React sample assets, mojibake, generic emoji identity, raw search controls, and local overlay contracts; classify every result as public residue, compatible technical identifier, historical data, or legal reference.
- [ ] **Step 3:** Add durable SAVANNAZ conventions, commands, and done criteria to `AGENTS.md` without removing existing rules.
- [ ] **Step 4:** Run the brand contract and attach its exact output to the audit.
- [ ] **Step 5:** Commit with message `docs: complete Savannaz atomic audit`.

### Task 2: Publish the implemented brand and design-system documents

**Files:**
- Create: `docs/SAVANNAZ_BRAND_GUIDELINES.md`
- Create: `docs/SAVANNAZ_DESIGN_SYSTEM.md`
- Create: `docs/SAVANNAZ_REBRAND_CHANGELOG.md`

**Interfaces:**
- Consumes: actual final assets/tokens/components.
- Produces: usage rules that match implemented behavior rather than proposals.

- [ ] **Step 1:** Document master/product marks, clear space, minimum sizes, color variants, misuse, naming, and public-versus-technical terminology from final assets.
- [ ] **Step 2:** Document semantic tokens, typography, density, icons, state language, focus, motion, themes, and component contracts from final code.
- [ ] **Step 3:** Record migrations, compatibility decisions, removed duplicates, backend changes, and known boundaries in the changelog.
- [ ] **Step 4:** Cross-check every documented token/component/path against source and remove speculative entries.
- [ ] **Step 5:** Commit with message `docs: publish Savannaz brand system`.

### Task 3: Run the full source and browser qualification matrix

**Files:**
- Modify: `frontend/scripts/{component-audit,visual-check,workflow-audit,performance-audit}.mjs`
- Create: `.e2e/savannaz-release/` evidence (ignored from Git unless a curated manifest is required)
- Create: `docs/SAVANNAZ_RELEASE_EVIDENCE.md`

**Interfaces:**
- Produces: command/result/evidence manifest for each viewport, theme, route, permission, and material state.

- [ ] **Step 1:** Run `npm ci`, `npm audit`, `npm run lint`, `npm run build`, and all frontend audits against managed Vite and the production preview.
- [ ] **Step 2:** Run `python -m compileall -q .`, full pytest, API safety contracts, and disposable PostgreSQL upgrade/downgrade/check.
- [ ] **Step 3:** Inspect screenshots at 320, 390, 768, and 1440 in light/dark, plus low height, 200% zoom, long content, reduced motion, read-only, loading, stale, error, empty, modal, menu, tree, Kanban, log, and Studio cases.
- [ ] **Step 4:** Perform manual keyboard and screen-reader spot checks for shell, modal, form error, folder tree, table, Kanban move, and rich comment flows.
- [ ] **Step 5:** Measure route bundles and interaction timings; fix only measured regressions beyond the recorded baseline.
- [ ] **Step 6:** Record exact passes, failures, screenshot paths, and unexecuted checks in `SAVANNAZ_RELEASE_EVIDENCE.md`.
- [ ] **Step 7:** Commit with message `test: qualify Savannaz application release`.

### Task 4: Qualify built and installed artifacts

**Files:**
- Modify: `docs/SAVANNAZ_RELEASE_EVIDENCE.md`
- Create: `docs/installers/SAVANNAZ_LION_OPERATOR_GUIDE.md`
- Create: `docs/installers/SAVANNAZ_CHEETAH_OPERATOR_GUIDE.md`
- Create: `docs/installers/SAVANNAZ_TROUBLESHOOTING.md`

**Interfaces:**
- Consumes: final installers and VM matrix results.
- Produces: operator-ready installation/recovery documentation and artifact evidence.

- [ ] **Step 1:** Verify installer hashes, product metadata, file versions, signature state, licenses, and manifest completeness.
- [ ] **Step 2:** From clean VM results, verify installed UI, login, health/live versus health/ready, service restart, Agent enrollment, database persistence, repair, upgrade, rollback, diagnostics, and uninstall.
- [ ] **Step 3:** Confirm normal F5 serves the same artifact version reported by the API and does not require cache clearing.
- [ ] **Step 4:** Inspect installer and application logs for secret leakage, raw exceptions, local absolute build paths, or sensitive diagnostic payloads.
- [ ] **Step 5:** Write operator guides with exact prerequisites, modes, ports, database choices, backup, upgrade, repair, rollback, diagnostics, and safe uninstall procedures.
- [ ] **Step 6:** Commit with message `docs: publish Savannaz installer operations`.

### Task 5: Issue the final release decision

**Files:**
- Create: `docs/SAVANNAZ_RELEASE_DECISION.md`

**Interfaces:**
- Consumes: all prior evidence.
- Produces: `ready`, `ready-with-documented-limitations`, or `not-ready` decision.

- [ ] **Step 1:** Compare every acceptance criterion in the spec to a concrete test, screenshot, installed-artifact check, or explicit blocker.
- [ ] **Step 2:** List new regressions separately from pre-existing risks and assign an owner/next action to every open item.
- [ ] **Step 3:** Set the release decision; unsigned Windows packages cannot receive an unrestricted production-ready decision.
- [ ] **Step 4:** Run `git diff --check`, verify a clean intended worktree, and record final commit/artifact hashes.
- [ ] **Step 5:** Commit with message `docs: record Savannaz release decision`.
