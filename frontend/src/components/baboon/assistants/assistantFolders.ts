// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - PASTAS (FUNÇÕES PURAS)
// ============================================================
//
// Caminho de uma pasta, opções de destino em ordem de árvore e
// as pastas de um caminho por nome (usado na conversa, que só
// recebe os nomes das pastas, nunca os ids).
// ============================================================

import type { FolderDestinationOption } from "../../ui/FolderEditorDialog";
import type { FolderItem } from "../../../types/baboonAssistants";
import { t } from "../../../i18n/index.ts";

const collator = new Intl.Collator("pt-BR", { numeric: true, sensitivity: "base" });

export function folderPath(folders: readonly FolderItem[], folderId: number | null): string[] {
    const byId = new Map(folders.map((folder) => [folder.id, folder]));
    const path: string[] = [];
    const visited = new Set<number>();
    let current = folderId === null ? undefined : byId.get(folderId);
    while (current && !visited.has(current.id)) {
        visited.add(current.id);
        path.unshift(current.name);
        current = current.parent_id === null ? undefined : byId.get(current.parent_id);
    }
    return path;
}

/** Pastas em ordem de árvore (irmãs em ordem alfabética), com profundidade e caminho. */
export function folderOptions(folders: readonly FolderItem[], excludeSubtreeOf: number | null = null): FolderDestinationOption[] {
    const children = new Map<number | null, FolderItem[]>();
    const ids = new Set(folders.map((folder) => folder.id));
    for (const folder of folders) {
        const parent = folder.parent_id !== null && ids.has(folder.parent_id) ? folder.parent_id : null;
        children.set(parent, [...(children.get(parent) ?? []), folder]);
    }
    for (const list of children.values()) list.sort((a, b) => collator.compare(a.name, b.name));

    const options: FolderDestinationOption[] = [];
    const visit = (parent: number | null, depth: number, path: string[], seen: Set<number>) => {
        for (const folder of children.get(parent) ?? []) {
            if (seen.has(folder.id) || folder.id === excludeSubtreeOf) continue;
            const next = [...path, folder.name];
            options.push({ id: folder.id, name: folder.name, depth, path: next });
            visit(folder.id, depth + 1, next, new Set(seen).add(folder.id));
        }
    };
    visit(null, 0, [], new Set());
    return options;
}

export function formatFolderPath(path: readonly string[]): string {
    return path.length ? path.join(" / ") : t("Sem pasta");
}
