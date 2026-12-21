import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright-core";

import { readdirSync } from "node:fs";
import { parse, walk } from "./i18n-scan.mjs";
import { DASHBOARD_NOW, QUEUE_WARNING_SECONDS, dashboardExecutions, dashboardOverview } from "./dashboard-fixtures.mjs";

const baseUrl = process.env.SAVANNAZ_FRONTEND_URL ?? "http://localhost:5173";
const executablePath = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const outputDir = path.resolve("..", ".e2e", "frontend-rebuild");
// Textos em português que têm inglês diferente: não podem sobrar numa tela em inglês.
const PORTUGUESE_TEXTS = [];
const PORTUGUESE_PATTERNS = [];
for (const file of readdirSync("src/i18n/en").filter((name) => name !== "index.ts")) {
  walk(parse(`src/i18n/en/${file}`).program, (node) => {
    if (node.type !== "Property" || !node.value.value) return;
    const key = node.key.value ?? node.key.name;
    if (key === node.value.value) return;
    if (!key.includes("{")) PORTUGUESE_TEXTS.push(key);
    // Com parâmetros, a frase vira um padrão; só se sobrar uma palavra de verdade.
    else if (/\p{L}{4,}/u.test(key.replace(/\{\w+\}/g, " "))) PORTUGUESE_PATTERNS.push(`^${key.split(/\{\w+\}/).map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join(".+")}$`);
  });
}
const ENGLISH_TEXTS = new Set();
for (const file of readdirSync("src/i18n/en").filter((name) => name !== "index.ts")) {
  walk(parse(`src/i18n/en/${file}`).program, (node) => { if (node.type === "Property") ENGLISH_TEXTS.add(node.value.value); });
}
const allCases = [
  { name: "locale-login-320-light", route: "/login", width: 320, height: 720, colorScheme: "light", locale: "en" },
  { name: "locale-login-1440-dark", route: "/login", width: 1440, height: 1000, colorScheme: "dark", locale: "en" },
  { name: "locale-menu-1440-light", route: "/settings", width: 1440, height: 1000, colorScheme: "light", authenticated: true, emailSettings: "ready", interaction: "locale-menu", endLocale: "en" },
  { name: "locale-menu-320-dark", route: "/settings", width: 320, height: 720, colorScheme: "dark", authenticated: true, emailSettings: "ready", interaction: "locale-menu", endLocale: "en" },
  { name: "locale-fails-1440-light", route: "/settings", width: 1440, height: 1000, colorScheme: "light", authenticated: true, emailSettings: "ready", interaction: "locale-fails" },
  { name: "locale-settings-1440-light", route: "/settings?aba=idioma", width: 1440, height: 1000, colorScheme: "light", authenticated: true, interaction: "locale-settings", endLocale: "en" },
  { name: "locale-settings-320-dark", route: "/settings?aba=idioma", width: 320, height: 720, colorScheme: "dark", authenticated: true, interaction: "locale-settings", endLocale: "en" },
  { name: "locale-email-320-dark", route: "/settings", width: 320, height: 720, colorScheme: "dark", authenticated: true, emailSettings: "ready", locale: "en" },
  { name: "login-320-light", route: "/login", width: 320, height: 720, colorScheme: "light" },
  { name: "login-390-light", route: "/login", width: 390, height: 844, colorScheme: "light" },
  { name: "login-768-dark", route: "/login", width: 768, height: 1024, colorScheme: "dark" },
  { name: "login-1440-light", route: "/login", width: 1440, height: 1000, colorScheme: "light" },
  { name: "dashboard-390-light", route: "/", width: 390, height: 844, colorScheme: "light", authenticated: true },
  { name: "dashboard-1440-dark", route: "/", width: 1440, height: 1000, colorScheme: "dark", authenticated: true },
  { name: "dashboard-390-reduced-motion", route: "/", width: 390, height: 844, colorScheme: "dark", authenticated: true, reducedMotion: "reduce" },
  { name: "shell-rbac-390-dark", route: "/", width: 390, height: 844, colorScheme: "dark", authenticated: true, limitedPermissions: ["Dashboard:view", "Vault:view"] },
  { name: "shell-rail-1440-dark", route: "/agentes/ferramentas", width: 1440, height: 900, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "shell-rail" },
  { name: "shell-search-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, interaction: "shell-search" },
  { name: "shell-search-320-light", route: "/", width: 320, height: 720, colorScheme: "light", authenticated: true, interaction: "shell-search" },
  { name: "shell-user-menu-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, interaction: "shell-user-menu" },
  { name: "shell-long-labels-320-light", route: "/", width: 320, height: 720, colorScheme: "light", authenticated: true, longLabels: true },
  { name: "agents-390-dark", route: "/devices", width: 390, height: 844, colorScheme: "dark", authenticated: true },
  { name: "agents-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true },
  { name: "agents-maintenance-390-light", route: "/devices", width: 390, height: 844, colorScheme: "light", authenticated: true, agentData: true, interaction: "agent-maintenance" },
  { name: "agents-maintenance-1440-dark", route: "/devices", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, agentData: true, interaction: "agent-maintenance" },
  { name: "agents-maintenance-editor-768-dark", route: "/devices", width: 768, height: 900, colorScheme: "dark", authenticated: true, agentData: true, interaction: "agent-maintenance-editor" },
  { name: "agents-health-attention-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true, agentData: true, interaction: "agent-health-attention" },
  { name: "agents-health-attention-390-light", route: "/devices", width: 390, height: 844, colorScheme: "light", authenticated: true, agentData: true, interaction: "agent-health-attention" },
  { name: "agents-health-attention-320-dark", route: "/devices", width: 320, height: 720, colorScheme: "dark", authenticated: true, agentData: true, interaction: "agent-health-attention" },
  { name: "agents-readonly-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true, agentData: true, readOnlyDomain: "Agents", interaction: "capability-readonly" },
  { name: "agents-create-error-persistent-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true, interaction: "agent-create-error" },
  { name: "agents-provisioning-390-dark", route: "/devices", width: 390, height: 844, colorScheme: "dark", authenticated: true, provisioningData: true, interaction: "agent-provisioning" },
  { name: "agents-provisioning-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true, provisioningData: true, interaction: "agent-provisioning" },
  { name: "agents-display-editor-390-dark", route: "/devices", width: 390, height: 844, colorScheme: "dark", authenticated: true, agentData: true, interaction: "agent-display-editor" },
  { name: "agents-ai-settings-320-dark", route: "/devices", width: 320, height: 900, colorScheme: "dark", authenticated: true, agentData: true, interaction: "agent-ai-settings" },
  { name: "agents-ai-settings-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true, agentData: true, interaction: "agent-ai-settings" },
  { name: "agents-display-editor-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true, agentData: true, interaction: "agent-display-editor" },
  { name: "automations-overview-390-light", route: "/automations/overview", width: 390, height: 844, colorScheme: "light", authenticated: true, automationData: true },
  { name: "automations-overview-1440-dark", route: "/automations/overview", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, automationData: true },
  { name: "robots-390-light", route: "/automations/catalog/robots", width: 390, height: 844, colorScheme: "light", authenticated: true },
  { name: "robots-1440-dark", route: "/automations/catalog/robots", width: 1440, height: 1000, colorScheme: "dark", authenticated: true },
  { name: "robots-folder-hit-area-390-dark", route: "/automations/catalog/robots", width: 390, height: 844, colorScheme: "dark", authenticated: true, automationData: true, interaction: "robot-folder-hit-area" },
  { name: "robots-folder-hit-area-1440-light", route: "/automations/catalog/robots", width: 1440, height: 1000, colorScheme: "light", authenticated: true, automationData: true, interaction: "robot-folder-hit-area" },
  { name: "robots-folder-create-768-light", route: "/automations/catalog/robots", width: 768, height: 900, colorScheme: "light", authenticated: true, automationData: true, interaction: "robot-folder-create" },
  { name: "robots-versions-390-dark", route: "/automations/catalog/robots", width: 390, height: 844, colorScheme: "dark", authenticated: true, robotData: true, interaction: "robot-versions" },
  { name: "robots-versions-1440-light", route: "/automations/catalog/robots", width: 1440, height: 1000, colorScheme: "light", authenticated: true, robotData: true, interaction: "robot-versions" },
  { name: "robots-readonly-1440-dark", route: "/automations/catalog/robots", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, robotData: true, readOnlyDomain: "Robots", interaction: "capability-readonly" },
  { name: "libraries-hierarchy-390-dark", route: "/automations/catalog/libraries", width: 390, height: 844, colorScheme: "dark", authenticated: true, libraryData: true, interaction: "library-folder-hierarchy" },
  { name: "libraries-hierarchy-1440-light", route: "/automations/catalog/libraries", width: 1440, height: 1100, colorScheme: "light", authenticated: true, libraryData: true, interaction: "library-folder-hierarchy" },
  { name: "libraries-readonly-1440-light", route: "/automations/catalog/libraries", width: 1440, height: 1100, colorScheme: "light", authenticated: true, libraryData: true, readOnlyDomain: "Libraries", interaction: "capability-readonly" },
  { name: "development-390-dark", route: "/automations/build", width: 390, height: 844, colorScheme: "dark", authenticated: true },
  { name: "development-1440-light", route: "/automations/build", width: 1440, height: 1000, colorScheme: "light", authenticated: true },
  { name: "development-kanban-390-dark", route: "/automations/build", width: 390, height: 844, colorScheme: "dark", authenticated: true, kanbanData: true, interaction: "development-kanban" },
  { name: "development-kanban-1440-light", route: "/automations/build", width: 1440, height: 900, colorScheme: "light", authenticated: true, kanbanData: true, interaction: "development-kanban" },
  { name: "development-activity-390-dark", route: "/automations/build", width: 390, height: 844, colorScheme: "dark", authenticated: true, kanbanData: true, interaction: "development-activity" },
  { name: "development-activity-1440-light", route: "/automations/build", width: 1440, height: 1000, colorScheme: "light", authenticated: true, kanbanData: true, interaction: "development-activity" },
  { name: "templates-390-dark", route: "/templates", width: 390, height: 844, colorScheme: "dark", authenticated: true },
  { name: "templates-1440-light", route: "/templates", width: 1440, height: 1000, colorScheme: "light", authenticated: true },
  { name: "templates-create-768-dark", route: "/templates", width: 768, height: 720, colorScheme: "dark", authenticated: true, interaction: "template-create" },
  { name: "executions-1440-light", route: "/executions", width: 1440, height: 1000, colorScheme: "light", authenticated: true },
  { name: "executions-filter-navigation-768-dark", route: "/executions", width: 768, height: 900, colorScheme: "dark", authenticated: true, interaction: "execution-filters" },
  { name: "executions-details-390-dark", route: "/executions", width: 390, height: 844, colorScheme: "dark", authenticated: true, interaction: "execution-details" },
  { name: "executions-details-1440-light", route: "/executions", width: 1440, height: 1000, colorScheme: "light", authenticated: true, interaction: "execution-details" },
  { name: "executions-queue-details-1440-dark", route: "/executions", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, queueData: true, interaction: "execution-queue-details" },
  { name: "executions-queue-details-390-light", route: "/executions", width: 390, height: 844, colorScheme: "light", authenticated: true, queueData: true, interaction: "execution-queue-details" },
  { name: "executions-release-1440-light", route: "/executions", width: 1440, height: 1000, colorScheme: "light", authenticated: true, queueData: true, interaction: "execution-release" },
  { name: "executions-release-320-dark", route: "/executions", width: 320, height: 844, colorScheme: "dark", authenticated: true, queueData: true, interaction: "execution-release" },
  { name: "executions-empty-1440-light", route: "/executions", width: 1440, height: 900, colorScheme: "light", authenticated: true, forceEmpty: true },
  { name: "executions-readonly-1440-light", route: "/executions", width: 1440, height: 1000, colorScheme: "light", authenticated: true, queueData: true, readOnlyDomain: "Executions", interaction: "capability-readonly" },
  { name: "history-1440-dark", route: "/history", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, historyData: true, interaction: "history-filter" },
  { name: "history-1440-light", route: "/history", width: 1440, height: 900, colorScheme: "light", authenticated: true },
  { name: "schedules-390-light", route: "/schedules", width: 390, height: 844, colorScheme: "light", authenticated: true },
  { name: "schedules-1440-light", route: "/schedules", width: 1440, height: 900, colorScheme: "light", authenticated: true },
  { name: "schedules-policy-1440-dark", route: "/schedules", width: 1440, height: 900, colorScheme: "dark", authenticated: true, scheduleData: true },
  { name: "schedules-modal-390-dark", route: "/schedules", width: 390, height: 844, colorScheme: "dark", authenticated: true, interaction: "schedule-modal" },
  { name: "schedules-modal-768-light", route: "/schedules", width: 768, height: 720, colorScheme: "light", authenticated: true, interaction: "schedule-modal" },
  { name: "schedules-readonly-1440-dark", route: "/schedules", width: 1440, height: 900, colorScheme: "dark", authenticated: true, scheduleData: true, readOnlyDomain: "Schedules", interaction: "capability-readonly" },
  { name: "vault-390-dark", route: "/vault", width: 390, height: 844, colorScheme: "dark", authenticated: true },
  { name: "vault-1440-light", route: "/vault", width: 1440, height: 1000, colorScheme: "light", authenticated: true },
  { name: "vault-automation-data-390-light", route: "/vault", width: 390, height: 844, colorScheme: "light", authenticated: true, vaultData: true, interaction: "vault-automation-data" },
  { name: "vault-automation-data-1440-dark", route: "/vault", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, vaultData: true, interaction: "vault-automation-data" },
  { name: "vault-readonly-1440-light", route: "/vault", width: 1440, height: 1000, colorScheme: "light", authenticated: true, vaultData: true, readOnly: true, interaction: "vault-readonly" },
  { name: "variables-320-light", route: "/variables", width: 320, height: 760, colorScheme: "light", authenticated: true, variableData: true },
  { name: "variables-390-dark", route: "/variables", width: 390, height: 844, colorScheme: "dark", authenticated: true, variableData: false },
  { name: "variables-1440-dark", route: "/variables", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, variableData: true },
  { name: "variables-hidden-1440-light", route: "/variables", width: 1440, height: 1000, colorScheme: "light", authenticated: true, variableData: true, interaction: "variable-hidden" },
  { name: "variables-readonly-1440-light", route: "/variables", width: 1440, height: 1000, colorScheme: "light", authenticated: true, variableData: true, readOnlyDomain: "Variables", interaction: "capability-readonly" },
  { name: "roles-390-light", route: "/roles", width: 390, height: 844, colorScheme: "light", authenticated: true },
  { name: "roles-1440-dark", route: "/roles", width: 1440, height: 1000, colorScheme: "dark", authenticated: true },
  { name: "roles-readonly-1440-light", route: "/roles", width: 1440, height: 1000, colorScheme: "light", authenticated: true, roleData: true, readOnlyDomain: "Roles", interaction: "capability-readonly" },
  { name: "users-390-light", route: "/users", width: 390, height: 844, colorScheme: "light", authenticated: true },
  { name: "users-sign-in-320-light", route: "/users", width: 320, height: 760, colorScheme: "light", authenticated: true, userData: true, emailReady: true, interaction: "user-sign-in" },
  { name: "users-sign-in-1440-dark", route: "/users", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, userData: true, emailReady: true, interaction: "user-sign-in" },
  { name: "users-email-not-ready-1440-light", route: "/users", width: 1440, height: 1000, colorScheme: "light", authenticated: true, userData: true, emailReady: false, interaction: "user-email-not-ready" },
  { name: "settings-email-320-light", route: "/settings", width: 320, height: 760, colorScheme: "light", authenticated: true, emailSettings: "ready" },
  { name: "settings-email-768-dark", route: "/settings", width: 768, height: 1000, colorScheme: "dark", authenticated: true, emailSettings: "ready" },
  { name: "settings-email-1440-light", route: "/settings", width: 1440, height: 1000, colorScheme: "light", authenticated: true, emailSettings: "ready", interaction: "email-settings-test" },
  { name: "settings-email-new-390-dark", route: "/settings", width: 390, height: 844, colorScheme: "dark", authenticated: true, emailSettings: "empty", interaction: "email-settings-new" },
  { name: "settings-email-new-1440-dark", route: "/settings", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, emailSettings: "empty", interaction: "email-settings-new" },
  { name: "settings-email-variable-320-light", route: "/settings", width: 320, height: 760, colorScheme: "light", authenticated: true, emailSettings: "ready", interaction: "email-settings-variable" },
  { name: "settings-email-variable-1440-dark", route: "/settings", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, emailSettings: "ready", interaction: "email-settings-variable" },
  { name: "settings-email-readonly-1440-light", route: "/settings", width: 1440, height: 1000, colorScheme: "light", authenticated: true, emailSettings: "ready", readOnlyDomain: "Settings", interaction: "capability-readonly" },
  { name: "users-password-shown-320-light", route: "/users", width: 320, height: 760, colorScheme: "light", authenticated: true, userData: true, emailReady: false, interaction: "initial-password-shown" },
  { name: "users-password-shown-1440-dark", route: "/users", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, userData: true, emailReady: false, interaction: "initial-password-shown" },
  { name: "users-password-resend-1440-light", route: "/users", width: 1440, height: 1000, colorScheme: "light", authenticated: true, userData: true, emailReady: true, firstAccess: "pending", interaction: "initial-password-resend" },
  { name: "users-password-pending-390-dark", route: "/users", width: 390, height: 844, colorScheme: "dark", authenticated: true, userData: true, emailReady: true, firstAccess: "expired", interaction: "initial-password-expired" },
  { name: "users-password-failed-1440-light", route: "/users", width: 1440, height: 1000, colorScheme: "light", authenticated: true, userData: true, emailReady: true, emailFails: true, interaction: "initial-password-failed" },
  { name: "users-readonly-1440-dark", route: "/users", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, userData: true, readOnlyDomain: "Users", interaction: "capability-readonly" },
  { name: "logs-390-light", route: "/logs", width: 390, height: 844, colorScheme: "light", authenticated: true },
  { name: "logs-explorer-1440-dark", route: "/logs", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, interaction: "logs-filter" },
  { name: "studio-390-dark", route: "/development/1/studio", width: 390, height: 844, colorScheme: "dark", authenticated: true, studio: true },
  { name: "studio-1440-light", route: "/development/1/studio", width: 1440, height: 1000, colorScheme: "light", authenticated: true, studio: true },
  { name: "development-create-390-dark", route: "/automations/build", width: 390, height: 844, colorScheme: "dark", authenticated: true, interaction: "development-create" },
  { name: "development-create-1440-dark", route: "/automations/build", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, interaction: "development-create" },
  { name: "baboon-tokens-390-dark", route: "/baboon/mcp", width: 390, height: 844, colorScheme: "dark", authenticated: true, baboonData: true },
  { name: "baboon-tokens-1440-light", route: "/baboon/mcp", width: 1440, height: 1000, colorScheme: "light", authenticated: true, baboonData: true },
  { name: "baboon-tools-320-light", route: "/baboon/mcp?aba=tools", width: 320, height: 720, colorScheme: "light", authenticated: true, baboonData: true },
  { name: "baboon-tools-1440-dark", route: "/baboon/mcp?aba=tools", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, baboonData: true },
  { name: "baboon-audit-390-light", route: "/baboon/mcp?aba=audit", width: 390, height: 844, colorScheme: "light", authenticated: true, baboonData: true },
  { name: "baboon-token-create-390-dark", route: "/baboon/mcp", width: 390, height: 844, colorScheme: "dark", authenticated: true, baboonData: true, interaction: "baboon-token-create" },
  { name: "baboon-access-only-390-light", route: "/baboon/mcp?aba=tools", width: 390, height: 844, colorScheme: "light", authenticated: true, baboonData: true, baboonAccessOnly: true },
  { name: "baboon-tool-edit-1440-light", route: "/baboon/mcp?aba=tools", width: 1440, height: 1000, colorScheme: "light", authenticated: true, baboonData: true, interaction: "baboon-tool-edit" },
  { name: "assistants-chat-1440-light", route: "/agentes/conversas", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-open-conversation" },
  { name: "assistants-chat-320-dark", route: "/agentes/conversas", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-open-conversation" },
  { name: "assistants-admin-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true },
  { name: "assistants-admin-390-light", route: "/agentes", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true },
  { name: "assistants-edit-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-edit" },
  { name: "assistants-edit-320-light", route: "/agentes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-edit" },
  { name: "assistants-edit-machines-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-edit-machines" },
  { name: "assistants-edit-machines-320-light", route: "/agentes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-edit-machines" },
  { name: "assistants-acting-chat-1440-dark", route: "/agentes/conversas", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-pending-action" },
  { name: "assistants-acting-chat-320-light", route: "/agentes/conversas", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-pending-action" },
  { name: "assistants-releases-320-dark", route: "/agentes", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-releases" },
  { name: "assistants-publish-320-light", route: "/agentes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-publish" },
  { name: "assistants-publish-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-publish" },
  { name: "assistants-devices-320-light", route: "/agentes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-devices" },
  { name: "assistants-devices-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-devices" },
  { name: "assistants-can-act-1440-light", route: "/agentes", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-can-act" },
  { name: "assistants-sources-1440-light", route: "/agentes/ferramentas?aba=fontes", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-source-detail" },
  { name: "assistants-sources-320-dark", route: "/agentes/ferramentas?aba=fontes", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-source-detail" },
  { name: "assistants-providers-390-dark", route: "/agentes/provedores", width: 390, height: 844, colorScheme: "dark", authenticated: true, assistantData: true },
  { name: "assistants-provider-edit-1440-light", route: "/agentes/provedores", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-provider-edit" },
  { name: "assistants-provider-edit-320-dark", route: "/agentes/provedores", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-provider-edit" },
  // Leitor externo que responde depois: o exemplo com espera entra no molde.
  { name: "assistants-provider-wait-1440-light", route: "/agentes/provedores", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-provider-wait" },
  { name: "assistants-provider-wait-320-dark", route: "/agentes/provedores", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-provider-wait" },
  { name: "assistants-settings-320-light", route: "/agentes/configuracoes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true },
  { name: "assistants-settings-1440-dark", route: "/agentes/configuracoes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true },
  { name: "assistants-audit-1440-light", route: "/agentes/auditoria", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true },
  { name: "assistants-audit-filter-320-dark", route: "/agentes/auditoria", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-audit-filter" },
  { name: "assistants-rename-1440-light", route: "/agentes/conversas", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-rename-conversation" },
  { name: "assistants-rename-320-dark", route: "/agentes/conversas", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-rename-conversation" },
  { name: "assistants-rename-saved-1024-light", route: "/agentes/conversas", width: 1024, height: 768, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-rename-saved" },
  // Endereço antigo: tem que cair em /agentes com a mesma aba.
  // Endereço antigo da página de Dispositivos: leva ao novo e mantém a busca.
  { name: "agents-legacy-redirect-390-light", route: "/agents?origem=favorito", width: 390, height: 844, colorScheme: "light", authenticated: true, agentData: true, interaction: "agents-legacy-redirect" },
  { name: "assistants-legacy-redirect-390-light", route: "/baboon/assistentes?aba=audit", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-legacy-redirect" },
  // Páginas dos Agentes no menu da esquerda: 8 itens, grupo que abre e fecha, endereço antigo de outra página.
  { name: "assistants-nav-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-nav" },
  { name: "assistants-nav-use-only-1440-light", route: "/agentes", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, limitedPermissions: ["Dashboard:view", "Assistants:use"], expectedNavItems: 5, interaction: "assistant-nav-use-only" },
  { name: "assistants-legacy-vectors-390-light", route: "/agentes?aba=vectors", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-legacy-vectors" },
  // 1024x768 (notebook comum) e zoom de 200% (tela 1280x720 com zoom 200% = 640x360 com escala 2).
  { name: "assistants-chat-1024-light", route: "/agentes/conversas", width: 1024, height: 768, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-open-conversation" },
  { name: "assistants-admin-1024-dark", route: "/agentes", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true },
  { name: "assistants-edit-1024-light", route: "/agentes", width: 1024, height: 768, colorScheme: "light", authenticated: true, assistantData: true, interaction: "assistant-edit" },
  { name: "assistants-audit-1024-dark", route: "/agentes/auditoria", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true },
  { name: "assistants-chat-new-1440-light", route: "/agentes/conversas", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-new" },
  { name: "assistants-chat-new-1440-dark", route: "/agentes/conversas", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-new" },
  { name: "assistants-chat-new-320-light", route: "/agentes/conversas", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-new" },
  { name: "assistants-chat-details-1440-light", route: "/agentes/conversas", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-details" },
  { name: "assistants-chat-details-1366-dark", route: "/agentes/conversas", width: 1366, height: 768, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-details" },
  { name: "assistants-chat-details-1024-dark", route: "/agentes/conversas", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-details" },
  { name: "assistants-chat-details-320-light", route: "/agentes/conversas", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-details" },
  { name: "assistants-chat-zoom200-dark", route: "/agentes/conversas", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-open-conversation" },
  { name: "assistants-admin-zoom200-light", route: "/agentes", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "light", authenticated: true, assistantData: true },
  { name: "assistants-edit-zoom200-dark", route: "/agentes", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "dark", authenticated: true, assistantData: true, interaction: "assistant-edit" },
  { name: "assistants-audit-zoom200-light", route: "/agentes/auditoria", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "light", authenticated: true, assistantData: true },
  // Chave "Telas novas de Agentes" ligada (newScreens): catálogo, editor de 7 seções, modelos e duração.
  { name: "assistants-catalog-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-catalog-1024-light", route: "/agentes", width: 1024, height: 768, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-catalog-list" },
  { name: "assistants-catalog-320-light", route: "/agentes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-catalog-empty-390-dark", route: "/agentes", width: 390, height: 844, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-catalog-empty" },
  { name: "assistants-catalog-zoom200-light", route: "/agentes", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-editor-1440-light", route: "/agentes", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-editor" },
  { name: "assistants-editor-guardrails-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-editor-guardrails" },
  { name: "assistants-editor-320-dark", route: "/agentes", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-editor" },
  { name: "assistants-editor-zoom200-light", route: "/agentes", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-editor-output" },
  { name: "assistants-editor-fallback-320-light", route: "/agentes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-editor-fallback" },
  { name: "assistants-editor-fallback-1440-dark", route: "/agentes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-editor-fallback" },
  { name: "assistants-editor-slow-1024-dark", route: "/agentes", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, slowCapabilities: true, interaction: "assistant-editor-fast-click" },
  { name: "assistants-providers-models-1440-light", route: "/agentes/provedores", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-provider-edit-models" },
  { name: "assistants-audit-duration-1440-dark", route: "/agentes/auditoria", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true },
  // Conhecimento (bases de documentos e sites) e limites de anexos, também atrás da chave.
  { name: "assistants-knowledge-1440-light", route: "/agentes/conhecimento", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-select" },
  { name: "assistants-knowledge-1024-dark", route: "/agentes/conhecimento", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-select" },
  { name: "assistants-knowledge-320-dark", route: "/agentes/conhecimento", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-select" },
  { name: "assistants-knowledge-empty-390-light", route: "/agentes/conhecimento", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-knowledge-zoom200-light", route: "/agentes/conhecimento", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-select" },
  { name: "assistants-knowledge-dialog-1440-dark", route: "/agentes/conhecimento", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-new-base" },
  { name: "assistants-knowledge-semantic-1440-light", route: "/agentes/conhecimento", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-semantic-on" },
  { name: "assistants-knowledge-semantic-320-dark", route: "/agentes/conhecimento", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-semantic-on" },
  { name: "assistants-vectors-1440-light", route: "/agentes/conhecimento?aba=vetores", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-vectors-320-dark", route: "/agentes/conhecimento?aba=vetores", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-vector-store-http-1440-dark", route: "/agentes/conhecimento?aba=vetores", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "vector-store-new-http" },
  { name: "assistants-vector-store-http-320-light", route: "/agentes/conhecimento?aba=vetores", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "vector-store-new-http" },
  { name: "assistants-mcp-servers-1440-light", route: "/agentes/ferramentas", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-mcp-servers-320-dark", route: "/agentes/ferramentas", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-mcp-server-oauth-1440-dark", route: "/agentes/ferramentas", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "mcp-server-new-oauth" },
  { name: "assistants-mcp-server-oauth-320-light", route: "/agentes/ferramentas", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "mcp-server-new-oauth" },
  { name: "assistants-mcp-tools-1440-light", route: "/agentes/ferramentas", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "mcp-server-tools" },
  { name: "assistants-mcp-tools-320-dark", route: "/agentes/ferramentas", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "mcp-server-tools" },
  { name: "assistants-mcp-connections-1440-dark", route: "/agentes/ferramentas?aba=contas", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-mcp-connections-320-light", route: "/agentes/ferramentas?aba=contas", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-mcp-return-error-320-dark", route: "/agentes/mcp-retorno?error=access_denied&error_description=O%20usu%C3%A1rio%20cancelou", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true },
  { name: "assistants-knowledge-dialog-320-light", route: "/agentes/conhecimento", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "knowledge-new-base" },
  { name: "assistants-settings-files-1440-light", route: "/agentes/configuracoes", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "settings-affected-agents" },
  { name: "assistants-settings-own-reader-1440-light", route: "/agentes/configuracoes", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "settings-own-reader" },
  { name: "assistants-settings-own-reader-320-dark", route: "/agentes/configuracoes", width: 320, height: 900, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "settings-own-reader" },
  { name: "assistants-readers-1440-light", route: "/agentes/ferramentas?aba=leitores", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "pdf-readers" },
  { name: "assistants-readers-320-dark", route: "/agentes/ferramentas?aba=leitores", width: 320, height: 900, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "pdf-readers" },
  { name: "assistants-dev-tools-390-light", route: "/agentes/ferramentas?aba=fontes", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, limitedPermissions: ["Dashboard:view", "Assistants:create", "AITools:create"], expectedNavItems: 5, interaction: "ai-tools-dev" },
  { name: "assistants-view-only-tools-1440-dark", route: "/agentes/ferramentas", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, limitedPermissions: ["Dashboard:view", "AITools:view", "AIConnections:view"], expectedNavItems: 5, interaction: "ai-view-only-tools" },
  { name: "assistants-view-only-connections-1440-light", route: "/agentes/provedores", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, limitedPermissions: ["Dashboard:view", "AITools:view", "AIConnections:view"], expectedNavItems: 5, interaction: "ai-view-only-connections" },
  { name: "assistants-settings-files-320-dark", route: "/agentes/configuracoes", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true },
  // E3: execuções dos agentes, cancelar pergunta e ocupação das máquinas de IA.
  { name: "assistants-runs-1440-light", route: "/agentes/execucoes", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-runs-steps" },
  { name: "assistants-runs-1024-dark", route: "/agentes/execucoes", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-runs-steps" },
  { name: "assistants-runs-320-dark", route: "/agentes/execucoes", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-runs-steps" },
  { name: "assistants-runs-zoom200-light", route: "/agentes/execucoes", width: 640, height: 360, deviceScaleFactor: 2, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-runs-steps" },
  { name: "assistants-runs-usage-1440-dark", route: "/agentes/execucoes", width: 1440, height: 1000, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-runs-usage" },
  { name: "assistants-runs-usage-320-light", route: "/agentes/execucoes", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-runs-usage" },
  { name: "assistants-usage-1440-light", route: "/agentes/uso", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-usage" },
  { name: "assistants-usage-320-dark", route: "/agentes/uso", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-usage" },
  { name: "assistants-budgets-1024-dark", route: "/agentes/uso?aba=orcamentos", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-budgets" },
  { name: "assistants-budgets-320-light", route: "/agentes/uso?aba=orcamentos", width: 320, height: 720, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-budgets" },
  { name: "assistants-budgets-readonly-1440-light", route: "/agentes/uso?aba=orcamentos", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, limitedPermissions: ["Dashboard:view", "AITools:view", "AIConnections:view"], expectedNavItems: 5, interaction: "assistant-budgets-readonly" },
  { name: "assistants-budgets-edit-390-dark", route: "/agentes/uso?aba=orcamentos", width: 390, height: 844, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-budget-edit" },
  { name: "assistants-prices-1024-dark", route: "/agentes/uso?aba=precos", width: 1024, height: 768, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-prices" },
  { name: "assistants-prices-390-light", route: "/agentes/uso?aba=precos", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-prices" },
  { name: "assistants-prices-readonly-1440-light", route: "/agentes/uso?aba=precos", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, limitedPermissions: ["Dashboard:view", "AITools:view", "AIConnections:view"], expectedNavItems: 5, interaction: "assistant-prices-readonly" },
  { name: "assistants-prices-new-390-light", route: "/agentes/uso?aba=precos", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-price-new" },
  { name: "assistants-runs-cancel-390-light", route: "/agentes/execucoes", width: 390, height: 844, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-runs-cancel" },
  { name: "assistants-chat-cancel-320-dark", route: "/agentes/conversas", width: 320, height: 720, colorScheme: "dark", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-cancel" },
  { name: "assistants-chat-cancel-1440-light", route: "/agentes/conversas", width: 1440, height: 1000, colorScheme: "light", authenticated: true, assistantData: true, newScreens: true, interaction: "assistant-chat-cancel" },
  { name: "agents-ai-occupancy-320-dark", route: "/devices", width: 320, height: 900, colorScheme: "dark", authenticated: true, agentData: true, interaction: "agent-ai-occupancy" },
  { name: "agents-ai-occupancy-1440-light", route: "/devices", width: 1440, height: 1000, colorScheme: "light", authenticated: true, agentData: true, interaction: "agent-ai-occupancy" },
  { name: "dashboard-full-1920-dark", route: "/", width: 1920, height: 1080, colorScheme: "dark", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-1600-dark", route: "/", width: 1600, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-1366-dark", route: "/", width: 1366, height: 768, colorScheme: "dark", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-1280-dark", route: "/", width: 1280, height: 720, colorScheme: "dark", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-1024-dark", route: "/", width: 1024, height: 768, colorScheme: "dark", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-390-dark", route: "/", width: 390, height: 844, colorScheme: "dark", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-320-light", route: "/", width: 320, height: 720, colorScheme: "light", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "default" },
  { name: "dashboard-full-zoom200-light", route: "/", width: 640, height: 360, colorScheme: "light", authenticated: true, dashboard: "default", deviceScaleFactor: 2 },
  { name: "dashboard-empty-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "empty" },
  { name: "dashboard-empty-390-light", route: "/", width: 390, height: 844, colorScheme: "light", authenticated: true, dashboard: "empty" },
  { name: "dashboard-offline-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "offline" },
  { name: "dashboard-busy-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "busy" },
  { name: "dashboard-idle-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "idle" },
  { name: "dashboard-many-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "many" },
  { name: "dashboard-failures-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "failures" },
  { name: "dashboard-failures-390-dark", route: "/", width: 390, height: 844, colorScheme: "dark", authenticated: true, dashboard: "failures" },
  { name: "dashboard-limited-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", limitedPermissions: ["Dashboard:view", "Vault:view"] },
  { name: "dashboard-operator-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "default", limitedPermissions: ["Dashboard:view", "Executions:view"] },
  { name: "dashboard-down-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-down" },
  { name: "dashboard-down-390-light", route: "/", width: 390, height: 844, colorScheme: "light", authenticated: true, dashboard: "default", interaction: "dashboard-down" },
  { name: "dashboard-partial-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-partial" },
  { name: "dashboard-partial-first-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "default", interaction: "dashboard-partial-first" },
  { name: "dashboard-reconnect-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-reconnect" },
  { name: "dashboard-forbidden-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "default", interaction: "dashboard-forbidden" },
  { name: "dashboard-user-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-user" },
  { name: "dashboard-session-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "default", interaction: "dashboard-session" },
  { name: "dashboard-tips-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-tips" },
  { name: "dashboard-tips-390-light", route: "/", width: 390, height: 844, colorScheme: "light", authenticated: true, dashboard: "default", interaction: "dashboard-tips" },
  { name: "dashboard-clock-1440-light", route: "/", width: 1440, height: 900, colorScheme: "light", authenticated: true, dashboard: "default", interaction: "dashboard-clock", browserAheadMinutes: 95 },
  { name: "dashboard-stale-390-light", route: "/", width: 390, height: 844, colorScheme: "light", authenticated: true, dashboard: "default", interaction: "dashboard-stale" },
  { name: "dashboard-stale-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-stale" },
  { name: "dashboard-period-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-period" },
  { name: "dashboard-details-1440-dark", route: "/", width: 1440, height: 900, colorScheme: "dark", authenticated: true, dashboard: "default", interaction: "dashboard-details" },
];
// Os mesmos casos, trocando para inglês com a tela já aberta: nada pode ficar em português.
// As linhas do output do Studio já escritas são histórico e ficam como saíram.
// Nomes de pastas e campos dos dados de exemplo: o que as pessoas escreveram não é traduzido.
const WRITTEN_BY_PEOPLE = ["Financeiro", "Documentos", "Login", "Operação assistida", "Consulta execuções e dispositivos sem alterar configurações.", "Integrações", "Produção", "Senha", "Projeto de validação visual"];
const ENGLISH_CASES = [
  "dashboard-full-1440-light", "dashboard-full-390-dark", "dashboard-full-320-light", "dashboard-failures-1440-dark", "dashboard-empty-390-light", "dashboard-down-1440-dark", "dashboard-many-1440-light",
  "executions-1440-light", "executions-queue-details-1440-dark", "executions-queue-details-390-light", "executions-empty-1440-light",
  "history-1440-dark", "logs-390-light", "logs-explorer-1440-dark",
  "agents-1440-light", "agents-390-dark", "agents-health-attention-320-dark", "agents-maintenance-editor-768-dark", "agents-display-editor-390-dark", "agents-ai-settings-320-dark", "agents-ai-settings-1440-light", "agents-provisioning-390-dark", "agents-create-error-persistent-1440-light",
  "automations-overview-390-light", "automations-overview-1440-dark", "robots-390-light", "robots-1440-dark", "robots-folder-create-768-light", "robots-versions-390-dark", "robots-versions-1440-light",
  "schedules-390-light", "schedules-1440-light", "schedules-policy-1440-dark", "schedules-modal-390-dark", "schedules-modal-768-light",
  "libraries-hierarchy-390-dark", "libraries-hierarchy-1440-light", "templates-390-dark", "templates-1440-light", "templates-create-768-dark",
  "vault-390-dark", "vault-automation-data-390-light", "vault-automation-data-1440-dark", "variables-320-light", "variables-1440-dark", "variables-hidden-1440-light",
  "roles-390-light", "roles-1440-dark", "roles-readonly-1440-light", "users-390-light", "users-sign-in-320-light", "users-sign-in-1440-dark", "users-password-pending-390-dark",
  "development-390-dark", "development-1440-light", "development-kanban-390-dark", "development-kanban-1440-light", "development-activity-1440-light", "studio-390-dark", "studio-1440-light", "development-create-390-dark", "development-create-1440-dark",
  "assistants-acting-chat-1440-dark", "assistants-admin-390-light", "assistants-admin-1440-dark", "assistants-audit-1440-light", "assistants-can-act-1440-light", "assistants-catalog-1440-dark", "assistants-catalog-320-light", "assistants-catalog-empty-390-dark",
  "assistants-chat-1440-light", "assistants-chat-320-dark", "assistants-chat-new-1440-light", "assistants-chat-details-1440-light", "assistants-devices-1440-dark", "assistants-devices-320-light", "assistants-edit-1440-dark", "assistants-edit-320-light", "assistants-editor-fallback-1440-dark", "assistants-editor-guardrails-1440-dark",
  "assistants-knowledge-1440-light", "assistants-knowledge-dialog-1440-dark", "assistants-knowledge-semantic-320-dark", "assistants-mcp-connections-1440-dark", "assistants-mcp-server-oauth-320-light", "assistants-mcp-servers-1440-light", "assistants-mcp-tools-320-dark",
  "assistants-provider-edit-1440-light", "assistants-provider-wait-320-dark", "assistants-providers-390-dark", "assistants-publish-320-light", "assistants-readers-1440-light", "assistants-releases-320-dark", "assistants-rename-1440-light", "assistants-runs-1440-light", "assistants-runs-320-dark",
  "assistants-settings-1440-dark", "assistants-settings-320-light", "assistants-settings-own-reader-1440-light", "assistants-sources-1440-light", "assistants-sources-320-dark", "assistants-vector-store-http-1440-dark", "assistants-vectors-320-dark",
  "baboon-audit-390-light", "baboon-token-create-390-dark", "baboon-tokens-1440-light", "baboon-tool-edit-1440-light", "baboon-tools-1440-dark", "baboon-tools-320-light",
];
for (const name of ENGLISH_CASES) {
  const base = allCases.find((item) => item.name === name);
  if (!base) throw new Error(`Caso em inglês sem original: ${name}`);
  allCases.push({ ...base, name: `en-${name}`, switchLocale: true, endLocale: "en" });
}
const requestedCase = process.env.SAVANNAZ_VISUAL_CASE;
const cases = requestedCase
  ? allCases.filter((testCase) => testCase.name === requestedCase)
  : allCases;

function emailSettingsMock(testCase) {
  const ready = testCase.emailSettings === "ready";
  return {
    configured: ready, ready,
    host: ready ? "smtp.office365.com" : "", port: 587, security: "starttls",
    from_name: ready ? "SAVANNAZ" : "", from_address: ready ? "automacoes@empresa.example" : "",
    auth_mode: ready ? "oauth" : "password", secret_source: ready ? "credential" : "typed",
    username: ready ? "automacoes@empresa.example" : "", has_secret: false,
    credential_id: ready ? 4 : null, credential_username_field: null, credential_secret_field: ready ? "segredo" : null,
    oauth_token_url: ready ? "https://login.microsoftonline.com/00000000-0000-0000-0000-000000000000/oauth2/v2.0/token" : "",
    oauth_client_id: ready ? "11111111-1111-1111-1111-111111111111" : "",
    oauth_scope: ready ? "https://outlook.office365.com/.default" : "",
    code_minutes: 10, code_attempts: 5, resend_seconds: 60,
    tested_at: ready ? "2026-09-26T18:30:00Z" : null, updated_at: ready ? "2026-09-26T18:29:00Z" : null,
    users_by_email: ready ? 3 : 0,
    username_variable: null, secret_variable: null,
    variables: [{ name: "SMTP_SENHA", hidden: true }, { name: "SMTP_USUARIO", hidden: false }],
    credentials: [{ id: 4, name: "E-mail da ferramenta", fields: ["usuario", "segredo"] }],
  };
}

function expectedProductForRoute(route) {
  if (route === "/login" || /\/development\/\d+\/studio/.test(route)) return null;
  if (route.startsWith("/devices") || route.startsWith("/agents")) return "cheetah";
  if (route.startsWith("/executions") || route.startsWith("/history") || route.startsWith("/logs")) return "meerkat";
  if (route.startsWith("/vault")) return "rhino";
  if (route.startsWith("/automations/catalog/libraries") || route.startsWith("/templates")) return "elephant";
  if (route.startsWith("/automations/build") || route.startsWith("/development")) return "weaver";
  return "lion";
}

await mkdir(outputDir, { recursive: true });
// Conversas: escolhe o agente pela lista suspensa.
async function chooseChatAgent(page, name) {
  await page.getByRole("combobox", { name: "Agente" }).click();
  await page.getByRole("option", { name, exact: true }).click();
}

const browser = await chromium.launch({ executablePath, headless: true });
const results = [];

try {
  for (const testCase of cases) {
    console.log(`[visual] ${testCase.name}`);
    const context = await browser.newContext({
      viewport: { width: testCase.width, height: testCase.height },
      deviceScaleFactor: testCase.deviceScaleFactor ?? 1,
      colorScheme: testCase.colorScheme,
      reducedMotion: testCase.reducedMotion ?? "no-preference",
      locale: "pt-BR",
    });
    const page = await context.newPage();
    // Servidor e navegador partem do mesmo horário e os dois andam.
    const dashboardStart = new Date(DASHBOARD_NOW).getTime();
    const dashboardOpenedAt = Date.now();
    const dashboardNow = () => new Date(dashboardStart + Date.now() - dashboardOpenedAt);
    if (testCase.dashboard) await page.clock.install({ time: new Date(dashboardStart + (testCase.browserAheadMinutes ?? 0) * 60_000) });
    const consoleErrors = [];
    const pageErrors = [];
    const unavailableApiRequests = [];
    const apiPaths = [];
    page.on("request", (request) => apiPaths.push(new URL(request.url()).pathname));
    page.on("console", (message) => {
      const expectedFailure = /^dashboard-(?:down|stale|partial|partial-first|reconnect|forbidden|session)$/.test(testCase.interaction ?? "") && /\b(?:401|403|503)\b/.test(message.text());
      if (message.type() === "error" && !message.text().includes("ERR_CONNECTION_REFUSED") && !expectedFailure) {
        consoleErrors.push(message.text());
      }
    });
    page.on("requestfailed", (request) => {
      if (request.url().startsWith("http://127.0.0.1:9000") || request.url().startsWith("http://localhost:9000")) {
        unavailableApiRequests.push(request.url());
      }
    });
    page.on("pageerror", (error) => pageErrors.push(error.message));

    let dashboardFails = /^dashboard-(?:down|reconnect)$/.test(testCase.interaction ?? "");
    let executionsFail = testCase.interaction === "dashboard-partial-first";
    let dashboardStatus = 503;
    let sessionReplaced = false;
    let emailSaved = null;
    // Conta conectada no servidor simulado: 0 é sem sessão.
    let viewer = 1;
    const mockApi = async (route) => {
        const pathname = new URL(route.request().url()).pathname;
        const method = route.request().method();
        const permissions = [
          "Dashboard:view", "Agents:view", "Agents:create", "Agents:edit", "Agents:delete", "Agents:bootstrap", "Development:view", "Development:create", "Development:edit",
          "Development:move_stage", "Development:delete", "Development:publish", "Development:trash_view",
          "Development:restore", "Development:permanent_delete", "Development:checkout",
          "Development:force_checkout_release", "Robots:view", "Robots:create", "Robots:delete", "Executions:view", "Executions:execute", "Executions:stop", "Executions:cancel",
          "History:view", "Schedules:view", "Schedules:create", "Schedules:edit", "Schedules:delete", "Vault:view", "Vault:create", "Vault:edit", "Vault:delete",
          "DeviceCredentials:view", "DeviceCredentials:create", "DeviceCredentials:edit", "DeviceCredentials:delete", "Roles:view", "Roles:create", "Roles:edit", "Roles:delete",
          "Users:view", "Users:create", "Users:edit", "Users:delete", "Logs:view", "Libraries:view",
          "Libraries:create", "Libraries:edit", "Libraries:delete", "Libraries:publish", "Libraries:use",
          "Templates:view", "Templates:create", "Templates:edit", "Templates:publish", "Templates:set_current", "Templates:download",
          "MCP:access", "MCP:manage", "MCP:audit",
          "Assistants:use", "Assistants:create", "Assistants:manage", "Assistants:audit", "Assistants:act",
          "AITools:view", "AITools:create", "AITools:manage", "AIConnections:view", "AIConnections:manage",
          "Variables:view", "Variables:create", "Variables:edit", "Variables:delete", "Variables:reveal",
          "Settings:view", "Settings:manage",
        ].filter((permission) => {
          // As permissões do Baboon só entram nos casos do Baboon, para não mudar o menu dos demais.
          if (/^MCP:/.test(permission) && !testCase.baboonData) return false;
          if (/^(?:Assistants|AITools|AIConnections):/.test(permission) && !testCase.assistantData) return false;
          // Configurações só nos casos da tela /settings, pelo mesmo motivo.
          if (/^Settings:/.test(permission) && !testCase.emailSettings && !testCase.route.startsWith("/settings")) return false;
          if (testCase.readOnlyDomain === "Settings" && permission === "Settings:manage") return false;
          // Variáveis só nos casos da tela /variables, para não mudar o menu dos demais.
          if (/^Variables:/.test(permission) && testCase.variableData === undefined) return false;
          if (testCase.readOnlyDomain === "Variables" && /^Variables:(?:create|edit|delete|reveal)$/.test(permission)) return false;
          if (testCase.baboonAccessOnly && /^MCP:(?:manage|audit)$/.test(permission)) return false;
          if (testCase.limitedPermissions && !testCase.limitedPermissions.includes(permission)) return false;
          if (testCase.readOnly && /^(?:Vault|DeviceCredentials):(?:create|edit|delete)$/.test(permission)) return false;
          if (testCase.readOnlyDomain === "Agents" && /^Agents:(?:create|edit|delete|bootstrap)$/.test(permission)) return false;
          if (testCase.readOnlyDomain === "Robots" && /^(?:Robots:(?:create|delete)|Executions:execute|Development:create|Libraries:)/.test(permission)) return false;
          if (testCase.readOnlyDomain === "Libraries" && /^Libraries:(?:create|edit|delete|publish|use)$/.test(permission)) return false;
          if (testCase.readOnlyDomain === "Executions" && /^Executions:(?:execute|stop|cancel)$/.test(permission)) return false;
          if (testCase.readOnlyDomain === "Schedules" && /^Schedules:(?:create|edit|delete)$/.test(permission)) return false;
          if (testCase.readOnlyDomain === "Roles" && /^Roles:(?:create|edit|delete)$/.test(permission)) return false;
          if (testCase.readOnlyDomain === "Users" && /^Users:(?:create|edit|delete)$/.test(permission)) return false;
          return true;
        });
        // O servidor diz se a pessoa edita cada item: quem gerencia edita
        // todos; quem só cria, os próprios.
        const canEditTool = (own) => permissions.includes("Assistants:manage") || permissions.includes("AITools:manage")
          || (own && permissions.includes("AITools:create"));
        // Quem só vê as conexões sabe se há chave, mas não de qual credencial vem.
        const connectionView = (item) => permissions.includes("Assistants:manage") || permissions.includes("AIConnections:manage")
          ? item
          : { ...item, has_api_key: item.has_api_key || Boolean(item.vault_field_name), vault_credential_id: null, vault_credential_name: null, vault_field_name: null, config_error: null };
        const emptyCollections = {
          agents: [], robots: [], folders: [], executions: [], schedules: [], roles: [], users: [],
          permissions: [], credentials: [], logs: [], projects: [], cards: [], columns: [], libraries: [],
          dependencies: [], versions: [], tree: [],
        };
        const body = method === "PATCH" && pathname.endsWith("/availability")
          ? { status: "success", message: "Device colocado em manutenção.", agent: { agent_id: "runner-fin-01", name: "Financeiro 01", environment: "production", host: "FIN-RPA-01", port: 8000, rpa_directory: "C:\\SAVANNAZ\\Robots", status: "online", accepting_work: false, maintenance_reason: "Atualização preventiva do runtime", availability_updated_at: "2026-09-26T15:00:00", last_heartbeat: "2026-09-26T14:58:30", heartbeat_age_seconds: 8, health_state: "healthy", session_status: "ready", username: "savannaz.rpa", execution_username: "savannaz.rpa", execution_domain: "CORP", display_width: 1920, display_height: 1080, display_scale: 100, display_current: { width: 1920, height: 1080 }, display_supported: [{ width: 1920, height: 1080 }] } }
          : pathname === "/auth/me"
          ? testCase.authenticated && viewer === 2
            ? { status: "success", user: { id: 2, username: "consulta", name: "Consulta SAVANNAZ", is_active: 1, permissions: ["Dashboard:view", "Agents:view"] } }
            : testCase.authenticated && viewer === 1
            ? { status: "success", user: { id: 1, username: "operador", name: testCase.longLabels ? "Administradora de automações corporativas da unidade Sudeste" : "Operador SAVANNAZ", is_active: 1, permissions, locale: testCase.locale ?? null, default_locale: "pt-BR" } }
            : { status: "unauthenticated" }
          : pathname === "/dashboard/overview"
            ? dashboardOverview(testCase.dashboard, new URL(route.request().url()).searchParams.get("period") ?? "24h", permissions, dashboardNow())
          : pathname === "/executions" && testCase.dashboard
            ? { status: "success", total: dashboardExecutions(testCase.dashboard).length, queue_warning_seconds: QUEUE_WARNING_SECONDS, executions: dashboardExecutions(testCase.dashboard) }
          : pathname === "/agents" && method === "POST" && testCase.interaction === "agent-create-error"
            ? { status: "error", error_code: "agent_token_key_unavailable", message: "O dispositivo não pôde ser criado porque a chave de proteção dos tokens dos Agents não está configurada no Control Room." }
          : pathname === "/agents/provisioning"
            ? { status: "success", total: testCase.provisioningData ? 1 : 0, provisionings: testCase.provisioningData ? [{ agent_id: "AGENT-PENDING-01", name: "Dispositivo pendente", environment: "development", status: "waiting", created_at: "2026-10-21T10:00:00Z", expires_at: "2026-10-21T10:30:00Z" }] : [] }
          : pathname === "/agents"
            ? { status: "success", total: testCase.agentData ? 3 : 0, agents: testCase.agentData ? [
                { agent_id: "runner-fin-01", name: "Financeiro 01", environment: "production", host: "FIN-RPA-01", port: 8000, rpa_directory: "C:\\SAVANNAZ\\Robots", status: "online", accepting_work: true, maintenance_reason: null, availability_updated_at: "2026-09-26T10:00:00", last_heartbeat: "2026-09-26T14:58:30", heartbeat_age_seconds: 8, health_state: "healthy", session_status: "ready", username: "savannaz.rpa", execution_username: "savannaz.rpa", execution_domain: "CORP", display_width: 1920, display_height: 1080, display_scale: 100, display_current: { width: 1920, height: 1080 }, display_supported: [{ width: 1920, height: 1080 }] },
                { agent_id: "runner-fiscal-02", name: "Fiscal 02", environment: "development", host: "FISCAL-RPA-02", port: 8000, rpa_directory: "C:\\SAVANNAZ\\Robots", status: "online", accepting_work: false, maintenance_reason: "Atualização programada do Windows", availability_updated_at: "2026-09-26T13:40:00", last_heartbeat: "2026-09-26T14:57:10", heartbeat_age_seconds: 20, health_state: "healthy", session_status: "ready", username: "savannaz.fiscal", execution_username: "savannaz.fiscal", execution_domain: "CORP", display_width: 1920, display_height: 1080, display_scale: 100, display_current: { width: 1920, height: 1080 }, display_supported: [{ width: 1920, height: 1080 }] },
                { agent_id: "runner-rh-03", name: "Recursos Humanos 03", environment: "production", host: "RH-RPA-03", port: 8000, rpa_directory: "C:\\SAVANNAZ\\Robots", status: "online", accepting_work: true, maintenance_reason: null, availability_updated_at: null, last_heartbeat: "2026-09-26T14:55:00", heartbeat_age_seconds: 210, health_state: "stale", session_status: "ready", username: "savannaz.rh", execution_username: "savannaz.rh", execution_domain: "CORP", display_width: 1920, display_height: 1080, display_scale: 100, display_current: { width: 1920, height: 1080 }, display_supported: [{ width: 1920, height: 1080 }] },
              ].map((agent) => (
                testCase.interaction === "agent-ai-settings" && agent.agent_id === "runner-fin-01"
                  ? { ...agent, workload_role: "ai", ai_run_mode: "sem_tela", ai_max_concurrent: 4 }
                  : testCase.interaction === "agent-ai-occupancy"
                    ? { ...agent, workload_role: agent.agent_id === "runner-fin-01" ? "ai" : "rpa_ai", ai_run_mode: "sem_tela", ai_max_concurrent: agent.agent_id === "runner-fin-01" ? 4 : agent.agent_id === "runner-fiscal-02" ? 2 : 1 }
                    : agent
              )) : [] }
          : pathname === "/agents/execution/available-agents"
            ? { status: "success", agents: testCase.automationData ? [
                { agent_id: "runner-fin-01", name: "Financeiro 01", status: "online", session_status: "ready", host: "FIN-RPA-01", port: 8000, rpa_directory: "C:\\SAVANNAZ\\Robots", username: "savannaz.rpa" },
                { agent_id: "runner-rh-03", name: "Recursos Humanos 03", status: "online", session_status: "ready", host: "RH-RPA-03", port: 8000, rpa_directory: "C:\\SAVANNAZ\\Robots", username: "savannaz.rh" },
              ] : [] }
          : pathname === "/development/projects"
            ? { status: "success", projects: testCase.automationData || testCase.kanbanData ? [
                { id: 37, name: "Conciliação bancária — regra fiscal", status: "modified", updated_at: "2026-09-26T18:30:00Z", checkout: { id: 8, user_id: 1 } },
                { id: 36, name: "Importação de documentos de transporte", status: "draft", updated_at: "2026-09-26T16:10:00Z", checkout: null },
                { id: 35, name: "Validação de fornecedores", status: "draft", updated_at: "2026-09-25T13:40:00Z", checkout: null },
              ] : [] }
          : pathname === "/development/workflow/board"
            ? { status: "success", stages: testCase.kanbanData ? [
                { id: 1, code: "BACKLOG", name: "Backlog", position: 1, is_active: true, total_projects: 1, projects: [{ id: 37, name: "Conciliação bancária", description: "Revisar conciliação mensal", status: "modified", current_stage_id: 1, base_robot_id: null, base_robot_name: null, base_version: null, folder_id: null, created_by: 1, created_at: "2026-09-20T10:00:00Z", updated_at: "2026-09-26T18:30:00Z", functional_responsible_id: null, technical_responsible_id: null, start_date: null, due_date: null, effort_hours: null, deleted_at: null, deleted_by: null, is_active: true }] },
                { id: 2, code: "DEVELOPMENT", name: "Em desenvolvimento", position: 2, is_active: true, total_projects: 1, projects: [{ id: 36, name: "Projeto de validação visual", description: "Validar o fluxo completo", status: "draft", current_stage_id: 2, base_robot_id: null, base_robot_name: null, base_version: null, folder_id: null, created_by: 1, created_at: "2026-09-21T10:00:00Z", updated_at: "2026-09-26T16:10:00Z", functional_responsible_id: null, technical_responsible_id: null, start_date: null, due_date: null, effort_hours: null, deleted_at: null, deleted_by: null, is_active: true }] },
                { id: 3, code: "READY_FOR_TEST", name: "Pronto para testes", position: 3, is_active: true, total_projects: 0, projects: [] },
                { id: 4, code: "TESTING", name: "Em testes", position: 4, is_active: true, total_projects: 0, projects: [] },
                { id: 5, code: "HOMOLOGATION", name: "Homologação", position: 5, is_active: true, total_projects: 0, projects: [] },
                { id: 6, code: "APPROVED", name: "Aprovado", position: 6, is_active: true, total_projects: 0, projects: [] },
                { id: 7, code: "PUBLISHED", name: "Publicado", position: 7, is_active: true, total_projects: 0, projects: [] },
              ] : [] }
          : pathname === "/development/card-users"
            ? { status: "success", users: [{ id: 1, name: "Operador SAVANNAZ" }, { id: 2, name: "Marina Costa" }] }
          : pathname === "/development/projects/37/comments"
            ? { status: "success", project_id: 37, total: 2, comments: [
                { id: 8, event_key: "comment-8", kind: "comment", project_id: 37, user_id: 2, user_name: "Marina Costa", content: "Validação concluída. Consulte a [documentação](https://example.com/validacao).", attachments: [], created_at: "2026-09-26T17:30:00Z", updated_at: "2026-09-26T17:30:00Z" },
                { id: 12, event_key: "stage-movement-12", kind: "stage_movement", project_id: 37, user_id: 1, user_name: "Operador SAVANNAZ", content: null, attachments: [], from_stage: { id: 2, code: "DEVELOPMENT", name: "Em desenvolvimento" }, to_stage: { id: 1, code: "BACKLOG", name: "Backlog" }, created_at: "2026-09-26T18:15:00Z", updated_at: "2026-09-26T18:15:00Z" },
              ] }
          : pathname === "/robot-folders"
            ? { status: "success", folders: testCase.automationData ? [{ id: 1, name: "Financeiro", parent_id: null }, { id: 2, name: "Fiscal", parent_id: null }, { id: 3, name: "RH", parent_id: null }, { id: 4, name: "Conciliações", parent_id: 1 }, { id: 5, name: "Fechamento mensal", parent_id: 4 }] : [] }
          : pathname === "/robots/root"
            ? { status: "success", total: testCase.robotData || testCase.automationData ? 1 : 0, robots: testCase.robotData || testCase.automationData ? [{ id: 12, name: "Conciliação financeira", filename: "conciliacao-financeira.zip", version: 4, file_hash: "a".repeat(64), file_path: "storage/releases/12/v4.zip" }] : [] }
          : pathname === "/robots/12/versions"
            ? { status: "success", robot: { id: 12, name: "Conciliação financeira", filename: "conciliacao-financeira.zip", current_version: 4 }, total: 3, versions: [
                { id: 104, version: 4, filename: "conciliacao-financeira-v4.zip", file_hash: "a".repeat(64), published_at: "2026-09-26T18:30:00Z", created_at: "2026-09-26T18:30:02Z", is_current: true, declared_variables: ["Financeiro_Email"], publisher: { id: 1, name: "Operador SAVANNAZ", username: "operador" }, source_project: { id: 37, name: "Conciliação — regra fiscal setembro" } },
                { id: 103, version: 3, filename: "conciliacao-financeira-v3.zip", file_hash: "b".repeat(64), published_at: "2026-08-18T11:20:00Z", created_at: "2026-08-18T11:20:01Z", is_current: false, declared_variables: [], publisher: { id: 2, name: "Marina Costa", username: "marina" }, source_project: { id: 31, name: "Conciliação — tolerância bancária" } },
                { id: 102, version: 2, filename: "conciliacao-financeira-v2.zip", file_hash: "c".repeat(64), published_at: null, created_at: "2026-07-02T09:10:00Z", is_current: false, publisher: null, source_project: null },
              ] }
          : pathname === "/robots/12/versions/4/libraries"
            ? { status: "success", total: 2, libraries: [
                { library_id: 8, name: "Integração Bancária", import_name: "savannaz_bank", library_version_id: 19, version: "2.4.0", is_current_production: true },
                { library_id: 11, name: "Documentos Fiscais", import_name: "savannaz_fiscal", library_version_id: 22, version: "1.8.2", is_current_production: false },
              ] }
          : pathname === "/libraries/tree"
            ? { status: "success", total_folders: testCase.libraryData ? 3 : 0, total_libraries: testCase.libraryData ? 2 : 0, tree: testCase.libraryData ? [{
                type: "folder", id: 31, name: "Integrações", parent_id: null, created_by: 1, created_at: "2026-08-10T12:00:00Z", updated_at: "2026-09-20T09:00:00Z", is_active: true, children: [{
                  type: "folder", id: 32, name: "Financeiro", parent_id: 31, created_by: 1, created_at: "2026-08-10T12:00:00Z", updated_at: "2026-09-20T09:00:00Z", is_active: true, children: [{
                    type: "library", id: 45, name: "Conciliação bancária", import_name: "savannaz_bank", description: "Rotinas compartilhadas de conciliação.", folder_id: 32, created_by: 1, created_at: "2026-08-12T12:00:00Z", updated_at: "2026-09-22T09:00:00Z", is_active: true,
                  }],
                }, {
                  type: "library", id: 44, name: "Conectores ERP", import_name: "savannaz_erp", description: "Conectores reutilizáveis para os ERPs homologados.", folder_id: 31, created_by: 1, created_at: "2026-08-11T12:00:00Z", updated_at: "2026-09-21T09:00:00Z", is_active: true,
                }],
              }, {
                type: "folder", id: 33, name: "Documentos", parent_id: null, created_by: 1, created_at: "2026-08-13T12:00:00Z", updated_at: "2026-09-23T09:00:00Z", is_active: true, children: [],
              }] : [] }
          : pathname === "/variables/3/reveal" && method === "POST"
            ? { status: "success", name: "Portal_Fornecedor_Codigo", value: "FORN-2026-8841" }
          : pathname === "/variables/3/history"
            ? { status: "success", events: [
                { action: "revealed", hidden: true, old_value: null, new_value: null, old_comment: null, new_comment: null, username: "marina", created_at: "2026-12-04T08:00:00Z" },
                { action: "created", hidden: true, old_value: null, new_value: null, old_comment: null, new_comment: "Código de acesso do portal de fornecedores.", username: "operador", created_at: "2026-12-03T09:00:00Z" },
              ] }
          : /^\/variables\/\d+\/history$/.test(pathname)
            ? { status: "success", events: [
                { action: "updated", hidden: false, old_value: "financas@empresa.com", new_value: "financeiro@empresa.com", old_comment: "Caixa que recebe os relatórios de conciliação.", new_comment: "Caixa que recebe os relatórios de conciliação.", username: "marina", created_at: "2026-12-10T14:30:00Z" },
                { action: "created", hidden: false, old_value: null, new_value: "financas@empresa.com", old_comment: null, new_comment: "Caixa que recebe os relatórios de conciliação.", username: "operador", created_at: "2026-12-01T10:00:00Z" },
              ] }
          : pathname === "/variables"
            ? { status: "success", variables: testCase.variableData ? [
                { id: 1, name: "Financeiro_Email", value: "financeiro@empresa.com", hidden: false, comment: "Caixa que recebe os relatórios de conciliação.", created_at: "2026-12-01T10:00:00Z", created_by_username: "operador", updated_at: "2026-12-10T14:30:00Z", updated_by_username: "marina", used_by: [{ robot_id: 12, robot_name: "Conciliação financeira", versions: [3, 4] }] },
                { id: 2, name: "Pasta_Notas_Fiscais_Processadas_Unidade_Sudeste_2026", value: "\\\\arquivos-corporativos\\fiscal\\notas\\processadas\\unidade-sudeste\\2026\\dezembro", hidden: false, comment: "", created_at: "2026-12-02T09:00:00Z", created_by_username: "operador", updated_at: "2026-12-02T09:00:00Z", updated_by_username: "operador", used_by: [] },
                { id: 3, name: "Portal_Fornecedor_Codigo", value: null, hidden: true, comment: "Código de acesso do portal de fornecedores.", created_at: "2026-12-03T09:00:00Z", created_by_username: "operador", updated_at: "2026-12-03T09:00:00Z", updated_by_username: "operador", used_by: [{ robot_id: 12, robot_name: "Conciliação financeira", versions: [4] }] },
              ] : [] }
          : pathname === "/vault/folders"
            ? { status: "success", folders: testCase.vaultData ? [
                { id: 4, name: "Financeiro", parent_id: null, children: [
                  { id: 7, name: "Produção", parent_id: 4, children: [] },
                ] },
              ] : [] }
          : pathname === "/vault/credentials"
            ? { status: "success", credentials: testCase.vaultData ? [
                { id: 21, name: "ERP Financeiro", folder_id: 7, created_at: "2026-06-12T10:00:00Z", updated_at: "2026-09-25T16:40:00Z", fields: [
                  { id: 81, name: "Usuário", value: "svc.savannaz.financeiro", is_secret: false },
                  { id: 82, name: "Senha", value: "********", is_secret: true },
                  { id: 83, name: "Tenant", value: "BR-SP-01", is_secret: false },
                ] },
                { id: 22, name: "Portal Bancário", folder_id: 7, created_at: "2026-07-08T09:30:00Z", updated_at: "2026-09-20T13:15:00Z", fields: [
                  { id: 84, name: "Login", value: "tesouraria.rpa", is_secret: false },
                  { id: 85, name: "Senha", value: "********", is_secret: true },
                  { id: 86, name: "Token MFA", value: "********", is_secret: true },
                ] },
              ] : [] }
          : pathname === "/schedules"
              ? { status: "success", total: testCase.scheduleData ? 1 : 0, schedules: testCase.scheduleData ? [{ id: 18, robot_id: 12, robot_name: "Conciliação financeira", agent_id: null, agent_name: "Automático", tipo: "daily", data_inicio: "2026-09-20T08:00:00", horario: "08:00", dias_semana: null, ativo: true, proxima_execucao: "2026-09-27T08:00:00", ultima_execucao: "2026-09-25T08:00:05", intervalo_ativo: false, intervalo_valor: null, intervalo_unidade: null, horario_fim: null, misfire_policy: "skip", misfire_grace_seconds: 600, ultima_ocorrencia_perdida: "2026-09-26T08:00:00" }] : [] }
            : pathname === "/schedules/options"
              ? { status: "success", timezone: "America/Sao_Paulo", robots: [{ id: 12, name: "Conciliação financeira" }], agents: [{ agent_id: "runner-01", name: "Dispositivo Financeiro", status: "online" }] }
            : pathname === "/roles/permissions"
              ? testCase.roleData ? [{ id: 1, resource: "Robots", action: "view" }, { id: 2, resource: "Robots", action: "create" }] : []
            : pathname === "/roles/7/permissions"
              ? testCase.roleData ? [{ id: 1, resource: "Robots", action: "view" }] : []
            : pathname === "/roles"
              ? testCase.roleData ? [{ id: 7, name: "Operação assistida", description: "Consulta execuções e dispositivos sem alterar configurações." }] : []
            : pathname === "/auth/locale"
              ? { default_locale: testCase.locale ?? "pt-BR" }
            : pathname === "/auth/me/locale"
              ? { locale: JSON.parse(route.request().postData() || "{}").locale, default_locale: "pt-BR" }
            : pathname === "/settings/locale"
              ? { default_locale: method === "PUT" ? JSON.parse(route.request().postData() || "{}").default_locale : "pt-BR" }
            : pathname === "/settings/email/status"
              ? { ready: testCase.emailReady ?? true }
            : pathname === "/settings/email/test"
              ? { status: "success", message: "E-mail de teste enviado.", tested_at: "2026-09-26T18:40:00Z" }
            : pathname === "/settings/email"
              ? method === "PUT"
                ? (emailSaved = { ...emailSettingsMock(testCase), ...JSON.parse(route.request().postData() || "{}"), configured: true, ready: false, has_secret: true, tested_at: null })
                : emailSaved ?? emailSettingsMock(testCase)
            : /^\/auth\/users\/\d+\/sign-in$/.test(pathname)
              ? { status: "success", message: "Forma de acesso atualizada.", user: { id: 12, email: "ana@empresa.example", second_factor: "totp" } }
            : /^\/auth\/users\/\d+\/initial-password$/.test(pathname)
              ? { status: "success", initial_password: JSON.parse(route.request().postData() || "{}").delivery === "show"
                ? { delivery: "shown", password: "Kp7m-Rt4x-Wz9a-Hq3n", expires_in_minutes: 15 }
                : { delivery: "email_sent", email_hint: "a***@empresa.example", expires_in_minutes: 15 } }
            : pathname === "/auth/users" && method === "POST"
              ? { status: "success", message: "Usuário criado com sucesso.", user: { id: 13, username: "bia.fiscal", name: "Bia Fiscal", is_active: 1 }, initial_password: testCase.emailFails
                ? { delivery: "email_failed", email_hint: "b***@empresa.example", expires_in_minutes: 15 }
                : { delivery: "shown", password: "Kp7m-Rt4x-Wz9a-Hq3n", expires_in_minutes: 15 } }
            : pathname === "/auth/users"
              ? testCase.userData ? [{ id: 12, username: "ana.operacao", name: "Ana Operação", is_active: 1, email: "ana@empresa.example", second_factor: "email", first_access: testCase.firstAccess ?? null, roles: [{ id: 7, name: "Operação assistida" }] }] : []
            : pathname === "/executions"
              ? { status: "success", total: testCase.forceEmpty ? 0 : 1, queue_warning_seconds: 900, executions: testCase.forceEmpty ? [] : [{ id: 142, source_type: "robot", robot_id: 9, robot_version: 3, project_id: null, robot_name: "Conciliação financeira", filename: "conciliacao.zip", folder_name: "Financeiro / Fechamento", user_id: 1, username: "operador", user_name: "Operador SAVANNAZ", agent_id: "runner-03", agent_name: "Financeiro 03", schedule_id: null, schedule_run_id: null, pid: testCase.queueData ? null : 4872, status: testCase.queueData ? "queued" : "running", priority: testCase.queueData ? "urgent" : "normal", queued_at: testCase.queueData ? "2026-09-26T10:00:00Z" : null, queue_position: testCase.queueData ? 1 : null, queue_wait: testCase.queueData ? { reason: "agent_busy", execution_id: 139, execution_active: false } : null, started_at: testCase.queueData ? null : "2026-09-26T14:45:00Z", finished_at: null, error_message: null }] }
              : pathname === "/executions/history"
                ? { status: "success", executions: testCase.historyData ? [
                    { id: 381, robot_name: "Conciliação financeira", folder_name: "Financeiro / Fechamento", user_id: 1, username: "operador", user_name: "Operador SAVANNAZ", agent_name: "Financeiro 03", started_at: "2026-09-26T17:40:00Z", finished_at: "2026-09-26T17:41:18Z", status: "success", error_message: null },
                    { id: 380, robot_name: "Importação fiscal", folder_name: "Fiscal", user_id: 2, username: "ana.operacao", user_name: "Ana Operação", agent_name: "Fiscal 02", started_at: "2026-09-26T16:10:00Z", finished_at: "2026-09-26T16:10:23Z", status: "error", error_message: "Falha controlada ao validar o arquivo de entrada." },
                  ] : [] }
              : pathname === "/logs"
                ? { status: "success", total: 3, truncated: false, logs: [
                    { timestamp: "2026-09-26T18:42:03Z", level: "ERROR", message: "Falha controlada ao consultar o Device.", event: "agent_health_failed", request_id: "req-9001", service: "control-room" },
                    { timestamp: "2026-09-26T18:41:55Z", level: "WARNING", message: "Device sem heartbeat dentro da janela esperada.", event: "agent_offline" },
                    { timestamp: "2026-09-26T18:41:30Z", level: "INFO", message: "Ciclo de monitoramento concluído.", event: "agent_monitor_cycle" },
                  ] }
              : pathname === "/baboon/mcp/tokens"
                ? [
                    { id: 3, name: "Claude Desktop — notebook", token_prefix: "svz_mcp_a1b2", scope: "read", created_at: "2026-12-01T12:00:00", expires_at: "2027-01-30T12:00:00", last_used_at: "2026-12-13T18:20:00", revoked: false, revoked_at: null },
                    { id: 2, name: "Codex — revisão de execuções com um nome bem longo para testar a quebra", token_prefix: "svz_mcp_c3d4", scope: "read_execute", created_at: "2026-11-01T12:00:00", expires_at: "2026-11-08T12:00:00", last_used_at: null, revoked: false, revoked_at: null },
                    { id: 1, name: "Teste antigo", token_prefix: "svz_mcp_e5f6", scope: "read", created_at: "2026-10-01T12:00:00", expires_at: "2026-10-31T12:00:00", last_used_at: null, revoked: true, revoked_at: "2026-10-05T09:00:00" },
                  ]
              : pathname === "/baboon/mcp/admin/tokens"
                ? [
                    { id: 4, user_id: 2, username: "marina", name: "Claude Desktop", token_prefix: "svz_mcp_g7h8", scope: "read", created_at: "2026-12-02T12:00:00", expires_at: "2027-01-01T12:00:00", last_used_at: null, revoked: false, revoked_at: null },
                  ]
              : pathname === "/baboon/mcp/tools"
                ? [
                    { name: "listar_robos", title: "Listar robôs", description: "Lista os robôs publicados que a pessoa pode ver.", risk: "read", required_permissions: ["Robots:view"], enabled: true, role_ids: [1, 2], updated_at: "2026-12-10T10:00:00", updated_by_user_id: 1, update_reason: "Piloto com a equipe de operação" },
                    { name: "executar_robo", title: "Executar robô", description: "Coloca uma execução na fila do Device escolhido.", risk: "execute", required_permissions: ["Executions:execute", "Robots:view"], enabled: false, role_ids: [], updated_at: null, updated_by_user_id: null, update_reason: null },
                  ]
              : pathname === "/baboon/mcp/roles"
                ? [{ id: 1, name: "Administrador" }, { id: 2, name: "Operação assistida" }, { id: 3, name: "Sustentação de automações corporativas" }]
              : pathname === "/baboon/mcp/settings"
                ? { enabled: false, calls_per_minute: 60, executions_per_hour: 20, updated_at: null, updated_by_user_id: null, update_reason: null }
              : pathname === "/baboon/mcp/audit"
                ? { total: 2, items: [
                    { id: 9, created_at: "2026-12-10T10:00:00", event: "mcp.tool.updated", outcome: "allowed", actor_user_id: 1, actor_username: "operador", token_prefix: null, tool_name: "listar_robos", detail: "enabled=true roles=[1, 2]", reason: "Piloto com a equipe de operação", client_ip: "10.0.0.15", request_id: "req-mcp-9" },
                    { id: 8, created_at: "2026-12-01T12:00:00", event: "mcp.token.created", outcome: "allowed", actor_user_id: 1, actor_username: "operador", token_prefix: "svz_mcp_a1b2", tool_name: null, detail: "scope=read expires_in_days=60", reason: null, client_ip: "10.0.0.15", request_id: "req-mcp-8" },
                  ] }
              : pathname === "/baboon/assistants/available"
                ? [
                    { id: 1, name: "Assistente de Normas Internas", description: "Responde com base nas normas e procedimentos da pasta de rede da Qualidade.", icon: "file-text", starter_prompts: ["Qual o prazo para aprovar uma compra?", "Onde está a norma de férias?"], folder_path: ["Qualidade", "Normas"], answered_by: "lion_ai", answer_deadline_seconds: 150, tool_kinds: ["knowledge", "source", "mcp"], tool_groups: [{ kind: "knowledge", name: null, icon: null, items: ["Normas da Qualidade", "Políticas de RH"] }, { kind: "source", name: null, icon: null, items: ["Pasta de rede da Qualidade"] }, { kind: "mcp", name: "Microsoft Learn", icon: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", items: ["Pesquisar na documentação", "Abrir página"] }, { kind: "mcp", name: "Planilhas", icon: null, items: ["Ler planilha"] }] },
                    { id: 3, name: "Agente de RH", description: null, icon: null, starter_prompts: [], folder_path: ["RH"], answered_by: "source_code", answer_deadline_seconds: 150 },
                    { id: 4, name: "Normas ISO 9001", description: "Requisitos da ISO 9001 e auditorias internas.", icon: null, starter_prompts: [], folder_path: ["Qualidade", "Normas", "ISO"], answered_by: "lion_ai", answer_deadline_seconds: 150 },
                    { id: 6, name: "Dúvidas gerais", description: "Perguntas do dia a dia sobre o Lion.", icon: "bot", starter_prompts: [], folder_path: [], answered_by: "lion_ai", answer_deadline_seconds: 150 },
                  ]
              : pathname === "/baboon/assistants/available/1/conversations"
                ? [
                    { id: 5, assistant_id: 1, title: "Qual o prazo para aprovar uma solicitação de compra acima do limite?", updated_at: new Date().toISOString() },
                    { id: 4, assistant_id: 1, title: "Política de férias", updated_at: "2026-12-10T09:00:00" },
                  ]
              : pathname === "/baboon/assistants/conversations/5"
                ? { id: 5, assistant_id: 1, title: "Qual o prazo para aprovar uma solicitação de compra acima do limite?", updated_at: "2026-12-13T14:20:00", last_run: { status: "concluida", started_at: "2026-12-13T14:19:40", duration_ms: 3400, tools: [{ kind: "fonte", name: "buscar_normas" }, { kind: "conhecimento", name: null }] }, messages: [
                    { id: 21, role: "user", content: "Qual o prazo para aprovar uma solicitação de compra acima do limite?", files: [], notices: [], created_at: "2026-12-13T14:19:40" },
                    { id: 22, role: "assistant", content: "Pelo procedimento de compras, o prazo é de 3 dias úteis.\nAcima de R$ 50 mil a aprovação também passa pela diretoria.", files: [{ id: 31, name: "PR-COMPRAS-007 Aprovação de solicitações com nome bem longo.docx" }, { id: 32, name: "Tabela de alçadas.csv" }], notices: ["A fonte Arquivo morto não respondeu a tempo; a resposta usou só as outras fontes."], created_at: "2026-12-13T14:20:00" },
                  ] }
              : pathname === "/baboon/assistants/available/6/conversations"
                ? [{ id: 7, assistant_id: 6, title: "Gerar o relatório de vendas", updated_at: "2026-12-16T10:00:00" }]
              : pathname === "/baboon/assistants/conversations/7"
                ? { id: 7, assistant_id: 6, title: "Gerar o relatório de vendas", updated_at: "2026-12-16T10:00:00", messages: [
                    { id: 41, role: "user", content: "Abra o portal e gere o relatório de vendas de novembro.", files: [], notices: [], images: [], created_at: "2026-12-16T09:59:30" },
                    { id: 42, role: "assistant", content: "Abri o portal. Esta é a tela atual.", files: [], notices: [], images: ["data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="], created_at: "2026-12-16T10:00:00" },
                  ], pending_action: { kind: "provider", description: "Clicar no botão \"Gerar relatório\" do portal de vendas.", name: null, expires_at: "2099-12-16T10:05:00", can_approve: true } }
              : /^\/baboon\/assistants\/available\/\d+\/conversations$/.test(pathname)
                ? []
              : pathname === "/baboon/assistants/ui-flags"
                ? { new_screens: Boolean(testCase.newScreens) }
              : pathname === "/baboon/assistants/admin/capabilities"
                ? { can_create: true, can_manage: true, can_act: true, default_guardrails: "Use só o que as ferramentas devolverem.\nNo máximo {limite} chamadas de ferramenta.\nNão invente arquivos nem números." }
              : pathname === "/baboon/assistants/admin/assistants"
                ? [
                    { id: 1, name: "Assistente de Normas Internas", description: "Normas e procedimentos da Qualidade.", instructions: "Responda em português e cite os arquivos.", provider_id: 1, folder_id: 2, mode: "tools", published: true, role_ids: [1, 2], source_ids: [1], ai_device_ids: ["ia-01", "ia-antiga"], live_without_ai_devices: false, max_tool_calls: null, answer_deadline_seconds: null, effective_max_tool_calls: 5, effective_answer_deadline_seconds: 150, created_by_user_id: 1, updated_at: "2026-12-12T10:00:00", can_edit: true, can_act: true, published_version: 2, pending_version: testCase.interaction === "assistant-devices" ? 3 : null, pending_mode: testCase.interaction === "assistant-devices" ? "all" : null, draft_changed: testCase.interaction !== "assistant-devices", next_version: 3, model: "claude-sonnet-5-5", creativity: 0.4, output_format: "json", output_schema: { type: "object", properties: { prazo_dias: { type: "integer" } }, required: ["prazo_dias"] }, guardrails: null, content_filter: { blocked_terms: ["salário da diretoria"], mask: ["cpf"], topic_terms: ["norma", "procedimento"] }, knowledge_base_ids: [1], icon: "file-text", owner_user_id: 1, owner_name: "operador", starter_prompts: ["Qual o prazo para aprovar uma compra?", "Onde está a norma de férias?"], memory_mode: "turns", memory_turns: 6, tool_result_max_chars: 20000, history_max_chars: 30000, fallback_model: "claude-haiku-5-5", fallback_providers: [{ provider_id: 6, model: null }, { provider_id: 2, model: "llama3.1" }], chat_files_mode: "request", chat_files_base_id: null, is_favorite: true, stats: { runs_today: 12, success_rate: 0.9167, avg_duration_ms: 8400 } },
                    { id: 2, name: "Assistente Fiscal (rascunho)", description: null, instructions: "", provider_id: null, folder_id: null, mode: "tools", published: false, role_ids: [], source_ids: [], ai_device_ids: [], live_without_ai_devices: false, max_tool_calls: null, answer_deadline_seconds: null, effective_max_tool_calls: 5, effective_answer_deadline_seconds: 150, created_by_user_id: 2, updated_at: "2026-12-11T10:00:00", can_edit: true, can_act: false, published_version: null, pending_version: null, pending_mode: null, draft_changed: false, next_version: 1, model: null, creativity: null, output_format: "text", output_schema: null, guardrails: "Responda só sobre tributos federais.", content_filter: { blocked_terms: [], mask: [], topic_terms: [] }, knowledge_base_ids: [], icon: null, owner_user_id: null, owner_name: null, starter_prompts: [], memory_mode: "none", memory_turns: null, tool_result_max_chars: null, history_max_chars: null, fallback_model: null, fallback_providers: [], chat_files_mode: "request", chat_files_base_id: null, is_favorite: false, stats: { runs_today: 0, success_rate: null, avg_duration_ms: null } },
                  ]
              : pathname === "/baboon/assistants/admin/assistants/1/devices"
                ? {
                    live_version: 2, pending_version: 3, pending_mode: "all",
                    devices: [
                      { agent_id: "ia-01", name: "VM IA 01", status: "pronta", error: null, available: true, is_ai: true },
                      { agent_id: "ia-03", name: "VM IA 03", status: "instalando", error: null, available: true, is_ai: true },
                      { agent_id: "ia-04", name: "VM IA 04", status: "pendente", error: null, available: false, is_ai: true },
                      { agent_id: "ia-05", name: "VM RPA e IA 05 com nome de máquina bem longo", status: "falhou", error: "A instalação dos pacotes falhou na máquina de IA. Confira o requirements.txt e o índice de pacotes.", available: true, is_ai: true },
                    ],
                  }
              : pathname === "/baboon/assistants/admin/assistants/1/releases"
                ? [
                    { id: 12, version_number: 2, published_at: "2026-12-14T10:00:00", published_by_username: "operador", live: true, pending: false, provider_name: "Claude", model: "claude-opus-5-5", instructions: "Responda em português e cite os arquivos." },
                    { id: 11, version_number: 1, published_at: "2026-12-10T10:00:00", published_by_username: "operador", live: false, pending: false, provider_name: "Servidor de IA interno com nome bem longo", model: "llama3.1", instructions: "Responda em português." },
                  ]
              : pathname === "/baboon/assistants/admin/folders"
                ? [
                    { id: 1, name: "Qualidade", parent_id: null, updated_at: "2026-12-12T10:00:00" },
                    { id: 2, name: "Normas", parent_id: 1, updated_at: "2026-12-12T10:00:00" },
                    { id: 3, name: "RH", parent_id: null, updated_at: "2026-12-12T10:00:00" },
                  ]
              : pathname === "/baboon/assistants/admin/ai-device-options"
                ? [
                    { agent_id: "ia-01", name: "VM IA 01", workload_role: "ai", available: true },
                    { agent_id: "ia-02", name: "VM RPA e IA 02 com nome de máquina bem longo", workload_role: "rpa_ai", available: false },
                  ]
              : pathname === "/baboon/assistants/admin/roles"
                ? [{ id: 1, name: "Administrador" }, { id: 2, name: "Operação assistida" }, { id: 3, name: "Sustentação de automações corporativas" }]
              : pathname === "/baboon/assistants/admin/provider-options" || pathname === "/baboon/assistants/admin/providers"
                ? [
                    { id: 1, name: "Claude", kind: "anthropic", model: "claude-opus-5-5", base_url: "{{global:ENDERECO_IA}}", template: { pedido: { caminho: "/messages" }, modelos: { caminho: "/models", lista: "data", id: "id" } }, model_options: ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"], has_api_key: true, vault_credential_id: 4, vault_credential_name: "Conta de leitura da rede", vault_field_name: "api_key", config_error: "O endereço deste provedor vem de uma variável global que agora aponta para outro servidor. Se estiver certo, abra o provedor e salve de novo para confirmar.", key_in_url: false, acts: false, runs_in_cloud: true, updated_at: "2026-12-12T09:00:00" },
                    { id: 3, name: "ChatGPT Agents", kind: "template", model: "computer-use-preview", base_url: "https://api.openai.com", has_api_key: true, vault_credential_id: null, vault_credential_name: null, vault_field_name: null, config_error: null, key_in_url: false, acts: true, runs_in_cloud: true, updated_at: "2026-12-16T09:00:00" },
                    { id: 2, name: "Servidor de IA interno", kind: "openai_compatible", model: "llama3.1", base_url: "http://servidor-ia:11434/v1", has_api_key: false, vault_credential_id: null, vault_credential_name: null, vault_field_name: null, config_error: null, key_in_url: true, acts: false, runs_in_cloud: false, updated_at: null, template: { pedido: { caminho: "/chat/completions" } }, model_options: [], purpose: "conversa" },
                    { id: 6, name: "OpenAI da empresa", kind: "openai", model: "gpt-5", base_url: "https://api.openai.com/v1", has_api_key: true, vault_credential_id: null, vault_credential_name: null, vault_field_name: null, config_error: null, key_in_url: false, acts: false, runs_in_cloud: true, updated_at: null, template: { pedido: { caminho: "/chat/completions" } }, model_options: ["gpt-5"], purpose: "conversa" },
                  ].map(connectionView)
              : pathname === "/baboon/assistants/admin/source-options" || pathname === "/baboon/assistants/admin/sources"
                ? [
                    { id: 1, can_edit: canEditTool(false), name: "Pasta de rede da Qualidade", description: "Normas em \\\\servidor\\qualidade.", config: { pasta: "\\\\servidor\\qualidade" }, vault_credential_id: 4, vault_credential_name: "Conta de leitura da rede", current_version: { mode: "tools", tools: [{ name: "buscar", description: "Procura trechos nos documentos da pasta." }, { name: "listar", description: "Lista os arquivos de uma subpasta." }], can_download: true, id: 3, version_number: 2, sha256: "9f2c1a7b4e8d0c3f6a5b2e1d7c9f0a3b6e8d1c4f7a2b5e9d0c3f6a8b1e4d7c2f", size_bytes: 48213, original_filename: "fonte-pasta-rede.zip", notes: "Busca também em CSV.", published_at: "2026-12-12T08:00:00" }, assistant_count: 1, updated_at: "2026-12-12T08:00:00" },
                    { id: 2, can_edit: canEditTool(true), name: "Arquivo morto", description: null, config: {}, vault_credential_id: null, vault_credential_name: null, current_version: null, assistant_count: 0, updated_at: null },
                  ]
              : pathname === "/baboon/assistants/admin/sources/1/versions"
                ? [
                    { mode: "tools", tools: [{ name: "buscar", description: "Procura trechos nos documentos da pasta." }, { name: "listar", description: "Lista os arquivos de uma subpasta." }], can_download: true, id: 3, version_number: 2, sha256: "9f2c1a7b4e8d0c3f6a5b2e1d7c9f0a3b6e8d1c4f7a2b5e9d0c3f6a8b1e4d7c2f", size_bytes: 48213, original_filename: "fonte-pasta-rede.zip", notes: "Busca também em CSV.", published_at: "2026-12-12T08:00:00" },
                    { mode: "tools", tools: [{ name: "buscar", description: "" }], can_download: true, id: 2, version_number: 1, sha256: "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b", size_bytes: 40110, original_filename: "fonte-pasta-rede.zip", notes: null, published_at: "2026-12-01T08:00:00" },
                  ]
              : pathname === "/baboon/assistants/admin/pdf-readers/2/test"
                ? { ok: true, pages: 2, preview: "Norma de qualidade\n\nRevisão 4, vigente desde março.", error: null, error_detail: null }
              : pathname === "/baboon/assistants/admin/pdf-readers"
                ? [
                    { id: 1, can_edit: canEditTool(true), name: "OCR da Qualidade", sha256: "a".repeat(64), size_bytes: 48213, created_at: "2026-12-18T14:20:00", created_by: "operador", in_use: true },
                    { id: 2, can_edit: canEditTool(false), name: "Leitor de notas digitalizadas com nome bem comprido", sha256: "b".repeat(64), size_bytes: 1048576, created_at: "2026-12-10T09:00:00", created_by: "analista.qualidade", in_use: false },
                  ]
              : pathname === "/baboon/assistants/admin/settings"
                ? { max_tool_calls: 5, call_timeout_seconds: 120, answer_deadline_seconds: 150, max_response_mb: 5, questions_per_minute: 10, ceiling_tool_calls: 50, ceiling_deadline_seconds: 1800, ceiling_response_mb: 50, source_tool_timeout_seconds: 20, source_answer_timeout_seconds: 150, source_download_timeout_seconds: 60, knowledge_max_file_mb: 50, site_max_mb: 10, site_timeout_seconds: 30, site_max_redirects: 5, attachment_types: ["pdf", "docx", "xlsx", "txt", "csv", "md", "html"], attachment_max_mb: 20, attachment_max_files: 5, attachment_expiry_days: 7, attachment_text_max_chars: 100000, content_filter: { blocked_terms: ["senha", "token de acesso"], mask: ["cpf", "email", "cartao"] }, pdf_reader_location: "cheetah", pdf_reader: "proprio", pdf_reader_provider_id: null, pdf_reader_package_id: 1, pdf_reader_timeout_seconds: 300, reading_ceilings: [{ location: "lion", reader: "pypdf", file_max_mb: null, site_max_mb: null }, { location: "cheetah", reader: "pypdf", file_max_mb: 64, site_max_mb: 50 }, { location: "cheetah", reader: "proprio", file_max_mb: 64, site_max_mb: 50 }], updated_at: null }
              : pathname === "/baboon/assistants/admin/settings/affected-agents"
                ? [
                    { id: 1, name: "Assistente de Normas Internas", reasons: ["Consultas às Fontes por pergunta: 5 → 8"] },
                    { id: 2, name: "Assistente Fiscal (rascunho)", reasons: ["Consultas às Fontes por pergunta: 5 → 8", "Tempo total da pergunta: 150 s → 200 s"] },
                  ]
              : pathname === "/baboon/assistants/admin/owner-options"
                ? [{ id: 1, name: "operador" }, { id: 2, name: "Analista da Qualidade" }]
              : pathname === "/baboon/assistants/knowledge/bases"
                ? (testCase.name.includes("knowledge-empty") ? [] : [
                    { id: 1, name: "Normas da Qualidade", description: "Procedimentos e instruções de trabalho publicados pela Qualidade.", chunk_size: 1200, chunk_overlap: 150, top_k: 5, roles: [{ role_id: 1, level: "promover" }, { role_id: 2, level: "ler" }], my_level: "promover", documents: { pronta: 2, processando: 1, falha: 1 }, used_by: ["Assistente de Normas Internas"], updated_at: "2026-12-16T10:00:00", semantic_enabled: true, embedding_provider_id: 5, embedding_provider_name: "Embeddings internos", embedding_model: "nomic-embed-text", vector_store_id: 1, vector_store_name: "Banco do Lion", vector_generation: 2, vectors: { pronta: 1, processando: 1, falha: 1, desligada: 1 } },
                    { id: 2, name: "Portal de RH com nome de base bem longo para testar quebra", description: null, chunk_size: 800, chunk_overlap: 100, top_k: 8, roles: [{ role_id: 3, level: "contribuir" }], my_level: "contribuir", documents: { pronta: 1 }, used_by: [], updated_at: "2026-12-15T10:00:00", semantic_enabled: false, embedding_provider_id: null, embedding_provider_name: null, embedding_model: null, vector_store_id: null, vector_store_name: null, vector_generation: 0, vectors: { desligada: 1 } },
                  ])
              : pathname === "/baboon/assistants/knowledge/bases/1/documents"
                ? [
                    { id: 11, base_id: 1, kind: "arquivo", title: "PR-COMPRAS-007 Aprovação de solicitações com nome bem longo.pdf", url: null, content_type: "application/pdf", size_bytes: 482133, status: "pronta", status_detail: null, chunk_count: 42, processed_at: "2026-12-16T10:02:00", created_at: "2026-12-16T10:00:00", vector_status: "pronta", vector_detail: null },
                    { id: 12, base_id: 1, kind: "site", title: "Normas publicadas na intranet", url: "https://intranet.exemplo.local/normas", content_type: "text/html", size_bytes: 91200, status: "pronta", status_detail: null, chunk_count: 9, processed_at: "2026-12-16T10:05:00", created_at: "2026-12-16T10:04:00", vector_status: "falha", vector_detail: "O banco de vetores não respondeu. O Lion tenta de novo sozinho." },
                    { id: 13, base_id: 1, kind: "arquivo", title: "Tabela de alçadas.xlsx", url: null, content_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", size_bytes: 20480, status: "processando", status_detail: null, chunk_count: 0, processed_at: null, created_at: "2026-12-16T10:06:00", vector_status: "processando", vector_detail: null },
                    { id: 14, base_id: 1, kind: "arquivo", title: "Manual escaneado.pdf", url: null, content_type: "application/pdf", size_bytes: 3145728, status: "falha", status_detail: "O PDF não tem texto (parece escaneado).", chunk_count: 0, processed_at: "2026-12-16T10:07:00", created_at: "2026-12-16T10:06:30", vector_status: "desligada", vector_detail: null },
                  ]
              : pathname === "/baboon/assistants/knowledge/semantic-options"
                ? {
                    providers: [{ id: 5, name: "Embeddings internos", model: "nomic-embed-text", model_options: ["nomic-embed-text", "mxbai-embed-large"] }],
                    vector_stores: [
                      { id: 1, name: "Banco do Lion", kind: "lion", available: true, unavailable_reason: null },
                      { id: 2, name: "Qdrant da TI com nome de banco bem longo", kind: "http", available: false, unavailable_reason: "Molde inválido: falta a operação buscar." },
                    ],
                  }
              : pathname === "/baboon/assistants/admin/vector-stores"
                ? [
                    { id: 1, name: "Banco do Lion", kind: "lion", base_url: null, template: null, has_api_key: false, vault_credential_id: null, vault_credential_name: null, vault_field_name: null, key_in_url: false, call_via: "lion", available: true, unavailable_reason: null, bases: ["Normas da Qualidade"], updated_at: "2026-12-16T09:00:00" },
                    { id: 3, name: "PostgreSQL do datacenter", kind: "postgres", base_url: "postgresql://vetores@pg-dc01.exemplo.local:5432/vetores", template: null, has_api_key: false, vault_credential_id: 4, vault_credential_name: "Conta de leitura da rede", vault_field_name: "api_key", key_in_url: false, call_via: "lion", available: true, unavailable_reason: null, bases: [], updated_at: "2026-12-16T11:00:00" },
                    { id: 2, name: "Qdrant da TI com nome de banco bem longo", kind: "http", base_url: "https://qdrant.exemplo.local:6333", template: { operacoes: {} }, has_api_key: false, vault_credential_id: 9, vault_credential_name: null, vault_field_name: "api_key", key_in_url: true, call_via: "maquinas_ia", available: false, unavailable_reason: "Molde inválido: falta a operação buscar.", bases: [], updated_at: null },
                  ].map(connectionView)
              : pathname === "/baboon/assistants/admin/vector-store-templates"
                ? []
              : pathname === "/baboon/assistants/admin/mcp-servers"
                ? [
                    { id: 1, icon: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAAN0lEQVR42mNgGAWjYBSMglEw1MGnE4L/8eFRB4w6YNQBow4YdcCoAwa/Ayg1YNQBow4YdQCl+gGTHXDfPQ7bgwAAAABJRU5ErkJggg==", can_edit: canEditTool(false), name: "Power BI (consultas)", description: "Servidor remoto da Microsoft para perguntar sobre os relatórios.", transport: "http", command: null, args: [], env: {}, url: "https://api.fabric.microsoft.com/v1/mcp/powerbi", headers: {}, auth_mode: "oauth_user", auth: { authorization_endpoint: "https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize", token_endpoint: "https://login.microsoftonline.com/organizations/oauth2/v2.0/token", client_id: "00000000-0000-0000-0000-000000000000", scopes: ["https://analysis.windows.net/powerbi/api/.default"] }, vault_credential_id: null, vault_credential_name: null, secret_env: {}, timeout_seconds: 60, protocol_version: "2025-11-25", device_ids: ["ia-01"], tools: [
                      { name: "executar_consulta_dax", title: "Executar consulta DAX", description: "Roda uma consulta DAX num modelo semântico e devolve as linhas.", input_schema: { type: "object" }, annotations: { readOnlyHint: true }, policy: "read" },
                      { name: "listar_workspaces", title: null, description: "Lista os workspaces que a conta enxerga.", input_schema: { type: "object" }, annotations: {}, policy: "act" },
                      { name: "atualizar_conjunto_de_dados_com_nome_de_ferramenta_bem_longo", title: null, description: "Dispara a atualização de um conjunto de dados.", input_schema: { type: "object" }, annotations: { destructiveHint: true }, policy: "off" },
                    ], tools_updated_at: "2026-12-17T09:00:00", used_by: [{ id: 1, name: "Assistente de Normas Internas" }], updated_at: "2026-12-17T09:00:00" },
                    { id: 2, can_edit: canEditTool(true), name: "Arquivos da rede com nome de servidor bem longo para quebrar", description: null, transport: "stdio", command: "npx", args: ["-y", "@modelcontextprotocol/server-filesystem", "D:\\Compartilhado"], env: {}, url: null, headers: {}, auth_mode: "vault", auth: {}, vault_credential_id: 4, vault_credential_name: "Conta de leitura da rede", secret_env: { API_KEY: "api_key" }, timeout_seconds: 120, protocol_version: null, device_ids: [], tools: [], tools_updated_at: null, used_by: [], updated_at: "2026-12-16T15:00:00" },
                  ]
              : pathname === "/baboon/assistants/admin/mcp-server-options"
                ? [{ id: 1, name: "Power BI (consultas)", description: null, transport: "http", auth_mode: "oauth_user", tools: [
                      { name: "executar_consulta_dax", title: "Executar consulta DAX", description: "Roda uma consulta DAX num modelo semântico e devolve as linhas.", input_schema: { type: "object" }, annotations: { readOnlyHint: true }, policy: "read" },
                      { name: "listar_workspaces", title: null, description: "Lista os workspaces que a conta enxerga.", input_schema: { type: "object" }, annotations: {}, policy: "act" },
                      { name: "atualizar_conjunto_de_dados_com_nome_de_ferramenta_bem_longo", title: null, description: "Dispara a atualização de um conjunto de dados.", input_schema: { type: "object" }, annotations: { destructiveHint: true }, policy: "off" },
                    ] }]
              : pathname === "/baboon/assistants/mcp/connections"
                ? [
                    { server_id: 1, name: "Power BI (consultas)", connected: true, expires_at: "2026-12-17T10:00:00" },
                    { server_id: 3, name: "CRM da empresa com nome de servidor bem longo para quebrar", connected: false, expires_at: null },
                  ]
              : pathname === "/baboon/assistants/admin/vault-credentials"
                ? [{ id: 4, name: "Conta de leitura da rede", fields: ["usuario", "api_key"] }]
              : pathname === "/baboon/assistants/admin/provider-templates"
                ? [{ id: "anthropic", name: "Claude", base_url: "https://api.anthropic.com/v1", template: { pedido: { caminho: "/messages" } } }]
              : pathname === "/baboon/assistants/admin/global-variables"
                ? [{ name: "CONTA_IA", hidden: true }, { name: "ENDERECO_IA", hidden: false }]
              : pathname === "/baboon/assistants/audit/assistants"
                ? [{ id: 1, name: "Assistente de Normas Internas" }, { id: 2, name: "Assistente Fiscal (rascunho)" }, { id: 6, name: "Dúvidas gerais" }]
              : pathname === "/baboon/assistants/conversations/4/title" && method === "PUT"
                ? { id: 4, assistant_id: 1, title: "Férias 2027", updated_at: "2026-12-10T09:00:00" }
              : /^\/baboon\/assistants\/available\/\d+\/attachments$/.test(pathname) && method === "GET"
                ? []
              : pathname === "/baboon/assistants/admin/ai-usage/summary"
                ? {"days": 30, "start": "2026-11-20T12:00:00", "end": "2026-12-20T12:00:00", "totals": {"calls": 4, "measured": {"calls": 2, "input_tokens": 18450, "input_uncached_tokens": 6450, "cache_read_tokens": 12000, "cache_write_tokens": 0, "output_tokens": 1320, "reasoning_tokens": 0}, "estimated": {"calls": 1, "input_tokens": 2100, "input_uncached_tokens": 2100, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 240, "reasoning_tokens": 0}, "unknown_calls": 1, "calls_without_cost": 2, "costs": [{"currency": "USD", "amount": "0.041730"}]}, "groups": [{"assistant_id": 6, "assistant_name": "Dúvidas gerais", "provider_name": "Claude (produção)", "model": "claude-sonnet-5-5", "totals": {"calls": 1, "measured": {"calls": 1, "input_tokens": 12300, "input_uncached_tokens": 300, "cache_read_tokens": 12000, "cache_write_tokens": 0, "output_tokens": 880, "reasoning_tokens": 0}, "estimated": {"calls": 0, "input_tokens": 0, "input_uncached_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}, "unknown_calls": 0, "calls_without_cost": 0, "costs": [{"currency": "USD", "amount": "0.030420"}]}}, {"assistant_id": 2, "assistant_name": "Assistente Fiscal (rascunho) com nome de agente bem longo para quebrar linha", "provider_name": "Servidor local", "model": "llama-local", "totals": {"calls": 2, "measured": {"calls": 0, "input_tokens": 0, "input_uncached_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}, "estimated": {"calls": 1, "input_tokens": 2100, "input_uncached_tokens": 2100, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 240, "reasoning_tokens": 0}, "unknown_calls": 1, "calls_without_cost": 2, "costs": []}}, {"assistant_id": null, "assistant_name": null, "provider_name": null, "model": null, "totals": {"calls": 1, "measured": {"calls": 1, "input_tokens": 6150, "input_uncached_tokens": 6150, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 440, "reasoning_tokens": 0}, "estimated": {"calls": 0, "input_tokens": 0, "input_uncached_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}, "unknown_calls": 0, "calls_without_cost": 0, "costs": [{"currency": "BRL", "amount": "0.058900"}]}}]}
              : pathname === "/baboon/assistants/admin/ai-budgets/targets"
                ? { agents: [{ id: 1, name: "Assistente de Normas Internas" }], folders: [{ id: 3, name: "Financeiro / Contas a pagar e receber" }], email_ready: false }
              : pathname === "/baboon/assistants/admin/ai-budgets" && method === "GET"
                ? [{"id": 1, "scope": "agent", "assistant_id": 1, "folder_id": null, "target_name": "Assistente de Normas Internas", "period": "day", "unit": "tokens", "currency": null, "limit_value": "200000.000000", "spent": "48210", "uncounted_calls": 0, "reached": false, "email": {"enabled": true, "to": ["ti@empresa.test", "financeiro.contas.a.pagar@empresa.test"], "subject": "Limite de IA: {{nome}}", "body": "Gasto {{gasto}} de {{limite}} em {{periodo}}.", "status": null}}, {"id": 2, "scope": "folder", "assistant_id": null, "folder_id": 3, "target_name": "Financeiro / Contas a pagar e receber", "period": "month", "unit": "money", "currency": "USD", "limit_value": "50.000000", "spent": "51.204000", "uncounted_calls": 7, "reached": true, "email": {"enabled": true, "to": ["ti@empresa.test", "financeiro.contas.a.pagar@empresa.test"], "subject": "Limite de IA: {{nome}}", "body": "Gasto {{gasto}} de {{limite}} em {{periodo}}.", "status": "failed"}}, {"id": 3, "scope": "global", "assistant_id": null, "folder_id": null, "target_name": null, "period": "month", "unit": "tokens", "currency": null, "limit_value": "5000000.000000", "spent": "5000120", "uncounted_calls": 0, "reached": true, "email": {"enabled": false, "to": [], "subject": "", "body": "", "status": null}}]
              : pathname === "/baboon/assistants/admin/ai-prices" && method === "GET"
                ? [{"id": 3, "provider_id": 1, "provider_name": "Claude (produção)", "model": "claude-sonnet-5-5", "version": 2, "currency": "USD", "valid_from": "2026-12-01T00:00:00", "created_at": "2026-12-01T00:00:00", "current": true, "input_per_million": "3", "output_per_million": "15", "cache_read_per_million": "0.3", "cache_write_per_million": "3.75"}, {"id": 1, "provider_id": 1, "provider_name": "Claude (produção)", "model": "claude-sonnet-5-5", "version": 1, "currency": "USD", "valid_from": "2026-10-01T00:00:00", "created_at": "2026-10-01T00:00:00", "current": false, "input_per_million": "2.5", "output_per_million": "12", "cache_read_per_million": null, "cache_write_per_million": null}, {"id": 2, "provider_id": 2, "provider_name": "Servidor local com nome de provedor bem longo", "model": "llama-local", "version": 1, "currency": "BRL", "valid_from": "2026-11-15T00:00:00", "created_at": "2026-11-15T00:00:00", "current": true, "input_per_million": "0", "output_per_million": null, "cache_read_per_million": null, "cache_write_per_million": null}]
              : pathname === "/baboon/assistants/runs/cancel" && method === "POST"
                ? { id: 41, assistant_id: 1, assistant_name: "Assistente de Normas Internas", user_id: 2, user_name: "ana.operacao", conversation_id: 5, is_draft: false, status: "rodando", error_code: null, error_message: null, cancel_requested: true, queue_devices: [], started_at: "2026-12-17T09:30:00", finished_at: null, duration_ms: null, can_cancel: true }
              : pathname === "/baboon/assistants/runs"
                ? { total: 3, limit: 50, offset: 0, items: [
                    { id: 41, assistant_id: 1, assistant_name: "Assistente de Normas Internas", user_id: 2, user_name: "ana.operacao", conversation_id: 5, is_draft: false, status: "rodando", error_code: null, error_message: null, cancel_requested: false, queue_devices: [], started_at: "2026-12-17T09:30:00", finished_at: null, duration_ms: null, can_cancel: true },
                    { id: 40, assistant_id: 6, assistant_name: "Dúvidas gerais", user_id: 1, user_name: "operador", conversation_id: 7, is_draft: false, status: "concluida", error_code: null, error_message: null, cancel_requested: false, queue_devices: [], started_at: "2026-12-17T09:10:00", finished_at: "2026-12-17T09:10:06", duration_ms: 6120, can_cancel: false },
                    { id: 39, assistant_id: 2, assistant_name: "Assistente Fiscal (rascunho) com nome de agente bem longo para quebrar linha", user_id: 1, user_name: "operador", conversation_id: null, is_draft: true, status: "falhou", error_code: "device_indisponivel", error_message: "Nenhuma máquina de IA respondeu. Tente de novo em instantes.", cancel_requested: false, queue_devices: ["VM IA 01", "VM RPA e IA 02 com nome de máquina bem longo"], started_at: "2026-12-17T08:55:00", finished_at: "2026-12-17T08:56:30", duration_ms: 90000, can_cancel: false },
                  ] }
              : pathname === "/baboon/assistants/runs/40"
                ? { id: 40, assistant_id: 6, assistant_name: "Dúvidas gerais", user_id: 1, user_name: "operador", conversation_id: 7, is_draft: false, status: "concluida", error_code: null, error_message: null, cancel_requested: false, queue_devices: [], started_at: "2026-12-17T09:10:00", finished_at: "2026-12-17T09:10:06", duration_ms: 6120, can_cancel: false, steps: [
                    { id: 1, position: 1, kind: "conhecimento", name: "Normas da Qualidade", agent_id: null, device_name: null, attempt: null, status: "ok", error_code: null, started_at: "2026-12-17T09:10:00", finished_at: "2026-12-17T09:10:00", duration_ms: 40, has_error_detail: false },
                    { id: 2, position: 2, kind: "ia", name: null, agent_id: "ia-01", device_name: "VM IA 01", attempt: 1, status: "falhou", error_code: "device_indisponivel", started_at: "2026-12-17T09:10:00", finished_at: "2026-12-17T09:10:02", duration_ms: 2000, has_error_detail: false },
                    { id: 3, position: 3, kind: "ia", name: null, agent_id: "ia-02", device_name: "VM RPA e IA 02 com nome de máquina bem longo", attempt: 2, status: "ok", error_code: null, started_at: "2026-12-17T09:10:02", finished_at: "2026-12-17T09:10:06", duration_ms: 4000, has_error_detail: false },
                    { id: 4, position: 4, kind: "fonte", name: "buscar_pedido", agent_id: "ia-02", device_name: "VM RPA e IA 02 com nome de máquina bem longo", attempt: 1, status: "ok", error_code: null, started_at: "2026-12-17T09:10:03", finished_at: "2026-12-17T09:10:04", duration_ms: 900, has_error_detail: false },
                    { id: 5, position: 5, kind: "fonte", name: "consultar_estoque", agent_id: "ia-02", device_name: "VM RPA e IA 02 com nome de máquina bem longo", attempt: 1, status: "falhou", error_code: "fonte_falhou", started_at: "2026-12-17T09:10:04", finished_at: "2026-12-17T09:10:05", duration_ms: 700, has_error_detail: true },
                  ], usage: {"cost_visible": true, "calls": [{"id": 91, "kind": "conversa", "attempt": 1, "provider_name": "Claude (produção)", "model_requested": "claude-sonnet-5-5", "model_used": "claude-sonnet-5-5", "origin": "medido", "input_tokens": 12300, "input_uncached_tokens": 300, "cache_read_tokens": 12000, "cache_write_tokens": 0, "output_tokens": 880, "reasoning_tokens": 0, "cost": "0.030420", "currency": "USD", "no_cost_reason": null, "input_parts": {"rules": 310, "instructions": 900, "tools": 2400, "history": 1600, "tool_results": 6900, "attachments": 180, "message": 10}, "strategy": "resultado=20000;historico=30000", "created_at": "2026-12-17T09:10:03"}, {"id": 92, "kind": "reserva", "attempt": 2, "provider_name": "Provedor reserva com nome bem longo para quebrar", "model_requested": "modelo-principal", "model_used": "modelo-reserva-mais-barato", "origin": "medido", "input_tokens": 6150, "input_uncached_tokens": 6150, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 440, "reasoning_tokens": 0, "cost": "0.011310", "currency": "USD", "no_cost_reason": null, "input_parts": null, "strategy": null, "created_at": "2026-12-17T09:10:04"}, {"id": 93, "kind": "resumo", "attempt": null, "provider_name": "Servidor local", "model_requested": "llama-local", "model_used": null, "origin": "estimado", "input_tokens": 2100, "input_uncached_tokens": 2100, "cache_read_tokens": null, "cache_write_tokens": null, "output_tokens": 240, "reasoning_tokens": null, "cost": null, "currency": null, "no_cost_reason": "modelo_sem_preco", "input_parts": null, "strategy": null, "created_at": "2026-12-17T09:10:05"}, {"id": 94, "kind": "conserto_json", "attempt": null, "provider_name": "Servidor local", "model_requested": "llama-local", "model_used": null, "origin": "desconhecido", "input_tokens": null, "input_uncached_tokens": null, "cache_read_tokens": null, "cache_write_tokens": null, "output_tokens": null, "reasoning_tokens": null, "cost": null, "currency": null, "no_cost_reason": "tokens_desconhecidos", "input_parts": null, "strategy": null, "created_at": "2026-12-17T09:10:06"}], "totals": {"calls": 4, "measured": {"calls": 2, "input_tokens": 18450, "input_uncached_tokens": 6450, "cache_read_tokens": 12000, "cache_write_tokens": 0, "output_tokens": 1320, "reasoning_tokens": 0}, "estimated": {"calls": 1, "input_tokens": 2100, "input_uncached_tokens": 2100, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 240, "reasoning_tokens": 0}, "unknown_calls": 1, "calls_without_cost": 2, "costs": [{"currency": "USD", "amount": "0.041730"}]}} }
              : pathname === "/baboon/assistants/admin/run-steps/5/error"
                ? { step_id: 5, device_name: "VM RPA e IA 02 com nome de máquina bem longo", items: [
                    { when: "2026-12-17T09:10:05", operation: "ferramenta", result: "erro", text: "Traceback (most recent call last):\n  File \"fonte.py\", line 42, in consultar_estoque\n    resposta.raise_for_status()\nErroDeExemplo: 500 <b>erro interno</b> em https://estoque.exemplo.invalid/api/v1/um/caminho/muito/longo/para/quebrar/a/linha" },
                  ] }
              : pathname === "/baboon/assistants/devices/occupancy"
                ? (testCase.agentData ? [
                    { agent_id: "runner-fin-01", name: "Financeiro 01", workload_role: "ai", accepting_work: true, maintenance_reason: null, running: 2, limit: 4, waiting: 1, robot_name: null },
                    { agent_id: "runner-fiscal-02", name: "Fiscal 02", workload_role: "rpa_ai", accepting_work: false, maintenance_reason: "Atualização programada do Windows", running: 0, limit: 2, waiting: 0, robot_name: null },
                    { agent_id: "runner-rh-03", name: "Recursos Humanos 03", workload_role: "rpa_ai", accepting_work: true, maintenance_reason: null, running: 1, limit: 1, waiting: 3, robot_name: "Conciliação bancária mensal com nome bem longo" },
                  ] : [])
              : pathname === "/baboon/assistants/audit"
                ? { total: 2, limit: 50, offset: 0, items: [
                    { id: 12, created_at: "2026-12-13T14:20:00", event: "chat.ask", outcome: "allowed", actor_user_id: 2, actor_username: "ana.operacao", assistant_id: 1, assistant_name: "Assistente de Normas Internas", source_id: null, source_name: null, detail: "fontes=1; arquivos=2", client_ip: "10.0.0.21", request_id: "req-ast-12", duration_ms: 8420 },
                    { id: 11, created_at: "2026-12-12T08:00:00", event: "source.publish", outcome: "changed", actor_user_id: 1, actor_username: "operador", assistant_id: null, assistant_name: null, source_id: 1, source_name: "Pasta de rede da Qualidade", detail: "v2 fonte-pasta-rede.zip", client_ip: "10.0.0.15", request_id: "req-ast-11", duration_ms: null },
                  ] }
              : pathname === "/development/projects/1"
                ? { project: { id: 1, name: "Validação visual", description: "Projeto sintético para auditoria local", folder_id: null, status: "development", base_robot_id: null, base_version: null, created_by: 1, created_at: "2026-09-26T12:00:00Z", updated_at: "2026-09-26T12:00:00Z", is_active: true } }
                : pathname === "/development/projects/1/checkout"
                  ? { checked_out: false, owns_checkout: false, checkout: null }
                  : emptyCollections;
        // Pergunta demorando: o botão Cancelar tem que aparecer enquanto espera.
        if (testCase.interaction === "assistant-chat-cancel" && /^\/baboon\/assistants\/available\/\d+\/ask$/.test(pathname)) {
          await new Promise((resolve) => setTimeout(resolve, 6000));
        }
        // Proteções padrão chegando devagar: o editor não pode abrir antes delas.
        if (testCase.slowCapabilities && pathname === "/baboon/assistants/admin/capabilities") {
          await new Promise((resolve) => setTimeout(resolve, 1500));
        }
        if (dashboardFails && pathname === "/dashboard/overview") {
          await route.fulfill({ status: dashboardStatus, contentType: "application/json", body: JSON.stringify({ detail: dashboardStatus === 403 ? "Permissão insuficiente." : "Visão geral indisponível." }) });
          return;
        }
        if (executionsFail && pathname === "/executions") {
          await route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Execuções indisponíveis." }) });
          return;
        }
        if (pathname === "/auth/logout") viewer = 0;
        if (sessionReplaced) {
          // Mesma resposta do servidor quando a conta entra em outro computador.
          await route.fulfill({ status: 401, contentType: "application/json", headers: { "Access-Control-Allow-Origin": new URL(baseUrl).origin, "Access-Control-Allow-Credentials": "true", "Access-Control-Expose-Headers": "X-Savannaz-Session-Ended", "X-Savannaz-Session-Ended": "replaced" }, body: JSON.stringify({ detail: "Sessão encerrada." }) });
          return;
        }
        if (pathname === "/auth/login") {
          await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "success" }) });
          return;
        }
        if (testCase.interaction === "dashboard-user" && viewer === 2 && pathname === "/dashboard/overview") {
          // Resposta lenta para a segunda conta: nada da primeira pode aparecer enquanto isso.
          await new Promise((resolve) => setTimeout(resolve, 1500));
          await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(dashboardOverview("idle", "24h", ["Dashboard:view", "Agents:view"], dashboardNow())) });
          return;
        }
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    };
    await context.route("http://127.0.0.1:9000/**", mockApi);
    await context.route("http://localhost:9000/**", mockApi);

    await page.goto(`${baseUrl}${testCase.route}`, { waitUntil: "networkidle" });
    const readySelector = testCase.authenticated
      ? testCase.studio ? ".robot-studio" : "#main-content"
      : "#access-title";
    try {
      await page.locator(readySelector).waitFor({ timeout: 8000 });
    } catch {
      await page.screenshot({ path: path.join(outputDir, `${testCase.name}-render-failure.png`), fullPage: true });
      results.push({
        ...testCase,
        rendered: false,
        url: page.url(),
        bodyText: (await page.locator("body").innerText()).slice(0, 500),
        consoleErrors,
        pageErrors,
        unavailableApiRequests,
      });
      await context.close();
      continue;
    }
    await page.waitForTimeout(120);
    if (testCase.dashboard && testCase.width > 640) {
      // Rolagem dentro da tabela esconderia as ações sem acusar sobra na página.
      const clipped = await page.locator(".dash-executions .table-container").evaluateAll((items) => items.some((item) => item.scrollWidth > item.clientWidth + 1));
      if (clipped) throw new Error("A tabela de execuções cortou colunas.");
    }
    if (testCase.interaction === "dashboard-down") {
      // Sem resposta, nenhum número: zero leria como operação parada.
      await page.getByText("Não foi possível carregar a Visão geral").waitFor();
      await page.getByText(/Próxima tentativa automática em \d+ s/).waitFor();
      if (await page.locator(".dash-kpi").count()) throw new Error("A Visão geral mostrou indicadores sem ter recebido dados.");
      if (testCase.width > 1000) {
        dashboardFails = false;
        await page.getByRole("button", { name: "Tentar novamente" }).click();
        await page.locator(".dash-kpi__value").first().waitFor();
        dashboardFails = true;
        await page.reload({ waitUntil: "networkidle" });
        await page.getByText("Não foi possível carregar a Visão geral").waitFor();
      }
    }
    if (testCase.interaction === "dashboard-stale") {
      const before = await page.locator(".dash-kpi__value").allInnerTexts();
      dashboardFails = true;
      const updated = (await page.locator(".dash-live").innerText()).match(/\d{2}:\d{2}:\d{2}/)[0];
      await page.getByRole("button", { name: "Atualizar" }).click();
      await page.getByText("Comunicação com o servidor interrompida").waitFor();
      const notice = await page.locator(".dash-live--stale").innerText();
      const shown = notice.match(/\d{2}:\d{2}:\d{2}/)?.[0] ?? "";
      if (!notice.includes("Desatualizado") || shown < updated) throw new Error("O aviso não traz a última atualização bem-sucedida.");
      const after = await page.locator(".dash-kpi__value").allInnerTexts();
      if (before.join() !== after.join()) throw new Error("A falha de atualização apagou os últimos dados.");
    }
    if (testCase.interaction === "dashboard-partial") {
      // Só as execuções falham: o restante segue atual e as ações ficam suspensas com motivo.
      executionsFail = true;
      await page.getByText(/Execuções desatualizadas: última leitura às/).waitFor({ timeout: 15000 });
      if (await page.locator(".dash-stale").count()) throw new Error("A falha de uma fonte marcou a página inteira como desatualizada.");
      if (!await page.locator(".dash-row-actions .ui-button--danger").first().isDisabled()) throw new Error("Parar continuou ativo com dados antigos.");
      const frozen = await page.locator(".dash-elapsed").first().innerText();
      await page.waitForTimeout(1300);
      if (await page.locator(".dash-elapsed").first().innerText() !== frozen) throw new Error("A duração avançou sem confirmação do servidor.");
      await page.getByRole("button", { name: "Ver detalhes da execução 160" }).click();
      const dialog = page.getByRole("dialog");
      if (!await dialog.getByRole("button", { name: "Parar execução" }).isDisabled()) throw new Error("Os detalhes permitiram parar com dados antigos.");
      await page.waitForTimeout(350);
      await page.screenshot({ path: path.join(outputDir, `${testCase.name}-details.png`) });
      await dialog.getByRole("button", { name: "Fechar", exact: true }).last().click();
      executionsFail = false;
      await page.locator(".dash-executions__stale").getByRole("button", { name: "Tentar novamente" }).click();
      await page.locator(".dash-executions__stale").waitFor({ state: "detached" });
      if (await page.locator(".dash-row-actions .ui-button--danger").first().isDisabled()) throw new Error("Parar não voltou depois da reconexão.");
      executionsFail = true;
      await page.locator(".dash-executions__stale").waitFor({ timeout: 15000 });
    }
    if (testCase.interaction === "dashboard-partial-first") {
      await page.getByText("Execuções indisponíveis agora").waitFor();
      if (await page.locator(".dash-kpi--running .dash-kpi__value").innerText() !== "—") throw new Error("Sem resposta, o indicador mostrou um número.");
      await page.locator(".dash-capacity").waitFor();
    }
    if (testCase.interaction === "dashboard-reconnect") {
      // Sem nenhum clique: a página volta sozinha quando o servidor responde.
      await page.getByText("Não foi possível carregar a Visão geral").waitFor();
      dashboardFails = false;
      await page.locator(".dash-kpi__value").first().waitFor({ timeout: 20000 });
      dashboardFails = true;
      await page.getByText("Comunicação com o servidor interrompida").waitFor({ timeout: 20000 });
      dashboardFails = false;
      await page.getByText("Comunicação com o servidor interrompida").waitFor({ state: "detached", timeout: 20000 });
      await page.getByText(/^Atualizado às/).waitFor();
    }
    if (testCase.interaction === "dashboard-forbidden") {
      // Permissão retirada durante o uso: os números anteriores somem.
      dashboardFails = true;
      dashboardStatus = 403;
      await page.getByRole("button", { name: "Atualizar" }).click();
      await page.locator(".dash-unavailable").waitFor();
      if (await page.locator(".dash-kpi").count()) throw new Error("Dados sem permissão continuaram na tela.");
    }
    if (testCase.interaction === "dashboard-user" || testCase.interaction === "dashboard-session") {
      const robot = await page.locator(".dash-executions .dash-name").first().innerText();
      if (testCase.interaction === "dashboard-session") {
        // Sem nenhum clique: a próxima leitura automática descobre que a sessão acabou.
        sessionReplaced = true;
        await page.getByText("Sua sessão foi encerrada porque você entrou em outro computador.").waitFor({ timeout: 15000 });
      } else {
        await page.locator(".sidebar-user > button, .sidebar-user button").last().click();
        await page.getByRole("menuitem", { name: "Sair" }).click();
      }
      await page.locator("#access-title").waitFor();
      if (await page.locator(".dash-kpi").count() || await page.getByText(robot).count()) throw new Error("Dados da sessão encerrada continuaram na tela.");
      if (testCase.interaction === "dashboard-user") {
        viewer = 2;
        await page.getByLabel("Usuário").fill("consulta");
        await page.locator("input[type=password]").fill("valor-de-teste");
        await page.getByRole("button", { name: "Entrar" }).click();
        await page.getByText("Consulta SAVANNAZ").first().waitFor();
        const leaked = [await page.locator(".dash-kpi__value").allInnerTexts(), await page.getByText(robot).count()];
        if (leaked[0].length || leaked[1]) throw new Error(`A segunda conta viu dados da primeira: ${JSON.stringify(leaked)}`);
        const loading = await page.evaluate(() => [...document.querySelectorAll(".dashboard-skeleton .dash-kpi")]
          .some((card) => [...card.children].some((item) => item.getBoundingClientRect().right > card.getBoundingClientRect().right)));
        if (loading) throw new Error("O carregamento vazou para fora dos cartões.");
        await page.locator(".dash-kpi__value").first().waitFor();
        await page.waitForTimeout(400);
        if (await page.locator(".dash-executions").count()) throw new Error("A segunda conta viu execuções sem permissão.");
      }
    }
    if (testCase.interaction === "dashboard-tips") {
      const tip = page.getByRole("tooltip");
      const help = page.getByRole("button", { name: "Entenda: Taxa de sucesso" });
      await help.focus();
      if (!/sucessos \+ falhas/.test(await tip.innerText())) throw new Error("A explicação da taxa não traz o cálculo.");
      await page.keyboard.press("Escape");
      await tip.waitFor({ state: "detached" });
      for (const name of await page.getByRole("button", { name: /^Entenda:/ }).all()) {
        await name.scrollIntoViewIfNeeded();
        await page.waitForTimeout(60);
        await name.hover();
        await tip.waitFor();
        const box = await tip.boundingBox();
        if (box.x < 0 || box.y < 0 || box.x + box.width > testCase.width || box.y + box.height > testCase.height) throw new Error("Uma explicação saiu da tela.");
        await page.mouse.move(1, 1);
        await tip.waitFor({ state: "detached" });
      }
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.waitForTimeout(150);
      await page.getByRole("button", { name: "Entenda: Falhas" }).hover();
      await tip.waitFor();
      await page.screenshot({ path: path.join(outputDir, `${testCase.name}-open.png`) });
    }
    if (testCase.interaction === "dashboard-clock") {
      // Computador 95 minutos adiantado: tudo segue o horário do servidor.
      const header = await page.locator(".dash-live").innerText();
      if (!header.includes("15:3")) throw new Error(`A atualização seguiu o relógio do computador: ${header}`);
      const elapsed = await page.locator(".dash-elapsed").first().innerText();
      if (/h/.test(elapsed)) throw new Error(`A duração seguiu o relógio do computador: ${elapsed}`);
      if (await page.getByText("Aguardando início").count()) throw new Error("Agendamentos futuros viraram passados.");
      await page.getByRole("button", { name: "Ver detalhes da execução 160" }).click();
      const duration = await page.getByRole("dialog").locator(".execution-detail-card", { hasText: "Duração" }).innerText();
      if (/\dh/.test(duration)) throw new Error(`Os detalhes seguiram o relógio do computador: ${duration}`);
    }
    if (testCase.interaction === "dashboard-period") {
      const available = page.locator(".dash-kpi--available .dash-kpi__value");
      const before = await available.innerText();
      if (await page.locator(".dash-day--change").count() !== 1) throw new Error("A mudança de dia não está marcada no gráfico.");
      await page.locator(".dash-column").first().hover();
      await page.getByText("25/09, 15:30 às 16:00").first().waitFor();
      // O cartão de falhas segue o período; o alerta é sempre das últimas 24 horas.
      const failures = page.locator(".dash-kpi").filter({ hasText: "Falhas" });
      const failureAlert = page.locator(".dash-alert").filter({ hasText: "com falha nas últimas 24 horas" });
      const failuresBefore = await failures.locator(".dash-kpi__value").innerText();
      const alertBefore = await failureAlert.innerText();
      if (!alertBefore.startsWith(`${failuresBefore} `)) throw new Error(`Em 24 horas, cartão (${failuresBefore}) e alerta (${alertBefore}) divergem.`);
      await page.getByRole("combobox", { name: /Período/ }).click();
      await page.getByRole("option", { name: "Últimos 30 dias" }).click();
      await page.waitForFunction(() => document.querySelectorAll(".dash-column").length === 30);
      if (!page.url().includes("periodo=30d")) throw new Error("O período não ficou no endereço da página.");
      if (await available.innerText() !== before) throw new Error("O período alterou o estado atual.");
      if (!(await failures.innerText()).includes("Últimos 30 dias")) throw new Error("O cartão de falhas não informa o novo período.");
      if (await failures.locator(".dash-kpi__value").innerText() === failuresBefore) throw new Error("O cartão de falhas não seguiu o período.");
      if (await failureAlert.innerText() !== alertBefore) throw new Error("O alerta de 24 horas mudou com o período.");
      const series = page.getByRole("button", { name: /Sucesso/ });
      await series.click();
      if (await page.locator(".dash-bar.dash-series--success").count()) throw new Error("A legenda não ocultou a série.");
      await series.click();
      await page.locator(".dash-column").nth(20).hover();
      await page.locator(".dash-tooltip").waitFor();
    }
    if (testCase.interaction === "dashboard-details") {
      const elapsed = page.locator(".dash-elapsed").first();
      const before = await elapsed.innerText();
      await page.waitForTimeout(2100);
      if (await elapsed.innerText() === before) throw new Error("A duração não avançou sozinha.");
      await page.getByRole("button", { name: "Ver detalhes da execução 160" }).click();
      await page.getByRole("dialog").waitFor();
      await page.waitForTimeout(300);
    }
    if (testCase.interaction === "baboon-token-create") {
      await page.getByRole("button", { name: "Novo token" }).first().click();
      await page.getByRole("dialog", { name: "Novo token MCP" }).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-open-conversation") {
      // Abre as pastas, busca dentro de Qualidade / Normas, escolhe e limpa a
      // busca: a árvore fica aberta no caminho dele (pastas dentro de pastas).
      await page.getByRole("button", { name: "Pastas de agentes" }).click();
      const search = page.getByRole("searchbox", { name: "Buscar agente ou pasta" });
      await search.fill("Normas Internas");
      await page.locator(".assistant-picker__assistant", { hasText: "Assistente de Normas Internas" }).first().click();
      await search.fill("");
      await page.locator(".assistant-conversation__open").first().click();
      await page.locator(".assistant-message--assistant").first().waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-chat-new") {
      await chooseChatAgent(page, "Assistente de Normas Internas");
      let asked = false;
      page.on("request", (request) => { if (request.url().endsWith("/ask")) asked = true; });
      const box = page.getByRole("textbox", { name: "Sua pergunta" });
      const ready = "Onde está a norma de férias?";
      await page.getByRole("button", { name: ready }).click();
      await page.waitForTimeout(120);
      if (await box.inputValue() !== ready) throw new Error("A sugestão não preencheu a caixa");
      if (!await box.evaluate((node) => node === document.activeElement)) throw new Error("A caixa não recebeu o foco");
      // O que a pessoa escreveu continua quando ela escolhe uma ferramenta.
      await box.fill("Meu rascunho");
      await page.getByRole("button", { name: "Ferramentas do agente" }).click();
      const menu = page.getByRole("menu", { name: "Ferramentas do agente" });
      const edge = await menu.boundingBox();
      if (!edge || edge.x < 0 || edge.x + edge.width > testCase.width) throw new Error("O menu de ferramentas saiu da tela");
      if (await menu.getByRole("menuitem").count() !== 6) throw new Error("O menu não listou as 6 ferramentas pelo nome");
      for (const group of ["Documentos", "Fontes", "Microsoft Learn", "Planilhas"]) await menu.getByText(group, { exact: true }).waitFor();
      await page.screenshot({ path: path.join(outputDir, `${testCase.name}-menu.png`) });
      await menu.getByRole("menuitem", { name: "Pesquisar na documentação" }).click();
      await page.waitForTimeout(60);
      if (!(await box.inputValue()).includes('Use a ferramenta "Pesquisar na documentação" para')) throw new Error("O nome da ferramenta não foi para a caixa");
      if (!(await box.inputValue()).startsWith("Meu rascunho\n")) throw new Error("A ferramenta apagou o rascunho");
      await box.fill("");
      if (asked) throw new Error("A sugestão enviou a pergunta sozinha");
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-chat-details") {
      await chooseChatAgent(page, "Assistente de Normas Internas");
      const history = page.locator(".assistant-chat__history");
      await history.getByRole("heading", { name: "Hoje" }).waitFor();
      await history.getByRole("heading", { name: "Mais antigas" }).waitFor();
      const find = page.getByRole("searchbox", { name: "Buscar conversas" });
      await find.fill("politica");
      if (await page.locator(".assistant-conversation__open").count() !== 1) throw new Error("Busca de conversas não filtrou");
      await find.fill("");
      await page.locator(".assistant-conversation__open").first().click();
      await page.locator(".assistant-message--assistant").first().waitFor();
      const panel = page.getByRole("complementary", { name: "Detalhes da conversa" });
      if (await panel.count()) throw new Error("Detalhes deveria começar fechado");
      await page.getByRole("button", { name: "Detalhes", exact: true }).click();
      for (const text of ["Concluída", "3,4 s", "buscar_normas", "Tabela de alçadas.csv"]) await panel.getByText(text).waitFor();
      await panel.scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-rename-conversation" || testCase.interaction === "assistant-rename-saved") {
      await chooseChatAgent(page, "Assistente de Normas Internas");
      await page.getByRole("button", { name: "Ações da conversa Política de férias" }).click();
      await page.getByRole("menuitem", { name: "Renomear" }).click();
      const dialog = page.getByRole("dialog", { name: "Renomear conversa" });
      await dialog.waitFor();
      await dialog.getByRole("textbox").fill("Férias 2027");
      if (testCase.interaction === "assistant-rename-saved") {
        const saved = page.waitForRequest((request) => request.method() === "PUT"
          && new URL(request.url()).pathname === "/baboon/assistants/conversations/4/title");
        await dialog.getByRole("button", { name: "Salvar nome" }).click();
        const body = (await saved).postDataJSON();
        if (body?.title !== "Férias 2027") throw new Error(`Título enviado errado: ${JSON.stringify(body)}`);
        await dialog.waitFor({ state: "detached" });
        await page.getByRole("button", { name: "Ações da conversa Férias 2027" }).waitFor();
      }
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "agents-legacy-redirect") {
      const current = new URL(page.url());
      if (current.pathname !== "/devices" || current.search !== "?origem=favorito") {
        throw new Error(`Endereço antigo não levou a /devices: ${current.pathname}${current.search}`);
      }
    }
    if (testCase.interaction === "assistant-legacy-redirect") {
      const current = new URL(page.url());
      if (current.pathname !== "/agentes/auditoria" || current.search !== "") {
        throw new Error(`Endereço antigo não levou a /agentes/auditoria: ${current.pathname}${current.search}`);
      }
      await page.getByRole("region", { name: "Auditoria dos Agentes" }).waitFor();
    }
    if (testCase.interaction === "assistant-nav") {
      const nav = page.locator("#primary-navigation");
      const expected = ["/agentes", "/agentes/conversas", "/agentes/conhecimento", "/agentes/ferramentas", "/agentes/provedores", "/agentes/execucoes", "/agentes/auditoria", "/agentes/uso", "/agentes/configuracoes"];
      const hrefs = await nav.locator('a[href^="/agentes"]').evaluateAll((links) => links.map((link) => link.getAttribute("href")));
      if (JSON.stringify(hrefs) !== JSON.stringify(expected)) throw new Error(`Menu dos Agentes diferente do esperado: ${hrefs.join(", ")}`);
      // As configurações de IA fecham o grupo de IA; o rodapé fica só com a pessoa.
      const lastOfGroup = await nav.locator("#nav-group-ia a").last().getAttribute("href", { timeout: 5000 });
      const footerLinks = await nav.locator(".sidebar-footer a").count();
      if (lastOfGroup !== "/agentes/configuracoes" || footerLinks !== 0) throw new Error(`Configurações de IA fora do grupo: último ${lastOfGroup}, rodapé com ${footerLinks}.`);
      const catalogLink = nav.locator('a[href="/agentes"]');
      if (!(await catalogLink.getAttribute("class"))?.includes("active")) throw new Error("Item Agentes não ficou marcado em /agentes.");
      const toggle = nav.getByRole("button", { name: "Inteligência artificial" });
      await toggle.click();
      if (await toggle.getAttribute("aria-expanded") !== "false" || await catalogLink.isVisible()) throw new Error("Grupo Inteligência artificial não fechou.");
      await toggle.click();
      if (await toggle.getAttribute("aria-expanded") !== "true") throw new Error("Grupo Inteligência artificial não abriu de novo.");
      await nav.locator('a[href="/agentes/ferramentas"]').click();
      await page.waitForURL((url) => url.pathname === "/agentes/ferramentas");
      await page.getByRole("tablist", { name: "Áreas de Ferramentas" }).getByRole("tab", { name: "Servidores MCP" }).waitFor();
      if (!(await nav.locator('a[href="/agentes/ferramentas"]').getAttribute("class"))?.includes("active")) throw new Error("Item Ferramentas não ficou marcado.");
      if ((await catalogLink.getAttribute("class"))?.includes("active")) throw new Error("Item Agentes continuou marcado fora de /agentes.");
      await page.getByRole("tab", { name: "Minhas contas" }).click();
      await page.waitForURL((url) => url.pathname === "/agentes/ferramentas" && url.searchParams.get("aba") === "contas");
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-nav-use-only") {
      // Só Assistants:use: /agentes leva a Conversas e o menu mostra só o que a pessoa pode abrir.
      await page.waitForURL((url) => url.pathname === "/agentes/conversas");
      const nav = page.getByRole("navigation").first();
      const hrefs = await nav.locator('a[href^="/agentes"]').evaluateAll((links) => links.map((link) => link.getAttribute("href")));
      const expected = ["/agentes/conversas", "/agentes/conhecimento", "/agentes/ferramentas", "/agentes/execucoes"];
      if (JSON.stringify(hrefs) !== JSON.stringify(expected)) throw new Error(`Menu de quem só conversa diferente do esperado: ${hrefs.join(", ")}`);
    }
    if (testCase.interaction === "assistant-legacy-vectors") {
      await page.waitForURL((url) => url.pathname === "/agentes/conhecimento" && url.searchParams.get("aba") === "vetores");
      const tab = page.getByRole("tab", { name: "Bancos de vetores" });
      if (await tab.getAttribute("aria-selected") !== "true") throw new Error("Endereço antigo de vetores não abriu a área Bancos de vetores.");
    }
    if (testCase.interaction === "assistant-audit-filter") {
      const filters = page.getByRole("form", { name: "Filtros da auditoria" });
      await filters.getByRole("combobox", { name: "Agente" }).click();
      await page.getByRole("option", { name: "Assistente de Normas Internas", exact: true }).click();
      await filters.getByLabel("Pessoa").fill("ana");
      const filtered = page.waitForRequest((request) => {
        const url = new URL(request.url());
        return url.pathname === "/baboon/assistants/audit"
          && url.searchParams.get("assistant_id") === "1" && url.searchParams.get("actor") === "ana";
      });
      await filters.getByRole("button", { name: "Filtrar" }).click();
      await filtered;
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-edit") {
      await page.locator(".assistant-card").first().getByRole("button", { name: "Editar" }).click();
      await page.getByRole("dialog", { name: "Assistente de Normas Internas" }).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-catalog-list") {
      await page.getByRole("group", { name: "Exibição" }).getByRole("button", { name: "Lista" }).click();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-runs-steps") {
      const row = page.locator(".mcp-audit-row").filter({ hasText: "#40" }).or(page.locator(".mcp-audit-row").filter({ hasText: "Dúvidas gerais" })).first();
      await row.getByRole("button", { name: "Ver etapas" }).click();
      await page.getByRole("list", { name: "Etapas da execução #40" }).waitFor();
      await page.getByText("buscar_pedido").waitFor();
      const verErro = page.getByRole("button", { name: "Ver detalhes do erro" });
      if (await verErro.count() !== 1) throw new Error("Só a etapa da Fonte que falhou deve oferecer os detalhes do erro.");
      await verErro.click();
      // O texto da Fonte aparece como texto: a marcação não vira HTML.
      await page.getByText("<b>erro interno</b>").waitFor();
      await page.locator(".source-error").scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-runs-usage") {
      const row = page.locator(".mcp-audit-row").filter({ hasText: "Dúvidas gerais" }).first();
      await row.getByRole("button", { name: "Ver etapas" }).click();
      const calls = page.getByRole("list", { name: "Chamadas à IA da execução #40" });
      await calls.waitFor();
      // Sem preço e sem medida aparecem com o nome, nunca como 0.
      if (await calls.getByText("Sem preço").count() < 1) throw new Error("Chamada sem preço precisa mostrar \"Sem preço\".");
      if (await calls.getByText("Sem custo: o provedor não informou todos os tokens").count() < 1) throw new Error("Chamada sem tokens precisa dizer o motivo do custo vazio.");
      if (await calls.getByText("Para onde foi a entrada (estimado)").count() !== 1) throw new Error("A divisão da entrada só aparece na chamada que tem divisão.");
      if (await calls.getByText("sem medida").count() < 1) throw new Error("Chamada sem medida precisa mostrar \"sem medida\".");
      await page.locator(".assistant-run-usage").scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-usage") {
      await page.getByRole("table", { name: "Uso por agente, provedor e modelo" }).waitFor();
      await page.getByText("Sem preço").first().waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction?.startsWith("assistant-budget")) {
      await page.getByRole("table", { name: "Orçamentos, com o que já foi gasto no período" }).waitFor();
      await page.getByText("O valor oficial e o limite de gasto ficam no provedor da IA. Configure o limite lá.").waitFor();
      if (await page.getByText(/Bloque/).count() !== 0) throw new Error("Orçamento só avisa: não pode oferecer bloqueio.");
      if (testCase.interaction === "assistant-budgets-readonly"
        && await page.getByRole("button", { name: /Novo orçamento|Editar orçamento|Excluir orçamento/ }).count() !== 0) {
        throw new Error("Leitura de orçamentos não pode oferecer mudança.");
      }
      if (testCase.interaction === "assistant-budget-edit") {
        await page.getByRole("button", { name: "Editar orçamento: Pasta: Financeiro / Contas a pagar e receber" }).click();
        await page.getByRole("dialog").filter({ hasText: "Salvar orçamento" }).waitFor();
        if (await page.locator("#ai-budget-limit").inputValue() !== "50") throw new Error("O limite salvo não voltou para a edição.");
        const emailSwitch = page.getByRole("switch", { name: "Enviar e-mail" });
        if (!await emailSwitch.isChecked()) await emailSwitch.press("Space");
        await page.getByText("E-mail do Lion não configurado").waitFor();
        if (!(await page.locator("#ai-budget-email-body").inputValue()).includes("{{gasto}}")) throw new Error("O texto do e-mail não mostra os campos.");
        await page.locator("#ai-budget-email-body").scrollIntoViewIfNeeded();
      }
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-prices-readonly") {
      await page.getByRole("table", { name: "Preços por provedor e modelo, com as versões" }).waitFor();
      // Quem só vê conexões vê os preços, mas não cadastra nem cria versão.
      const actions = await page.getByRole("button", { name: /Novo preço|Nova versão/ }).count();
      if (actions !== 0) throw new Error("Leitura de preços não pode oferecer cadastro.");
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-prices" || testCase.interaction === "assistant-price-new") {
      await page.getByRole("table", { name: "Preços por provedor e modelo, com as versões" }).waitFor();
      if (testCase.interaction === "assistant-price-new") {
        await page.getByRole("button", { name: "Novo preço" }).first().click();
        await page.getByRole("dialog").filter({ hasText: "Cadastrar preço de modelo" }).waitFor();
      }
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-runs-cancel") {
      const row = page.locator(".mcp-audit-row").filter({ hasText: "Assistente de Normas Internas" }).first();
      await row.getByRole("button", { name: "Cancelar" }).click();
      const dialog = page.getByRole("alertdialog").or(page.getByRole("dialog")).filter({ hasText: "Cancelar esta pergunta?" });
      await dialog.waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-chat-cancel") {
      await chooseChatAgent(page, "Assistente de Normas Internas");
      const asked = page.waitForRequest((request) => request.method() === "POST"
        && /\/baboon\/assistants\/available\/\d+\/ask$/.test(new URL(request.url()).pathname));
      await page.getByRole("textbox", { name: "Sua pergunta" }).fill("Qual o prazo de férias?");
      await page.getByRole("button", { name: "Enviar" }).click();
      const body = (await asked).postDataJSON();
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(body?.run_key ?? "")) {
        throw new Error(`Pergunta sem chave de execução válida: ${JSON.stringify(body?.run_key)}`);
      }
      await page.locator(".assistant-chat__composer").getByRole("button", { name: "Cancelar" }).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "agent-ai-occupancy") {
      const fin = page.locator(".agent-card").filter({ hasText: "Financeiro 01" });
      await fin.locator(".agent-occupancy").getByText("2/4 perguntas rodando · 1 esperando a vez").waitFor();
      await page.locator(".agent-card").filter({ hasText: "Fiscal 02" }).locator(".agent-occupancy").getByText("Em manutenção").waitFor();
      await page.locator(".agent-card").filter({ hasText: "Recursos Humanos 03" }).locator(".agent-occupancy").getByText("Robô rodando agora").waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "knowledge-select") {
      await page.locator(".knowledge-base-card").first().getByRole("button", { name: "Documentos" }).click();
      await page.getByText("Tabela de alçadas.xlsx").waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "knowledge-new-base") {
      await page.getByRole("button", { name: "Nova base" }).click();
      await page.getByRole("dialog", { name: "Criar base de conhecimento" }).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "knowledge-semantic-on") {
      await page.getByRole("button", { name: "Nova base" }).click();
      const dialog = page.getByRole("dialog", { name: "Criar base de conhecimento" });
      await dialog.getByRole("switch", { name: /Buscar também por significado/ }).click();
      await dialog.getByRole("combobox", { name: "Provedor de embeddings" }).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "vector-store-new-http") {
      await page.getByText("Qdrant da TI com nome de banco bem longo").first().waitFor();
      await page.getByRole("button", { name: "Novo banco" }).click();
      const dialog = page.getByRole("dialog", { name: "Cadastrar banco de vetores" });
      await dialog.getByRole("combobox", { name: "Tipo" }).click();
      await page.getByRole("option", { name: "Serviço HTTP", exact: true }).click();
      await dialog.getByLabel("Molde (JSON)").waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "mcp-server-new-oauth") {
      await page.getByText("Power BI (consultas)").first().waitFor();
      await page.getByRole("button", { name: "Novo servidor" }).click();
      const dialog = page.getByRole("dialog", { name: "Cadastrar servidor MCP" });
      await dialog.getByRole("combobox", { name: "Login" }).click();
      await page.getByRole("option", { name: "Conta de cada pessoa (OAuth)", exact: true }).click();
      await dialog.getByLabel("Endereço de login").waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "mcp-server-tools") {
      await page.getByText("Power BI (consultas)").first().waitFor();
      const icones = await page.locator(".mcp-server-card .agent-entity__icon").evaluateAll((nodes) => nodes.map((node) => {
        const img = node.querySelector("img");
        return img ? `img:${img.complete && img.naturalWidth > 0}` : node.querySelector("svg") ? "generico" : "vazio";
      }));
      if (icones[0] !== "img:true" || icones.slice(1).some((item) => item !== "generico")) failures.push(`${name}: ícones dos servidores: ${icones.join(", ")}`);
      const resumo = await page.getByRole("region", { name: "Resumo dos servidores MCP" }).innerText();
      if (!/2\s+Servidores[\s\S]*1\s+Testados[\s\S]*2\s+Ferramentas ativas/.test(resumo)) throw new Error(`Resumo das ferramentas: ${resumo}`);
      const card = page.locator(".agent-entity").filter({ hasText: "Power BI (consultas)" });
      const barra = card.getByRole("meter", { name: "Ferramentas ativas de Power BI (consultas)" });
      if (await barra.getAttribute("aria-valuenow") !== "2" || await barra.getAttribute("aria-valuemax") !== "3") throw new Error("Barra de ferramentas ativas diferente do servidor");
      await card.getByRole("button", { name: "Testar conexão de Power BI (consultas)" }).waitFor();
      await card.getByRole("button", { name: "Gerenciar Power BI (consultas)" }).click();
      await page.getByRole("dialog", { name: "Power BI (consultas)" }).getByText("executar_consulta_dax", { exact: true }).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "settings-affected-agents") {
      await page.getByLabel("Consultas às fontes por pergunta").fill("8");
      await page.getByRole("button", { name: "Salvar configurações" }).click();
      await page.getByRole("alertdialog").or(page.getByRole("dialog")).getByText("2 agentes mudam de limite").waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "settings-own-reader") {
      // O leitor próprio não roda no Lion: a tela avisa antes de salvar.
      const location = page.getByRole("combobox", { name: "Onde ler" });
      await location.click();
      await page.getByRole("option", { name: "No Lion (servidor)" }).click();
      await page.getByText("O leitor próprio não roda no Lion.").waitFor();
      await location.click();
      await page.getByRole("option", { name: "Na máquina de IA (Cheetah)" }).click();
      await page.getByText("O leitor próprio não roda no Lion.").waitFor({ state: "detached" });
      // Enviar e excluir leitores fica em Ferramentas; aqui só se escolhe.
      if (await page.getByRole("button", { name: "Enviar leitor" }).count()) throw new Error("Envio de leitor ainda em Configurações");
      const readersTab = page.getByRole("link", { name: "Ferramentas, aba Leitores de PDF" });
      if (await readersTab.getAttribute("href") !== "/agentes/ferramentas?aba=leitores") throw new Error("Configurações não leva aos leitores");
      await readersTab.scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "pdf-readers") {
      await page.getByRole("tab", { name: "Leitores de PDF", selected: true }).waitFor();
      // Em uso não exclui; o outro pode ser testado.
      if (!(await page.getByRole("button", { name: "Excluir leitor OCR da Qualidade" }).isDisabled())) {
        throw new Error("Leitor em uso com Excluir liberado");
      }
      await page.getByRole("button", { name: "Testar leitor Leitor de notas" }).click();
      await page.getByLabel("PDF para o teste").setInputFiles({ name: "nota.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") });
      await page.getByRole("button", { name: "Ler este PDF" }).click();
      await page.getByText("Revisão 4, vigente desde março.").waitFor();
      await page.getByRole("heading", { name: "Leitores de PDF próprios" }).scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "ai-tools-dev") {
      // Só AITools:create: cria tudo, mexe só no que é dele.
      await page.getByRole("tab").first().waitFor();
      const tabs = await page.getByRole("tab").allInnerTexts();
      if (tabs.join("|") !== "Servidores MCP|Fontes Python|Leitores de PDF|Minhas contas") throw new Error(`Abas do dev: ${tabs.join("|")}`);
      await page.getByRole("button", { name: "Nova fonte" }).first().waitFor();
      const alheia = page.locator(".agent-entity").filter({ hasText: "Pasta de rede da Qualidade" }).first();
      const propria = page.locator(".agent-entity").filter({ hasText: "Arquivo morto" }).first();
      if (await alheia.getByRole("button", { name: /^Editar/ }).count()) throw new Error("Dev edita fonte de outra pessoa");
      if (!await propria.getByRole("button", { name: /^Editar/ }).count()) throw new Error("Dev não edita a própria fonte");
      await page.getByRole("tab", { name: "Leitores de PDF" }).click();
      await page.getByRole("button", { name: "Testar leitor OCR da Qualidade" }).waitFor();
      if (await page.getByRole("button", { name: /Leitor de notas/ }).count()) throw new Error("Dev mexe no leitor de outra pessoa");
      await page.getByRole("button", { name: "Enviar leitor" }).waitFor();
      await page.getByRole("tab", { name: "Fontes Python" }).click();
      await propria.waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "ai-view-only-tools" || testCase.interaction === "ai-view-only-connections") {
      // Só ver: nenhum botão de mexer e nenhum pedido que o servidor recusaria.
      const semBotoes = async (onde) => {
        const botoes = await page.getByRole("main").getByRole("button", { name: /^(?:Nov[oa] |Editar|Gerenciar|Testar|Excluir|Enviar|Mais ações|Ações)/ }).allInnerTexts();
        if (botoes.length) throw new Error(`Só visualização com botões em ${onde}: ${botoes.join("|")}`);
      };
      if (testCase.interaction === "ai-view-only-tools") {
        await page.getByText("Power BI (consultas)").first().waitFor();
        await semBotoes("Servidores MCP");
        await page.getByRole("button", { name: "Ver ferramentas de Power BI (consultas)" }).click();
        const dialog = page.getByRole("dialog");
        await dialog.getByText("Executar consulta DAX").first().waitFor();
        if (await dialog.getByRole("combobox").count() || await dialog.getByRole("button", { name: "Salvar ferramentas" }).count()) throw new Error("Só visualização muda ferramenta");
        await page.keyboard.press("Escape");
        await dialog.waitFor({ state: "detached" });
        await page.getByRole("tab", { name: "Leitores de PDF" }).click();
        await page.getByText("OCR da Qualidade").first().waitFor();
        await semBotoes("Leitores de PDF");
        await page.getByRole("tab", { name: "Fontes Python" }).click();
        await page.getByText("Pasta de rede da Qualidade").first().waitFor();
        await semBotoes("Fontes Python");
      } else {
        await page.getByText("OpenAI da empresa").first().waitFor();
        await semBotoes("Provedores");
        // Os avisos de credencial são de quem configura.
        if (await page.getByText(/credencial excluída/i).count()) throw new Error("Só visualização acusa credencial excluída");
        await page.locator("#primary-navigation").getByRole("link", { name: "Conhecimento" }).click();
        await page.getByText("PostgreSQL do datacenter").first().waitFor();
        await semBotoes("Bancos de vetores");
        if (await page.getByText(/credencial excluída/i).count()) throw new Error("Só visualização acusa credencial excluída");
      }
      const proibidos = apiPaths.filter((item) => /\/(?:vault-credentials|provider-templates|vector-store-templates|global-variables|ai-device-options)$/.test(item));
      if (proibidos.length) throw new Error(`Só visualização pediu: ${proibidos.join(", ")}`);
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-catalog-empty") {
      await page.getByRole("searchbox", { name: "Buscar agente" }).fill("nada com este nome");
      await page.getByText("Nenhum agente com esses filtros").waitFor();
      await page.waitForTimeout(180);
    }
    if (["assistant-editor", "assistant-editor-guardrails", "assistant-editor-output", "assistant-editor-fallback"].includes(testCase.interaction)) {
      await page.locator(".assistant-card").first().getByRole("button", { name: "Editar" }).click();
      const dialog = page.getByRole("dialog", { name: "Assistente de Normas Internas" });
      await dialog.getByRole("navigation", { name: "Seções do agente" }).waitFor();
      if (testCase.interaction === "assistant-editor-guardrails") {
        await dialog.getByRole("button", { name: "7. Proteções" }).click();
      }
      if (testCase.interaction === "assistant-editor-output") {
        await dialog.getByRole("button", { name: "3. Modelo e saída" }).click();
      }
      if (testCase.interaction === "assistant-editor-fallback") {
        // Sobe a segunda reserva e confere que a ordem mudou.
        await dialog.getByRole("button", { name: "Subir reserva 2" }).click();
        await dialog.getByLabel("Modelo (opcional)").first().and(dialog.locator("[value='llama3.1']")).waitFor();
        await dialog.getByRole("button", { name: "Adicionar provedor reserva" }).scrollIntoViewIfNeeded();
      }
      await page.waitForTimeout(400);
    }
    if (testCase.interaction === "assistant-editor-fast-click") {
      // Clica antes das proteções padrão chegarem: o botão espera e o editor abre completo.
      const edit = page.locator(".assistant-card").first().getByRole("button", { name: "Editar" });
      await edit.waitFor();
      await edit.click();
      const dialog = page.getByRole("dialog", { name: "Assistente de Normas Internas" });
      await dialog.getByRole("button", { name: "7. Proteções" }).click();
      await dialog.getByText("Usa o padrão").first().waitFor();
      await page.waitForTimeout(400);
    }
    if (testCase.interaction === "assistant-provider-edit-models") {
      await page.locator(".provider-card").first().getByRole("button", { name: "Editar Claude" }).click();
      const dialog = page.getByRole("dialog", { name: "Claude" });
      await dialog.getByRole("button", { name: "Buscar modelos no provedor" }).scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-edit-machines") {
      await page.locator(".assistant-card").first().getByRole("button", { name: "Editar" }).click();
      const dialog = page.getByRole("dialog", { name: "Assistente de Normas Internas" });
      await dialog.waitFor();
      const step = dialog.getByRole("region", { name: "Passo 6: Em quais máquinas de IA roda" });
      await step.scrollIntoViewIfNeeded();
      // Uma marcada saiu da lista: aparece com aviso para desmarcar.
      await step.getByText("Não é mais máquina de IA ou foi excluída. Desmarque para salvar.").waitFor();
      await step.getByRole("button", { name: "Marcar todas" }).click();
      if (!(await step.getByRole("checkbox", { name: /VM RPA e IA 02/ }).isChecked())) {
        throw new Error("Marcar todas não marcou a máquina listada.");
      }
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-provider-edit") {
      await page.locator(".provider-card").first().getByRole("button", { name: "Editar Claude" }).click();
      const dialog = page.getByRole("dialog", { name: "Claude" });
      await dialog.waitFor();
      // Inserir a variável no Modelo, no ponto do cursor.
      await dialog.locator("#assistant-provider-model").fill("modelo-");
      await dialog.getByRole("combobox", { name: "Inserir variável global em Modelo" }).click();
      await page.getByRole("option", { name: "ENDERECO_IA", exact: true }).click();
      const model = await dialog.locator("#assistant-provider-model").inputValue();
      if (model !== "modelo-{{global:ENDERECO_IA}}") throw new Error(`Variável não inserida no Modelo: ${model}`);
      await dialog.getByRole("combobox", { name: "Campo da credencial com a chave" }).scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-provider-wait") {
      await page.getByRole("button", { name: "Novo provedor" }).first().click();
      const dialog = page.getByRole("dialog", { name: "Cadastrar provedor de IA" });
      await dialog.waitFor();
      await dialog.getByRole("combobox", { name: "Uso" }).click();
      await page.getByRole("option", { name: "Documentos" }).click();
      const template = dialog.locator("#assistant-provider-template");
      if ((await template.inputValue()).includes('"espera"')) throw new Error("O ponto de partida não deveria esperar");
      await dialog.getByRole("button", { name: "Usar exemplo: responde depois" }).click();
      const waiting = JSON.parse(await template.inputValue());
      if (waiting.espera?.tempo_maximo_segundos !== 600) throw new Error("Exemplo com espera não entrou no molde");
      await dialog.getByRole("button", { name: "Usar exemplo: responde depois" }).scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-pending-action") {
      await chooseChatAgent(page, "Dúvidas gerais");
      await page.locator(".assistant-conversation__open").first().click();
      await page.locator(".assistant-pending").first().waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-publish" || testCase.interaction === "assistant-devices") {
      await page.locator(".assistant-card").first().getByRole("button", { name: /^Mais ações de / }).click();
      const publishing = testCase.interaction === "assistant-publish";
      await page.getByRole("menuitem", { name: publishing ? "Publicar v3 do rascunho" : "Máquinas" }).click();
      const dialog = page.getByRole("dialog");
      await (publishing ? dialog.getByText("Liberar nas prontas") : dialog.getByRole("button", { name: /^Tentar de novo: VM RPA/ })).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-releases") {
      await page.locator(".assistant-card").first().getByRole("button", { name: /^Mais ações de / }).click();
      await page.getByRole("menuitem", { name: "Versões" }).click();
      await page.getByRole("dialog").getByRole("button", { name: "Voltar para esta versão" }).first().click();
      await page.getByRole("dialog").getByRole("button", { name: "Confirmar: usar v1" }).waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-can-act") {
      await page.locator(".assistant-card", { hasText: "Assistente Fiscal" }).first().getByRole("button", { name: "Editar" }).click();
      const dialog = page.getByRole("dialog", { name: "Assistente Fiscal (rascunho)" });
      await dialog.waitFor();
      await dialog.getByRole("switch", { name: /Pode agir/ }).click();
      await dialog.getByLabel("Digite PODE AGIR para confirmar").fill("PODE");
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "assistant-source-detail") {
      await page.locator(".assistant-source-row").first().getByRole("button", { name: "Versões e teste" }).click();
      await page.locator(".assistant-version-list li").first().waitFor();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "baboon-tool-edit") {
      await page.locator(".mcp-tool-row").first().getByRole("button", { name: "Alterar" }).click();
      await page.getByRole("dialog", { name: "Listar robôs" }).waitFor();
      await page.waitForTimeout(180);
    }
    let scheduleRecoveryWorks = null;
    if (testCase.interaction === "schedule-modal") {
      await page.getByRole("button", { name: "Novo agendamento" }).click();
      const dialog = page.getByRole("dialog", { name: "Novo agendamento" });
      await dialog.waitFor();
      await dialog.getByRole("combobox", { name: "Ocorrência vencida" }).click();
      await page.getByRole("option", { name: "Ignorar e seguir a agenda" }).click();
      await dialog.getByRole("combobox", { name: "Tolerância" }).click();
      await page.getByRole("option", { name: "10 minutos" }).click();
      scheduleRecoveryWorks = await dialog.getByText("A ocorrência antiga não gera execução").isVisible();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "development-create") {
      await page.getByRole("button", { name: "Novo projeto" }).first().click();
      await page.getByRole("heading", { name: "Crie um projeto de automação" }).waitFor();
      await page.waitForTimeout(180);
    }
    let kanbanSpacingWorks = null;
    if (testCase.interaction === "development-kanban") {
      await page.getByRole("button", { name: /Kanban/ }).click();
      const board = page.locator(".kanban-board");
      await board.waitFor();
      await page.waitForTimeout(180);
      kanbanSpacingWorks = await board.evaluate(async (element) => {
        const columns = [...element.querySelectorAll(".kanban-column")];
        const first = columns[0];
        const last = columns.at(-1);
        if (!first || !last) return false;
        const boardRect = element.getBoundingClientRect();
        const startGap = first.getBoundingClientRect().left - boardRect.left;
        element.scrollLeft = element.scrollWidth;
        await new Promise((resolve) => requestAnimationFrame(() => resolve()));
        const endGap = boardRect.right - last.getBoundingClientRect().right;
        element.scrollLeft = 0;
        return startGap >= 12 && endGap >= 12;
      });
    }
    let activityTimelineWorks = null;
    if (testCase.interaction === "development-activity") {
      await page.getByRole("button", { name: /Kanban/ }).click();
      await page.locator(".kanban-board").waitFor();
      await page.getByRole("button", { name: "Detalhes" }).first().click();
      const drawer = page.locator(".card-details-drawer");
      await drawer.waitFor();
      activityTimelineWorks = await drawer.locator(".card-comment--movement").getByText("Em desenvolvimento", { exact: true }).isVisible()
        && await drawer.getByRole("toolbar", { name: "Formatação do comentário" }).isVisible()
        && await drawer.getByRole("button", { name: "Anexar imagem" }).isVisible()
        && await drawer.getByRole("link", { name: "documentação" }).isVisible();
      await page.waitForTimeout(180);
    }
    let agentCreateErrorPersists = null;
    if (testCase.interaction === "agent-create-error") {
      await page.getByRole("button", { name: "Preparar novo dispositivo" }).click();
      const failureDialog = page.getByRole("dialog", { name: "Não foi possível continuar" });
      await failureDialog.getByText(/chave de proteção/).first().waitFor();
      await failureDialog.getByRole("button", { name: "Continuar em segundo plano" }).click();
      const errorBanner = page.getByRole("alert").filter({ hasText: "chave de proteção" });
      await errorBanner.waitFor();
      await page.waitForTimeout(2_500);
      agentCreateErrorPersists = await errorBanner.isVisible()
        && await page.getByRole("button", { name: "Repetir cadastro" }).isVisible();
    }
    let agentProvisioningWorks = null;
    if (testCase.interaction === "agent-provisioning") {
      const tray = page.getByRole("region", { name: "Provisionamentos pendentes" });
      await tray.waitFor();
      await tray.getByRole("button", { name: /Abrir acompanhamento/ }).first().click();
      const dialog = page.getByRole("dialog", { name: "Aguardando o Cheetah" });
      await dialog.waitFor();
      agentProvisioningWorks = await dialog.getByRole("button", { name: "Continuar em segundo plano" }).isVisible()
        && await dialog.getByRole("button", { name: "Baixar novamente" }).isVisible()
        && await dialog.getByText("Não é preciso informar ambiente, endereço ou porta.").isVisible();
      await page.waitForTimeout(180);
    }
    let robotFolderCreateWorks = null;
    if (testCase.interaction === "robot-folder-create") {
      await page.locator(".robots-folders-panel").getByRole("button", { name: "Nova pasta" }).click();
      const dialog = page.getByRole("dialog", { name: "Nova pasta" });
      await dialog.waitFor();
      await dialog.getByRole("combobox", { name: "Criar dentro de" }).click();
      await page.getByRole("option", { name: "— Financeiro", exact: true }).click();
      const subfolderDialog = page.getByRole("dialog", { name: "Nova subpasta" });
      await subfolderDialog.getByRole("textbox", { name: "Nome da pasta" }).fill("Conferências");
      const destinationPreview = subfolderDialog.locator(".folder-editor-dialog__path-preview");
      const overlayBox = await page.locator(".folder-editor-overlay").boundingBox();
      const overlayCoversViewport = overlayBox !== null
        && Math.abs(overlayBox.x) <= 1
        && Math.abs(overlayBox.y) <= 1
        && Math.abs(overlayBox.width - testCase.width) <= 1
        && Math.abs(overlayBox.height - testCase.height) <= 1;
      robotFolderCreateWorks = overlayCoversViewport
        && await destinationPreview.getByText("Raiz de Robôs", { exact: true }).isVisible()
        && await destinationPreview.getByText("Financeiro", { exact: true }).isVisible()
        && await destinationPreview.getByText("Conferências", { exact: true }).isVisible()
        && await subfolderDialog.getByRole("button", { name: "Criar subpasta" }).isEnabled();
      await page.waitForTimeout(180);
    }
    let robotFolderHitAreaWorks = null;
    let robotFolderHitAreaDetails = null;
    let robotFolderHierarchyWorks = null;
    if (testCase.interaction === "robot-folder-hit-area") {
      const folderTree = page.locator(".robot-folders-tree");
      const financeRow = page.locator(".robot-folder-row").filter({ hasText: "Financeiro" }).first();
      await financeRow.waitFor();
      await financeRow.getByRole("button", { name: "Expandir pasta Financeiro" }).click();
      await page.waitForTimeout(120);
      const reconciliationsButton = folderTree.getByRole("button", { name: "Conciliações", exact: true });
      await reconciliationsButton.waitFor();
      await folderTree.getByRole("button", { name: "Expandir pasta Conciliações" }).click();
      const monthlyClosingButton = folderTree.getByRole("button", { name: "Fechamento mensal", exact: true });
      await monthlyClosingButton.waitFor();
      const folderSearch = page.getByRole("searchbox", { name: "Pesquisar pastas" });
      await folderSearch.fill("Fechamento");
      robotFolderHierarchyWorks = await financeRow.isVisible()
        && await reconciliationsButton.isVisible()
        && await monthlyClosingButton.isVisible();
      await page.getByRole("button", { name: "Limpar pesquisa de pastas" }).click();
      const menuButton = financeRow.getByRole("button", { name: "Ações da pasta Financeiro" });
      await menuButton.click();
      const menuKeepsSelectionIsolated = !(await financeRow.evaluate((element) => element.classList.contains("robot-folder-row-selected")));
      await menuButton.click();
      const selectionBox = await financeRow.locator(".robot-folder-select").boundingBox();
      if (selectionBox) {
        await page.mouse.click(selectionBox.x + selectionBox.width * 0.8, selectionBox.y + selectionBox.height / 2);
      }
      await page.waitForTimeout(120);
      const blankAreaSelects = await financeRow.evaluate((element) => element.classList.contains("robot-folder-row-selected"));
      const fiscalButton = page.locator(".robot-folders-tree").getByRole("button", { name: "Fiscal", exact: true });
      await fiscalButton.focus();
      await page.keyboard.press("Enter");
      const keyboardSelects = await fiscalButton.getAttribute("aria-pressed") === "true";
      robotFolderHitAreaWorks = Boolean(selectionBox) && menuKeepsSelectionIsolated && blankAreaSelects && keyboardSelects;
      robotFolderHitAreaDetails = { hasGeometry: Boolean(selectionBox), menuKeepsSelectionIsolated, blankAreaSelects, keyboardSelects };
      await page.waitForTimeout(180);
    }
    let robotVersionsWorks = null;
    if (testCase.interaction === "robot-versions") {
      await page.getByRole("button", { name: "Versões", exact: true }).click();
      const dialog = page.getByRole("dialog", { name: "Conciliação financeira" });
      await dialog.waitFor();
      await dialog.getByRole("button", { name: "Bibliotecas" }).first().click();
      robotVersionsWorks = await dialog.locator(".robot-version-number").filter({ hasText: "v4" }).isVisible()
        && await dialog.getByText("Vigente", { exact: true }).isVisible()
        && await dialog.getByText("Integração Bancária").isVisible()
        && await dialog.getByRole("button", { name: "Exportar v3" }).isVisible();
      await page.waitForTimeout(180);
    }
    let vaultAutomationWorks = null;
    if (testCase.interaction === "vault-automation-data") {
      const credentialRequest = page.waitForRequest((request) => {
        const url = new URL(request.url());
        return url.pathname === "/vault/credentials" && url.searchParams.get("folder_id") === "7";
      });
      await page.getByRole("button", { name: "Produção", exact: true }).click();
      await credentialRequest;
      await page.getByText("ERP Financeiro", { exact: true }).waitFor();
      const search = page.getByRole("searchbox", { name: "Buscar credenciais de automação" });
      await search.fill("tesouraria");
      vaultAutomationWorks = await page.locator(".vault-credential-card").count() === 1
        && await page.getByText("Portal Bancário", { exact: true }).isVisible()
        && await page.getByText("2 campos protegidos", { exact: true }).isVisible()
        && await page.getByRole("button", { name: "Copiar Login" }).isVisible();
      await page.waitForTimeout(180);
    }
    let vaultReadOnlyWorks = null;
    if (testCase.interaction === "vault-readonly") {
      const credentialRequest = page.waitForRequest((request) => {
        const url = new URL(request.url());
        return url.pathname === "/vault/credentials" && url.searchParams.get("folder_id") === "7";
      });
      await page.getByRole("button", { name: "Produção", exact: true }).click();
      await credentialRequest;
      await page.getByText("ERP Financeiro", { exact: true }).waitFor();
      vaultReadOnlyWorks = await page.getByText("Somente leitura", { exact: true }).count() === 2
        && await page.getByRole("button", { name: "Nova pasta" }).count() === 0
        && await page.getByRole("button", { name: "Nova credencial" }).count() === 0
        && await page.getByRole("button", { name: /Editar|Excluir|Subpasta/ }).count() === 0
        && await page.getByRole("button", { name: "Copiar Usuário" }).isVisible();
      await page.waitForTimeout(180);
    }
    let filterNavigationWorks = null;
    if (testCase.interaction === "execution-filters") {
      await page.getByRole("combobox", { name: "Robô" }).click();
      await page.getByRole("option", { name: "Conciliação financeira", exact: true }).click();
      await page.waitForURL(/robot=Concilia/);
      await page.waitForFunction(() => document.querySelector('#filtro-robo')?.textContent?.includes("Conciliação financeira"));
      await page.goBack();
      await page.waitForURL((url) => !url.searchParams.has("robot"));
      await page.waitForFunction(() => document.querySelector('#filtro-robo')?.textContent?.includes("Todos os robôs"));
      await page.waitForFunction(() => document.querySelector('button') && [...document.querySelectorAll('button')].find((button) => button.textContent?.includes("Limpar filtros"))?.disabled);
      filterNavigationWorks = true;
    }
    let executionDetailsWorks = null;
    if (testCase.interaction === "execution-details") {
      await page.getByRole("button", { name: "Ver detalhes da execução 142" }).click();
      const dialog = page.getByRole("dialog", { name: "Execução #142" });
      await dialog.waitFor();
      executionDetailsWorks = await dialog.locator(".execution-timeline__step").count() === 3
        && await dialog.getByRole("button", { name: "Parar execução" }).isVisible()
        && await dialog.getByText("Financeiro / Fechamento").isVisible();
      await page.waitForTimeout(180);
    }
    let executionQueueDetailsWorks = null;
    if (testCase.interaction === "execution-release") {
      await page.getByRole("button", { name: "Ver detalhes da execução 142" }).click();
      await page.getByRole("dialog", { name: "Execução #142" }).getByRole("button", { name: "Liberar máquina" }).click();
      const confirmation = page.getByRole("alertdialog");
      await confirmation.waitFor();
      const confirmButton = confirmation.getByRole("button", { name: "Liberar máquina" });
      const blockedBefore = await confirmButton.isDisabled();
      await confirmation.getByRole("textbox").fill("LIBERAR");
      executionQueueDetailsWorks = blockedBefore && await confirmButton.isEnabled();
      await page.waitForTimeout(180);
    }
    if (testCase.interaction === "execution-queue-details") {
      // O motivo completo abre pelo teclado já na lista.
      await page.getByRole("button", { name: "Entenda: Espera da execução 142" }).focus();
      await page.getByRole("tooltip").filter({ hasText: "foi enviada para Financeiro 03 e só roda nele" }).waitFor();
      await page.getByRole("button", { name: "Ver detalhes da execução 142" }).click();
      const dialog = page.getByRole("dialog", { name: "Execução #142" });
      await dialog.waitFor();
      executionQueueDetailsWorks = await dialog.getByText("Gestão da fila").isVisible()
        && await dialog.getByText("1ª posição neste dispositivo").isVisible()
        && await dialog.getByText("Requer atenção").isVisible()
        && await dialog.getByText("A máquina ainda segura a execução #139, já encerrada aqui.").isVisible()
        && await dialog.getByRole("button", { name: "Liberar máquina" }).isVisible()
        && await dialog.getByRole("combobox", { name: "Prioridade operacional" }).isVisible();
      if (testCase.width <= 600) await dialog.locator(".execution-queue-panel").scrollIntoViewIfNeeded();
      await page.waitForTimeout(180);
    }
    let logsExplorerWorks = null;
    if (testCase.interaction === "logs-filter") {
      await page.getByRole("combobox", { name: "Nível" }).click();
      await page.getByRole("option", { name: "Erros", exact: true }).click();
      await page.getByRole("searchbox", { name: "Pesquisar registros" }).fill("req-9001");
      await page.getByRole("switch", { name: /Atualização automática/ }).uncheck();
      await page.getByText("Atualização pausada").waitFor();
      logsExplorerWorks = await page.locator(".logs-entry").count() === 1
        && await page.getByText("referência: req-9001").isVisible();
    }
    let agentMaintenanceWorks = null;
    if (testCase.interaction === "agent-maintenance") {
      await page.getByRole("combobox", { name: "Disponibilidade" }).click();
      await page.getByRole("option", { name: "Em manutenção" }).click();
      await page.getByText("Atualização programada do Windows").waitFor();
      agentMaintenanceWorks = await page.locator(".agent-card").count() === 1
        && await page.getByText("Fiscal 02").isVisible()
        && await page.locator(".agent-maintenance-badge").getByText("Manutenção", { exact: true }).isVisible();
      await page.waitForTimeout(180);
    }
    let agentMaintenanceEditorWorks = null;
    if (testCase.interaction === "agent-maintenance-editor") {
      const card = page.locator(".agent-card").filter({ hasText: "Financeiro 01" });
      await card.getByRole("switch", { name: /Novas reservas habilitadas/ }).click();
      const reason = card.getByRole("textbox", { name: "Motivo da manutenção" });
      await reason.waitFor();
      const submit = card.getByRole("button", { name: "Pausar novas execuções" });
      const requiredStateWorks = await submit.isDisabled();
      await reason.fill("Atualização preventiva do runtime");
      await submit.click();
      await card.getByText("Atualização preventiva do runtime").waitFor();
      agentMaintenanceEditorWorks = requiredStateWorks
        && await card.locator(".agent-maintenance-badge").isVisible();
      await page.waitForTimeout(180);
    }
    let variableHiddenWorks = null;
    if (testCase.interaction === "variable-hidden") {
      const row = page.locator("tr").filter({ hasText: "Portal_Fornecedor_Codigo" });
      await row.waitFor();
      const masked = await row.getByLabel("Valor escondido").isVisible()
        && await row.getByText("FORN-2026-8841").count() === 0;
      await row.getByRole("button", { name: "Revelar valor de Portal_Fornecedor_Codigo" }).click();
      await row.getByText("FORN-2026-8841", { exact: true }).waitFor();
      const hideButton = row.getByRole("button", { name: "Esconder valor de Portal_Fornecedor_Codigo" });
      const revealWorks = await hideButton.getAttribute("aria-pressed") === "true";
      await hideButton.click();
      await row.getByLabel("Valor escondido").waitFor();
      const hidesAgain = await row.getByText("FORN-2026-8841").count() === 0;
      await row.getByRole("button", { name: "Editar Portal_Fornecedor_Codigo" }).click();
      const editor = page.getByRole("dialog", { name: "Editar variável" });
      await editor.waitFor();
      const hiddenSwitch = editor.getByRole("switch", { name: /Esconder valor/ });
      const editorWorks = await editor.getByRole("textbox", { name: /Valor/ }).inputValue() === ""
        && await hiddenSwitch.isChecked()
        && await hiddenSwitch.isEnabled()
        && await editor.getByText(/Deixe em branco para mantê-lo/).isVisible();
      await page.keyboard.press("Escape");
      await editor.waitFor({ state: "detached" });
      await row.getByRole("button", { name: "Ver histórico de Portal_Fornecedor_Codigo" }).click();
      const history = page.getByRole("dialog", { name: /Portal_Fornecedor_Codigo/ });
      await history.waitFor();
      const historyWorks = await history.getByText("Valor revelado").isVisible()
        && await history.getByText("•••••• escondido").count() === 1
        && await history.getByText("FORN-2026-8841").count() === 0;
      variableHiddenWorks = masked && revealWorks && hidesAgain && editorWorks && historyWorks;
      if (!variableHiddenWorks) console.error(JSON.stringify({ masked, revealWorks, hidesAgain, editorWorks, historyWorks }));
      await page.waitForTimeout(180);
    }
    let agentHealthAttentionWorks = null;
    if (testCase.interaction === "agent-health-attention") {
      await page.getByRole("combobox", { name: "Disponibilidade" }).click();
      await page.getByRole("option", { name: "Requer atenção" }).click();
      const card = page.locator(".agent-card").filter({ hasText: "Recursos Humanos 03" });
      await card.waitFor();
      agentHealthAttentionWorks = await page.locator(".agent-card").count() === 1
        && await card.getByText("Heartbeat atrasado").isVisible()
        && await card.getByText("Há 3 min").isVisible()
        // O nome aparece inteiro e não encosta no aviso de conexão.
        && await card.evaluate((element) => {
          const name = element.querySelector(".agent-card-identity h3");
          const text = document.createRange();
          text.selectNodeContents(name);
          const a = text.getBoundingClientRect();
          const b = element.querySelector(".agent-status").getBoundingClientRect();
          const sameRow = a.bottom > b.top && b.bottom > a.top;
          return name.scrollWidth <= name.clientWidth && (!sameRow || b.left - a.right >= 8);
        });
      await page.waitForTimeout(180);
    }
    let agentDisplayEditorWorks = null;
    if (testCase.interaction === "agent-display-editor") {
      const card = page.locator(".agent-card").filter({ hasText: "Financeiro 01" });
      await card.getByRole("button", { name: "Alterar display" }).click();
      const editor = card.locator(".agent-display-editor");
      await editor.waitFor();
      agentDisplayEditorWorks = await editor.evaluate((element) => {
        const style = getComputedStyle(element);
        return Number.parseFloat(style.paddingLeft) >= 16
          && Number.parseFloat(style.paddingRight) >= 16
          && element.scrollWidth <= element.clientWidth;
      });
      await page.waitForTimeout(180);
    }
    let agentAiSettingsWorks = null;
    if (testCase.interaction === "agent-ai-settings") {
      const card = page.locator(".agent-card").filter({ hasText: "Financeiro 01" });
      await card.getByRole("button", { name: "Alterar IA do Device" }).click();
      const editor = card.locator(".agent-credential-editor");
      await editor.waitFor();
      await editor.getByRole("combobox", { name: "Como rodar as fontes" }).click();
      await page.getByRole("option", { name: "Sessão aberta", exact: true }).click();
      const warningVisible = await editor.getByText("A sessão Windows precisa ficar aberta").isVisible();
      const limitField = editor.getByRole("textbox", { name: "Perguntas ao mesmo tempo" });
      await limitField.fill("33");
      const rejectsOutOfRange = await editor.getByRole("button", { name: "Salvar IA" }).isDisabled()
        && await limitField.getAttribute("aria-invalid") === "true";
      await limitField.fill("8");
      const acceptsValid = await editor.getByRole("button", { name: "Salvar IA" }).isEnabled();
      const fits = await editor.evaluate((element) => element.scrollWidth <= element.clientWidth);
      agentAiSettingsWorks = warningVisible && rejectsOutOfRange && acceptsValid && fits;
      await page.waitForTimeout(180);
    }
    let historyFilterWorks = null;
    if (testCase.interaction === "history-filter") {
      await page.getByText("Conciliação financeira", { exact: true }).waitFor();
      const search = page.getByRole("searchbox", { name: "Pesquisar no histórico" });
      await search.fill("registro inexistente");
      await page.getByRole("heading", { name: "Nenhuma execução corresponde aos filtros" }).waitFor();
      await page.locator(".ui-empty-state").getByRole("button", { name: "Limpar filtros" }).click();
      await page.getByRole("combobox", { name: "Filtrar histórico por situação" }).click();
      await page.getByRole("option", { name: "Erro", exact: true }).click();
      const statusWorks = await page.getByText("Importação fiscal", { exact: true }).isVisible()
        && await page.getByText("Conciliação financeira", { exact: true }).count() === 0;
      await page.getByRole("button", { name: "Limpar filtros" }).click();
      historyFilterWorks = statusWorks
        && await page.getByText("Conciliação financeira", { exact: true }).isVisible();
      await page.waitForTimeout(180);
    }
    let libraryFolderHierarchyWorks = null;
    if (testCase.interaction === "library-folder-hierarchy") {
      const module = page.locator(".libraries-module");
      const financeFolder = module.getByRole("button", { name: "Financeiro, pasta" });
      await financeFolder.waitFor();
      await financeFolder.click();

      await module.getByRole("button", { name: "Recolher", exact: true }).click();
      const selectedPathPreserved = await financeFolder.isVisible();

      await module.getByRole("button", { name: "Expandir", exact: true }).click();
      const nestedLibraryVisible = await module.getByText("Conciliação bancária", { exact: true }).isVisible();

      const search = module.getByRole("searchbox", { name: "Buscar no catálogo de bibliotecas" });
      await search.fill("conciliação");
      const searchKeepsAncestors = await module.getByText("Integrações", { exact: true }).isVisible()
        && await financeFolder.isVisible()
        && await module.getByText("Conciliação bancária", { exact: true }).isVisible();
      await search.fill("");

      await module.getByRole("button", { name: "Ações da pasta Financeiro" }).click();
      await module.getByRole("menuitem", { name: "Criar subpasta", exact: true }).click();
      const dialog = page.getByRole("dialog", { name: "Nova subpasta" });
      await dialog.waitFor();
      const destinationText = (await dialog.locator(".folder-editor-dialog__path").textContent())
        ?.replace(/\s+/g, " ")
        .trim() ?? "";
      const overlayBox = await page.locator(".folder-editor-overlay").boundingBox();
      const destinationIsExplicit = destinationText.includes("Bibliotecas")
        && destinationText.includes("Integrações")
        && destinationText.includes("Financeiro");
      const overlayCoversViewport = overlayBox !== null
        && Math.abs(overlayBox.x) <= 1
        && Math.abs(overlayBox.y) <= 1
        && Math.abs(overlayBox.width - testCase.width) <= 1
        && Math.abs(overlayBox.height - testCase.height) <= 1;
      libraryFolderHierarchyWorks = selectedPathPreserved
        && nestedLibraryVisible
        && searchKeepsAncestors
        && destinationIsExplicit
        && overlayCoversViewport;
    }
    let capabilityReadOnlyWorks = null;
    if (testCase.interaction === "capability-readonly") {
      if (testCase.readOnlyDomain === "Agents") {
        await page.getByText("Financeiro 01", { exact: true }).waitFor();
        capabilityReadOnlyWorks = await page.getByText("Somente leitura", { exact: true }).count() === 1
          && await page.getByRole("switch").count() === 0
          && await page.locator(".agent-availability-readonly").count() === 3
          && await page.getByRole("button", { name: /Preparar novo dispositivo|Alterar ambiente|Alterar display|Baixar|Excluir/ }).count() === 0;
      }
      if (testCase.readOnlyDomain === "Robots") {
        await page.getByText("Conciliação financeira", { exact: true }).waitFor();
        capabilityReadOnlyWorks = await page.getByText("Somente leitura", { exact: true }).count() === 1
          && await page.getByRole("button", { name: /Nova pasta|Enviar pacote|Nova versão|Executar|Adicionar robô|Criar subpasta|Excluir/ }).count() === 0
          && await page.getByRole("button", { name: "Versões", exact: true }).isVisible()
          && await page.getByRole("heading", { name: "Catálogo de bibliotecas" }).count() === 0;
      }
      if (testCase.readOnlyDomain === "Executions") {
        await page.getByRole("button", { name: "Ver detalhes da execução 142" }).click();
        const dialog = page.getByRole("dialog", { name: "Execução #142" });
        await dialog.waitFor();
        capabilityReadOnlyWorks = await page.getByText("Somente leitura", { exact: true }).count() === 1
          && await page.getByRole("button", { name: /Parar|Cancelar da fila/ }).count() === 0
          && await dialog.getByRole("combobox", { name: "Prioridade operacional" }).count() === 0
          && await dialog.locator(".execution-queue-priority-readonly").getByText("Urgente").isVisible();
      }
      if (testCase.readOnlyDomain === "Schedules") {
        await page.getByText("Conciliação financeira", { exact: true }).waitFor();
        capabilityReadOnlyWorks = await page.getByText("Somente leitura", { exact: true }).count() === 2
          && await page.getByRole("button", { name: /Novo agendamento|Editar|Ativar|Desativar|Excluir/ }).count() === 0
          && await page.getByText("Consulta", { exact: true }).isVisible();
      }
      if (testCase.readOnlyDomain === "Libraries") {
        const module = page.locator(".libraries-module");
        await module.getByText("Conectores ERP", { exact: true }).waitFor();
        await module.getByRole("button", { name: "Ações de Conectores ERP" }).click();
        const libraryReadOnlyChecks = {
          badges: await module.getByText("Somente leitura", { exact: true }).count(),
          forbiddenActions: await module.getByRole("button", { name: /Nova pasta|Nova biblioteca|Criar pasta|Criar subpasta|Editar metadados|Mover para pasta|Desativar/ }).count(),
          detailsVisible: await module.getByRole("menuitem", { name: "Ver detalhes" }).isVisible(),
        };
        capabilityReadOnlyWorks = libraryReadOnlyChecks.badges >= 1
          && libraryReadOnlyChecks.forbiddenActions === 0
          && libraryReadOnlyChecks.detailsVisible;
      }
      if (testCase.readOnlyDomain === "Roles") {
        await page.getByText("Operação assistida", { exact: true }).waitFor();
        await page.getByRole("button", { name: "Consultar" }).click();
        await page.getByRole("heading", { name: "Operação assistida" }).last().waitFor();
        const search = page.getByRole("searchbox", { name: "Pesquisar perfis de acesso" });
        await search.fill("perfil inexistente");
        await page.getByRole("heading", { name: "Nenhum perfil corresponde à pesquisa" }).waitFor();
        await page.locator(".ui-empty-state").getByRole("button", { name: "Limpar pesquisa" }).click();
        const roleFilterWorks = await page.getByRole("button", { name: "Consultar" }).isVisible();
        capabilityReadOnlyWorks = roleFilterWorks
          && await page.getByText("Somente leitura", { exact: true }).count() >= 1
          && await page.getByRole("button", { name: /Novo perfil|Excluir|Salvar permissões/ }).count() === 0
          && await page.getByRole("switch").count() === 2
          && await page.getByRole("switch").first().isDisabled();
      }
      if (testCase.readOnlyDomain === "Variables") {
        await page.getByText("Financeiro_Email", { exact: true }).waitFor();
        const search = page.getByRole("searchbox", { name: "Pesquisar variáveis" });
        await search.fill("variável inexistente");
        await page.getByRole("heading", { name: "Nenhuma variável corresponde à pesquisa" }).waitFor();
        await page.locator(".ui-empty-state").getByRole("button", { name: "Limpar pesquisa" }).click();
        const variableFilterWorks = await page.getByText("Financeiro_Email", { exact: true }).isVisible();
        await page.getByRole("button", { name: "Ver histórico de Financeiro_Email" }).click();
        const historyDialog = page.getByRole("dialog", { name: /Financeiro_Email/ });
        await historyDialog.waitFor();
        const historyOpens = await historyDialog.isVisible();
        await page.keyboard.press("Escape");
        await historyDialog.waitFor({ state: "detached" });
        capabilityReadOnlyWorks = variableFilterWorks
          && historyOpens
          && await page.getByText("Somente leitura", { exact: true }).count() >= 1
          && await page.getByRole("button", { name: /Nova variável|Editar |Excluir |Revelar valor/ }).count() === 0
          && await page.getByLabel("Valor escondido").isVisible();
      }
      if (testCase.readOnlyDomain === "Settings") {
        await page.getByRole("heading", { name: "Servidor de envio" }).waitFor();
        capabilityReadOnlyWorks = await page.getByText("Somente leitura", { exact: true }).count() === 1
          && await page.locator("#email-host").isDisabled()
          && await page.getByRole("button", { name: /^Salvar|Enviar teste/ }).count() === 0;
      }
      if (testCase.readOnlyDomain === "Users") {
        await page.getByText("Ana Operação", { exact: true }).waitFor();
        const search = page.getByRole("searchbox", { name: "Pesquisar usuários" });
        await search.fill("usuário inexistente");
        await page.getByRole("heading", { name: "Nenhum usuário corresponde aos filtros" }).waitFor();
        await page.locator(".ui-empty-state").getByRole("button", { name: "Limpar filtros" }).click();
        const userFilterWorks = await page.getByText("Ana Operação", { exact: true }).isVisible();
        capabilityReadOnlyWorks = userFilterWorks
          && await page.getByText("Somente leitura", { exact: true }).count() >= 1
          && await page.getByRole("button", { name: /Editar perfis|Alterar senha|Forma de acesso|Excluir|Desativar|Ativar/ }).count() === 0
          && await page.getByText("Consulta", { exact: true }).isVisible();
      }
      await page.waitForTimeout(180);
    }
    const metrics = await page.evaluate((activeRoute) => {
      const visible = (element) => {
        const style = getComputedStyle(element);
        const rect = element.getBoundingClientRect();
        return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
      };
      const horizontalOverflow = document.documentElement.scrollWidth > document.documentElement.clientWidth;
      // Botões da linha de uma execução ficam inteiros dentro da tabela.
      const tableBox = document.querySelector(".executions-table-wrapper")?.getBoundingClientRect();
      const cutRowActions = !tableBox || innerWidth < 721 ? 0 : [...document.querySelectorAll(".execution-actions button")]
        .filter((node) => { const box = node.getBoundingClientRect(); return box.left < tableBox.left - 1 || box.right > tableBox.right + 1; }).length;
      // Em 1440 px todas as colunas de Execuções cabem sem rolar, para as ações fixas não cobrirem o status.
      const tableWrapper = document.querySelector(".executions-table-wrapper");
      const hiddenTableWidth = tableWrapper && innerWidth >= 1440 ? tableWrapper.scrollWidth - tableWrapper.clientWidth : 0;
      const dialogElements = [...document.querySelectorAll('[role="dialog"], [role="alertdialog"]')];
      const overflowingDialogs = dialogElements
        .filter((element) => visible(element) && element.scrollWidth > element.clientWidth + 1).length;
      const modalStyleProbe = document.createElement("div");
      modalStyleProbe.className = "ui-modal-backdrop";
      modalStyleProbe.hidden = true;
      document.body.append(modalStyleProbe);
      const expectedModalStyle = getComputedStyle(modalStyleProbe);
      const expectedModalBackground = expectedModalStyle.backgroundColor;
      const expectedModalFilter = expectedModalStyle.backdropFilter;
      modalStyleProbe.remove();
      const modalContractViolations = dialogElements
        .filter(visible)
        .flatMap((dialog) => {
          const violations = [];
          const backdrop = dialog.closest(".ui-modal-backdrop");
          if (!dialog.classList.contains("ui-modal-surface")) violations.push("surface-class");
          if (!backdrop) return [...violations, "backdrop-class"];
          const rect = backdrop.getBoundingClientRect();
          const style = getComputedStyle(backdrop);
          if (Math.abs(rect.x) > 1 || Math.abs(rect.y) > 1 || Math.abs(rect.width - innerWidth) > 1 || Math.abs(rect.height - innerHeight) > 1) {
            violations.push("viewport-coverage");
          }
          if (style.backgroundColor !== expectedModalBackground) violations.push("backdrop-color");
          if (style.backdropFilter !== expectedModalFilter) violations.push("backdrop-filter");
          return violations;
        });
      const panelHeaders = [...document.querySelectorAll(".ui-panel-header")].filter(visible);
      const executionSummaryCards = [...document.querySelectorAll(".execution-summary-card")].filter(visible);
      const executionSummaryGridAligned = executionSummaryCards.length === 0 || innerWidth <= 1024
        ? null
        : executionSummaryCards.length === 4
          && new Set(executionSummaryCards.map((card) => Math.round(card.getBoundingClientRect().top))).size === 1
          && Math.max(...executionSummaryCards.map((card) => card.getBoundingClientRect().width))
            - Math.min(...executionSummaryCards.map((card) => card.getBoundingClientRect().width)) <= 2;
      const misalignedFillEmptyStates = [...document.querySelectorAll(".ui-empty-state--fill")]
        .filter(visible)
        .filter((emptyState) => {
          const stateRect = emptyState.getBoundingClientRect();
          const content = [...emptyState.children].filter(visible);
          if (content.length === 0) return true;
          const contentRects = content.map((element) => element.getBoundingClientRect());
          const contentTop = Math.min(...contentRects.map((rect) => rect.top));
          const contentBottom = Math.max(...contentRects.map((rect) => rect.bottom));
          const verticalDelta = Math.abs((contentTop + contentBottom) / 2 - (stateRect.top + stateRect.bottom) / 2);
          const horizontalDelta = Math.max(...contentRects.map((rect) => Math.abs((rect.left + rect.right) / 2 - (stateRect.left + stateRect.right) / 2)));
          return verticalDelta > 2 || horizontalDelta > 2;
        })
        .length;
      const compositeRows = [
        ...[...document.querySelectorAll(".robot-folder-row")].map((row) => ({
          row,
          target: row.querySelector(".robot-folder-select"),
          lead: row.querySelector(".robot-folder-expand"),
          trailing: row.querySelector(":scope > .robot-folder-actions"),
        })),
        ...[...document.querySelectorAll(".library-catalog-row")].map((row) => ({
          row,
          target: row.querySelector(":scope > .library-catalog-main-button"),
          lead: row.querySelector(":scope > .library-catalog-expand"),
          trailing: row.querySelector(":scope > .library-catalog-actions"),
        })),
        ...[...document.querySelectorAll(".vault-folder-row")].map((row) => ({
          row,
          target: row.querySelector(":scope > .vault-folder-select-button"),
          lead: null,
          trailing: row.querySelector(":scope > .vault-folder-action-button"),
        })),
      ];
      const incompleteCompositeTargets = compositeRows.flatMap(({ row, target, lead, trailing }) => {
        if (!visible(row) || !target || !visible(target)) return [];
        const rowRect = row.getBoundingClientRect();
        const targetRect = target.getBoundingClientRect();
        const rowStyle = getComputedStyle(row);
        const contentLeft = rowRect.left + Number.parseFloat(rowStyle.paddingLeft || "0") + Number.parseFloat(rowStyle.borderLeftWidth || "0");
        const contentRight = rowRect.right - Number.parseFloat(rowStyle.paddingRight || "0") - Number.parseFloat(rowStyle.borderRightWidth || "0");
        const expectedLeft = lead && visible(lead) ? lead.getBoundingClientRect().right : contentLeft;
        const expectedRight = trailing && visible(trailing) ? trailing.getBoundingClientRect().left : contentRight;
        const rowGap = Number.parseFloat(rowStyle.columnGap || rowStyle.gap || "0");
        const targetGap = Number.parseFloat(getComputedStyle(target.parentElement ?? row).columnGap || "0");
        const allowedHorizontalGap = Math.max(rowGap, targetGap, 0) + 1;
        const incomplete = targetRect.left - expectedLeft > allowedHorizontalGap
          || expectedRight - targetRect.right > allowedHorizontalGap
          || targetRect.top - rowRect.top > 8
          || rowRect.bottom - targetRect.bottom > 8;
        return incomplete ? [{
          row: row.className,
          target: target.className,
          text: target.textContent?.trim().slice(0, 80) ?? "",
          startGap: Math.round(targetRect.left - expectedLeft),
          endGap: Math.round(expectedRight - targetRect.right),
          topGap: Math.round(targetRect.top - rowRect.top),
          bottomGap: Math.round(rowRect.bottom - targetRect.bottom),
          allowedHorizontalGap,
        }] : [];
      });
      return {
        horizontalOverflow,
        cutRowActions,
        hiddenTableWidth,
        language: document.documentElement.lang,
        theme: document.documentElement.dataset.theme,
        unlabelledFields: [...document.querySelectorAll("input, select, textarea")]
          .filter((element) => visible(element) && !(element.labels?.length || element.getAttribute("aria-label") || element.getAttribute("aria-labelledby"))).length,
        unnamedButtons: [...document.querySelectorAll("button")]
          .filter((element) => visible(element) && !(element.textContent?.trim() || element.getAttribute("aria-label") || element.getAttribute("aria-labelledby"))).length,
        visibleNativeFileInputs: [...document.querySelectorAll('input[type="file"]')].filter((element) => {
          const style = getComputedStyle(element);
          const rect = element.getBoundingClientRect();
          return style.display !== "none"
            && style.visibility !== "hidden"
            && style.opacity !== "0"
            && style.clipPath !== "inset(50%)"
            && rect.width > 4
            && rect.height > 4;
        }).length,
        stackedButtonContent: [...document.querySelectorAll(".ui-button__label")]
          .filter((label) => visible(label) && label.querySelector("svg"))
          .filter((label) => {
            const style = getComputedStyle(label);
            const labelRect = label.getBoundingClientRect();
            const iconRect = label.querySelector("svg").getBoundingClientRect();
            return style.flexDirection !== "row"
              || style.flexWrap !== "nowrap"
              || Math.abs((labelRect.top + labelRect.height / 2) - (iconRect.top + iconRect.height / 2)) > 2;
          }).map((label) => label.textContent?.trim()),
        undersizedTargets: [...document.querySelectorAll("button")]
          .filter((element) => {
            if (!visible(element)) return false;
            const rect = element.getBoundingClientRect();
            return rect.width < 24 || rect.height < 24;
          }).map((element) => element.getAttribute("aria-label") || element.textContent?.trim()),
        decorativeHeaderIcons: [...document.querySelectorAll(".page-heading-icon")].filter(visible).length,
        sharedPageHeader: activeRoute === "/templates"
          ? document.querySelectorAll(".ui-page-header").length === 1
          : null,
        inconsistentPanelHeaders: panelHeaders.filter((header) => {
          const heading = header.querySelector("h2, h3");
          return heading && Math.abs(Number.parseFloat(getComputedStyle(heading).fontSize) - 16) > 0.1;
        }).length,
        legacyPanelHeaders: [...document.querySelectorAll(".content-panel-header, .executions-table-header, .roles-panel-header, .users-panel-header, .logs-panel-header, .vault-panel-header, .device-credentials-panel-header, .dashboard-module-header, .panel-header")]
          .filter((header) => visible(header) && !header.classList.contains("ui-panel-header")).length,
        executionSummaryGridAligned,
        unstyledSearchFields: [...document.querySelectorAll('input[type="search"]')]
          .filter((element) => visible(element) && !element.classList.contains("ui-input")).length,
        legacyEmptyStates: [...document.querySelectorAll(".empty-state, .panel-empty-state, .execution-empty-state, .users-empty-state, .roles-empty-state, .vault-empty-state, .logs-empty-state")]
          .filter(visible).length,
        misalignedFillEmptyStates,
        incompleteCompositeTargets,
        reducedMotionSafe: !matchMedia("(prefers-reduced-motion: reduce)").matches || document.getAnimations().every((animation) => Number(animation.effect?.getTiming().duration ?? 0) <= 1),
        modalContractViolations,
        overflowingDialogs,
        dialogGeometry: dialogElements
          .filter(visible)
          .map((element) => ({ className: element.className, clientWidth: element.clientWidth, scrollWidth: element.scrollWidth })),
        dialogOverflowSources: dialogElements
          .filter(visible)
          .flatMap((dialog) => [...dialog.querySelectorAll("*")]
            .filter((element) => visible(element) && element.scrollWidth > element.clientWidth + 2)
            .map((element) => ({
              tag: element.tagName,
              className: typeof element.className === "string" ? element.className : "",
              clientWidth: element.clientWidth,
              scrollWidth: element.scrollWidth,
            })))
          .slice(0, 8),
        overflowSources: horizontalOverflow || overflowingDialogs ? [...document.querySelectorAll("body *")]
          .filter((element) => {
            if (!visible(element)) return false;
            if (element.classList.contains("sr-only")) return false;
            const rect = element.getBoundingClientRect();
            return rect.right > document.documentElement.clientWidth + 1 || element.scrollWidth > element.clientWidth + 2;
          })
          .sort((left, right) => {
            const leftRect = left.getBoundingClientRect();
            const rightRect = right.getBoundingClientRect();
            const leftOverflow = Math.max(leftRect.right - document.documentElement.clientWidth, left.scrollWidth - left.clientWidth);
            const rightOverflow = Math.max(rightRect.right - document.documentElement.clientWidth, right.scrollWidth - right.clientWidth);
            return rightOverflow - leftOverflow;
          })
          .slice(0, 24)
          .map((element) => ({
            tag: element.tagName,
            className: typeof element.className === "string" ? element.className : "",
            text: element.textContent?.trim().slice(0, 80) ?? "",
            clientWidth: element.clientWidth,
            scrollWidth: element.scrollWidth,
            rect: Math.round(element.getBoundingClientRect().width),
          })) : [],
      };
    }, testCase.route);

    const rootUploadAvailable = testCase.route === "/automations/catalog/robots" && testCase.readOnlyDomain !== "Robots"
      ? await page.getByRole("button", { name: "Importar pacote" }).isEnabled()
      : null;
    const schedulePolicyWorks = testCase.scheduleData
      ? await page.getByText("Ignora atraso > 10 min").isVisible()
        && await page.getByText(/Ignorada em/).isVisible()
      : null;

    let mobileNavigation = null;
    if (testCase.authenticated && !testCase.studio && !testCase.interaction && testCase.width <= 1024) {
      await page.getByRole("button", { name: /^(?:Abrir navegação|Open navigation)$/ }).click();
      await page.waitForTimeout(260);
      mobileNavigation = await page.locator("#primary-navigation").evaluate((element) => element.classList.contains("sidebar--open") && Math.abs(element.getBoundingClientRect().left) < 1);
      await page.keyboard.press("Escape");
      await page.waitForTimeout(260);
    }
    // Casca: menu que encolhe, busca por Ctrl+K e menu da pessoa.
    if (testCase.interaction === "shell-rail") {
      const trail = await page.getByRole("navigation", { name: "Caminho da página" }).innerText();
      if (!trail.includes("Ferramentas")) throw new Error(`caminho sem a página: ${trail}`);
      await page.getByRole("button", { name: "Recolher menu" }).click();
      await page.reload();
      await page.getByRole("button", { name: "Expandir menu" }).waitFor();
      await page.waitForTimeout(260);
      const width = await page.locator("#primary-navigation").evaluate((element) => element.getBoundingClientRect().width);
      if (width > 80) throw new Error(`menu não encolheu: ${width}`);
      const unnamed = await page.locator("#primary-navigation .nav-item").evaluateAll((items) => items.filter((item) => !item.textContent?.trim() || !item.getAttribute("title")).length);
      if (unnamed) throw new Error(`${unnamed} itens sem nome no menu encolhido`);
    }
    if (testCase.interaction === "user-sign-in") {
      await page.getByText("Código por e-mail · ana@empresa.example").waitFor();
      await page.getByRole("button", { name: "Forma de acesso" }).click();
      await page.getByRole("heading", { name: "Forma de acesso" }).waitFor();
      const email = page.locator("#edit-user-sign-in-email");
      if (await email.inputValue() !== "ana@empresa.example") throw new Error("O painel não trouxe o e-mail atual.");
      await email.fill("");
      await page.getByRole("button", { name: "Salvar forma de acesso" }).click();
      await page.getByText("Informe o e-mail que vai receber o código.").waitFor();
      await email.fill("ana@empresa.example");
      const sent = page.waitForRequest((request) => request.method() === "PATCH" && request.url().endsWith("/auth/users/12/sign-in"));
      await page.getByRole("button", { name: "Salvar forma de acesso" }).click();
      const body = (await sent).postDataJSON();
      if (body.email !== "ana@empresa.example" || body.second_factor !== "email") throw new Error("A forma de acesso foi enviada errada.");
      await page.getByText("Forma de acesso de Ana Operação atualizada.").waitFor();
      await page.getByRole("button", { name: "Forma de acesso" }).click();
      await page.getByRole("heading", { name: "Forma de acesso" }).scrollIntoViewIfNeeded();
    }
    if (testCase.interaction === "initial-password-shown" || testCase.interaction === "initial-password-failed") {
      const failed = testCase.interaction === "initial-password-failed";
      if (await page.locator("#new-user-password").count()) throw new Error("A criação não deveria pedir senha.");
      await page.locator("#new-user-username").fill("bia.fiscal");
      await page.locator("#new-user-name").fill("Bia Fiscal");
      await page.getByText(/Sem e-mail, a senha inicial aparece na tela/).waitFor();
      if (failed) await page.locator("#new-user-email").fill("bia@empresa.example");
      const sent = page.waitForRequest((request) => request.method() === "POST" && request.url().endsWith("/auth/users"));
      await page.getByRole("button", { name: "Criar usuário" }).click();
      if ("password" in (await sent).postDataJSON()) throw new Error("A tela não deveria enviar senha.");
      const dialog = page.getByRole("dialog");
      if (failed) {
        await dialog.getByText("O e-mail não saiu").waitFor();
        await dialog.getByRole("button", { name: "Mostrar na tela" }).waitFor();
        await dialog.getByRole("button", { name: "Enviar por e-mail" }).waitFor();
      } else {
        await dialog.getByRole("heading", { name: "Copie a senha inicial agora" }).waitFor();
        if (await page.locator("#initial-password-value").inputValue() !== "Kp7m-Rt4x-Wz9a-Hq3n") throw new Error("A senha inicial não apareceu.");
        await page.keyboard.press("Escape");
        if (!await dialog.isVisible()) throw new Error("Escape não deveria fechar a senha que aparece uma vez só.");
      }
    }
    if (testCase.interaction === "initial-password-resend") {
      await page.getByText("Aguardando primeiro acesso").waitFor();
      const resend = page.getByRole("button", { name: "Reenviar senha inicial" });
      await resend.click();
      const sent = page.waitForRequest((request) => request.url().endsWith("/auth/users/12/initial-password"));
      await page.getByRole("button", { name: "Enviar por e-mail" }).click();
      if ((await sent).postDataJSON().delivery !== "email") throw new Error("O reenvio pediu a entrega errada.");
      await page.getByText("Senha inicial de Ana Operação enviada para a***@empresa.example. Ela vale por 15 minutos.").waitFor();
      await resend.click();
      await page.getByRole("button", { name: "Mostrar na tela" }).click();
      await page.locator("#initial-password-value").waitFor();
      await page.getByRole("button", { name: "Já copiei, fechar" }).click();
      if (await page.getByText("Kp7m-Rt4x-Wz9a-Hq3n").count() || await page.locator("#initial-password-value").count()) throw new Error("A senha continuou na tela.");
      await resend.scrollIntoViewIfNeeded();
    }
    if (testCase.interaction === "initial-password-expired") {
      const expired = page.getByText("Senha inicial vencida");
      await expired.waitFor();
      await expired.scrollIntoViewIfNeeded();
      await page.getByRole("button", { name: "Reenviar senha inicial" }).click();
      await page.getByRole("dialog").getByRole("button", { name: "Enviar por e-mail" }).waitFor();
    }
    if (testCase.interaction === "user-email-not-ready") {
      await page.getByText(/configure e teste o envio em Administração/).first().waitFor();
      await page.getByRole("combobox", { name: "Segundo passo do login" }).click();
      const option = page.getByRole("option", { name: "Código por e-mail" });
      await option.waitFor();
      if (await option.getAttribute("aria-disabled") !== "true" && await option.isEnabled()) throw new Error("Sem envio pronto, a opção por e-mail deveria estar bloqueada.");
      await page.keyboard.press("Escape");
    }
    if (testCase.interaction === "email-settings-test") {
      await page.getByText("3 pessoas entram com código por e-mail.", { exact: false }).waitFor();
      await page.locator("#email-test-to").fill("pessoa@empresa.example");
      await page.getByRole("button", { name: "Enviar teste" }).click();
      await page.getByText("E-mail de teste enviado.").first().waitFor();
      // Com mudança sem salvar, o teste provaria a configuração antiga.
      await page.locator("#email-from-name").fill("Outro nome");
      if (await page.getByRole("button", { name: "Enviar teste" }).isEnabled()) throw new Error("O teste deveria esperar o salvamento.");
    }
    if (testCase.interaction === "email-settings-new") {
      await page.getByText("Envio não configurado", { exact: true }).waitFor();
      const choose = async (label, name) => {
        await page.getByRole("combobox", { name: label }).click();
        await page.getByRole("option", { name }).click();
      };
      await choose("Provedor", "Gmail");
      if (await page.locator("#email-host").inputValue() !== "smtp.gmail.com") throw new Error("O modelo Gmail não preencheu o servidor.");
      await page.locator("#email-from-address").fill("robo@empresa.example");
      await page.locator("#email-username").fill("robo@empresa.example");
      await page.locator("#email-secret").fill("valor-de-teste");
      const sent = page.waitForRequest((request) => request.method() === "PUT" && request.url().endsWith("/settings/email"));
      await page.getByRole("button", { name: "Salvar configuração" }).click();
      const body = (await sent).postDataJSON();
      if (body.host !== "smtp.gmail.com" || body.port !== 587 || body.auth_mode !== "password" || body.secret !== "valor-de-teste" || "credentials" in body) throw new Error("A configuração foi enviada errada.");
      await page.getByText("Falta testar o envio", { exact: true }).waitFor();
      if (await page.locator("#email-secret").inputValue() !== "") throw new Error("A senha ficou na tela depois de salvar.");
    }
    if (testCase.interaction === "email-settings-variable") {
      const choose = async (label, name) => {
        await page.getByRole("combobox", { name: label, exact: true }).click();
        await page.getByRole("option", { name, exact: true }).click();
      };
      const warning = page.getByText("O valor desta variável aparece na tela de Variáveis.", { exact: false });
      await choose("De onde vem", "Variável global");
      await choose("Variável com o segredo", "SMTP_USUARIO");
      await warning.waitFor();
      await choose("Variável com o segredo", "SMTP_SENHA");
      if (await warning.count()) throw new Error("O aviso ficou para uma variável escondida.");
      await choose("Variável com o usuário", "SMTP_USUARIO");
      if (await page.locator("#email-username, #email-secret, #email-credential").count()) throw new Error("Sobrou campo de outra origem.");
      const sent = page.waitForRequest((request) => request.method() === "PUT" && request.url().endsWith("/settings/email"));
      await page.getByRole("button", { name: "Salvar configuração" }).click();
      const body = (await sent).postDataJSON();
      if (body.secret_source !== "variable" || body.secret_variable !== "SMTP_SENHA" || body.username_variable !== "SMTP_USUARIO"
        || body.username !== null || body.secret !== null || body.credential_id !== null) throw new Error("A variável foi enviada errada.");
      await page.getByText("Falta testar o envio", { exact: true }).waitFor();
      await page.locator("#email-variable-secret").scrollIntoViewIfNeeded();
    }
    if (testCase.interaction === "shell-search") {
      await page.keyboard.press("Control+k");
      const dialog = page.getByRole("dialog", { name: "Buscar páginas" });
      await dialog.waitFor();
      await page.keyboard.type("credenc");
      await dialog.getByRole("option", { name: /Credenciais/ }).waitFor();
      if (await dialog.getByRole("option").count() !== 1) throw new Error("a busca não filtrou");
      await page.keyboard.press("Enter");
      await page.waitForURL("**/vault");
      await page.keyboard.press("Control+k");
      await dialog.waitFor();
      await page.keyboard.type("visao");
      await dialog.getByRole("option", { name: /Visão geral/ }).waitFor();
      await page.keyboard.press("Enter");
      await page.waitForURL((url) => url.pathname === "/");
      await page.keyboard.press("Control+k");
      await dialog.waitFor();
      await page.waitForTimeout(260);
    }
    if (testCase.interaction === "locale-menu" || testCase.interaction === "locale-fails") {
      await page.getByText("Servidor de envio", { exact: true }).waitFor();
      // O que a pessoa digitou continua na tela depois da troca.
      await page.locator("#email-from-name").fill("Nome digitado");
      const fails = testCase.interaction === "locale-fails";
      if (fails) await page.route("**/auth/me/locale", (route) => route.fulfill({ status: 503, contentType: "application/json", headers: { "access-control-allow-origin": new URL(page.url()).origin, "access-control-allow-credentials": "true" }, body: "{}" }));
      const opener = page.getByRole("button", { name: "Abrir navegação" });
      if (await opener.isVisible()) await opener.click();
      await page.locator("#primary-navigation").getByRole("button", { name: /Menu de/ }).click();
      const portuguese = page.getByRole("menuitemradio", { name: "Português" });
      if (await portuguese.getAttribute("aria-checked") !== "true" || !await portuguese.evaluate((item) => item === document.activeElement)) throw new Error("O menu não marcou o idioma atual.");
      await page.keyboard.press("ArrowDown");
      const sent = page.waitForRequest((request) => request.method() === "PUT" && request.url().endsWith("/auth/me/locale"));
      await page.keyboard.press("Enter");
      if ((await sent).postDataJSON().locale !== "en") throw new Error("O idioma foi enviado errado.");
      if (fails) {
        await page.getByText("O idioma não foi trocado", { exact: true }).waitFor();
        await page.getByRole("heading", { name: "Configurações", level: 1 }).waitFor();
        consoleErrors.length = 0; // o 503 simulado
      } else {
        await page.getByText("Outgoing server", { exact: true }).waitFor();
        await page.locator("#primary-navigation").getByRole("link", { name: "Runs", exact: true }).waitFor({ state: "attached" });
      }
      if (await page.locator("#email-from-name").inputValue() !== "Nome digitado") throw new Error("A troca de idioma apagou o que foi digitado.");
      await page.waitForTimeout(300);
    }
    if (testCase.interaction === "locale-settings") {
      await page.getByRole("combobox", { name: "Idioma" }).click();
      await page.getByRole("option", { name: "English" }).click();
      const sent = page.waitForRequest((request) => request.method() === "PUT" && request.url().endsWith("/settings/locale"));
      await page.getByRole("button", { name: "Salvar idioma" }).click();
      if ((await sent).postDataJSON().default_locale !== "en") throw new Error("O idioma padrão foi enviado errado.");
      // Quem segue o padrão vê a mudança na hora.
      await page.getByRole("heading", { name: "Settings", level: 1 }).waitFor();
      await page.waitForTimeout(300);
    }
    if (testCase.interaction === "shell-user-menu") {
      await page.locator("#primary-navigation").getByRole("button", { name: /Menu de/ }).click();
      await page.getByRole("menuitem", { name: "Sair" }).waitFor();
      await page.waitForTimeout(200);
    }
    if (testCase.interaction === "template-create") {
      await page.getByRole("button", { name: "Novo template" }).click();
      await page.getByRole("dialog", { name: "Novo template" }).waitFor();
      await page.waitForTimeout(180);
    }

    if (testCase.switchLocale) {
      await page.evaluate(() => import("/src/i18n/index.ts").then((i18n) => i18n.setLocale("en")));
    }
    if ((testCase.endLocale ?? testCase.locale) === "en") {
      await page.waitForTimeout(150);
      const left = await page.evaluate(({ portuguese, patterns, english }) => {
        const known = new Set(portuguese), valid = new Set(english), found = new Set(), templates = patterns.map((pattern) => new RegExp(pattern, "u"));
        const check = (text) => { const clean = text?.trim(); if (clean && !valid.has(clean) && (known.has(clean) || templates.some((template) => template.test(clean)))) found.add(clean); };
        const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        while (texts.nextNode()) if (!texts.currentNode.parentElement.closest("script, style, .ui-toast, .studio-output")) check(texts.currentNode.data);
        for (const element of document.querySelectorAll("[aria-label], [title], [placeholder]")) for (const name of ["aria-label", "title", "placeholder"]) check(element.getAttribute(name));
        return [...found];
      }, { portuguese: PORTUGUESE_TEXTS, patterns: PORTUGUESE_PATTERNS, english: [...ENGLISH_TEXTS, ...WRITTEN_BY_PEOPLE] });
      if (await page.evaluate(() => document.documentElement.lang) !== "en") throw new Error("A página não se declarou em inglês.");
      if (await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error("A tela em inglês passou da largura.");
      if (left.length) throw new Error(`Sobrou português na tela em inglês: ${left.slice(0, 12).join(" | ")}`);
    }

    // Depois de sair, a página é a de login e não tem menu de produto.
    const expectedProduct = testCase.interaction === "dashboard-session" ? null : expectedProductForRoute(testCase.route);
    const activeProduct = expectedProduct
      ? await page.evaluate(() => document.querySelector("[data-product-context]")?.getAttribute("data-product-id") ?? null)
      : null;
    const productContextMatches = expectedProduct ? activeProduct === expectedProduct : null;
    // Só MCP:access: uma aba, sem tokens de outras pessoas, mesmo pedindo ?aba=tools.
    const baboonAccessOnlyWorks = testCase.baboonAccessOnly
      ? await page.getByRole("tab").count() === 1
        && await page.getByRole("tab", { name: /Meus tokens/ }).getAttribute("aria-selected") === "true"
        && await page.getByText("Tokens de todas as pessoas").count() === 0
      : null;
    const navigationPermissionWorks = testCase.limitedPermissions
      ? await page.locator("#primary-navigation .nav-item").evaluateAll((items, expected) => items.length === expected, testCase.expectedNavItems ?? 2)
      : null;
    if (testCase.name === "dashboard-1440-dark") {
      const padding = await page.locator(".table-container td").first().evaluate((cell) => parseFloat(getComputedStyle(cell).paddingLeft));
      if (padding < 12) throw new Error(`Tabela da Visão geral sem espaçamento: ${padding}px.`);
    }
    const longShellLabelsFit = testCase.longLabels
      ? await page.locator(".app-header").evaluate((header) => header.scrollWidth <= header.clientWidth)
      : null;

    await page.screenshot({ path: path.join(outputDir, `${testCase.name}.png`), fullPage: true });
    results.push({ ...testCase, ...metrics, rendered: true, expectedProduct, activeProduct, productContextMatches, navigationPermissionWorks, longShellLabelsFit, rootUploadAvailable, schedulePolicyWorks, mobileNavigation, scheduleRecoveryWorks, robotFolderCreateWorks, robotFolderHitAreaWorks, robotFolderHitAreaDetails, robotFolderHierarchyWorks, robotVersionsWorks, kanbanSpacingWorks, activityTimelineWorks, vaultAutomationWorks, vaultReadOnlyWorks, libraryFolderHierarchyWorks, capabilityReadOnlyWorks, filterNavigationWorks, executionDetailsWorks, executionQueueDetailsWorks, logsExplorerWorks, agentMaintenanceWorks, agentMaintenanceEditorWorks, agentHealthAttentionWorks, agentCreateErrorPersists, agentProvisioningWorks, agentDisplayEditorWorks, agentAiSettingsWorks, historyFilterWorks, baboonAccessOnlyWorks, variableHiddenWorks, consoleErrors, pageErrors, unavailableApiRequests });
    await context.close();
  }
} finally {
  await browser.close();
}

const failures = results.filter((result) => result.rendered === false || result.horizontalOverflow || result.cutRowActions || result.hiddenTableWidth > 0 || result.overflowingDialogs || result.modalContractViolations?.length || result.unlabelledFields || result.unnamedButtons || result.visibleNativeFileInputs || result.stackedButtonContent?.length || result.undersizedTargets?.length || result.decorativeHeaderIcons || result.sharedPageHeader === false || result.inconsistentPanelHeaders || result.legacyPanelHeaders || result.executionSummaryGridAligned === false || result.unstyledSearchFields || result.legacyEmptyStates || result.misalignedFillEmptyStates || result.incompleteCompositeTargets?.length || !result.reducedMotionSafe || result.language !== (result.locale ?? "pt-BR") || result.consoleErrors.length || result.pageErrors.length || result.mobileNavigation === false || result.productContextMatches === false || result.navigationPermissionWorks === false || result.longShellLabelsFit === false || result.rootUploadAvailable === false || result.schedulePolicyWorks === false || result.scheduleRecoveryWorks === false || result.robotFolderCreateWorks === false || result.robotFolderHitAreaWorks === false || result.robotFolderHierarchyWorks === false || result.robotVersionsWorks === false || result.kanbanSpacingWorks === false || result.activityTimelineWorks === false || result.vaultAutomationWorks === false || result.vaultReadOnlyWorks === false || result.libraryFolderHierarchyWorks === false || result.capabilityReadOnlyWorks === false || result.filterNavigationWorks === false || result.executionDetailsWorks === false || result.executionQueueDetailsWorks === false || result.logsExplorerWorks === false || result.agentMaintenanceWorks === false || result.agentMaintenanceEditorWorks === false || result.agentHealthAttentionWorks === false || result.agentCreateErrorPersists === false || result.agentProvisioningWorks === false || result.agentDisplayEditorWorks === false || result.agentAiSettingsWorks === false || result.historyFilterWorks === false || result.baboonAccessOnlyWorks === false || result.variableHiddenWorks === false);
const report = { results, failures: failures.length };
await writeFile(path.join(outputDir, "audit.json"), JSON.stringify(report, null, 2), "utf8");
console.log(JSON.stringify(report, null, 2));
if (failures.length) process.exitCode = 1;
