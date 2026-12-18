// ============================================================
// SAVANNAZ BABOON - AGENTES - ÍCONES
// ============================================================
//
// Lista fixa de ícones que o editor oferece. O servidor guarda só o
// nome (letras minúsculas, números e hífen); nome que esta lista não
// conhece mostra o ícone padrão, sem quebrar a tela.
// ============================================================

import { Bot } from "lucide-react";

import { AGENT_ICONS } from "./agentIconCatalog";

const BY_NAME = new Map(AGENT_ICONS.map((item) => [item.name, item]));

export function AgentIcon({ name, size = 20 }: { name: string | null | undefined; size?: number }) {
    const Icon = (name && BY_NAME.get(name)?.Icon) || Bot;
    return <Icon size={size} strokeWidth={1.8} aria-hidden="true" />;
}
