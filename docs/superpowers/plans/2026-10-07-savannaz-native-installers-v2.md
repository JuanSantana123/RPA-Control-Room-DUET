# SAVANNAZ Native Installers V2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the visible Inno wizard with self-contained premium WPF installers for Lion and Cheetah while preserving verified lifecycle behavior.

**Architecture:** A shared .NET 8 core creates validated immutable install plans and redacted progress events; a shared WPF shell renders the SAVANNAZ dark experience; two thin product hosts provide metadata and lifecycle adapters. Existing PowerShell and verified payloads remain behind an elevated worker boundary.

**Tech Stack:** .NET 8, WPF, xUnit, PowerShell and the existing Python packaging toolchain. Inno templates remain transitional compatibility assets only.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-native-experience-design.md`

## Global Constraints

- Publish `win-x64`, self-contained, single-file artifacts.
- Never pass or log passwords, tokens, connection strings, or generated secrets.
- Preserve data by default during rollback and uninstall.
- Visible controls must be custom SAVANNAZ controls with keyboard focus and reduced-motion support.
- Keep Lion and Cheetah behavior and payloads separate while sharing the shell and core.

## Review Focus

- Invalid, reserved, occupied, and duplicate ports block progression with actionable messages.
- Elevation cancellation returns to review without losing non-secret choices.
- Worker failure produces rollback and a redacted diagnostic reference.
- Small displays and 200% scaling keep primary actions reachable.
- Cheetah enrollment tokens never appear in build workspaces, generated installer binaries, logs or process arguments. The final runtime configuration may persist the token only with SYSTEM/Administrators ACL because the service needs it to authenticate.

---

### Task 1: Installer Core Contracts

**Files:**
- Create: `installers/src/Savannaz.Installer.Core/*`
- Create: `installers/tests/Savannaz.Installer.Core.Tests/*`
- Create: `installers/Savannaz.Installers.sln`

**Interfaces:**
- Produces: `InstallPlan`, `InstallerProduct`, `InstallOption<T>`, `ValidationResult`, `IInstallationStep`, `IInstallationRunner`, `Redactor`.

- [x] Write xUnit tests for plan immutability, port validation, URL validation, redaction, ordered progress, cancellation, and rollback.
- [x] Run tests and confirm they fail because the contracts do not exist.
- [x] Implement the smallest core contracts and runner that satisfy the tests.
- [x] Run the core suite and confirm it passes.
- [x] Commit the task.

### Task 2: Shared WPF Experience

**Files:**
- Create: `installers/src/Savannaz.Installer.UI/*`
- Create: `installers/tests/Savannaz.Installer.UI.Tests/*`

**Interfaces:**
- Consumes: Task 1 contracts.
- Produces: `InstallerShell`, `InstallerViewModel`, `InstallerTheme`, `HorizonCircuit`, shared field/dialog/stepper/progress controls.

- [x] Write tests for navigation, validation blocking, secret clearing, reduced motion, and reachable actions.
- [x] Run tests and observe the expected failures.
- [x] Implement the custom borderless dark shell, branded dialogs and controls.
- [x] Run UI and core suites, render the shell and publish a smoke executable.
- [x] Commit the task.

### Task 3: Lion Host and Lifecycle Adapter

**Files:**
- Create: `installers/src/Savannaz.Lion.Setup/*`
- Create: `installers/tests/Savannaz.Lion.Setup.Tests/*`
- Modify: `installer_tooling/windows/lion/build_installer.py`

**Interfaces:**
- Consumes: Tasks 1-2 and `packaging/windows/lion/scripts/*.ps1`.
- Produces: a Lion Express/Custom plan and a deterministic self-contained artifact.

- [x] Write failing tests for Express/Custom defaults, PostgreSQL modes, command redaction, and artifact naming.
- [x] Implement the Lion host and lifecycle adapter.
- [x] Run tests, publish Release `win-x64`, and scan the artifact inputs for secrets.
- [x] Commit the task.

### Task 4: Cheetah Host and Lifecycle Adapter

**Files:**
- Create: `installers/src/Savannaz.Cheetah.Setup/*`
- Create: `installers/tests/Savannaz.Cheetah.Setup.Tests/*`
- Modify: `installer_tooling/windows/cheetah/build_installer.py`

**Interfaces:**
- Consumes: Tasks 1-2 and the existing Cheetah verified runtime.
- Produces: a Cheetah enrollment plan and deterministic self-contained artifact.

- [x] Write failing tests for URL safety, enrollment handling, service plan, and token isolation.
- [x] Implement the Cheetah host and adapter.
- [x] Run tests, publish Release `win-x64`, and scan output for the test token.
- [x] Commit the task.

### Task 5: Packaging and Evidence

**Files:**
- Modify: `packaging/windows/tests/Invoke-SavannazInstallerMatrix.ps1`
- Modify: `docs/installers/SAVANNAZ_WINDOWS_TEST_MATRIX.md`
- Modify: `docs/SAVANNAZ_RELEASE_EVIDENCE.md`

**Interfaces:**
- Consumes: Tasks 3-4 artifacts.
- Produces: repeatable build commands, hashes, signature status, and explicit external gates.

- [x] Add failing packaging contract assertions for both native hosts.
- [x] Update packaging entry points and test matrix.
- [x] Run .NET, Python packaging, PowerShell parser, publish, hash, and signature-status checks.
- [x] Record evidence without claiming VM or signing validation that was not run.
- [x] Commit the task.
