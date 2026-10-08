# SAVANNAZ Contract Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the DUET identity from active product surfaces and make SAVANNAZ canonical without breaking supported upgrades.

**Architecture:** A small compatibility boundary reads legacy inputs for one release while all domain code consumes canonical SAVANNAZ settings. Package/protocol/path/Credential Provider migration is explicit and idempotent; public assets and code use the new identity exclusively.

**Tech Stack:** Python, TypeScript, PowerShell, C++/native provider assets, GitHub Actions, Node contract scripts.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-native-experience-design.md`

## Global Constraints

- Do not rewrite applied migration history.
- Prefer canonical values when canonical and legacy values coexist.
- Export only canonical contracts.
- Allow legacy strings only in the isolated compatibility module and upgrade tests.
- Preserve endpoints, persisted permissions, and payload semantics.

## Review Focus

- Existing theme, environment, package, protocol, and workspace values migrate once without data loss.
- Conflicting canonical and legacy values choose canonical deterministically.
- Old packages remain importable while new exports contain only SAVANNAZ manifests.
- Credential Provider replacement never leaves both providers active after success.
- CI rejects newly introduced legacy branding outside the explicit allowlist.

---

### Task 1: Brand Contract and Compatibility Boundary

**Files:**
- Modify: `frontend/scripts/brand-contract.mjs`
- Create: `core/legacy_compat.py`
- Create: `frontend/src/config/legacyCompatibility.ts`
- Create: `tests/test_legacy_compat.py`

**Interfaces:**
- Produces: canonical-first environment and browser-storage migration helpers.

- [ ] Write failing tests for canonical precedence, single-use migration, and brand allowlist enforcement.
- [ ] Implement the compatibility helpers and stricter contract.
- [ ] Run focused tests and commit.

### Task 2: Runtime, SDK, Protocol, and Package Contracts

**Files:**
- Modify: `core/*`, `agents/*`, `developer_bridge/*`, `releases/service.py`, `packaging/project_packager.py`, `robots/*`, `agent/sdk/rpa/*`
- Test: corresponding `tests/*`

**Interfaces:**
- Consumes: Task 1 compatibility helpers.
- Produces: `SAVANNAZ_*`, `savannaz://`, `.savannaz`, and SAVANNAZ manifests as canonical contracts.

- [ ] Write or update failing contract tests for each migrated boundary.
- [ ] Migrate active code and keep imports of old artifacts inside compatibility adapters.
- [ ] Run Python contract tests and commit.

### Task 3: Credential Provider, Services, and Packaging Names

**Files:**
- Rename/modify: `agent/native/credential_provider/*`
- Modify: `packaging/windows/manifests/dependencies.json`, installer scripts, service templates.
- Test: `tests/packaging/*`, PowerShell parser checks.

**Interfaces:**
- Produces: SAVANNAZ Cheetah friendly names, DLL/script paths, services, and atomic legacy cleanup.

- [ ] Write failing packaging assertions for canonical names and upgrade cleanup.
- [ ] Rename and update provider/service assets and scripts.
- [ ] Run packaging and parser tests and commit.

### Task 4: Source, CI, Documentation, and Repository Audit

**Files:**
- Modify: active frontend/backend comments and copy, `.github/workflows/quality.yml`, `README.md`, `LEIA-ME.md`, `AGENTS.md`, current docs.

**Interfaces:**
- Consumes: Tasks 1-3 canonical contracts.
- Produces: zero non-allowlisted active DUET references.

- [ ] Run the brand contract to capture the failing inventory.
- [ ] Replace active names and document the compatibility exception.
- [ ] Run brand, lint, build, Python tests, and a full repository scan.
- [ ] Commit the task.
