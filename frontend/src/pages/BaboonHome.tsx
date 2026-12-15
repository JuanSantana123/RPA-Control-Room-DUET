// ============================================================
// SAVANNAZ BABOON - ENTRADA /baboon
// ============================================================
//
// Leva para a primeira área do Baboon liberada para o perfil:
// MCP ou Assistentes. Sem nenhuma, abre o MCP, que explica o
// acesso restrito.
// ============================================================

import { Navigate } from "react-router-dom";

import { useAuth } from "../context/useAuth";

const MCP_PERMISSIONS = ["MCP:access", "MCP:manage", "MCP:audit"];
const ASSISTANT_PERMISSIONS = ["Assistants:use", "Assistants:create", "Assistants:manage", "Assistants:audit"];

export default function BaboonHome() {
    const { can } = useAuth();
    const target = !MCP_PERMISSIONS.some((permission) => can(permission)) && ASSISTANT_PERMISSIONS.some((permission) => can(permission))
        ? "/baboon/assistentes"
        : "/baboon/mcp";
    return <Navigate replace to={target} />;
}
