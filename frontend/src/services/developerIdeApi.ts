// ============================================================
// SAVANNAZ LION - EXTERNAL IDE API
// ============================================================
//
// Responsabilidade:
// - solicitar código de abertura ao Control Room;
// - disparar o protocolo local savannaz://;
// - não conhecer regras de Checkout/Workspace.
// ============================================================

import api from "./api";
import { t } from "../i18n/index.ts";


export interface DeveloperIdeLaunchResponse {
    status: string;

    project: {
        id: number;
        name: string;
    };

    launch_code: string;
    launch_expires_at: string;

    // Impressão digital do certificado HTTPS do Lion; ausente sem HTTPS.
    control_room_tls_sha256?: string | null;
}


export async function createDeveloperIdeLaunch(
    projectId: number
): Promise<DeveloperIdeLaunchResponse> {

    const response =
        await api.post<DeveloperIdeLaunchResponse>(
            `/development/external-ide/projects/${projectId}/launch`
        );

    return response.data;
}


export function openDeveloperIdeProtocol(
    launch: DeveloperIdeLaunchResponse
): void {

    const server =
        String(
            api.defaults.baseURL || ""
        ).replace(
            /\/+$/,
            ""
        );

    if (!server) {
        throw new Error(
            t("A URL do Control Room não está configurada.")
        );
    }

    const params =
        new URLSearchParams({
            server,
            project_id:
                String(
                    launch.project.id
                ),
            project_name:
                launch.project.name,
            code:
                launch.launch_code,
        });

    // O Developer Bridge confia somente no certificado deste Lion.
    if (launch.control_room_tls_sha256) {
        params.set(
            "tls_sha256",
            launch.control_room_tls_sha256
        );
    }

    // O protocolo é registrado localmente pelo
    // SAVANNAZ Developer Tools.
    window.location.href =
        `savannaz://open?${params.toString()}`;
}
