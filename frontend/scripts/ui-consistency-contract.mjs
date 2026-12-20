import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";

const root = path.resolve("src");
const failures = [];

function walk(directory) {
  return readdirSync(directory).flatMap((entry) => {
    const target = path.join(directory, entry);
    return statSync(target).isDirectory() ? walk(target) : [target];
  });
}

const tsxFiles = walk(root).filter((file) => file.endsWith(".tsx"));
for (const file of tsxFiles) {
  const source = readFileSync(file, "utf8");
  for (const match of source.matchAll(/<input\b[\s\S]*?type\s*=\s*["']file["'][\s\S]*?\/>/g)) {
    const tag = match[0];
    const isPrimitive = file.endsWith(`${path.sep}ui${path.sep}FilePicker.tsx`);
    const isHidden = /\shidden(?:\s|=|\/>)/.test(tag)
      || /className\s*=\s*["'][^"']*sr-only/.test(tag)
      || /style\s*=\s*\{\{[\s\S]*?display\s*:\s*["']none["']/.test(tag);
    if (!isPrimitive && !isHidden) {
      failures.push(`${path.relative(root, file)} exposes browser-native file input chrome`);
    }
  }
}

const filePickerPath = path.join(root, "components", "ui", "FilePicker.tsx");
if (!existsSync(filePickerPath)) failures.push("shared FilePicker primitive is missing");

const buttonPath = path.join(root, "components", "ui", "Button.tsx");
const buttonSource = readFileSync(buttonPath, "utf8");
if (!buttonSource.includes('className="ui-button__label"')) {
  failures.push("Button does not isolate its label for ellipsis and row alignment");
}

const controlsSource = readFileSync(path.join(root, "styles", "controls.css"), "utf8");
if (!/\.ui-button__content\s*\{[^}]*flex-flow:\s*row nowrap/s.test(controlsSource)) {
  failures.push("Button content does not lock a horizontal non-wrapping flow");
}
if (!/\.ui-button__label\s*\{[^}]*text-overflow:\s*ellipsis/s.test(controlsSource)) {
  failures.push("Button label does not define overflow-safe ellipsis");
}

const templatesCss = readFileSync(path.join(root, "styles", "templates.css"), "utf8");
if (/templates-file-field input\[type=["']?file/i.test(templatesCss)) {
  failures.push("Templates still styles native file input chrome locally");
}
if (/#60a5fa|rgba\(37,\s*99,\s*235/i.test(templatesCss)) {
  failures.push("Templates still contains legacy blue focus literals");
}

const agentsCss = readFileSync(path.join(root, "styles", "agents.css"), "utf8");
if (!/\.agent-display-editor\s*\{[^}]*padding:\s*(?:1[4-9]|2\d)px/s.test(agentsCss)) {
  failures.push("Agent display editor does not preserve internal padding");
}

const libraryHeaderSource = readFileSync(
  path.join(root, "components", "libraries", "catalog", "LibraryCatalogHeader.tsx"),
  "utf8",
);
if (!libraryHeaderSource.includes('from "../../ui/Button"')) {
  failures.push("Library catalog toolbar does not consume the shared Button primitives");
}
if (/className=(?:\{`|["'])library-(?:button|toolbar-button)/.test(libraryHeaderSource)) {
  failures.push("Library catalog toolbar still exposes legacy local button templates");
}

const agentCreatePanelSource = readFileSync(
  path.join(root, "components", "agents", "AgentCreatePanel.tsx"),
  "utf8",
);
for (const forbidden of ["PremiumSelect", "TextField", "Porta de comunicação", "Ambiente de execução"]) {
  if (agentCreatePanelSource.includes(forbidden)) {
    failures.push(`Agent creation still asks the operator for ${forbidden}`);
  }
}
const agentsHookSource = readFileSync(
  path.join(root, "hooks", "agents", "useAgentsData.ts"),
  "utf8",
);
const agentProvisioningSource = readFileSync(
  path.join(root, "utils", "agentProvisioning.ts"),
  "utf8",
);
if (!/client\.post\(\s*["']\/agents["']\s*,\s*\{\s*\}\s*\)/s.test(agentProvisioningSource)
  || !agentsHookSource.includes("startAgentProvisioning")) {
  failures.push("Agent creation does not submit the zero-configuration payload");
}
const agentsPageSource = readFileSync(path.join(root, "pages", "Agents.tsx"), "utf8");
if (!agentsPageSource.includes("canCreateAgents && canBootstrapAgents && <AgentCreatePanel")) {
  failures.push("Agent provisioning panel is not guarded by create and bootstrap permissions");
}
if (!agentsPageSource.includes("provisioningEnabled: canCreateAgents && canBootstrapAgents")) {
  failures.push("Agent provisioning polling runs without create and bootstrap permissions");
}
const provisioningDialogSource = readFileSync(
  path.join(root, "components", "agents", "AgentProvisioningDialog.tsx"),
  "utf8",
);
for (const requirement of ["useDialogFocus", 'role="dialog"', 'aria-modal="true"', 'aria-live="polite"']) {
  if (!provisioningDialogSource.includes(requirement)) {
    failures.push(`Agent provisioning dialog is missing ${requirement}`);
  }
}

// Menu: o que é de robô fica em Automação; os registros são do Lion inteiro.
const navigationSource = readFileSync(path.join(root, "components", "navigation", "navigationModel.ts"), "utf8");
const menuPages = (group) => {
  const block = navigationSource.match(new RegExp(`\\{ id: "${group}"[\\s\\S]*?\\n  \\]\\}`))?.[0] ?? "";
  return [...block.matchAll(/^ {4}\{ to: "([^"]+)"/gm)].map((match) => match[1]).join(" ");
};
for (const [group, expected] of [
  ["automacao", "/automations /templates /schedules /devices /executions /history"],
  ["administracao", "/variables /vault /roles /users /settings /logs"],
  ["monitoramento", ""],
]) {
  if (menuPages(group) !== expected) failures.push(`menu group ${group} has "${menuPages(group)}" instead of "${expected}"`);
}

if (failures.length) {
  console.error(failures.map((failure) => `- ${failure}`).join("\n"));
  process.exitCode = 1;
} else {
  console.log(`UI consistency contract passed across ${tsxFiles.length} TSX files.`);
}
