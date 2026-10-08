# SAVANNAZ Native Experience Design

## Objective

Deliver a coherent SAVANNAZ product surface across Windows installers, runtime
contracts, authentication, and brand assets. Public experiences must contain no
DUET identity and must use the Horizon Teal design language without purple.

## Native installer architecture

Lion and Cheetah use a shared .NET 8 WPF shell published as self-contained
single-file Windows executables. The visible process runs without elevation;
an explicit install action launches a narrowly scoped elevated worker. Existing
verified payload, checksum, PowerShell lifecycle, backup, health, and rollback
logic remains the installation engine until it is replaced with equivalent
tested native services.

`Savannaz.Installer.Core` owns immutable plans, validation, step execution,
redaction, and progress events. `Savannaz.Installer.UI` owns a borderless,
keyboard-accessible dark shell and reusable controls. Product executables supply
only product metadata and product-specific steps. The UI never puts passwords or
tokens on a process command line, in logs, or in diagnostics.

The visual system uses Obsidian `#081310`, Canopy `#10231D`, Graphite
`#1B3029`, Horizon Teal `#55C8BE`, Signal Amber `#E4A84A`, Mist `#EAF4F0`,
and neutral shadows. The memorable element is the animated Horizon Circuit:
two operational paths converge through a protected node and continue as one.
Motion is 160-240 ms, purposeful, and disabled when Windows requests reduced
motion. Every control has visible focus and a minimum 40 px target.

Lion supports Express and Custom installation, local or external PostgreSQL,
port/path validation, service configuration, preflight, review, transactional
progress, health verification, repair, upgrade, diagnostics, and data-preserving
uninstall. Cheetah supports Control Room validation, masked enrollment, Runner
identity/capabilities, isolated runtime, service and Credential Provider setup,
connectivity verification, repair, re-enrollment, diagnostics, and uninstall.

## SAVANNAZ contract migration

All new contracts use `SAVANNAZ_*`, `savannaz://`, `.savannaz`,
`savannaz-release.json`, `savannaz-runtime.json`, and SAVANNAZ product names.
Public source comments, UI, logs, examples, CI artifact names, service names, and
new files contain no DUET brand.

One isolated compatibility module accepts legacy environment variables,
package manifests, theme storage, protocol registrations, and local application
paths for one migration release. It always prefers SAVANNAZ values, emits only
SAVANNAZ values, never exposes the old brand to the UI, and is covered by tests.
Applied database migrations are not rewritten. Credential Provider migration
keeps the existing CLSID only long enough to replace the old registration
atomically; the friendly name, DLL, scripts, logs, and installed paths become
SAVANNAZ Cheetah.

The repository passes an allowlist-based brand contract: remaining legacy text
is permitted only in the compatibility module, its upgrade tests, and immutable
historical migration identifiers. The allowlist is explicit and reviewed.

## Authentication and administrator bootstrap

Login is eager-loaded independently of protected application routes, so it never
shows a dashboard skeleton. It uses a responsive dark SAVANNAZ Lion composition:
an operational Horizon Circuit on desktop, a compact brand band on mobile, and a
form above the fold. Authentication distinguishes rejected credentials,
unreachable Control Room, timeout, forbidden origin, rate limiting, and unknown
server failure without exposing technical details.

Administrator provisioning is an idempotent CLI. It creates or updates a named
superadministrator, grants the complete permission catalog through the canonical
administrator role, accepts a password from a secure prompt or generates one,
and can write a one-time credential file outside the repository with restricted
ACL. It never prints secrets in ordinary logs. Local provisioning uses the
dedicated project PostgreSQL endpoint and never modifies unrelated system
databases.

## Brand system

The Horizon Circuit master mark replaces the current purple-containing mark. It
is constructed from two distinct routes, one protected junction, and one
forward signal. Lion, Cheetah, Weaver, Rhino, and Meerkat derive recognizable
glyphs from the same geometry instead of unrelated generic icons. SVG, React,
favicon, installer XAML, and generated installer artwork use one geometry and the
same semantic palette.

## Verification

Required local evidence includes .NET unit tests and Release publishes for both
installers, secret scanning of generated output, Python contract and migration
tests, frontend brand/lint/build/component/visual audits, browser review of login
in both themes and representative viewports, PowerShell parsing, full pytest,
and `git diff --check`. Clean-VM lifecycle, Authenticode trust, screen-reader
manual testing, and production connectivity remain release gates when the
required external infrastructure is unavailable.
