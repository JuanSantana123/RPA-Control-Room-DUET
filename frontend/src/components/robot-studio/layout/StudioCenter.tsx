import Editor from "@monaco-editor/react";
import { FileCode2, Terminal, X } from "lucide-react";

// ============================================================
// TERMINAL INTEGRADO
// ============================================================
//
// O componente encapsula xterm + WebSocket.
// RobotStudio apenas decide qual projeto está aberto e se o
// usuário possui Checkout para utilizar o terminal.
// ============================================================


import RobotStudioTerminal from
    "../RobotStudioTerminal";
import { fileIcon, languageFromFilename } from "./robotStudioFiles";
import { styles } from "./robotStudioStyles";
import type {
    CheckoutController,
    LibraryCheckoutController,
    WorkspaceController,
} from "./robotStudioControllers";
import { t } from "../../../i18n/index.ts";

type StudioCenterProps =
    Pick<
        CheckoutController,
        | "canWriteWorkspace"
        | "showOutput"
        | "setShowOutput"
        | "outputLines"
    >
    & Pick<
        WorkspaceController,
        | "openTabs"
        | "activeFileId"
        | "setActiveFileId"
        | "activeFile"
        | "dirtyFiles"
        | "closeTab"
        | "handleEditorChange"
    >
    & {
        projectId: string | undefined;
        libraryCheckout: LibraryCheckoutController;
        canWriteActiveFile: boolean;
        activeReadOnlyMessage: string;
    };

function StudioCenter({
    projectId,
    openTabs,
    activeFileId,
    setActiveFileId,
    activeFile,
    dirtyFiles,
    closeTab,
    handleEditorChange,
    canWriteWorkspace,
    showOutput,
    setShowOutput,
    outputLines,
    libraryCheckout,
    canWriteActiveFile,
    activeReadOnlyMessage,
}: StudioCenterProps) {

    return (
        <>
            {/* =============================================
                ÁREA CENTRAL
            ============================================= */}
            <main className="robot-studio__center" style={styles.center}>
                {/* =========================================
                    ABAS
                ========================================= */}
                <div style={styles.tabs}>
                    {openTabs.map((tab) => {
                        const active = tab.id === activeFileId;

                        return (
                            <div
                                key={tab.id}
                                style={{
                                    ...styles.tab,
                                    background: active
                                        ? "var(--studio-surface)"
                                        : "var(--studio-surface-hover)",
                                    borderTop: active
                                        ? "1px solid var(--studio-accent)"
                                        : "1px solid transparent",
                                }}
                            >
                                <button
                                    type="button"
                                    onClick={() => setActiveFileId(tab.id)}
                                    style={styles.tabMain}
                                >
                                    {fileIcon(tab.name, 14)}
                                    <span>{tab.name}</span>

                                    {dirtyFiles.has(tab.id) && (
                                        <span style={styles.dirtyDot}>
                                            ●
                                        </span>
                                    )}
                                </button>

                                <button
                                    type="button"
                                    onClick={() => closeTab(tab.id)}
                                    style={styles.tabClose}
                                    title={t("Fechar")}
                                    aria-label={t("Fechar {name}", { name: tab.name })}
                                >
                                    <X size={13} />
                                </button>
                            </div>
                        );
                    })}
                </div>

                {/* =========================================
                    MONACO EDITOR
                ========================================= */}
                <div style={styles.editorArea}>
                    {activeFile && activeFile.type === "file" ? (
                        <Editor
                            height="100%"
                            theme="vs-dark"
                            language={languageFromFilename(activeFile.name)}
                            value={activeFile.content || ""}
                            onChange={handleEditorChange}
                            onMount={(editor) => {
                                editor.getDomNode()
                                    ?.querySelector(".ime-text-area")
                                    ?.setAttribute("aria-hidden", "true");
                            }}
                            options={{
                                ariaLabel: t("Editor de código"),
                                // O código somente pode ser alterado
                                // com Development:edit + Checkout próprio.
                                readOnly: !canWriteActiveFile,

                                readOnlyMessage: {
                                    value: activeReadOnlyMessage,
                                },
                                fontSize: 14,
                                fontFamily:
                                    "Consolas, 'Courier New', monospace",
                                minimap: {
                                    enabled: true,
                                },
                                automaticLayout: true,
                                scrollBeyondLastLine: false,
                                wordWrap: "off",
                                tabSize: 4,
                                insertSpaces: true,
                                renderWhitespace: "selection",
                                smoothScrolling: true,
                                padding: {
                                    top: 12,
                                },
                            }}
                        />
                    ) : (
                        <div style={styles.editorEmpty}>
                            <FileCode2 size={34} strokeWidth={1.3} />
                            <h3>{t("Nenhum arquivo aberto")}</h3>
                            <p>
                                {t("Selecione um arquivo no Explorer para começar a desenvolver.")}
                            </p>
                        </div>
                    )}
                </div>

                {/* =========================================
                    OUTPUT
                ========================================= */}
                {showOutput ? (
                    <section style={styles.output}>
                        <div style={styles.outputHeader}>
                            <div style={styles.outputTitle}>
                                <Terminal size={15} />
                                {t("OUTPUT")}
                            </div>

                            <button
                                type="button"
                                onClick={() => setShowOutput(false)}
                                style={styles.smallIconButton}
                                title={t("Fechar output")}
                                aria-label={t("Fechar output")}
                            >
                                <X size={14} />
                            </button>
                        </div>

                        <div className="studio-output" style={styles.outputBody}>
                            {outputLines.map((line, index) => (
                                <div key={`${index}-${line}`}>
                                    {line}
                                </div>
                            ))}
                        </div>
                    </section>
                ) : (
                    <button
                        type="button"
                        onClick={() => setShowOutput(true)}
                        style={styles.outputCollapsed}
                    >
                        <Terminal size={14} />
                        {t("OUTPUT")}
                    </button>
                )}


                {/* =========================================
                    TERMINAL
                =========================================

                    O terminal pertence ao projeto atualmente
                    aberto no Studio.

                    canWriteWorkspace já representa a regra:

                        Development:edit
                                +
                        Checkout do próprio usuário

                    O backend repete essas validações antes de
                    iniciar o cmd.exe, portanto esta condição
                    frontend é apenas a camada visual.
                ========================================= */}

                {projectId && (
                    <RobotStudioTerminal
                        projectId={Number(projectId)}
                        enabled={
                            canWriteWorkspace &&
                            libraryCheckout.allLibrariesOwnedForTerminal
                        }
                        disabledMessage={
                            !canWriteWorkspace
                                ? t("Faça Checkout do projeto para utilizar o terminal.")
                                : !libraryCheckout.overviewLoaded
                                    ? t("Consultando Checkout das bibliotecas...")
                                    : t("Faça Checkout de todas as bibliotecas do projeto para utilizar o terminal.")
                        }
                    />
                )}

            </main>
        </>
    );
}

export default StudioCenter;
