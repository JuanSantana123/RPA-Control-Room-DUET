/**
 * CABEÇALHO DO CATÁLOGO DE BIBLIOTECAS
 * =====================================
 *
 * Responsável somente por:
 * - título do módulo;
 * - ações principais;
 * - feedback de erro/sucesso.
 *
 * Não possui chamadas HTTP nem estado de negócio.
 */

import {
    Archive,
    BookOpen,
    FolderPlus,
    LibraryBig,
    Plus,
    RefreshCw,
    Upload,
    X,
} from "lucide-react";

import type {
    LibraryCatalogView,
} from "../types/libraries";
import AccessModeBadge from "../../ui/AccessModeBadge";
import { Button, IconButton } from "../../ui/Button";
import { t } from "../../../i18n/index.ts";

interface LibraryCatalogHeaderProps {
    readOnly: boolean;
    loading: boolean;

    error: string;

    success: string;

    catalogView:
        LibraryCatalogView;

    onCatalogViewChange:
        (
            view: LibraryCatalogView
        ) => void;

    onRefresh: () => void | Promise<void>;

    onCreateFolder: () => void;

    onImportLibrary: () => void;

    onCreateLibrary: () => void;

    onClearError: () => void;

    onClearSuccess: () => void;
}

function LibraryCatalogHeader({
    readOnly,
    loading,
    error,
    success,

    catalogView,
    onCatalogViewChange,

    onRefresh,
    onCreateFolder,
    onImportLibrary,
    onCreateLibrary,
    onClearError,
    onClearSuccess,
}: LibraryCatalogHeaderProps) {
    return (
        <>
            <div className="libraries-catalog-header">
                <div className="libraries-catalog-title-group">
                    <div className="libraries-catalog-title-icon">
                        <BookOpen
                            size={20}
                            strokeWidth={1.8}
                        />
                    </div>

                    <div>
                        <div className="libraries-catalog-eyebrow">
                            {t("REUSABLE COMPONENTS")}
                        </div>

                        <h2>{t("Bibliotecas")}</h2>

                        <p>
                            {t("Organize componentes reutilizáveis em pastas e controle exatamente quais versões estão publicadas.")}
                        </p>
                    </div>
                </div>

                <div className="libraries-catalog-header-actions">
                    {readOnly && <AccessModeBadge />}
                    <Button
                        size="sm"
                        variant={catalogView === "active" ? "primary" : "secondary"}
                        aria-pressed={catalogView === "active"}
                        onClick={(event) => {
                            event.stopPropagation();

                            onCatalogViewChange(
                                "active"
                            );
                        }}
                    >
                        <LibraryBig
                            size={15}
                            strokeWidth={1.9}
                        />

                        {t("Ativas")}
                    </Button>

                    <Button
                        size="sm"
                        variant={catalogView === "archived" ? "primary" : "secondary"}
                        aria-pressed={catalogView === "archived"}
                        onClick={(event) => {
                            event.stopPropagation();

                            onCatalogViewChange(
                                "archived"
                            );
                        }}
                    >
                        <Archive
                            size={15}
                            strokeWidth={1.9}
                        />

                        {t("Arquivadas")}
                    </Button>

                    <IconButton
                        size="sm"
                        variant="secondary"
                        label={t("Atualizar catálogo")}
                        tooltip={t("Atualizar catálogo")}
                        busy={loading}
                        icon={<RefreshCw size={15} strokeWidth={1.9} />}
                        onClick={(event) => {
                            event.stopPropagation();
                            void onRefresh();
                        }}
                    />

                    {catalogView === "active" && !readOnly && (
                        <>
                            <Button
                                size="sm"
                                variant="secondary"
                                onClick={(event) => {
                                    event.stopPropagation();
                                    onCreateFolder();
                                }}
                            >
                                <FolderPlus
                                    size={15}
                                    strokeWidth={1.9}
                                />
                                {t("Nova pasta")}
                            </Button>

                            <Button
                                size="sm"
                                variant="secondary"
                                onClick={(event) => {
                                    event.stopPropagation();
                                    onImportLibrary();
                                }}
                            >
                                <Upload
                                    size={15}
                                    strokeWidth={1.9}
                                />
                                {t("Importar biblioteca")}
                            </Button>

                            <Button
                                size="sm"
                                variant="primary"
                                onClick={(event) => {
                                    event.stopPropagation();
                                    onCreateLibrary();
                                }}
                            >
                                <Plus
                                    size={15}
                                    strokeWidth={2}
                                />
                                {t("Nova biblioteca")}
                            </Button>
                        </>
                    )}
                </div>
            </div>

            {(error || success) && (
                <div className="libraries-catalog-message-area">
                    {error && (
                        <div className="library-inline-alert library-inline-alert-error">
                            <span>{error}</span>

                            <IconButton
                                size="sm"
                                variant="ghost"
                                onClick={onClearError}
                                label={t("Fechar mensagem de erro")}
                                icon={<X size={15} />}
                            />
                        </div>
                    )}

                    {success && (
                        <div className="library-inline-alert library-inline-alert-success">
                            <span>{success}</span>

                            <IconButton
                                size="sm"
                                variant="ghost"
                                onClick={onClearSuccess}
                                label={t("Fechar mensagem de sucesso")}
                                icon={<X size={15} />}
                            />
                        </div>
                    )}
                </div>
            )}
        </>
    );
}


export default LibraryCatalogHeader;
