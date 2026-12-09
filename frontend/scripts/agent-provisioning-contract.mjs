import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

import {
    AGENT_PROVISIONING_STAGES,
    PROVISIONING_POLL_INTERVAL_MS,
    downloadProvisioningInstaller,
    startAgentProvisioning,
} from "../src/utils/agentProvisioning.ts";
import { deliverInstallerDownload } from "../src/utils/installerDownload.ts";

assert.deepEqual(AGENT_PROVISIONING_STAGES, [
    "creating",
    "building",
    "downloaded",
    "waiting",
    "connected",
    "expired",
    "failed",
    "cancelled",
]);
assert.equal(PROVISIONING_POLL_INTERVAL_MS, 4_000);

const rejectionMessage = "A chave de proteção do Control Room precisa ser configurada.";
await assert.rejects(
    startAgentProvisioning({
        client: {
            post: async () => ({
                data: { status: "error", error_code: "agent_token_key_unavailable", message: rejectionMessage },
                headers: {},
            }),
        },
        onStage: () => {},
        deliver: () => assert.fail("A rejected provisioning must not deliver an installer"),
    }),
    (error) => error.message === rejectionMessage
        && error.code === "agent_token_key_unavailable",
);

const agentsHookSource = fs.readFileSync(
    path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../src/hooks/agents/useAgentsData.ts"),
    "utf8",
);
assert.match(agentsHookSource, /\/agents\/\$\{agentId\}\/provisioning/);
assert.match(agentsHookSource, /provisioningDownloadsInFlight/);

const calls = [];
const stages = [];
const delivered = [];
const client = {
    async post(url, data, config) {
        calls.push({ url, data, config });
        if (url === "/agents") {
            return { data: { status: "success", agent: { agent_id: "AGENT-ONE" } }, headers: {} };
        }
        return {
            data: new Blob(["installer"], { type: "application/octet-stream" }),
            headers: {
                "content-type": "application/octet-stream",
                "content-disposition": "attachment; filename=SAVANNAZ-Cheetah-AGENT-ONE.exe",
            },
        };
    },
};

const agentId = await startAgentProvisioning({
    client,
    onStage: (stage) => stages.push(stage),
    deliver: (response, fallbackName) => delivered.push({ response, fallbackName }),
});

assert.equal(agentId, "AGENT-ONE");
assert.deepEqual(calls.map((call) => call.url), ["/agents", "/agents/AGENT-ONE/download"]);
assert.deepEqual(stages, ["creating", "building", "downloaded", "waiting"]);
assert.equal(delivered.length, 1);

calls.length = 0;
await downloadProvisioningInstaller({ client, agentId: "AGENT-ONE", deliver: () => {} });
assert.deepEqual(calls.map((call) => call.url), ["/agents/AGENT-ONE/download"]);

let clicked = 0;
let removed = 0;
let revoked = "";
const link = {
    href: "",
    download: "",
    click() { clicked += 1; },
    remove() { removed += 1; },
};
const result = deliverInstallerDownload(
    {
        data: new Blob(["installer"], { type: "application/octet-stream" }),
        headers: {
            "content-type": "application/octet-stream",
            "content-disposition": "attachment; filename*=UTF-8''SAVANNAZ-Cheetah-%C3%81rea.exe",
        },
    },
    "fallback.exe",
    {
        createObjectURL: () => "blob:test-installer",
        revokeObjectURL: (url) => { revoked = url; },
        createLink: () => link,
        appendLink: () => {},
    },
);

assert.equal(result.filename, "SAVANNAZ-Cheetah-Área.exe");
assert.equal(clicked, 1);
assert.equal(removed, 1);
assert.equal(revoked, "blob:test-installer");

const vite = await createServer({
    root: path.resolve(path.dirname(fileURLToPath(import.meta.url)), ".."),
    appType: "custom",
    server: { middlewareMode: true },
});

try {
    const { AgentProvisioningDialogContent } = await vite.ssrLoadModule(
        "/src/components/agents/AgentProvisioningDialog.tsx",
    );
    const { default: AgentProvisioningTray } = await vite.ssrLoadModule(
        "/src/components/agents/AgentProvisioningTray.tsx",
    );

    const dialog = renderToStaticMarkup(React.createElement(AgentProvisioningDialogContent, {
        state: { status: "waiting", agentId: "AGENT-ONE" },
        provisioning: {
            agent_id: "AGENT-ONE",
            name: "Dispositivo de homologação",
            environment: "development",
            status: "waiting",
            created_at: "2026-10-21T10:00:00Z",
            expires_at: "2026-10-21T10:30:00Z",
        },
        onClose: () => {},
        onRetry: () => {},
        onComplete: () => {},
    }));
    assert.match(dialog, /role="dialog"/);
    assert.match(dialog, /aria-modal="true"/);
    assert.match(dialog, /aria-labelledby="agent-provisioning-title"/);
    assert.match(dialog, /aria-live="polite"/);
    assert.match(dialog, /Continuar em segundo plano/);
    assert.match(dialog, /Baixar novamente/);
    assert.doesNotMatch(dialog, />Concluir</);

    const connectedDialog = renderToStaticMarkup(React.createElement(AgentProvisioningDialogContent, {
        state: { status: "connected", agentId: "AGENT-ONE" },
        onClose: () => {},
        onRetry: () => {},
        onComplete: () => {},
    }));
    assert.match(connectedDialog, /Cheetah conectado/);
    assert.match(connectedDialog, />Concluir</);

    const tray = renderToStaticMarkup(React.createElement(AgentProvisioningTray, {
        provisionings: [{
            agent_id: "AGENT-TWO",
            name: "Dispositivo pendente",
            environment: "development",
            status: "expired",
            created_at: null,
            expires_at: null,
        }],
        selectedId: null,
        onOpen: () => {},
        onRedownload: () => {},
        onCancel: () => {},
    }));
    assert.match(tray, /Provisionamentos pendentes/);
    assert.match(tray, /Vínculo expirado/);
    assert.match(tray, /Abrir acompanhamento/);
    assert.match(tray, /Baixar novamente/);
    assert.match(tray, /Cancelar/);
    assert.doesNotMatch(tray, /Host|Porta|Resolução/);
} finally {
    await vite.close();
}

console.log("agent provisioning contract: ok");
