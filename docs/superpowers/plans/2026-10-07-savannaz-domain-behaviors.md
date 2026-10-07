# SAVANNAZ Domain Behaviors Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the operational behaviors that make SAVANNAZ consistent, auditable, resilient, and easy to use.

**Architecture:** Reuse the existing folder, activity, attachment, polling, and interaction contracts. Consolidate domain implementations behind shared presentation models while keeping backend authorization and persisted audit records authoritative.

**Tech Stack:** React/TypeScript, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Markdown-safe rendering, Playwright Core, pytest.

**Spec:** `docs/superpowers/specs/2026-10-07-savannaz-platform-rebrand-installers-design.md`

## Global Constraints

- Backend permissions remain authoritative and RBAC resources are not renamed.
- Attachment content is authenticated, project-scoped, type/size validated, and never exposed by storage path.
- `ProjectStageHistory` is the authoritative Kanban movement audit.
- Mutation feedback remains until dismissal or successful retry; catalog refresh must not erase it.
- Folder selection and stale data may be preserved only for the same domain context.

## Review Focus

- Clicking blank space in a folder row selects it while expand/menu buttons perform only their own action.
- Moving a project records exactly one audit entry with actor, timestamp, source, and destination, including keyboard moves and retry behavior.
- Malicious Markdown/URLs/filenames render as inert text or rejected input rather than executable content.
- Device creation failure remains visible through polling refreshes and exposes an actionable retry without duplicate registration.
- Out-of-order responses cannot replace newer filters, folder selection, or form drafts.

---

### Task 1: Unify published and library folder trees

**Files:**
- Create: `frontend/src/components/ui/tree/types.ts`
- Create: `frontend/src/components/ui/tree/buildTreeView.ts`
- Modify: `frontend/src/components/ui/FolderTreeToolbar.tsx`, `FolderEditorDialog.tsx`, `folder-tree.css`
- Modify: `frontend/src/components/robots/RobotFolderTree.tsx`, `RobotFolderNode.tsx`
- Modify: `frontend/src/components/libraries/catalog/LibraryCatalogTree.tsx`, `LibraryCatalogExplorer.tsx`
- Test: `frontend/scripts/component-audit.mjs`, `frontend/scripts/visual-check.mjs`

**Interfaces:**
- Produces: `TreeItem { id, parentId, name, count, disabled? }`; `TreeViewNode<T>`; `buildTreeView(items, query, expandedIds, selectedId)` returning sorted visible nodes and ancestor context.

- [ ] **Step 1:** Add contract cases for deep nesting, duplicate names under different parents, long labels, search ancestors, selection after collapse, full-row hit area, menu propagation, keyboard arrows, and read-only actions; run and expect failure.
- [ ] **Step 2:** Implement the pure tree-view transformation and use it in both catalog adapters.
- [ ] **Step 3:** Align row semantics with `role=treeitem`, `aria-level`, `aria-expanded`, `aria-selected`, and roving focus; reserve explicit expand and menu controls.
- [ ] **Step 4:** Reuse `FolderEditorDialog` for create/rename destination preview in both domains while preserving their API services.
- [ ] **Step 5:** Run component/visual audits for robots and libraries in light/dark at 390 and 1440.
- [ ] **Step 6:** Commit with message `refactor: unify hierarchical catalogs`.

### Task 2: Guarantee Kanban movement audit and layout behavior

**Files:**
- Modify: `development/workflow_service.py`, `development/projects_service.py`
- Modify: `api/development.py`
- Modify: `frontend/src/hooks/development/useDevelopmentKanban.ts`
- Modify: `frontend/src/components/development/kanban/{KanbanBoard,KanbanColumn,KanbanCard,CardDetailsPanel}.tsx`
- Modify: `frontend/src/styles/automations.css`
- Test: `tests/test_development_activity.py`
- Test: `frontend/scripts/workflow-audit.mjs`, `visual-check.mjs`

**Interfaces:**
- Consumes: persisted `ProjectStageHistory` and current project activity feed.
- Produces: one normalized `stage_move` activity item with actor, `occurred_at`, `from_stage`, `to_stage`, and project identity.

- [ ] **Step 1:** Add backend tests asserting one history row per successful move, no row on rejected/no-op move, actor attribution, source/destination, and stable retry behavior; run and expect uncovered assertions to fail.
- [ ] **Step 2:** Make movement and history persistence atomic and return the normalized activity payload without changing existing success/error envelopes.
- [ ] **Step 3:** Render system movement events distinctly from user comments in the details activity feed.
- [ ] **Step 4:** Add safe inline padding before the first and after the last Kanban column, a visible horizontal-scroll affordance, and keyboard-accessible movement actions.
- [ ] **Step 5:** Run backend activity tests and Kanban workflow/visual cases at 320, 390, 768, and 1440.
- [ ] **Step 6:** Commit with message `feat: make Kanban movement fully auditable`.

### Task 3: Harden rich comments and image attachments

**Files:**
- Modify: `frontend/src/components/ui/RichTextEditor.tsx`, `RichTextContent.tsx`
- Modify: `frontend/src/components/development/kanban/CardCommentsSection.tsx`
- Modify: `development/comment_attachments_service.py`, `comment_attachment_storage.py`
- Modify: `api/development.py`
- Test: `tests/test_development_activity.py`
- Test: `frontend/scripts/component-audit.mjs`, `workflow-audit.mjs`

**Interfaces:**
- Consumes: existing Markdown text and `CardCommentAttachment` contracts.
- Produces: safe links (`http`/`https`), safe image references, authenticated attachment download, five-file/5 MB client limits mirrored by the server.

- [ ] **Step 1:** Add tests for script URLs, HTML injection, traversal filenames, MIME spoofing, oversize files, cross-project reads, unauthorized removal, five-file limit, and comment-draft preservation; run and verify failure where unimplemented.
- [ ] **Step 2:** Centralize URL and Markdown-node allowlists and render untrusted input without `dangerouslySetInnerHTML`.
- [ ] **Step 3:** Validate attachment signature, MIME, size, ownership, and project scope before storage and download; return controlled error codes.
- [ ] **Step 4:** Preserve editor content and successfully uploaded attachments across recoverable submit failures; prevent duplicate submits while busy.
- [ ] **Step 5:** Run backend tests and browser keyboard/upload/link/image cases.
- [ ] **Step 6:** Commit with message `feat: secure rich project collaboration`.

### Task 4: Make Device registration failure-resilient

**Files:**
- Modify: `frontend/src/hooks/agents/useAgentsData.ts`
- Modify: `frontend/src/components/agents/AgentCreatePanel.tsx`, `AgentsList.tsx`
- Modify: `frontend/src/components/ui/FeedbackBanner.tsx`
- Modify: `agents/registration_service.py`, `api/agents.py`
- Test: `tests/test_agent_contracts.py`, `tests/test_api_error_safety.py`
- Test: `frontend/scripts/visual-check.mjs`, `workflow-audit.mjs`

**Interfaces:**
- Produces: discriminated create state `idle | validating | submitting | accepted | provisioned | failed`; persistent `MutationFailure { code, message, requestId?, retryable }`.

- [ ] **Step 1:** Add tests distinguishing validation, connection, token-key readiness, server rejection, accepted, and provisioned states; assert catalog polling cannot clear `failed`; run and expect failure.
- [ ] **Step 2:** Refactor the hook so catalog refresh state and create-mutation state have separate owners and stale requests are ignored/aborted.
- [ ] **Step 3:** Map controlled backend error codes to actionable PT-BR messages while logging only correlation-safe technical context.
- [ ] **Step 4:** Keep the failure banner until dismissal or successful retry and prevent duplicate registration while a request is pending.
- [ ] **Step 5:** Run agent/API tests plus the persistent-error visual case for at least three polling intervals.
- [ ] **Step 6:** Commit with message `fix: preserve actionable device registration failures`.

### Task 5: Normalize remote data and operational feedback

**Files:**
- Modify: domain hooks under `frontend/src/hooks/{dashboard,executions,history,schedules,logs,roles,users,vault}`
- Modify: corresponding panels/tables under `frontend/src/components`
- Modify: `frontend/src/hooks/async/usePollingTask.ts`
- Test: `frontend/scripts/workflow-audit.mjs`, `performance-audit.mjs`, `visual-check.mjs`

**Interfaces:**
- Consumes: `usePollingTask`.
- Produces: consistent `initial-loading | ready | refreshing | empty | initial-error | stale-error` presentation across server-data pages.

- [ ] **Step 1:** Add workflow cases for initial failure, empty success, refresh failure with data, out-of-order response, route back/forward filters, and read-only permissions; run and record current failures.
- [ ] **Step 2:** Extend `usePollingTask` with request generation/cancellation and explicit stale-error metadata without overlapping polls.
- [ ] **Step 3:** Migrate each domain hook and preserve form drafts/selected context through same-context refreshes.
- [ ] **Step 4:** Standardize panel headers, counts, refresh status, empty/error actions, and live indicators through shared components.
- [ ] **Step 5:** Run workflow, visual, and performance audits; verify no polling overlap or avoidable page-wide rerender regression.
- [ ] **Step 6:** Commit with message `refactor: normalize Savannaz remote states`.
