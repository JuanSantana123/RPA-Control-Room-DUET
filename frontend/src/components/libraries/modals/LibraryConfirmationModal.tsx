/**
 * MODAL - CONFIRMAÇÃO DE AÇÃO DESTRUTIVA
 * =======================================
 *
 * Componente visual reutilizável para:
 * - excluir pasta;
 * - desativar Library.
 *
 * A execução da ação permanece no componente/orquestrador.
 */

import {
    Trash2,
} from "lucide-react";

import type {
    LibraryConfirmationState,
} from "../types/libraries";
import { t } from "../../../i18n/index.ts";


interface LibraryConfirmationModalProps {
    confirmation:
        LibraryConfirmationState;

    busy: boolean;

    onCancel: () => void;

    onConfirm: () => void | Promise<void>;
}


function LibraryConfirmationModal({
    confirmation,
    busy,
    onCancel,
    onConfirm,
}: LibraryConfirmationModalProps) {
    if (!confirmation) {
        return null;
    }

    const deletingFolder =
        confirmation.kind ===
        "delete-folder";

    return (
        <div
            className="library-modal-backdrop library-confirm-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (
                    !busy &&
                    event.target ===
                        event.currentTarget
                ) {
                    onCancel();
                }
            }}
        >
            <div
                className="library-confirm-modal"
                role="dialog"
                aria-modal="true"
                aria-labelledby="library-confirm-title"
                onClick={(event) =>
                    event.stopPropagation()
                }
            >
                <div className="library-confirm-icon">
                    <Trash2
                        size={20}
                        strokeWidth={1.8}
                    />
                </div>

                <div className="library-confirm-content">
                    <div className="library-modal-eyebrow">
                        {t("CONFIRMAÇÃO")}
                    </div>

                    <h3 id="library-confirm-title">
                        {deletingFolder
                            ? t("Excluir pasta?")
                            : t("Desativar biblioteca?")}
                    </h3>

                    <p>
                        {deletingFolder
                            ? t("A pasta “{name}” só poderá ser excluída se estiver vazia.", { name: confirmation.folder.name })
                            : t("A biblioteca “{name}” deixará de aparecer para novos vínculos. O histórico publicado não será apagado.", { name: confirmation.library.name })}
                    </p>
                </div>

                <div className="library-confirm-actions">
                    <button
                        type="button"
                        className="library-button library-button-secondary"
                        disabled={busy}
                        onClick={onCancel}
                    >
                        {t("Cancelar")}
                    </button>

                    <button
                        type="button"
                        className="library-button library-button-danger"
                        disabled={busy}
                        onClick={() =>
                            void onConfirm()
                        }
                    >
                        {busy
                            ? t("Processando...")
                            : deletingFolder
                                ? t("Excluir pasta")
                                : t("Desativar biblioteca")}
                    </button>
                </div>
            </div>
        </div>
    );
}


export default LibraryConfirmationModal;
