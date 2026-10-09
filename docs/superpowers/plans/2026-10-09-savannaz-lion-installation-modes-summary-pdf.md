# SAVANNAZ Lion Installation Modes and Summary PDF Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a zero-input Express installation, a destination-aware Custom installation, automatic free-port selection, and a validated SAVANNAZ-branded installation summary PDF.

**Architecture:** Evolve the shared WPF installer model with conditional steps and completion state, while keeping Lion-specific policy in focused resolver, destination, orchestration, and reporting classes. The elevated worker returns a sanitized structured result; the host uses an allowlisted summary model to persist a protected manifest and atomically render the PDF with PDFsharp/MigraDoc.

**Tech Stack:** .NET 8, WPF, PowerShell 5.1, xUnit, PDFsharp-MigraDoc-GDI 6.2.4, Python/pytest packaging contracts

**Spec:** `docs/superpowers/specs/2026-10-09-savannaz-lion-installation-modes-summary-pdf-design.md`

## Global Constraints

- Express installation has no editable configuration fields.
- Preferred ports are Lion `9000` and PostgreSQL `5432`; automatic ranges are `9000–9099` and `5432–5531`.
- Custom installation allows explicit destination, port, database, and administrator configuration.
- The default destination remains `C:\Program Files\Savannaz\Lion`.
- The completion PDF is `<effective-install-path>\SAVANNAZ-Lion-Installation-Summary.pdf`.
- Secrets, tokens, keys, full connection strings, secret files, and secret command-line values must never enter the summary model, PDF, manifest, logs, or diagnostics.
- PDF generation is offline and native with `PDFsharp-MigraDoc-GDI` version `6.2.4`, compatible with the existing `net8.0-windows` target.
- A healthy installation is not rolled back solely because report generation failed; it enters a recoverable report-pending state.
- The installer does not show complete success or enable Finish until the PDF exists and validates.
- Existing repair/update behavior and Cheetah installer behavior must remain compatible.
- All implementation changes use TDD and focused commits.

## Review Focus

- A preferred port becomes occupied between review and preflight: Express reallocates and retries at most three times without starting a partial installation.
- A custom path contains spaces, Portuguese characters, or a non-existent final directory: it normalizes and installs when its existing parent is a writable local fixed volume.
- A previous SAVANNAZ installation owns the configured ports: repair reuses only ports proven to belong to managed SAVANNAZ services.
- PDF generation fails after services are healthy: services remain installed, Finish stays disabled, and retry regenerates the report from the protected allowlisted manifest.
- A secret resembles normal text or appears in worker output: only allowlisted fields reach the manifest/report and diagnostic text still passes through `Redactor`.

---

## File Structure

### Create

- `installers/src/Savannaz.Lion.Setup/LionPortAllocator.cs` — deterministic Express port resolution.
- `installers/src/Savannaz.Lion.Setup/LionInstallDestinationValidator.cs` — path normalization, volume, capacity, and write checks.
- `installers/src/Savannaz.Lion.Setup/LionWorkerResult.cs` — sanitized worker result and JSON parsing.
- `installers/src/Savannaz.Lion.Setup/LionInstallationSummary.cs` — allowlisted summary records and factory.
- `installers/src/Savannaz.Lion.Setup/LionInstallationSummaryStore.cs` — protected JSON manifest and atomic promotion.
- `installers/src/Savannaz.Lion.Setup/LionInstallationSummaryPdfWriter.cs` — branded PDF rendering and validation.
- `installers/src/Savannaz.Lion.Setup/LionInstallCoordinator.cs` — retries, worker execution, report generation, and final state.
- `installers/tests/Savannaz.Lion.Setup.Tests/LionPortAllocatorTests.cs`
- `installers/tests/Savannaz.Lion.Setup.Tests/LionInstallDestinationValidatorTests.cs`
- `installers/tests/Savannaz.Lion.Setup.Tests/LionWorkerResultTests.cs`
- `installers/tests/Savannaz.Lion.Setup.Tests/LionInstallationSummaryTests.cs`
- `installers/tests/Savannaz.Lion.Setup.Tests/LionInstallCoordinatorTests.cs`

### Modify

- `installers/src/Savannaz.Installer.UI/InstallerViewModel.cs` — conditional steps, field presentation, run and completion state.
- `installers/src/Savannaz.Installer.UI/InstallerShell.xaml` — Express summary, path picker, progress, and completion surfaces.
- `installers/src/Savannaz.Installer.UI/InstallerShell.xaml.cs` — folder selection and completion actions.
- `installers/src/Savannaz.Installer.UI/Themes/InstallerTheme.xaml` — reusable summary/completion card styles.
- `installers/src/Savannaz.Installer.Core/InstallationRunner.cs` — enriched success/reference contract without breaking Cheetah.
- `installers/src/Savannaz.Lion.Setup/LionPlanFactory.cs` — separate Express and Custom experiences.
- `installers/src/Savannaz.Lion.Setup/LionWorker.cs` — structured result parsing.
- `installers/src/Savannaz.Lion.Setup/native-install-worker.ps1` — sanitized final facts and error code output.
- `installers/src/Savannaz.Lion.Setup/App.xaml.cs` — coordinator integration and non-closing completion flow.
- `installers/src/Savannaz.Lion.Setup/Savannaz.Lion.Setup.csproj` — PDF package reference.
- `installers/tests/Savannaz.Installer.UI.Tests/InstallerViewModelTests.cs`
- `installers/tests/Savannaz.Lion.Setup.Tests/LionSetupTests.cs`
- `tests/packaging/test_lion_installer_contract.py`
- `docs/installers/SAVANNAZ_LION_OPERATOR_GUIDE.md`
- `docs/installers/SAVANNAZ_WINDOWS_TEST_MATRIX.md`

---

### Task 1: Deterministic Express port allocation

**Files:**
- Create: `installers/src/Savannaz.Lion.Setup/LionPortAllocator.cs`
- Create: `installers/tests/Savannaz.Lion.Setup.Tests/LionPortAllocatorTests.cs`
- Modify: `installers/src/Savannaz.Lion.Setup/LionPlanFactory.cs:13-67`

**Interfaces:**
- Produces: `PortSelection(int PreferredPort, int EffectivePort)`, `LionPortResolution(PortSelection Http, PortSelection Database)`, `PortResolutionResult(bool Succeeded, LionPortResolution? Resolution, string Error)`, and `LionPortAllocator.Resolve(Func<int, bool> isPortAvailable) -> PortResolutionResult`.
- Consumes: existing managed-port detection from `LionPlanFactory.Validate`.

- [ ] **Step 1: Write failing allocation tests**

Add tests named `Resolve_UsesPreferredPortsWhenAvailable`, `Resolve_SelectsNextAvailablePortsWithoutCollision`, `Resolve_FailsWhenEitherRangeIsExhausted`, and `CreateExpress_UsesResolvedEffectivePorts`. Assert exact preferred/effective values, including `9001` and `5434` for simulated conflicts.

- [ ] **Step 2: Run the focused tests and verify failure**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj --filter FullyQualifiedName~LionPortAllocatorTests`

Expected: FAIL because `LionPortAllocator` and its records do not exist.

- [ ] **Step 3: Implement the allocator and Express plan integration**

Implement `Resolve` as a deterministic ascending scan of `9000..9099` and `5432..5531`; exclude the chosen HTTP port from the database candidate set. Add `LionPlanFactory.CreateExpressResolved(Func<int, bool> isPortAvailable) -> (InstallPlan Plan, LionPortResolution Ports)` and keep `Create(InstallMode.Express)` backward compatible.

- [ ] **Step 4: Run Lion setup tests**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Lion.Setup/LionPortAllocator.cs installers/src/Savannaz.Lion.Setup/LionPlanFactory.cs installers/tests/Savannaz.Lion.Setup.Tests/LionPortAllocatorTests.cs
git commit -m "feat(installer): resolve Lion express ports automatically"
```

### Task 2: Safe Custom destination selection and validation

**Files:**
- Create: `installers/src/Savannaz.Lion.Setup/LionInstallDestinationValidator.cs`
- Create: `installers/tests/Savannaz.Lion.Setup.Tests/LionInstallDestinationValidatorTests.cs`
- Modify: `installers/src/Savannaz.Lion.Setup/LionPlanFactory.cs:49-67`

**Interfaces:**
- Produces: `InstallDestinationProbe(string NormalizedPath, DriveType DriveType, long AvailableBytes, bool CanWrite)` and `DestinationValidationResult(bool Succeeded, string NormalizedPath, long AvailableBytes, string Message)`.
- Produces: `LionInstallDestinationValidator.Validate(string path, long requiredBytes, Func<string, InstallDestinationProbe> probe) -> DestinationValidationResult`.

- [ ] **Step 1: Write failing destination tests**

Cover the default Program Files path, a missing final directory with a writable parent, spaces/Portuguese characters, relative paths, drive roots, remote/removable volumes, insufficient space, forbidden temporary/system locations, and denied writes.

- [ ] **Step 2: Run the focused tests and verify failure**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj --filter FullyQualifiedName~LionInstallDestinationValidatorTests`

Expected: FAIL because the validator types do not exist.

- [ ] **Step 3: Implement validation and connect it to Custom plan validation**

Normalize with `Path.GetFullPath`, inspect the nearest existing parent, require `DriveType.Fixed`, require `requiredBytes`, and use a create/delete probe file only through the injected production probe. Return Portuguese actionable messages without logging the probe contents.

- [ ] **Step 4: Run destination and existing Lion validation tests**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Lion.Setup/LionInstallDestinationValidator.cs installers/src/Savannaz.Lion.Setup/LionPlanFactory.cs installers/tests/Savannaz.Lion.Setup.Tests/LionInstallDestinationValidatorTests.cs
git commit -m "feat(installer): validate custom Lion destinations"
```

### Task 3: Conditional Express and Custom wizard model

**Files:**
- Modify: `installers/src/Savannaz.Installer.UI/InstallerViewModel.cs:7-188`
- Modify: `installers/src/Savannaz.Lion.Setup/LionPlanFactory.cs:70-117`
- Modify: `installers/tests/Savannaz.Installer.UI.Tests/InstallerViewModelTests.cs`
- Modify: `installers/tests/Savannaz.Lion.Setup.Tests/LionSetupTests.cs`

**Interfaces:**
- Produces: `InstallerStepScope { All, Express, Custom }` and `InstallerFieldPresentation { Text, Secret, Choice, ReadOnly, Path }`.
- Produces: `InstallerViewModel.VisibleSteps`, `InstallerViewModel.SelectedMode`, `InstallerViewModel.SelectMode(InstallMode mode)`, and run states `Configuring`, `Installing`, `ReportPending`, `Complete`, `Failed`.
- Consumes: Task 1 `LionPortResolution` and Task 2 normalized destination.

- [ ] **Step 1: Write failing workflow tests**

Assert that Express exposes only mode, read-only automatic summary, review, progress, and completion; contains zero editable fields after mode selection; Custom exposes destination/network/database/identity; Back preserves values; and Cheetah steps remain visible.

- [ ] **Step 2: Run UI and Lion workflow tests and verify failure**

Run: `dotnet test installers/Savannaz.Installers.sln --filter "FullyQualifiedName~InstallerViewModelTests|FullyQualifiedName~LionSetupTests"`

Expected: FAIL because scopes, presentations, and run states are absent.

- [ ] **Step 3: Implement conditional steps and refactor `CreateExperience`**

Visible navigation must be derived from the selected mode; navigation indexes operate on `VisibleSteps`, while all step definitions remain available for plan capture. Express read-only fields show effective path, database mode, preferred/effective ports, and administrator name. Custom uses `Path` presentation for `installPath`.

- [ ] **Step 4: Run all .NET installer tests**

Run: `dotnet test installers/Savannaz.Installers.sln`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Installer.UI/InstallerViewModel.cs installers/src/Savannaz.Lion.Setup/LionPlanFactory.cs installers/tests/Savannaz.Installer.UI.Tests/InstallerViewModelTests.cs installers/tests/Savannaz.Lion.Setup.Tests/LionSetupTests.cs
git commit -m "feat(installer): separate express and custom Lion journeys"
```

### Task 4: Premium wizard, destination picker, progress, and completion surfaces

**Files:**
- Modify: `installers/src/Savannaz.Installer.UI/InstallerShell.xaml:79-270`
- Modify: `installers/src/Savannaz.Installer.UI/InstallerShell.xaml.cs:5-48`
- Modify: `installers/src/Savannaz.Installer.UI/Themes/InstallerTheme.xaml`
- Modify: `installers/tests/Savannaz.Installer.UI.Tests/InstallerViewModelTests.cs`

**Interfaces:**
- Consumes: Task 3 `VisibleSteps`, field presentation, and run state.
- Produces: `InstallerShell.InstallPathSelected`, `InstallerShell.OpenApplicationRequested`, `OpenInstallFolderRequested`, `OpenSummaryRequested`, `RetrySummaryRequested`, and `FinishRequested` events.

- [ ] **Step 1: Write failing XAML/UI contract tests**

Assert `ItemsSource="{Binding VisibleSteps}"`, read-only summary cards, `OpenFolderDialog`, accessible names for path selection and completion actions, no editable Express container when `Presentation=ReadOnly`, and Finish disabled during `ReportPending`.

- [ ] **Step 2: Run UI tests and verify failure**

Run: `dotnet test installers/tests/Savannaz.Installer.UI.Tests/Savannaz.Installer.UI.Tests.csproj`

Expected: FAIL on the new shell contract assertions.

- [ ] **Step 3: Implement the WPF surfaces**

Use the existing Horizon Circuit palette; add compact configuration cards, path picker, dedicated progress stage, completion hero, status rail, and action buttons. Use `Microsoft.Win32.OpenFolderDialog`; keep keyboard focus, automation names, high contrast, and reduced motion behavior.

- [ ] **Step 4: Run UI tests and compile both native installers**

Run: `dotnet test installers/tests/Savannaz.Installer.UI.Tests/Savannaz.Installer.UI.Tests.csproj; dotnet build installers/Savannaz.Installers.sln -c Release`

Expected: PASS and build success with zero errors.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Installer.UI/InstallerShell.xaml installers/src/Savannaz.Installer.UI/InstallerShell.xaml.cs installers/src/Savannaz.Installer.UI/Themes/InstallerTheme.xaml installers/tests/Savannaz.Installer.UI.Tests/InstallerViewModelTests.cs
git commit -m "feat(installer): add premium Lion setup and completion surfaces"
```

### Task 5: Structured, sanitized worker result

**Files:**
- Create: `installers/src/Savannaz.Lion.Setup/LionWorkerResult.cs`
- Create: `installers/tests/Savannaz.Lion.Setup.Tests/LionWorkerResultTests.cs`
- Modify: `installers/src/Savannaz.Lion.Setup/LionWorker.cs:6-49`
- Modify: `installers/src/Savannaz.Lion.Setup/native-install-worker.ps1:1-94`
- Modify: `installers/src/Savannaz.Installer.Core/InstallationRunner.cs:3-13`

**Interfaces:**
- Produces: `LionServiceFact(string Name, string DisplayName, string StartMode, string State)`.
- Produces: `LionInstallationFacts(string InstallPath, int HttpPort, string DatabaseMode, string DatabaseHost, int DatabasePort, string DatabaseName, string DatabaseUser, string AdminUsername, IReadOnlyList<LionServiceFact> Services, bool HealthCheckPassed)`.
- Produces: `LionWorkerResult(InstallationResult Outcome, string ErrorCode, LionInstallationFacts? Facts)` and `LionWorkerResultParser.Parse(string stdout, string stderr, int exitCode, IEnumerable<string> secrets)`.

- [ ] **Step 1: Write failing parser and secret-boundary tests**

Test success facts, `port_in_use`, malformed output, mixed script output plus final JSON, Portuguese characters, and a synthetic password in stdout/stderr. Assert the parsed safe message contains no synthetic secret.

- [ ] **Step 2: Run focused worker tests and verify failure**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj --filter FullyQualifiedName~LionWorkerResultTests`

Expected: FAIL because result types/parser do not exist.

- [ ] **Step 3: Emit and parse one final allowlisted JSON envelope**

The PowerShell worker must emit `success`, `code`, and allowlisted `facts` after superadmin provisioning and health checks. It must not serialize `$secrets`, settings objects, environment variables, or connection strings. `LionWorker.RunAsync` returns `Task<LionWorkerResult>`.

- [ ] **Step 4: Run .NET and packaging contract tests**

Run: `dotnet test installers/Savannaz.Installers.sln; python -m pytest tests/packaging/test_lion_installer_contract.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Installer.Core/InstallationRunner.cs installers/src/Savannaz.Lion.Setup/LionWorkerResult.cs installers/src/Savannaz.Lion.Setup/LionWorker.cs installers/src/Savannaz.Lion.Setup/native-install-worker.ps1 installers/tests/Savannaz.Lion.Setup.Tests/LionWorkerResultTests.cs tests/packaging/test_lion_installer_contract.py
git commit -m "feat(installer): return sanitized Lion installation facts"
```

### Task 6: Allowlisted manifest and branded PDF writer

**Files:**
- Create: `installers/src/Savannaz.Lion.Setup/LionInstallationSummary.cs`
- Create: `installers/src/Savannaz.Lion.Setup/LionInstallationSummaryStore.cs`
- Create: `installers/src/Savannaz.Lion.Setup/LionInstallationSummaryPdfWriter.cs`
- Create: `installers/tests/Savannaz.Lion.Setup.Tests/LionInstallationSummaryTests.cs`
- Modify: `installers/src/Savannaz.Lion.Setup/Savannaz.Lion.Setup.csproj`

**Interfaces:**
- Consumes: Task 5 `LionInstallationFacts`.
- Produces: immutable allowlisted `LionInstallationSummary` and `LionInstallationSummaryFactory.Create(InstallPlan plan, LionInstallationFacts facts, string productVersion, string installerVersion, DateTimeOffset startedAt, TimeSpan duration, string reference) -> LionInstallationSummary`.
- Produces: `ILionInstallationSummaryStore.SaveAsync(LionInstallationSummary summary, CancellationToken) -> Task<string>` returning the protected manifest path.
- Produces: `ILionInstallationSummaryPdfWriter.WriteAsync(LionInstallationSummary summary, string destination, CancellationToken) -> Task<string>` returning the validated final PDF path.

- [ ] **Step 1: Write failing summary, manifest, and PDF tests**

Assert the summary type has no password/token/key/connection-string property; JSON contains only approved fields; manifest writes atomically; PDF destination has the exact filename; output begins `%PDF-`, has at least one page, includes document metadata, survives long Portuguese values, and failed rendering leaves no final file.

- [ ] **Step 2: Run focused summary tests and verify failure**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj --filter FullyQualifiedName~LionInstallationSummaryTests`

Expected: FAIL because summary/store/writer do not exist.

- [ ] **Step 3: Add PDFsharp/MigraDoc and implement the allowlisted report pipeline**

Add `<PackageReference Include="PDFsharp-MigraDoc-GDI" Version="6.2.4" />`. Build an A4 light Horizon Circuit document with SAVANNAZ/Lion header, status hero, configuration cards, service table, health result, operational guidance, footer reference, pagination, and SHA-256 of the canonical sanitized JSON. Write to a same-volume temporary file, reopen to verify header/page count, then atomically replace the final path.

- [ ] **Step 4: Run tests and create a synthetic preview PDF**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj`

Expected: PASS and a test fixture PDF generated only inside the test temporary directory.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Lion.Setup/Savannaz.Lion.Setup.csproj installers/src/Savannaz.Lion.Setup/LionInstallationSummary.cs installers/src/Savannaz.Lion.Setup/LionInstallationSummaryStore.cs installers/src/Savannaz.Lion.Setup/LionInstallationSummaryPdfWriter.cs installers/tests/Savannaz.Lion.Setup.Tests/LionInstallationSummaryTests.cs
git commit -m "feat(installer): generate branded Lion installation summary"
```

### Task 7: Installation coordinator, retries, and report-pending recovery

**Files:**
- Create: `installers/src/Savannaz.Lion.Setup/LionInstallCoordinator.cs`
- Create: `installers/tests/Savannaz.Lion.Setup.Tests/LionInstallCoordinatorTests.cs`
- Modify: `installers/src/Savannaz.Lion.Setup/App.xaml.cs:8-83`
- Modify: `installers/src/Savannaz.Installer.UI/InstallerViewModel.cs`
- Modify: `installers/src/Savannaz.Installer.UI/InstallerShell.xaml.cs`

**Interfaces:**
- Consumes: Task 1 allocator, Task 5 worker result, Task 6 store/writer.
- Produces: `LionInstallOutcome(InstallerRunState State, InstallPlan EffectivePlan, LionInstallationFacts? Facts, string SummaryPath, string SafeMessage, string Reference)`.
- Produces: `LionInstallCoordinator.InstallAsync(InstallPlan plan, IProgress<InstallationProgress> progress, CancellationToken cancellationToken) -> Task<LionInstallOutcome>` and `RetrySummaryAsync(LionInstallOutcome outcome, CancellationToken) -> Task<LionInstallOutcome>`.

- [ ] **Step 1: Write failing coordinator tests**

Cover success, two consecutive `port_in_use` results followed by success, retry limit of three, Custom never auto-changing user-selected ports, worker failure, PDF failure producing `ReportPending`, retry success producing `Complete`, and summary factory receiving effective ports rather than preferred ports.

- [ ] **Step 2: Run focused coordinator tests and verify failure**

Run: `dotnet test installers/tests/Savannaz.Lion.Setup.Tests/Savannaz.Lion.Setup.Tests.csproj --filter FullyQualifiedName~LionInstallCoordinatorTests`

Expected: FAIL because the coordinator does not exist.

- [ ] **Step 3: Implement orchestration and replace modal-success shutdown**

Move installation orchestration out of `App.xaml.cs`. Express retries only when `ErrorCode == "port_in_use"`, before a worker reports persistent mutation, with a maximum of three attempts. Persist the sanitized manifest before rendering. Feed completion properties into the shared view model; do not close the shell automatically.

- [ ] **Step 4: Run all installer tests**

Run: `dotnet test installers/Savannaz.Installers.sln`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Lion.Setup/LionInstallCoordinator.cs installers/src/Savannaz.Lion.Setup/App.xaml.cs installers/src/Savannaz.Installer.UI/InstallerViewModel.cs installers/src/Savannaz.Installer.UI/InstallerShell.xaml.cs installers/tests/Savannaz.Lion.Setup.Tests/LionInstallCoordinatorTests.cs
git commit -m "feat(installer): coordinate resilient Lion setup completion"
```

### Task 8: Completion actions, packaging contracts, and operator documentation

**Files:**
- Modify: `installers/src/Savannaz.Installer.UI/InstallerShell.xaml`
- Modify: `installers/src/Savannaz.Installer.UI/InstallerShell.xaml.cs`
- Modify: `installers/tests/Savannaz.Installer.UI.Tests/InstallerViewModelTests.cs`
- Modify: `tests/packaging/test_lion_installer_contract.py`
- Modify: `docs/installers/SAVANNAZ_LION_OPERATOR_GUIDE.md`
- Modify: `docs/installers/SAVANNAZ_WINDOWS_TEST_MATRIX.md`

**Interfaces:**
- Consumes: Task 7 completion outcome and report retry.
- Produces: safe shell-open actions for application URL, install folder, PDF, and Finish.

- [ ] **Step 1: Write failing completion and packaging tests**

Assert buttons are visible only in appropriate states; shell-open uses `ProcessStartInfo.UseShellExecute = true`; paths/URL come from the effective outcome; Finish is disabled for `Installing` and `ReportPending`; the packaging contract requires `PDFsharp-MigraDoc-GDI`, the summary filename, structured worker facts, and no secret keys in summary serialization.

- [ ] **Step 2: Run UI and packaging tests and verify failure**

Run: `dotnet test installers/tests/Savannaz.Installer.UI.Tests/Savannaz.Installer.UI.Tests.csproj; python -m pytest tests/packaging/test_lion_installer_contract.py -q`

Expected: FAIL on the new completion/package assertions.

- [ ] **Step 3: Implement actions and document Express/Custom/report recovery**

Open only normalized known targets. Document automatic port changes, Custom destination requirements, report location/content, secrets exclusion, report-pending retry, repair behavior, and artifact signature status.

- [ ] **Step 4: Run the complete automated suite**

Run: `dotnet test installers/Savannaz.Installers.sln; python -m pytest tests/packaging -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add installers/src/Savannaz.Installer.UI/InstallerShell.xaml installers/src/Savannaz.Installer.UI/InstallerShell.xaml.cs installers/tests/Savannaz.Installer.UI.Tests/InstallerViewModelTests.cs tests/packaging/test_lion_installer_contract.py docs/installers/SAVANNAZ_LION_OPERATOR_GUIDE.md docs/installers/SAVANNAZ_WINDOWS_TEST_MATRIX.md
git commit -m "docs(installer): complete Lion setup and report workflow"
```

### Task 9: Artifact, PDF visual QA, and release evidence

**Files:**
- Modify only if validation finds a defect in files owned by Tasks 1–8.
- Produce locally ignored artifacts under the existing installer output/test-evidence directories.

**Interfaces:**
- Consumes: complete implementation.
- Produces: validated unsigned development installer, SHA-256, rendered PDF evidence, and explicit release boundary.

- [ ] **Step 1: Run source hygiene and full regression checks**

Run: `git diff --check; dotnet test installers/Savannaz.Installers.sln; python -m pytest tests/packaging -q`

Expected: no whitespace errors; all tests pass.

- [ ] **Step 2: Build the native Lion installer from a verified bundle**

Use the repository's `installer_tooling.windows.lion.build_installer` native path and a fresh output directory. Confirm the artifact name matches `SAVANNAZ-Lion-Setup-<version>-win-x64.exe`, record size and SHA-256, and preserve the `development-unsigned` label unless a trusted certificate is supplied.

- [ ] **Step 3: Exercise both flows on disposable local inputs**

Validate Express with preferred ports, Express with `9000` and `5432` deliberately occupied, and Custom with a temporary path containing spaces. Confirm no real production data or credentials are used.

- [ ] **Step 4: Render and inspect the generated Summary PDF**

Generate a synthetic completed-install summary, render every page to PNG with `pdftoppm -png`, inspect for clipping, overflow, broken accents, inconsistent spacing, brand mismatch, and unreadable contrast, then correct and rerun focused tests if needed.

- [ ] **Step 5: Run the Windows installer matrix in dry-run and eligible local modes**

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File packaging/windows/tests/Invoke-SavannazInstallerMatrix.ps1` with the supported dry-run parameters first. Execute destructive installation cases only against the explicit disposable test target.

Expected: all eligible checks pass; unavailable signing or clean-VM cases are reported as unverified rather than passed.

- [ ] **Step 6: Commit any validation corrections**

```powershell
git add <only-files-corrected-by-validation>
git commit -m "fix(installer): close Lion setup validation findings"
```

Skip this commit when no correction was required.

---

## Final Verification Gate

- [ ] `git status --short` contains no unintended files.
- [ ] `git diff --check` succeeds.
- [ ] All four .NET installer test projects pass.
- [ ] All packaging tests pass.
- [ ] Express requires no editable value.
- [ ] Automatic port replacement is visible and reflected in the effective plan and PDF.
- [ ] Custom destination selection works with spaces and Portuguese characters.
- [ ] PDF exists in the effective installation directory and reopens successfully.
- [ ] Manifest and PDF contain no synthetic secrets used by tests.
- [ ] Cheetah installer tests still pass.
- [ ] Final executable hash, size, version, signing status, and validation boundary are reported.

