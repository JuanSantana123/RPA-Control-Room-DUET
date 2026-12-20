import {
    ChevronsDownUp,
    ChevronsUpDown,
} from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "./Button";
import SearchField from "./SearchField";
import "./folder-tree.css";
import { t } from "../../i18n/index.ts";

interface FolderTreeToolbarProps {
    searchLabel: string;
    searchPlaceholder: string;
    searchValue: string;
    clearLabel: string;
    summary?: ReactNode;
    onSearchChange: (value: string) => void;
    onExpandAll: () => void;
    onCollapseAll: () => void;
}

export function FolderTreeToolbar({
    searchLabel,
    searchPlaceholder,
    searchValue,
    clearLabel,
    summary,
    onSearchChange,
    onExpandAll,
    onCollapseAll,
}: FolderTreeToolbarProps) {
    return (
        <div className="folder-tree-toolbar">
            <SearchField
                label={searchLabel}
                placeholder={searchPlaceholder}
                value={searchValue}
                clearLabel={clearLabel}
                onValueChange={onSearchChange}
            />

            <div className="folder-tree-toolbar__footer">
                {summary && (
                    <div className="folder-tree-toolbar__summary">
                        {summary}
                    </div>
                )}
                <div
                    className="folder-tree-toolbar__actions"
                    aria-label={t("Controles da árvore")}
                >
                    <Button size="sm" variant="ghost" onClick={onExpandAll}>
                        <ChevronsUpDown size={15} aria-hidden="true" />
                        {t("Expandir")}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={onCollapseAll}>
                        <ChevronsDownUp size={15} aria-hidden="true" />
                        {t("Recolher")}
                    </Button>
                </div>
            </div>
        </div>
    );
}
