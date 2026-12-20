// ============================================================
// SAVANNAZ CORE - ROBOT STUDIO
// ADD EXISTING LIBRARIES MODAL
// ============================================================
//
// Responsabilidade:
// - renderizar o catálogo de Libraries publicadas disponíveis
//   para associação ao AutomationProject;
// - apresentar seleção múltipla;
// - apresentar seleção explícita da versão;
// - informar quando a versão selecionada é anterior à versão
//   vigente em Produção.
//
// IMPORTANTE:
// Este componente preserva a interface e as condições atuais
// existentes no RobotStudio.tsx.
//
// Este componente NÃO deve:
// - buscar Libraries na API;
// - adicionar dependências;
// - decidir qual versão deve ser utilizada;
// - modificar o workspace;
// - implementar regras de versionamento.
//
// Toda operação é recebida por callbacks.
// ============================================================

import type {
    CSSProperties,
    MouseEvent,
} from "react";
import { createPortal } from "react-dom";

import {
    X,
} from "lucide-react";

import type {
    AvailableProjectLibrary,
} from "../../../types/robotStudio";

import { PanelSkeleton }
    from "../../ui/Skeletons";
import PremiumSelect from "../../ui/PremiumSelect";
import { useDialogFocus } from "../../../hooks/ui/useDialogFocus";
import { Button, IconButton } from "../../ui/Button";
import { t } from "../../../i18n/index.ts";


export interface AddExistingLibrariesModalStyles {
    modalBackdrop: CSSProperties;
    modalCardWide: CSSProperties;
    modalHeader: CSSProperties;
    modalEyebrow: CSSProperties;
    modalTitle: CSSProperties;
    modalSubtitle: CSSProperties;
    modalClose: CSSProperties;

    existingLibrariesBody: CSSProperties;
    libraryEmptyState: CSSProperties;
    existingLibrariesList: CSSProperties;
    existingLibraryRow: CSSProperties;
    existingLibraryMain: CSSProperties;
    libraryCheckbox: CSSProperties;
    existingLibraryInfo: CSSProperties;
    existingLibraryNameRow: CSSProperties;
    libraryAlreadyBadge: CSSProperties;
    existingLibraryDescription: CSSProperties;
    existingLibraryVersionArea: CSSProperties;
    libraryVersionSelect: CSSProperties;
    productionVersionInfo: CSSProperties;
    oldVersionWarning: CSSProperties;

    modalError: CSSProperties;
    modalFooter: CSSProperties;
    librarySelectionCount: CSSProperties;
    modalSecondaryButton: CSSProperties;
    modalPrimaryButton: CSSProperties;
}


interface AddExistingLibrariesModalProps {
    open: boolean;

    availableLibraries: AvailableProjectLibrary[];

    selectedExistingLibraries: Set<number>;

    selectedExistingVersions:
        Record<number, number>;

    loadingAvailableLibraries: boolean;
    addingExistingLibraries: boolean;

    existingLibraryError: string;

    styles: AddExistingLibrariesModalStyles;

    onClose: () => void;

    onToggleLibrary: (
        libraryId: number
    ) => void;

    onSelectVersion: (
        libraryId: number,
        versionId: number
    ) => void;

    onAddLibraries: () => void;
}


function AddExistingLibrariesModal({
    open,
    availableLibraries,
    selectedExistingLibraries,
    selectedExistingVersions,
    loadingAvailableLibraries,
    addingExistingLibraries,
    existingLibraryError,
    styles,
    onClose,
    onToggleLibrary,
    onSelectVersion,
    onAddLibraries,
}: AddExistingLibrariesModalProps) {
    const dialogRef = useDialogFocus<HTMLDivElement>({
        open,
        onClose,
        closeOnEscape: !addingExistingLibraries,
    });

    if (!open) {
        return null;
    }


    const handleBackdropMouseDown = (
        event: MouseEvent<HTMLDivElement>
    ) => {

        if (
            event.target ===
                event.currentTarget &&
            !addingExistingLibraries
        ) {
            onClose();
        }
    };


    return createPortal(
        <div
            className="ui-modal-backdrop"
            style={styles.modalBackdrop}
            onMouseDown={handleBackdropMouseDown}
        >
            <div
                ref={dialogRef}
                className="ui-modal-surface"
                style={styles.modalCardWide}
                role="dialog"
                aria-modal="true"
                aria-labelledby="studio-add-library-title"
                tabIndex={-1}
            >

                {/* =============================================
                    CABEÇALHO
                ============================================= */}

                <div className="ui-modal-header" style={styles.modalHeader}>

                    <div>
                        <div style={styles.modalEyebrow}>
                            {t("PUBLISHED LIBRARIES")}
                        </div>

                        <h2 id="studio-add-library-title" style={styles.modalTitle}>
                            {t("Adicionar bibliotecas")}
                        </h2>

                        <p style={styles.modalSubtitle}>
                            {t("Selecione uma ou várias bibliotecas. A versão vigente em Produção é utilizada por padrão.")}
                        </p>
                    </div>


                    <IconButton
                        label={t("Fechar")}
                        icon={<X size={16} aria-hidden="true" />}
                        onClick={() =>
                            !addingExistingLibraries &&
                            onClose()
                        }
                        style={styles.modalClose}
                        disabled={addingExistingLibraries}
                    />

                </div>


                {/* =============================================
                    CONTEÚDO
                ============================================= */}

                <div style={styles.existingLibrariesBody}>

                    {loadingAvailableLibraries ? (
                        <PanelSkeleton lines={4} />

                    ) : availableLibraries.length === 0 ? (

                        <div style={styles.libraryEmptyState}>
                            {t("Nenhuma biblioteca publicada está disponível.")}
                        </div>

                    ) : (

                        <div style={styles.existingLibrariesList}>

                            {availableLibraries.map(
                                (item) => {

                                    const library =
                                        item.library;

                                    const selected =
                                        selectedExistingLibraries.has(
                                            library.id
                                        );

                                    const selectedVersionId =
                                        selectedExistingVersions[
                                            library.id
                                        ];

                                    const selectedVersion =
                                        item.versions.find(
                                            (version) =>
                                                version.id ===
                                                selectedVersionId
                                        );

                                    const usingOldVersion =
                                        selected &&
                                        selectedVersionId !==
                                            item.production_version.id;


                                    return (
                                        <div
                                            key={library.id}
                                            style={{
                                                ...styles.existingLibraryRow,

                                                borderColor:
                                                    selected
                                                        ? "var(--studio-accent)"
                                                        : "var(--studio-border)",

                                                background:
                                                    selected
                                                        ? "var(--studio-accent-soft)"
                                                        : "var(--studio-canvas)",

                                                opacity:
                                                    item.already_added
                                                        ? 0.58
                                                        : 1,
                                            }}
                                        >

                                            <div
                                                style={
                                                    styles.existingLibraryMain
                                                }
                                            >

                                                <input
                                                    type="checkbox"
                                                    checked={
                                                        selected ||
                                                        item.already_added
                                                    }
                                                    disabled={
                                                        item.already_added ||
                                                        addingExistingLibraries
                                                    }
                                                    onChange={() =>
                                                        onToggleLibrary(
                                                            library.id
                                                        )
                                                    }
                                                    style={
                                                        styles.libraryCheckbox
                                                    }
                                                />


                                                <div
                                                    style={
                                                        styles.existingLibraryInfo
                                                    }
                                                >

                                                    <div
                                                        style={
                                                            styles.existingLibraryNameRow
                                                        }
                                                    >
                                                        <strong>
                                                            {library.name}
                                                        </strong>

                                                        <code>
                                                            {library.import_name}
                                                        </code>

                                                        {item.already_added && (
                                                            <span
                                                                style={
                                                                    styles.libraryAlreadyBadge
                                                                }
                                                            >
                                                                {t("JÁ NO PROJETO")}
                                                            </span>
                                                        )}
                                                    </div>


                                                    {library.description && (
                                                        <span
                                                            style={
                                                                styles.existingLibraryDescription
                                                            }
                                                        >
                                                            {library.description}
                                                        </span>
                                                    )}

                                                </div>
                                            </div>


                                            <div
                                                style={
                                                    styles.existingLibraryVersionArea
                                                }
                                            >
                                                <label>
                                                    {t("Versão")}
                                                </label>

                                                <PremiumSelect
                                                    value={
                                                        selectedVersionId || ""
                                                    }
                                                    disabled={
                                                        !selected ||
                                                        item.already_added ||
                                                        addingExistingLibraries
                                                    }
                                                    onChange={(event) =>
                                                        onSelectVersion(
                                                            library.id,
                                                            Number(
                                                                event.target.value
                                                            )
                                                        )
                                                    }
                                                    style={
                                                        styles.libraryVersionSelect
                                                    }
                                                >
                                                    {item.versions.map(
                                                        (version) => (
                                                            <option
                                                                key={version.id}
                                                                value={version.id}
                                                            >
                                                                {version.version}
                                                                {version.is_production
                                                                    ? ` ${t("• PRODUÇÃO")}`
                                                                    : " • anterior"}
                                                            </option>
                                                        )
                                                    )}
                                                </PremiumSelect>
                                            </div>


                                            {selected &&
                                                !usingOldVersion && (

                                                <div
                                                    style={
                                                        styles.productionVersionInfo
                                                    }
                                                >
                                                    {t("Produção atual:")}{" "}

                                                    <strong>
                                                        {
                                                            item.production_version
                                                                .version
                                                        }
                                                    </strong>
                                                </div>
                                            )}


                                            {usingOldVersion && (

                                                <div
                                                    style={
                                                        styles.oldVersionWarning
                                                    }
                                                >
                                                    <strong>
                                                        {t("Atenção:")}
                                                    </strong>{" "}{t("você selecionou uma versão anterior.")}

                                                    <span>
                                                        {t("Produção atual: {version} · Selecionada: {version2}", { version: item.production_version
                                                                .version, version2: selectedVersion?.version })}
                                                    </span>
                                                </div>
                                            )}

                                        </div>
                                    );
                                }
                            )}

                        </div>
                    )}


                    {existingLibraryError && (
                        <div style={styles.modalError}>
                            {existingLibraryError}
                        </div>
                    )}

                </div>


                {/* =============================================
                    RODAPÉ
                ============================================= */}

                <div className="ui-modal-footer" style={styles.modalFooter}>

                    <div style={styles.librarySelectionCount}>
                        {selectedExistingLibraries.size === 1 ? t("{size} selecionada", { size: selectedExistingLibraries.size }) : t("{size} selecionadas", { size: selectedExistingLibraries.size })}
                    </div>


                    <Button
                        variant="secondary"
                        onClick={onClose}
                        disabled={addingExistingLibraries}
                        style={styles.modalSecondaryButton}
                    >
                        {t("Cancelar")}
                    </Button>


                    <Button
                        variant="primary"
                        busy={addingExistingLibraries}
                        loadingLabel={t("Adicionando bibliotecas")}
                        onClick={onAddLibraries}
                        disabled={
                            selectedExistingLibraries.size === 0
                        }
                        style={{
                            ...styles.modalPrimaryButton,

                            opacity:
                                addingExistingLibraries ||
                                selectedExistingLibraries.size === 0
                                    ? 0.55
                                    : 1,
                        }}
                    >
                        {addingExistingLibraries
                            ? t("Adicionando...")
                            : selectedExistingLibraries.size === 1
                                ? t("Adicionar biblioteca")
                                : t("Adicionar {size} bibliotecas", { size: selectedExistingLibraries.size })}
                    </Button>

                </div>

            </div>
        </div>,
        document.body,
    );
}


export default AddExistingLibrariesModal;
