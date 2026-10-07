# SAVANNAZ Program Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the approved SAVANNAZ rebrand, product UX, domain refinements, and production-oriented Lion and Cheetah Windows installers without breaking existing contracts.

**Architecture:** Execute five reviewable workstreams in dependency order. Each workstream has its own plan and produces a testable checkpoint; release evidence is collected only from the integrated tree and built artifacts.

**Tech Stack:** React 19, TypeScript 6, Vite 8, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Python 3.11, Playwright Core, PowerShell, Inno Setup 7, WinSW.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-platform-rebrand-installers-design.md`

## Global Constraints

- Preserve HTTP routes, API payloads, RBAC resources, database history, `DUET_*` variables, service identifiers, and Agent protocols unless a tested compatibility alias is explicitly added.
- Keep all human-facing product copy in Brazilian Portuguese, except the approved tagline `One ecosystem. Infinite possibilities.`
- SAVANNAZ public identity uses Horizon Weave V2 in independently tuned light and dark themes.
- The product remains self-hosted and gains no mandatory cloud service, analytics, CDN, or multitenancy dependency.
- Every modal uses the shared portal, `ui-modal-backdrop`, `ui-modal-surface`, focus containment, scroll lock, and focus restoration contracts.
- New or changed UI reuses semantic tokens and shared primitives and supports WCAG 2.2 AA, reduced motion, keyboard operation, and 320 px reflow.
- Secrets never appear in URLs, screenshots, general logs, generated fixtures, or installer summaries.
- No real production robot execution is part of verification.
- No unsigned package is described as production-ready; code signing is an explicit release gate.

## Review Focus

- Existing installations with only legacy `DUET_*` settings continue to start and retain theme/user preferences.
- Long names, deep folder trees, empty collections, and read-only permissions remain operable at 320 px and 200% zoom.
- Refresh failures keep same-context stale data without converting errors into empty states or dismissing mutation failures.
- Installer failures after database migration or service replacement restore the prior application/configuration while preserving user data.
- Tokens, passwords, database credentials, and enrollment secrets are redacted from console, file, event, and installer logs.

---

## Workstream order

1. `2026-10-07-savannaz-integration-foundation.md`
2. `2026-10-07-savannaz-product-experience.md`
3. `2026-10-07-savannaz-domain-behaviors.md`
4. `2026-10-07-savannaz-windows-installers.md`
5. `2026-10-07-savannaz-release-verification.md`

Do not start a later workstream until the prior workstream's checkpoint is green or its blocker is explicitly recorded. Installer work may begin only after the public brand assets and runtime configuration contracts from workstream 2 are stable.

### Task 1: Execute integration foundation

**Files:** See workstream 1.

**Interfaces:**
- Consumes: approved spec and current `main` plus `origin/main`.
- Produces: integrated, audited, reproducible baseline.

- [ ] **Step 1:** Complete every checkbox in `2026-10-07-savannaz-integration-foundation.md`.
- [ ] **Step 2:** Record the integration commit and green baseline commands in `progress.md`.
- [ ] **Step 3:** Commit the checkpoint with message `chore: integrate upstream Savannaz baseline`.

### Task 2: Implement brand and product experience

**Files:** See workstream 2.

**Interfaces:**
- Consumes: integrated baseline.
- Produces: SAVANNAZ assets, tokens, themes, shell, shared UI, and migrated pages.

- [ ] **Step 1:** Complete every checkbox in `2026-10-07-savannaz-product-experience.md`.
- [ ] **Step 2:** Inspect the generated light/dark visual matrix and record accepted evidence.
- [ ] **Step 3:** Commit the checkpoint with message `feat: establish Savannaz product experience`.

### Task 3: Implement domain behavior refinements

**Files:** See workstream 3.

**Interfaces:**
- Consumes: stable shared UI and product identity.
- Produces: unified folders, auditable Kanban, safe rich comments, resilient devices and remote states.

- [ ] **Step 1:** Complete every checkbox in `2026-10-07-savannaz-domain-behaviors.md`.
- [ ] **Step 2:** Run backend contracts plus browser interaction audits.
- [ ] **Step 3:** Commit the checkpoint with message `feat: harden Savannaz operational workflows`.

### Task 4: Build Windows installers

**Files:** See workstream 4.

**Interfaces:**
- Consumes: stable SAVANNAZ assets, frontend build, backend bundle, migration CLI, and Agent runtime.
- Produces: deterministic Lion and Cheetah packages with lifecycle tooling.

- [ ] **Step 1:** Complete every checkbox in `2026-10-07-savannaz-windows-installers.md`.
- [ ] **Step 2:** Validate both packages in clean Windows virtual machines.
- [ ] **Step 3:** Commit the checkpoint with message `feat: package Savannaz Lion and Cheetah for Windows`.

### Task 5: Qualify the release

**Files:** See workstream 5.

**Interfaces:**
- Consumes: integrated application and installer artifacts.
- Produces: final docs, evidence, checksums, and explicit release decision.

- [ ] **Step 1:** Complete every checkbox in `2026-10-07-savannaz-release-verification.md`.
- [ ] **Step 2:** Resolve every new regression or mark an environment-dependent check blocked with evidence.
- [ ] **Step 3:** Commit the checkpoint with message `docs: qualify Savannaz release`.
