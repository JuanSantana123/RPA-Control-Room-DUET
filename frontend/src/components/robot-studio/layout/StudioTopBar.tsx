import { useNavigate } from "react-router-dom";
import { ArrowLeft, Save } from "lucide-react";

import ProjectEntrypointControl from "../ProjectEntrypointControl";
import { styles } from "./robotStudioStyles";
import type {
    CheckoutController,
    EntrypointController,
    WorkspaceController,
} from "./robotStudioControllers";
import { t } from "../../../i18n/index.ts";

type StudioTopBarProps =
    Pick<
        CheckoutController,
        | "checkoutState"
        | "loadingCheckout"
        | "checkoutActionLoading"
        | "ownsCheckout"
        | "canWriteWorkspace"
        | "realizarCheckout"
        | "realizarForceReleaseCheckout"
    >
    & Pick<WorkspaceController, "activeFile" | "dirty" | "saveWorkspace">
    & {
        projectName: string;
        projectEntrypoint: EntrypointController;
        canCheckout: boolean;
        canForceCheckoutRelease: boolean;
        canWriteActiveFile: boolean;
        realizarCheckin: () => Promise<void>;
    };

function StudioTopBar({
    projectName,
    projectEntrypoint,
    canWriteWorkspace,
    loadingCheckout,
    ownsCheckout,
    checkoutState,
    canCheckout,
    realizarCheckout,
    checkoutActionLoading,
    realizarCheckin,
    dirty,
    canForceCheckoutRelease,
    realizarForceReleaseCheckout,
    saveWorkspace,
    canWriteActiveFile,
    activeFile,
}: StudioTopBarProps) {

    const navigate = useNavigate();

    return (
        <>
            {/* =================================================
                TOP BAR
            ================================================= */}
            <header className="robot-studio__topbar" style={styles.topbar}>
                <div className="robot-studio__topbar-left" style={styles.topbarLeft}>
                    <button
                        type="button"
                        onClick={() => navigate("/development")}
                        style={styles.iconButton}
                        title={t("Voltar para Robôs")}
                        aria-label={t("Voltar para Robôs")}
                    >
                        <ArrowLeft size={18} />
                    </button>

                    <div>
                        <div style={styles.eyebrow}>
                            {t("SAVANNAZ WEAVER STUDIO")}
                        </div>

                        <div style={styles.robotTitle}>
                            {projectName}
                        </div>
                    </div>
                </div>

                <div className="robot-studio__topbar-right" style={styles.topbarRight}>

                    <ProjectEntrypointControl
                        state={projectEntrypoint.state}
                        pythonFiles={projectEntrypoint.pythonFiles}
                        loading={projectEntrypoint.loading}
                        saving={projectEntrypoint.saving}
                        canWrite={canWriteWorkspace}
                        onChange={projectEntrypoint.changeEntrypoint}
                    />


                    {/* Mostra o estado atual do Checkout. */}
                    <span style={styles.checkoutState}>

                        {loadingCheckout
                            ? t("Verificando Checkout...")

                            : ownsCheckout
                                ? t("Checkout: você")

                                : checkoutState.checked_out
                                    ? t("Checkout: {user_name}", { user_name: checkoutState.checkout?.user_name ||
                                        "outro usuário" })

                                    : t("Somente leitura")}

                    </span>


                    {/* Se o projeto estiver livre, mostra Checkout. */}
                    {canCheckout &&
                        !loadingCheckout &&
                        !checkoutState.checked_out && (

                        <button
                            type="button"
                            onClick={realizarCheckout}
                            disabled={checkoutActionLoading}
                            style={{
                                ...styles.checkoutButton,
                                opacity:
                                    checkoutActionLoading
                                        ? 0.6
                                        : 1,
                                cursor:
                                    checkoutActionLoading
                                        ? "not-allowed"
                                        : "pointer",
                            }}
                        >
                            {checkoutActionLoading
                                ? t("Aguarde...")
                                : t("Checkout")}
                        </button>
                    )}


                    {/* Se EU possuir Checkout, mostra Checkin. */}
                    {canCheckout &&
                        !loadingCheckout &&
                        ownsCheckout && (

                        <button
                            type="button"
                            onClick={realizarCheckin}
                            disabled={
                                checkoutActionLoading ||
                                dirty
                            }
                            title={
                                dirty
                                    ? t("Salve as alterações antes do Checkin.")
                                    : t("Liberar Checkout")
                            }
                            style={{
                                ...styles.checkinButton,
                                opacity:
                                    checkoutActionLoading ||
                                    dirty
                                        ? 0.55
                                        : 1,
                                cursor:
                                    checkoutActionLoading ||
                                    dirty
                                        ? "not-allowed"
                                        : "pointer",
                            }}
                        >
                            {checkoutActionLoading
                                ? t("Aguarde...")
                                : t("Checkin")}
                        </button>
                    )}


                    {/* Force Release aparece somente para usuários autorizados. */}
                    {canForceCheckoutRelease &&
                        !loadingCheckout &&
                        checkoutState.checked_out &&
                        !ownsCheckout && (

                        <button
                            type="button"
                            onClick={realizarForceReleaseCheckout}
                            disabled={checkoutActionLoading}
                            style={{
                                ...styles.forceReleaseButton,
                                opacity:
                                    checkoutActionLoading
                                        ? 0.6
                                        : 1,
                                cursor:
                                    checkoutActionLoading
                                        ? "not-allowed"
                                        : "pointer",
                            }}
                            title={t("Forçar liberação do Checkout")}
                        >
                            {checkoutActionLoading
                                ? t("Aguarde...")
                                : t("Force Release")}
                        </button>
                    )}


                    {/* Estado dos arquivos. */}
                    <span
                        style={{
                            ...styles.saveState,
                            color:
                                dirty
                                    ? "var(--studio-warning)"
                                    : "var(--studio-text-muted)",
                        }}
                    >
                        {dirty
                            ? t("Alterações não salvas")
                            : t("Salvo")}
                    </span>


                    {/* Salvar só funciona com Checkout e alteração. */}
                    <button
                        type="button"
                        onClick={saveWorkspace}
                        disabled={
                            !canWriteActiveFile ||
                            !dirty ||
                            !activeFile
                        }
                        style={{
                            ...styles.primaryButton,
                            opacity:
                                !canWriteActiveFile ||
                                !dirty ||
                                !activeFile
                                    ? 0.5
                                    : 1,
                            cursor:
                                !canWriteActiveFile ||
                                !dirty ||
                                !activeFile
                                    ? "not-allowed"
                                    : "pointer",
                        }}
                    >
                        <Save
                            size={15}
                            strokeWidth={1.9}
                        />

                        {t("Salvar")}
                    </button>

                </div>
            </header>
        </>
    );
}

export default StudioTopBar;
