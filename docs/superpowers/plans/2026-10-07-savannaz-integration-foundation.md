# SAVANNAZ Integration Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate current upstream work into a clean, reproducible baseline before brand or installer changes.

**Architecture:** Preserve the approved local design commit, integrate `origin/main`, classify suspicious artifacts, and establish frontend/backend/database/security baselines. Fix integration regressions separately from new SAVANNAZ implementation.

**Tech Stack:** Git, React/Vite toolchain, Python 3.11, pytest, Alembic, PostgreSQL, Playwright Core.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-platform-rebrand-installers-design.md`

## Global Constraints

- Preserve the local spec commit and the user's untracked planning files.
- Do not execute unknown upstream binaries during classification.
- Treat Alembic as schema source of truth; do not run `create_all` as an upgrade.
- Separate pre-existing upstream failures from integration regressions.

## Review Focus

- Merge conflict resolution must not drop local modal, folder, rich-comment, or accessibility work.
- The upstream Templates route must retain its RBAC contract while being marked for shared-component migration.
- Migration graph must have one head and upgrade a representative earlier schema.
- Upstream binary artifacts must have provenance/checksums before later packaging uses them.
- npm dependency remediation must not silently break Monaco/Studio.

---

### Task 1: Create the recoverable integration checkpoint

**Files:**
- Modify: `progress.md`
- Inspect: `.gitignore`, `.gitattributes`, `AGENTS.md`

**Interfaces:**
- Consumes: local `main` at the approved spec commit and `origin/main`.
- Produces: recorded refs and a recoverable pre-merge tag or branch.

- [ ] **Step 1:** Run `git status --short`, `git branch -vv`, `git rev-parse HEAD`, and `git rev-parse origin/main`; record exact refs in `progress.md`.
- [ ] **Step 2:** Create `safety/pre-savannaz-integration-20261007` at the local HEAD and verify it with `git show --no-patch`.
- [ ] **Step 3:** Confirm only known planning files are untracked; stop if product files have unexplained modifications.

### Task 2: Integrate upstream and classify artifacts

**Files:**
- Merge: all paths changed by `HEAD..origin/main`
- Inspect/remove only when confirmed generated: `backups/duet_before_alembic_20260926_202836.dump`, `cd`, `development/projects_service_old.py`, `migracao_templates.py`, `security/reports/*`, `security/npm-audit.json`
- Document: `docs/upstream-integration-audit.md`

**Interfaces:**
- Consumes: recoverable checkpoint.
- Produces: one integrated tree and an artifact disposition table.

- [ ] **Step 1:** Merge `origin/main` without auto-committing and resolve conflicts by contract, not by choosing one entire side.
- [ ] **Step 2:** Write `docs/upstream-integration-audit.md` with each suspicious path classified as source, fixture, generated evidence, binary dependency, obsolete copy, or unknown.
- [ ] **Step 3:** Remove only confirmed obsolete/generated artifacts; keep required binaries pinned with source, version, license, and SHA-256 metadata.
- [ ] **Step 4:** Run `git diff --check` and inspect the full staged diff before creating the integration commit.

### Task 3: Pin the frontend baseline

**Files:**
- Modify: `frontend/package.json`, `frontend/package-lock.json`
- Modify: `frontend/scripts/visual-check.mjs`
- Test: `frontend/scripts/component-audit.mjs`, `frontend/scripts/performance-audit.mjs`, `frontend/scripts/workflow-audit.mjs`

**Interfaces:**
- Consumes: integrated frontend and Templates route.
- Produces: reproducible dependency graph and a complete route matrix.

- [ ] **Step 1:** Add a visual case for `/templates` and replace the obsolete `Enviar pacote` selector with a role/name contract matching the final published-catalog action; run the case and verify it fails before the UI/test contract is aligned.
- [ ] **Step 2:** Run `npm ci`, `npm run lint`, `npm run build`, and `npm run test:components` with managed Vite; record exact outcomes.
- [ ] **Step 3:** Resolve `source-map-js`, `dompurify`, and Monaco advisories with the smallest compatible lockfile update; do not use `--force` without a reviewed major-version migration.
- [ ] **Step 4:** Run Studio build/visual/performance checks after dependency remediation and verify no editor, worker, or syntax-highlighting regression.

### Task 4: Pin backend and database baselines

**Files:**
- Test: `tests/test_database_migrations.py`
- Test: `tests/test_api_error_safety.py`
- Test: all `tests/test_*.py`
- Inspect: `migrations/versions/*.py`, `requirements.txt`

**Interfaces:**
- Consumes: integrated backend and six upstream revisions.
- Produces: green Python contracts and verified single-head migrations.

- [ ] **Step 1:** Run `python -m compileall -q .` and `python -m pytest -q`; classify every failure as pre-existing, integration, or environment-dependent.
- [ ] **Step 2:** Start disposable PostgreSQL, run `alembic heads`, upgrade from the supported prior revision to `head`, downgrade one revision, re-upgrade, and run `alembic check`.
- [ ] **Step 3:** Add or correct migration tests for any uncovered revision-order or schema-default failure, verify the test fails, then fix the migration and verify it passes.
- [ ] **Step 4:** Commit the integrated baseline only after frontend build, backend tests, and migration checks are green or precisely documented as blocked.
