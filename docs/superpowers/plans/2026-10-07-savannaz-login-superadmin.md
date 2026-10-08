# SAVANNAZ Login and Superadministrator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver an immediate, responsive SAVANNAZ login experience, a coherent new mark family, precise authentication feedback, and secure idempotent superadministrator provisioning.

**Architecture:** Login is eagerly loaded outside the protected-route Suspense boundary and uses a pure error classifier. Brand geometry is shared across React and SVG assets. A backend CLI provisions the canonical administrator role and user without embedding credentials.

**Tech Stack:** React 19, TypeScript, CSS, Playwright Core, FastAPI/SQLAlchemy, Python unittest/pytest.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-native-experience-design.md`

## Global Constraints

- No dashboard skeleton or wrong-theme flash on `/login`.
- Login messages must not conflate invalid credentials with connection or origin failures.
- Preserve session and endpoint contracts.
- Never commit, log, or retain a generated administrator password in ordinary artifacts.
- Use Horizon Teal semantic tokens and no purple literals.

## Review Focus

- 320 px and low-height screens keep username, password, error, and submit reachable.
- A screen reader receives one useful error announcement and labels every field.
- Double submit is prevented without losing an error response.
- Existing administrator data is not overwritten unless explicitly requested.
- Generated credentials are excluded from Git and protected by local ACL.

---

### Task 1: Authentication Error Contract

**Files:**
- Create: `frontend/src/utils/loginError.ts`
- Create/modify: frontend component audit coverage.
- Modify: `frontend/src/context/AuthContext.tsx`, `frontend/src/hooks/auth/useLogin.ts`

**Interfaces:**
- Produces: `classifyLoginError(error): LoginFailure` and a discriminated `login()` result.

- [ ] Write failing browser/component contract cases for credentials, origin, timeout, network, rate limit, and server errors.
- [ ] Implement classification and preserve technical details outside the UI.
- [ ] Run focused audit and commit.

### Task 2: Eager Login and Responsive Experience

**Files:**
- Modify: `frontend/src/App.tsx`, `frontend/src/pages/Login.tsx`, `frontend/src/styles/login.css`
- Modify: `frontend/scripts/visual-check.mjs`, `frontend/scripts/component-audit.mjs`

**Interfaces:**
- Consumes: Task 1 failure contract.
- Produces: a no-skeleton login route and responsive Horizon Circuit composition.

- [ ] Add failing assertions for eager route structure and 320/390/768/1440 login states.
- [ ] Implement the route boundary and visual composition.
- [ ] Run component and visual checks; inspect screenshots and refine.
- [ ] Commit the task.

### Task 3: Horizon Circuit Brand Family

**Files:**
- Modify: `frontend/src/components/brand/*`, `frontend/public/brand/*`, favicon/metadata, installer artwork sources.
- Test: `frontend/scripts/brand-contract.mjs` and component audit.

**Interfaces:**
- Produces: one canonical geometry used by platform and product marks.

- [ ] Add failing brand assertions for palette, accessible names, and asset parity.
- [ ] Implement the SVG/React/product mark family and propagate consumers.
- [ ] Run brand, component, and visual checks and commit.

### Task 4: Secure Superadministrator CLI and Local Provisioning

**Files:**
- Create: `tools/create_superadmin.py`
- Create: `tests/test_create_superadmin.py`
- Modify: `.gitignore`, operator documentation.

**Interfaces:**
- Produces: an idempotent CLI with secure prompt/generation and full-role synchronization.

- [ ] Write failing tests for create, idempotency, no-overwrite, role synchronization, and secret-safe output.
- [ ] Implement the CLI and run its focused tests.
- [ ] Provision only against the dedicated project database after verifying the target identity.
- [ ] Run authenticated login smoke if the local backend is available; document exact boundaries.
- [ ] Commit the task.
