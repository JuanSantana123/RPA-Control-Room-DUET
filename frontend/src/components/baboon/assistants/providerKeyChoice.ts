// Origem da chave de API (ou senha) nos diálogos de provedor e de
// banco de vetores: digitada ou de um campo de uma credencial do Cofre.

import type { ProviderItem, VaultCredentialOption } from "../../../types/baboonAssistants";

export interface KeyChoice {
    source: "typed" | "credential";
    typed: string;
    credentialId: number | null;
    fieldName: string;
}

// O que os diálogos sabem da chave já salva (nunca o valor).
export type KeyOwner = Pick<ProviderItem, "has_api_key" | "vault_credential_id" | "vault_credential_name" | "vault_field_name">;

export function initialKeyChoice(current: KeyOwner | null): KeyChoice {
    return {
        source: current?.vault_field_name ? "credential" : "typed",
        typed: "",
        credentialId: current?.vault_credential_id ?? null,
        fieldName: current?.vault_field_name ?? "",
    };
}

// Com a lista carregada, o campo precisa existir na credencial.
export function keyChoiceIncomplete(choice: KeyChoice, credentials: VaultCredentialOption[] | null): boolean {
    if (choice.source === "typed") return false;
    if (choice.credentialId === null || !choice.fieldName) return true;
    if (!credentials) return false;
    const credential = credentials.find((item) => item.id === choice.credentialId);
    return !credential?.fields.includes(choice.fieldName);
}
