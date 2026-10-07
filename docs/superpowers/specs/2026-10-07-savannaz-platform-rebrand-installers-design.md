# SAVANNAZ platform rebrand and installers design

Date: 2026-10-07

Status: approved conversational design, pending written-spec review

Target repository: `RPA-Control-Room-DUET`

## 1. Purpose

Transform the public DUET product experience into the SAVANNAZ automation
ecosystem, apply the approved Horizon Weave V2 identity throughout the actual
application, integrate the current upstream work safely, and deliver two
production-oriented Windows installation experiences:

- SAVANNAZ Lion, the on-premises Control Room;
- SAVANNAZ Cheetah, the Automation Runner.

The result must be visually distinctive, usable in light and dark themes,
operationally safe, backward compatible with existing deployments, and
verifiable from source through the browser-served and installed artifacts.

## 2. Design intent

SAVANNAZ is a cohesive automation ecosystem rather than a collection of
unrelated tools. Its personality is precise, calm, technological, and premium.
It avoids safari imagery, literal animal mascots, generic blue SaaS styling,
decorative gradients, and excessive card-based composition.

The approved visual direction is **Horizon Weave V2**:

- an abstract woven `S` formed by a horizon path and an execution-flow path;
- small event nodes that connect the mark to observability and automation;
- mineral daylight surfaces in light mode;
- deep vegetal graphite surfaces in dark mode, without absolute black;
- olive and amber as brand signatures;
- restrained Horizon Teal for interaction, focus, and selected state;
- topographic flow lines used only where they encode journeys, queues, or
  operational movement;
- geometric interface typography with compact, readable operational density.

The light and dark themes are independently tuned experiences. Dark mode is not
a mechanical inversion of light mode.

## 3. Product architecture

The ecosystem has one public brand and five product responsibilities:

| Product | Public responsibility | Current functional scope |
| --- | --- | --- |
| SAVANNAZ Lion | Govern and orchestrate | overview, published automations, schedules, users, roles, policy entry points |
| SAVANNAZ Cheetah | Execute quickly and reliably | devices, runners, capacity, registration, runner lifecycle |
| SAVANNAZ Weaver | Build and evolve automations | projects, Kanban, templates, libraries, Studio entry points |
| SAVANNAZ Rhino | Protect secrets | Vault, credential folders, access boundaries, secret operations |
| SAVANNAZ Meerkat | Observe operations | live executions, history, logs, health, alerts, diagnostics |

Elephant is reserved. Zebra, Falcon, and Ant are future names and must not be
shown as active products until real capabilities exist.

The existing integrated `/automations` journey remains the main automation
workspace. Product identities clarify responsibility through contextual labels,
icons, and copy; they do not fragment the application into disconnected sites.

## 4. Compatibility boundary

The rebrand changes public presentation without blindly renaming technical
contracts. The following remain stable unless a separately tested compatibility
migration is justified:

- HTTP routes and API paths;
- database schemas, migration history, identifiers, and stored historical data;
- RBAC resource names and authorization decisions;
- environment variables, especially existing `DUET_*` keys;
- service names used by Windows services and deployment automation;
- Docker service names, internal DNS aliases, ports, volumes, and network names;
- agent enrollment, token, websocket, broker, and credential-provider contracts;
- imported package and library formats;
- audit-event identifiers and machine-consumed log fields.

Where useful, new `SAVANNAZ_*` aliases may be accepted alongside legacy keys,
with deterministic precedence, validation, and deprecation documentation. A
legacy key is not removed in this delivery.

Public metadata, titles, descriptions, UI copy, generated documents, downloads,
installer surfaces, and human-readable logs use SAVANNAZ terminology. Historical
records keep their original content when mutation would damage auditability.

## 5. Brand and design-system foundation

### 5.1 Assets

Create original SVG assets for:

- SAVANNAZ master mark and wordmark;
- monochrome, light-surface, dark-surface, compact, and favicon variants;
- Lion, Cheetah, Weaver, Rhino, and Meerkat product symbols derived from one
  shared geometric grammar;
- installer imagery that reuses the same mark rather than a separate identity.

Functional interface icons continue to use the existing coherent icon library.
Product symbols are not substituted for generic action icons.

### 5.2 Tokens

The semantic token layer owns color, typography, spacing, radii, borders,
elevation, focus, density, and motion. Components consume semantic roles rather
than hard-coded theme colors. Required roles include:

- canvas, raised, inset, interactive, overlay, and scrim surfaces;
- primary, secondary, muted, inverse, link, and disabled text;
- subtle, standard, strong, focus, and destructive borders;
- brand olive, amber, and interaction Horizon Teal;
- info, success, warning, danger, and neutral operational states;
- compact, standard, and comfortable control density;
- reduced-motion alternatives.

Focus contrast, state contrast, and both theme palettes target WCAG 2.2 AA.

### 5.3 Shared component contract

Shared primitives and compositions are corrected at their source and propagated
to consumers. The minimum audited families are:

- buttons, links, icon actions, segmented navigation, and action bars;
- search, text fields, selects, comboboxes, dates, times, toggles, uploads, and
  validation messages;
- page headers, section headers, breadcrumbs, tabs, and navigation;
- cards, statistics, badges, tables, lists, pagination, filters, and row actions;
- empty, loading, stale, refreshing, error, permission, and disconnected states;
- modal, drawer, menu, popover, tooltip, notification, and confirmation flows;
- folder trees, package catalog, Kanban boards, comments, logs, and charts.

Page-local duplicates migrate to shared contracts when behavior is genuinely
common. Legitimate domain differences use composition or explicit variants.

## 6. Application experience

### 6.1 Global shell

The shell displays the SAVANNAZ mark, the active product context, and a stable
navigation hierarchy. Page headers share one typography and spacing contract.
An action, live indicator, or decorative symbol appears only when the page has a
real corresponding capability or state.

Theme selection supports light, dark, and system preference. It persists as a
non-sensitive preference and does not flash the wrong theme at startup.

### 6.2 Automation workspace

`/automations` becomes the coherent bridge between governance, construction,
published packages, and reusable libraries. Its overview explains the lifecycle
and provides task-oriented entry points without duplicating each child page.

The construction area keeps Projects, Kanban, and Trash visually prominent and
keyboard accessible. Kanban columns receive balanced inline padding and safe
horizontal scroll boundaries. Moves record an immutable system comment with
actor, timestamp, origin, destination, and relevant item identity.

Comments support sanitized rich text, links, URLs, and image attachments. File
type, size, storage, authorization, malware-handling boundary, and deletion
behavior are explicit. User-authored HTML is never trusted directly.

Published automations and libraries use the same shared folder-tree model and
visual component. Entire folder rows are interactive; nested action menus stop
propagation and preserve their own accessible name. The tree supports nesting,
expand/collapse all, search, long names, keyboard navigation, selection, empty
branches, and permission-aware actions.

### 6.3 Operational modules

Executions, history, and schedules use the same page-header, grid-header, filter,
empty-state, refresh, error, and count patterns. Statistics fill their grid
without accidental blank slots and reflow intentionally at supported widths.
Live state is displayed only for truly live data.

Vault and access-profile detail panels center instructional empty states within
the usable content area at normal and low viewport heights. Search fields across
users, automation construction, Kanban, catalogs, Vault, and administration use
one shared field contract.

### 6.4 Modals and feedback

Every modal uses the shared portal, full-viewport dark scrim, backdrop blur,
surface geometry, header, scroll body, sticky footer, focus trap, Escape policy,
and focus restoration. Nested menus and select portals maintain correct stacking.

Persistent operation errors do not disappear on short timers. Transient success
feedback may time out, but failures remain until dismissed or resolved and offer
a useful recovery action. Device registration distinguishes validation failure,
connection failure, server rejection, accepted registration, and completed
provisioning.

## 7. State and integration model

- Local interaction state stays local to its component.
- Form drafts survive recoverable submission failures.
- Server state continues through the repository's established query/cache
  mechanism, with stable keys and mutation invalidation.
- Initial load, background refresh, empty data, initial failure, and refresh
  failure with stale data are separate states.
- Filters, sorting, pagination, and navigable views use URL state when useful and
  never place secrets in URLs or browser storage.
- Robot request acceptance, execution start, and execution completion remain
  distinct states. The client blocks accidental duplicate clicks but does not
  assume server idempotency.
- External data crossing changed boundaries is runtime-validated through the
  existing validation strategy.

No backend contract is replaced merely to support the visual transformation.
Backend changes are limited, backward compatible, and covered by contract tests.

## 8. Control Room installer: SAVANNAZ Lion

### 8.1 Packaging architecture

The Lion installer is a signed Windows bootstrapper that deploys a versioned,
offline-capable application bundle. The bundle includes immutable application
artifacts, configuration templates, checksums, migration tooling, health checks,
and uninstall/repair metadata. It must not clone a repository or depend on a
development toolchain at installation time.

### 8.2 Modes

**Express installation** uses safe defaults, validates port availability and
machine prerequisites, installs a local supported PostgreSQL deployment, creates
cryptographic secrets, configures services, and opens the local readiness page.

**Custom installation** allows the operator to choose installation/data paths,
HTTP and service ports, local versus external PostgreSQL, database connection
details, TLS/proxy options supported by the current architecture, service
account, backup location, and startup policy. Secrets are masked and never
written to general installer logs.

### 8.3 Lifecycle

The installer provides preflight, install, repair, upgrade, diagnostics export,
backup-aware uninstall, and rollback. A failed migration or failed readiness
check restores the prior version and configuration when rollback is safe. User
data is never removed by the default uninstall path.

The visual flow uses SAVANNAZ Lion branding, Horizon Weave light/dark-compatible
artwork, clear progress stages, plain-language errors, and an installation
summary that lists endpoints and next actions without exposing credentials.

## 9. Runner installer: SAVANNAZ Cheetah

The existing generated Runner installer is retained as the functional base and
restructured into a branded, deterministic package. The installer bundles or
bootstraps one supported runtime strategy; it must not simultaneously claim that
Python is unnecessary while requiring an arbitrary system Python.

The flow covers:

- Control Room address and secure connectivity validation;
- one-time enrollment token entry with masking and non-persistence in logs;
- runner name and optional tags/capabilities;
- Windows service configuration and least-privilege guidance;
- broker, credential-provider, SDK, and automation-runtime installation;
- connectivity test, service start, health confirmation, and clear recovery;
- repair, upgrade, re-enrollment, diagnostics, and uninstall;
- offline package verification and cryptographic checksums.

The Cheetah installer shares the SAVANNAZ system but uses the product symbol and
execution-oriented copy. It never performs real production robot executions as
part of validation.

## 10. Upstream integration and repository hygiene

The current `origin/main` changes are integrated before broad product edits.
Integration is performed with a clean recovery point and focused conflict
resolution that preserves both upstream functionality and known local work.

Upstream content is classified before acceptance. Database dumps, obsolete
copies, raw audit artifacts, generated binaries, empty placeholder paths, and
other suspicious repository material are either removed from the intended
product commit or documented when they are legitimate. No unknown binary is
executed during review.

New large pages, especially Templates, are decomposed where necessary into
domain state, transformation functions, and shared presentation contracts. This
refactoring is limited to what is required for maintainability and consistent UX.

## 11. Delivery sequence

1. Create a recoverable baseline and integrate `origin/main`.
2. Re-run frontend, backend, migration, and security baselines against the
   integrated tree.
3. Establish SAVANNAZ assets, semantic tokens, themes, metadata, and shared shell.
4. Migrate shared primitives and interaction compositions.
5. Apply the system through all pages and responsive states, including the new
   upstream capabilities.
6. Complete domain behavior changes: folder trees, Kanban audit comments, rich
   comments, persistent errors, and consistent remote states.
7. Build Lion packaging and lifecycle scripts.
8. Rework Cheetah packaging and lifecycle scripts.
9. Validate source, built artifacts, browser-served application, installer
   packages, upgrade/repair/rollback, documentation, and security boundaries.
10. Produce final audit, changelog, evidence, and release artifacts.

Each step remains buildable. Commits are cohesive and do not combine unrelated
large changes.

## 12. Verification strategy

### 12.1 Automated checks

- frontend typecheck, lint, production build, unit, component, and integration
  tests;
- backend compilation, unit, integration, API-contract, permission, and migration
  tests;
- single Alembic head and upgrade from representative supported schemas;
- accessibility automation on catalog states and real routes;
- visual regression at 320, 390, 768, and 1440 widths in both themes;
- keyboard flows for navigation, searches, trees, Kanban, forms, and modals;
- install, silent install where supported, repair, upgrade, rollback, and
  uninstall tests in clean Windows virtual machines;
- checksum, secret redaction, dependency, and installer security checks.

### 12.2 Manual checks

- visual review of every page and materially distinct component state;
- 200% zoom, low-height viewport, long content, empty content, error states, and
  reduced motion;
- screen-reader spot checks for shell, modal, form validation, folder tree,
  tables, Kanban move feedback, and rich comments;
- installed application health, authentication, API/UI version agreement,
  persistence across restart, backup restore, and browser refresh without cache
  workarounds.

A generated screenshot is evidence only after visual inspection. A passed build
does not substitute for rendered UX review.

## 13. Documentation and evidence

The delivery includes:

- `SAVANNAZ_BRAND_GUIDELINES.md`;
- `SAVANNAZ_DESIGN_SYSTEM.md`;
- `SAVANNAZ_REBRAND_AUDIT.md`;
- `SAVANNAZ_REBRAND_CHANGELOG.md`;
- installer operator and troubleshooting documentation;
- an atomic inventory that maps tokens to primitives, compositions, domain
  components, layouts, pages, statuses, evidence, and remaining blocks;
- durable repository conventions and verification commands in the applicable
  `AGENTS.md`, preserving existing instructions.

Evidence distinguishes source validation, local runtime validation, installed
artifact validation, and any environment-dependent checks that remain blocked.

## 14. Acceptance criteria

The work is complete only when all of the following are true:

1. Public UI and distributable artifacts consistently present SAVANNAZ and the
   correct product identity, with no accidental DUET public residue.
2. Approved light and dark Horizon Weave themes cover all material states.
3. Existing routes, integrations, permissions, automation packages, credentials,
   schedules, and operational contracts remain compatible.
4. Shared components are applied to real consumers; page-local inconsistencies
   are removed or explicitly justified.
5. Folder trees, Kanban audit history, rich comments, persistent errors, device
   registration, modals, searches, empty states, headers, and grids meet the
   behavior described above.
6. Lion installs successfully in express and custom configurations and supports
   repair, upgrade, diagnostics, rollback, and safe uninstall.
7. Cheetah enrolls, installs its controlled runtime, runs as a Windows service,
   reports health, and supports repair, upgrade, diagnostics, and uninstall.
8. Automated checks pass for the integrated tree, with pre-existing versus new
   findings clearly separated.
9. Browser and installer evidence has been manually inspected.
10. Documentation identifies any validation that could not be performed and does
    not represent a blocked check as approved.

## 15. Explicit non-goals

- rewriting the backend or replacing the frontend framework;
- renaming every internal DUET identifier;
- fabricating capabilities for reserved product names;
- weakening authentication, authorization, validation, or audit behavior;
- substituting integration mocks for deliverable production behavior;
- publishing or executing real production automations during validation;
- claiming support for an installer path that was not exercised in a clean
  representative environment.
