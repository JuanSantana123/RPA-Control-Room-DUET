import { useEffect, useMemo, useState } from "react";
import {
    BookOpen,
    Check,
    ChevronDown,
    ChevronRight,
    Folder,
    X,
} from "lucide-react";
import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import { createPortal } from "react-dom";
import { Button, IconButton } from "../ui/Button";
import SearchField from "../ui/SearchField";
import { t } from "../../i18n/index.ts";
import { useLocale } from "../../i18n/useLocale.ts";

// ============================================================
// TIPO - PASTA UTILIZADA PELO SELETOR
// ============================================================

// Este tipo é propositalmente simples e independente do backend.
// O componente pai transforma a árvore de Bibliotecas neste formato.
export interface LibraryFolderOption {
    id: number;
    name: string;
    parent_id: number | null;
    children: LibraryFolderOption[];
}

// ============================================================
// PROPRIEDADES DO SELETOR
// ============================================================

interface LibraryFolderPickerProps {
    open: boolean;
    title: string;
    description?: string;
    folders: LibraryFolderOption[];
    selectedFolderId: number | null;
    disabledFolderIds?: Set<number>;
    confirmLabel?: string;
    busy?: boolean;
    onChange: (folderId: number | null) => void;
    onCancel: () => void;
    onConfirm: () => void;
}

// ============================================================
// FUNÇÕES AUXILIARES
// ============================================================

// Filtra a árvore sem perder os ancestrais do resultado.
// Dessa forma, uma pasta profunda continua aparecendo no contexto certo.
function filtrarPastas(
    folders: LibraryFolderOption[],
    searchValue: string
): LibraryFolderOption[] {
    const termo = searchValue.trim().toLocaleLowerCase("pt-BR");

    if (!termo) {
        return folders;
    }

    const resultado: LibraryFolderOption[] = [];

    for (const folder of folders) {
        const children = filtrarPastas(folder.children, searchValue);
        const combina = folder.name
            .toLocaleLowerCase("pt-BR")
            .includes(termo);

        if (combina || children.length > 0) {
            resultado.push({
                ...folder,
                // Quando a própria pasta combina com a busca, mantém a
                // subárvore completa. Caso contrário, mostra só matches.
                children: combina ? folder.children : children,
            });
        }
    }

    return resultado;
}

// Localiza o caminho visual de uma pasta.
// Exemplo: Bibliotecas / Corporativo / Financeiro.
function encontrarCaminho(
    folders: LibraryFolderOption[],
    folderId: number,
    caminhoAtual: string[] = []
): string[] | null {
    for (const folder of folders) {
        const caminho = [...caminhoAtual, folder.name];

        if (folder.id === folderId) {
            return caminho;
        }

        const encontrado = encontrarCaminho(
            folder.children,
            folderId,
            caminho
        );

        if (encontrado) {
            return encontrado;
        }
    }

    return null;
}

// Retorna os IDs das pastas de primeiro nível.
// Eles são abertos automaticamente quando o seletor aparece.
function obterIdsRaiz(
    folders: LibraryFolderOption[]
): Set<number> {
    return new Set(folders.map((folder) => folder.id));
}

// ============================================================
// COMPONENTE
// ============================================================

function LibraryFolderPicker({
    open,
    title,
    description,
    folders,
    selectedFolderId,
    disabledFolderIds = new Set<number>(),
    confirmLabel = t("Selecionar"),
    busy = false,
    onChange,
    onCancel,
    onConfirm,
}: LibraryFolderPickerProps) {
    const locale = useLocale();
    const dialogRef = useDialogFocus<HTMLDivElement>({
        open,
        onClose: onCancel,
        closeOnEscape: !busy,
    });
    // Texto de busca local do seletor.
    const [search, setSearch] = useState("");

    // Guarda quais pastas estão abertas somente dentro deste modal.
    const [expandedFolders, setExpandedFolders] =
        useState<Set<number>>(new Set());

    // Sempre que o modal abrir, limpa a busca e abre as pastas raiz.
    useEffect(() => {
        if (!open) {
            return;
        }

        const resetPicker = window.setTimeout(() => {
            setSearch("");
            setExpandedFolders(obterIdsRaiz(folders));
        }, 0);

        return () => window.clearTimeout(resetPicker);
    }, [open, folders]);

    const visibleFolders = useMemo(
        () => filtrarPastas(folders, search),
        [folders, search]
    );

    const selectedPath = useMemo(() => {
        if (selectedFolderId === null) {
            return [t("Bibliotecas")];
        }

        return [
            t("Bibliotecas"),
            ...(encontrarCaminho(folders, selectedFolderId) || []),
        ];
    // Os textos saem no idioma atual.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [folders, selectedFolderId, locale]);

    if (!open) {
        return null;
    }

    const alternarPasta = (
        folderId: number
    ) => {
        setExpandedFolders((atual) => {
            const novo = new Set(atual);

            if (novo.has(folderId)) {
                novo.delete(folderId);
            } else {
                novo.add(folderId);
            }

            return novo;
        });
    };

    const renderFolder = (
        folder: LibraryFolderOption,
        level: number = 0
    ): React.ReactNode => {
        const hasChildren = folder.children.length > 0;
        const forceExpanded = Boolean(search.trim());
        const expanded = forceExpanded || expandedFolders.has(folder.id);
        const disabled = disabledFolderIds.has(folder.id);
        const selected = selectedFolderId === folder.id;

        return (
            <div
                key={folder.id}
                className="library-picker-node"
            >
                <div
                    className={`library-picker-row ${
                        selected
                            ? "library-picker-row-selected"
                            : ""
                    } ${
                        disabled
                            ? "library-picker-row-disabled"
                            : ""
                    }`}
                    style={{
                        paddingLeft: `${12 + level * 22}px`,
                    }}
                >
                    {hasChildren ? (
                        <button
                            type="button"
                            className="library-picker-expand"
                            disabled={busy}
                            onClick={() => alternarPasta(folder.id)}
                            aria-label={
                                expanded
                                    ? t("Recolher {name}", { name: folder.name })
                                    : t("Expandir {name}", { name: folder.name })
                            }
                        >
                            {expanded ? (
                                <ChevronDown size={15} />
                            ) : (
                                <ChevronRight size={15} />
                            )}
                        </button>
                    ) : (
                        <span className="library-picker-expand-placeholder" />
                    )}

                    <button
                        type="button"
                        className="library-picker-select"
                        disabled={disabled || busy}
                        onClick={() => onChange(folder.id)}
                    >
                        <Folder
                            size={16}
                            strokeWidth={1.8}
                        />

                        <span>{folder.name}</span>

                        {disabled && (
                            <small>{t("destino inválido")}</small>
                        )}

                        {selected && !disabled && (
                            <Check
                                className="library-picker-check"
                                size={15}
                                strokeWidth={2}
                            />
                        )}
                    </button>
                </div>

                {expanded && hasChildren && (
                    <div className="library-picker-children">
                        {folder.children.map((child) =>
                            renderFolder(child, level + 1)
                        )}
                    </div>
                )}
            </div>
        );
    };

    return createPortal(
        <div className="libraries-module library-modal-portal">
            <div
                className="library-picker-backdrop ui-modal-backdrop"
                role="presentation"
                onMouseDown={(event) => {
                    if (
                        !busy &&
                        event.target === event.currentTarget
                    ) {
                        onCancel();
                    }
                }}
            >
            <div
                ref={dialogRef}
                className="library-picker-modal ui-modal-surface"
                role="dialog"
                aria-modal="true"
                aria-labelledby="library-folder-picker-title"
                tabIndex={-1}
            >
                <div className="library-picker-header ui-modal-header">
                    <div>
                        <div className="library-picker-eyebrow">
                            {t("ORGANIZAÇÃO")}
                        </div>

                        <h3 id="library-folder-picker-title">
                            {title}
                        </h3>

                        {description && (
                            <p>{description}</p>
                        )}
                    </div>

                    <IconButton
                        label={t("Fechar seletor de pasta")}
                        icon={<X size={18} aria-hidden="true" />}
                        className="library-picker-close"
                        disabled={busy}
                        onClick={onCancel}
                    />
                </div>

                <div className="library-picker-body">
                    <div className="library-picker-current-path">
                        <span>{t("Destino selecionado")}</span>
                        <strong>
                            {selectedPath.join(" / ")}
                        </strong>
                    </div>

                    <SearchField
                        label={t("Buscar pasta")}
                        containerClassName="library-picker-search-field"
                        value={search}
                        placeholder={t("Buscar pasta por nome")}
                        disabled={busy}
                        clearLabel={t("Limpar busca de pasta")}
                        onValueChange={setSearch}
                    />

                    <div className="library-picker-tree">
                        <div
                            className={`library-picker-row library-picker-root-row ${
                                selectedFolderId === null
                                    ? "library-picker-row-selected"
                                    : ""
                            }`}
                        >
                            <span className="library-picker-expand-placeholder" />

                            <button
                                type="button"
                                className="library-picker-select"
                                disabled={busy}
                                onClick={() => onChange(null)}
                            >
                                <BookOpen
                                    size={16}
                                    strokeWidth={1.8}
                                />

                                <span>{t("Bibliotecas")}</span>
                                <small>{t("Raiz")}</small>

                                {selectedFolderId === null && (
                                    <Check
                                        className="library-picker-check"
                                        size={15}
                                        strokeWidth={2}
                                    />
                                )}
                            </button>
                        </div>

                        {visibleFolders.length === 0 ? (
                            <div className="library-picker-empty">
                                {t("Nenhuma pasta encontrada.")}
                            </div>
                        ) : (
                            visibleFolders.map((folder) =>
                                renderFolder(folder)
                            )
                        )}
                    </div>
                </div>

                <div className="library-picker-footer ui-modal-footer">
                    <Button
                        variant="secondary"
                        disabled={busy}
                        onClick={onCancel}
                    >
                        {t("Cancelar")}
                    </Button>

                    <Button
                        variant="primary"
                        busy={busy}
                        loadingLabel={t("Salvando seleção")}
                        onClick={onConfirm}
                    >
                        {confirmLabel}
                    </Button>
                </div>
            </div>
        </div>
        </div>,
        document.body,
    );
}

export default LibraryFolderPicker;
