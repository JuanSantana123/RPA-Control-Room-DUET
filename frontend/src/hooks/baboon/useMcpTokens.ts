// ============================================================
// SAVANNAZ BABOON - MCP - TOKENS
// ============================================================
//
// Estado de servidor dos tokens MCP:
// - meus tokens (MCP:access);
// - tokens de todas as pessoas (MCP:manage);
// - criar e revogar.
//
// O token completo devolvido na criação NÃO fica guardado aqui:
// ele vai direto para quem chamou, que o mostra uma única vez.
// ============================================================

import { useCallback } from "react";

import { baboonApi } from "../../services/baboonApi";
import type { McpTokenCreate, McpTokenCreated } from "../../types/baboon";
import { useMcpResource } from "./useMcpResource";
import { t } from "../../i18n/index.ts";

export function useMcpTokens({ canManage }: { canManage: boolean }) {
    const mine = useMcpResource(baboonApi.listMyTokens, {
        enabled: true,
        errorMessage: t("Não foi possível carregar seus tokens MCP."),
    });
    const all = useMcpResource(baboonApi.listAllTokens, {
        enabled: canManage,
        errorMessage: t("Não foi possível carregar os tokens de todas as pessoas."),
    });
    const reloadMine = mine.reload;
    const reloadAll = all.reload;

    const createToken = useCallback(async (payload: McpTokenCreate): Promise<McpTokenCreated> => {
        const created = await baboonApi.createToken(payload);
        await reloadMine();
        if (canManage) await reloadAll();
        return created;
    }, [canManage, reloadAll, reloadMine]);

    const revokeToken = useCallback(async (tokenId: number, asAdmin: boolean) => {
        if (asAdmin) {
            await baboonApi.revokeAnyToken(tokenId);
        } else {
            await baboonApi.revokeMyToken(tokenId);
        }
        await reloadMine();
        if (canManage) await reloadAll();
    }, [canManage, reloadAll, reloadMine]);

    return { mine, all, createToken, revokeToken };
}
