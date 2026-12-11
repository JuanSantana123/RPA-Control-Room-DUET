# Upstream integration audit

Date: 2026-10-07

Integrated source: `origin/main` at `f52814da3614ff8ffeaffd48b8cf0e899bfd958c`

Local recovery point: `safety/pre-savannaz-integration-20261007` at
`530a8694e306c76d675728dafec2e0162a5e05be`

## Scope

The upstream branch adds Templates, robot/project/library import and export,
external IDE integration, catalog and checkout refinements, additional
observability, database revisions, and a newer Runner runtime/installer flow.
The integration preserves the existing frontend reconstruction, modal, folder,
rich-comment, RBAC, scheduling, queue, Vault, and accessibility contracts.

## Artifact disposition

| Path | Classification | Decision | Reason |
| --- | --- | --- | --- |
| `backups/savannaz_before_alembic_20260926_202836.dump` | Generated database backup | Removed | Runtime data may contain operational information and is reproducible outside source control. |
| `cd` | Empty accidental file | Removed | No executable or documentation purpose. |
| `development/projects_service_old.py` | Obsolete source copy | Removed | Divergent copy of the active service; no references. Git history is the recovery mechanism. |
| `migracao_templates.py` | Parallel manual migration | Removed | Duplicates schema evolution now represented by Alembic revisions. |
| `INSTRUCOES.txt` | Obsolete delivery instructions | Removed | Contains machine-specific copy/replace steps and instructs use of the removed parallel migration. |
| `security/npm-audit.json` | Generated security evidence | Removed | Snapshot becomes stale; the release plan regenerates machine-readable evidence. |
| `security/python-environment-freeze.txt` | Generated environment snapshot | Removed | Records one workstation rather than the supported dependency contract. |
| `security/reports/*` | Generated raw scanner output | Removed | Large/stale output belongs in ignored release evidence, not product source. |
| `agent/SAVANNAZ-Cheetah.exe` (formerly `agent/RPA-Agent.exe`) | Required internal binary | Retained, blocked for release provenance | Rebuilt from the Runner source with PyInstaller and used by the Cheetah installer; checksum recorded in `security/binary-artifacts.json`. Rebuild/version provenance is still required before production release. |
| `agent/SAVANNAZ-Cheetah-Service.exe` (formerly `agent/RPA-Agent-Service.exe`) | Required internal binary | Retained, blocked for release provenance | Rebuilt from the Runner source with PyInstaller and registered as `SAVANNAZCheetahService`; checksum recorded. Rebuild/version provenance is still required. |
| `agent/tools/uv.exe` | Third-party runtime tool | Retained, blocked for version provenance | Required by `runtime_bootstrap.ps1`; checksum recorded. Exact upstream version/license bundle must be pinned before packaging. |
| `agent/runtime_bootstrap.ps1` | Runtime source | Retained | Auditable PowerShell source used to build the controlled Runner runtime. |
| `agent/python_versions.json` | Runtime configuration | Retained | Declares the supported Python choices consumed by the Runner flow. |

## Compatibility decisions

- The only merge conflict was `.gitignore`; local `.superpowers/` and
  `.worktrees/` exclusions and upstream `.venv-security/` were all preserved.
- Existing routes and RBAC resource identifiers remain unchanged.
- Upstream Alembic revisions remain the only schema migration path.
- Templates is accepted as a real feature but remains scheduled for decomposition
  and shared-component migration before the SAVANNAZ release.
- Required binaries are not executed during this integration audit.

## Validation boundary

This document records source integration and artifact disposition. Dependency,
frontend, backend, PostgreSQL migration, browser, and installer checks are
recorded separately as their corresponding workstream tasks run.
