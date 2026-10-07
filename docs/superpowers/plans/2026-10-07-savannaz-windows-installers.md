# SAVANNAZ Windows Installers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce deterministic, branded Windows installers for SAVANNAZ Lion and SAVANNAZ Cheetah with safe lifecycle operations.

**Architecture:** Use versioned offline bundles compiled with Inno Setup 7. Shared Python build code validates manifests and hashes; WinSW wraps long-running application/PostgreSQL processes as Windows services; PowerShell lifecycle scripts expose structured exit codes and redact secrets.

**Tech Stack:** Python 3.11, PowerShell 7/Windows PowerShell 5.1-compatible scripts, Inno Setup 7, WinSW, PostgreSQL Windows binaries, Vite build, Alembic, pytest.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-platform-rebrand-installers-design.md`

## Global Constraints

- Build inputs are pinned by version, source URL, license, and SHA-256; unknown binaries are never executed.
- Express mode uses local PostgreSQL; custom mode supports validated external PostgreSQL.
- Installer logs, command lines, summaries, diagnostics, and uninstall metadata must not expose passwords or enrollment tokens.
- Default uninstall preserves database, robot repository, attachments, backups, and operator configuration.
- Code signing is a release gate; unsigned test packages are labeled development artifacts.

## Review Focus

- Ports already occupied are detected before mutation and return the owning endpoint plus a safe alternative.
- External PostgreSQL with invalid TLS/auth/schema permissions fails before service installation and preserves entered non-secret choices.
- A failure after migration or binary replacement restores the previous version/configuration and leaves user data intact.
- Paths with spaces/non-ASCII characters and machines without system Python install successfully from the offline bundle.
- Secrets are absent from process lists, `install.log`, Windows Event Log, diagnostic ZIPs, and generated `.iss` files.

---

### Task 1: Create shared manifest, provenance, and redaction contracts

**Files:**
- Create: `packaging/windows/__init__.py`
- Create: `packaging/windows/common/{manifest.py,hashes.py,redaction.py,process.py}`
- Create: `packaging/windows/manifests/dependencies.json`
- Test: `tests/packaging/test_windows_manifest.py`, `test_windows_redaction.py`

**Interfaces:**
- Produces: `ArtifactSpec(name, version, source, license, sha256, path)`; `BundleManifest(product, version, artifacts)`; `verify_artifact(spec) -> VerificationResult`; `redact_mapping(values, secret_keys) -> dict`.

- [ ] **Step 1:** Write tests for missing artifact, wrong hash, duplicate name, unsupported version, non-HTTPS remote source, license absence, and nested secret redaction; run and expect import failure.
- [ ] **Step 2:** Implement immutable manifest models, streaming SHA-256 verification, and key/value redaction.
- [ ] **Step 3:** Populate dependencies with the exact Python runtime, PostgreSQL, WinSW, Inno Setup build requirement, Agent executables, `uv`, and native provider artifacts accepted during provenance review.
- [ ] **Step 4:** Run `python -m pytest tests/packaging/test_windows_manifest.py tests/packaging/test_windows_redaction.py -q`.
- [ ] **Step 5:** Commit with message `build: verify Windows packaging inputs`.

### Task 2: Build the Lion runtime bundle

**Files:**
- Create: `packaging/windows/lion/build_bundle.py`
- Create: `packaging/windows/lion/runtime_requirements.lock`
- Create: `packaging/windows/lion/services/{lion-api.xml,lion-postgres.xml}`
- Create: `packaging/windows/lion/scripts/{preflight,configure-database,install-services,health,backup,rollback,uninstall}.ps1`
- Create: `core/frontend_assets.py`
- Modify: `main.py`
- Test: `tests/packaging/test_lion_bundle.py`, `tests/test_frontend_assets.py`

**Interfaces:**
- Produces: `build_lion_bundle(version, output_dir) -> Path`; `resolve_frontend_dist() -> Path | None`; structured PowerShell result `{ ok, code, message, details? }`.

- [ ] **Step 1:** Write tests asserting deterministic bundle layout, complete hashes/licenses, no development files, SPA fallback after API routes, and missing frontend behavior; run and expect failure.
- [ ] **Step 2:** Implement a reproducible bundle containing the frontend production build, backend source/runtime, offline wheels, Alembic, scripts, WinSW, and optional local PostgreSQL payload.
- [ ] **Step 3:** Serve the packaged frontend through FastAPI only after API/websocket routes, with history fallback and immutable hashed-asset caching.
- [ ] **Step 4:** Implement preflight for OS/architecture, elevation, disk, ports, paths, runtime hashes, local/external database connectivity, and rollback space.
- [ ] **Step 5:** Implement configuration and service scripts using protected configuration ACLs, generated secrets, explicit exit codes, readiness polling, backup, and rollback.
- [ ] **Step 6:** Run Python tests and PowerShell syntax/static checks on a non-production fixture directory.
- [ ] **Step 7:** Commit with message `build: assemble Savannaz Lion runtime`.

### Task 3: Implement the Lion express/custom installer

**Files:**
- Create: `packaging/windows/lion/SavannazLion.iss`
- Create: `packaging/windows/lion/build_installer.py`
- Create: `packaging/windows/lion/assets/{wizard-light.bmp,wizard-dark.bmp,small.bmp,savannaz-lion.ico}`
- Test: `tests/packaging/test_lion_installer_contract.py`

**Interfaces:**
- Consumes: verified Lion bundle.
- Produces: `build_lion_installer(bundle, output_dir, signing) -> InstallerArtifact` and `SAVANNAZ-Lion-<version>-x64.exe`.

- [ ] **Step 1:** Write installer-contract tests for Express/Custom pages, port validation, local/external database branches, masked password controls, service account, paths, review summary, failure recovery, repair/upgrade/uninstall, and Portuguese messages; run and expect failure.
- [ ] **Step 2:** Implement one Inno template with branded wizard surfaces and conditional Express/Custom pages; avoid generated scripts containing secret values.
- [ ] **Step 3:** Invoke lifecycle scripts through protected temporary input files, delete them after use, and display only redacted structured results.
- [ ] **Step 4:** Compile with Inno Setup, verify output hash/version/icon/metadata, and assert the signature status is `development-unsigned` or a valid trusted signature.
- [ ] **Step 5:** Run clean-VM Express and Custom installs, readiness, restart, repair, upgrade, rollback injection, and data-preserving uninstall.
- [ ] **Step 6:** Commit with message `feat: add Savannaz Lion installer`.

### Task 4: Refactor Cheetah generation around a deterministic template

**Files:**
- Create: `packaging/windows/cheetah/SavannazCheetah.iss`
- Create: `packaging/windows/cheetah/build_installer.py`
- Create: `packaging/windows/cheetah/config.py`
- Create: `packaging/windows/cheetah/assets/{wizard-light.bmp,wizard-dark.bmp,small.bmp,savannaz-cheetah.ico}`
- Modify: `agents/installer_service.py`
- Modify: `agent/runtime_bootstrap.ps1`, `agent/python_versions.json`
- Test: `tests/packaging/test_cheetah_installer.py`, `tests/test_agent_contracts.py`

**Interfaces:**
- Produces: `CheetahInstallerConfig(control_room_url, enrollment_token, runner_name, tags, capabilities, runtime_version)`; `build_cheetah_installer(config, output_dir) -> InstallerArtifact`; existing `gerar_instalador_agent_service(...)` delegates to the builder without changing its API response.

- [ ] **Step 1:** Write tests for URL/TLS validation, token non-disclosure, runner-name escaping, paths with spaces, supported runtime selection, missing/invalid binary hash, and unchanged API envelope; run and expect failure.
- [ ] **Step 2:** Extract the giant inline `.iss` string into the static SAVANNAZ template and pass non-secret build values through an escaped manifest.
- [ ] **Step 3:** Choose one runtime contract: the pinned embedded/bootstrap runtime owns Python; remove contradictory external-Python requirements and validate runtime integrity before service mutation.
- [ ] **Step 4:** Add branded enrollment, configuration, connectivity, install, health, and completion stages plus repair/re-enrollment/upgrade/diagnostic/uninstall entries.
- [ ] **Step 5:** Preserve atomic Agent/service/provider replacement, ACLs, rollback, exact enrollment semantics, and existing download response fields.
- [ ] **Step 6:** Run packaging and Agent contracts, compile Inno, and inspect the generated script/logs for token leakage.
- [ ] **Step 7:** Commit with message `feat: rebuild Runner installer as Savannaz Cheetah`.

### Task 5: Exercise installer lifecycle in clean Windows VMs

**Files:**
- Create: `packaging/windows/tests/Invoke-SavannazInstallerMatrix.ps1`
- Create: `docs/installers/SAVANNAZ_WINDOWS_TEST_MATRIX.md`

**Interfaces:**
- Consumes: Lion/Cheetah installer artifacts.
- Produces: machine-readable result JSON and human-readable matrix without secrets.

- [ ] **Step 1:** Implement matrix cases for fresh/dirty machines, interactive and supported silent install, occupied ports, offline install, non-ASCII path, standard/elevated users, local/external database, restart, repair, upgrade, injected failure, rollback, and uninstall.
- [ ] **Step 2:** Snapshot each clean VM before each destructive lifecycle case and use only synthetic credentials/data.
- [ ] **Step 3:** Run the matrix, verify services/readiness/UI/database persistence, and archive redacted logs plus hashes.
- [ ] **Step 4:** Mark code signing, SmartScreen reputation, or external-certificate tests blocked unless real authorized signing material is available; never fabricate a pass.
- [ ] **Step 5:** Commit with message `test: validate Savannaz Windows lifecycle`.
