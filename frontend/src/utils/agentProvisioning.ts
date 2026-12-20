import type { AgentProvisioningStage } from "../types/agents.ts";
import type { InstallerDownloadResponse } from "./installerDownload.ts";
import { t } from "../i18n/index.ts";

export const AGENT_PROVISIONING_STAGES = [
    "creating",
    "building",
    "downloaded",
    "waiting",
    "connected",
    "expired",
    "failed",
    "cancelled",
] as const satisfies readonly AgentProvisioningStage[];

export const PROVISIONING_POLL_INTERVAL_MS = 4_000;

interface ProvisioningHttpResponse<T = unknown> {
    data: T;
    headers: Record<string, unknown>;
}

export interface ProvisioningHttpClient {
    post: (
        url: string,
        data?: unknown,
        config?: Record<string, unknown>,
    ) => Promise<ProvisioningHttpResponse>;
}

interface DownloadProvisioningOptions {
    client: ProvisioningHttpClient;
    agentId: string;
    deliver: (response: InstallerDownloadResponse, fallbackName: string) => unknown;
}

export async function downloadProvisioningInstaller({
    client,
    agentId,
    deliver,
}: DownloadProvisioningOptions): Promise<void> {
    const response = await client.post(
        `/agents/${agentId}/download`,
        undefined,
        { responseType: "blob" },
    );
    deliver(
        response as InstallerDownloadResponse,
        `SAVANNAZ-Cheetah-${agentId}.exe`,
    );
}

interface StartProvisioningOptions {
    client: ProvisioningHttpClient;
    onStage: (stage: AgentProvisioningStage, agentId?: string) => void;
    deliver: (response: InstallerDownloadResponse, fallbackName: string) => unknown;
}

export class ProvisioningRejectedError extends Error {
    readonly code?: string;

    constructor(message: string, code?: string) {
        super(message);
        this.name = "ProvisioningRejectedError";
        this.code = code;
    }
}

export async function startAgentProvisioning({
    client,
    onStage,
    deliver,
}: StartProvisioningOptions): Promise<string> {
    onStage("creating");
    const response = await client.post("/agents", {});
    const payload = response.data as {
        status?: string;
        message?: string;
        error_code?: string;
        agent?: { agent_id?: string };
    };
    const agentId = String(payload.agent?.agent_id ?? "").trim();
    if (payload.status !== "success" || !agentId) {
        throw new ProvisioningRejectedError(
            payload.message?.trim() || t("Não foi possível criar a identidade do Device."),
            payload.error_code,
        );
    }

    onStage("building", agentId);
    await downloadProvisioningInstaller({ client, agentId, deliver });
    onStage("downloaded", agentId);
    onStage("waiting", agentId);
    return agentId;
}
