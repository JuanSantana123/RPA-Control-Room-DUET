// ============================================================
// SAVANNAZ BABOON - ENTRADA /baboon
// ============================================================
//
// Leva para a primeira área do Baboon liberada para o perfil:
// MCP ou Assistentes. Sem nenhuma, abre o MCP, que explica o
// acesso restrito.
// ============================================================

import { Navigate } from "react-router-dom";

import { AGENT_PERMISSIONS } from "../components/baboon/assistants/agentSections";
import { useAuth } from "../context/useAuth";

const MCP_PERMISSIONS = ["MCP:access", "MCP:manage", "MCP:audit"];

export default function BaboonHome() {
    const { can } = useAuth();
    const target = !MCP_PERMISSIONS.some((permission) => can(permission)) && AGENT_PERMISSIONS.some((permission) => can(permission))
        ? "/agentes"
        : "/baboon/mcp";
    return <Navigate replace to={target} />;
}
