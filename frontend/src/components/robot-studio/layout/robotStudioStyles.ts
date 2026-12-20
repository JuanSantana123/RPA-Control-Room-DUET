import type { CSSProperties } from "react";

import type { LibraryActionsModalStyles } from "../libraries/LibraryActionsModal";
import type { AddExistingLibrariesModalStyles } from "../libraries/AddExistingLibrariesModal";
import type { CreateLibraryModalStyles } from "../libraries/CreateLibraryModal";

// ============================================================
// ESTILOS LOCAIS
// ============================================================
//
// Mantidos no próprio arquivo para que RobotStudio.tsx seja adicionado
// ao projeto sem exigir a criação imediata de outro CSS.
// Depois podemos mover tudo para RobotStudio.css.
// ============================================================

export type RobotStudioStyles = Record<string, CSSProperties>
    & LibraryActionsModalStyles
    & AddExistingLibrariesModalStyles
    & CreateLibraryModalStyles;

export const styles: RobotStudioStyles = {
    page: {
        width: "100%",
        height: "100vh",
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        background: "var(--studio-canvas)",
        color: "var(--studio-text)",
        overflow: "hidden",
        fontFamily:
            "Inter, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    },

    topbar: {
        height: 58,
        minHeight: 58,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "0 16px",
        background: "var(--studio-surface)",
        borderBottom: "1px solid var(--studio-surface-hover)",
        boxSizing: "border-box",
    },

    topbarLeft: {
        display: "flex",
        alignItems: "center",
        gap: 12,
        minWidth: 0,
    },

    topbarRight: {
        display: "flex",
        alignItems: "center",
        gap: 12,
    },

    eyebrow: {
        fontSize: 10,
        letterSpacing: "0.12em",
        color: "var(--studio-text-muted)",
        fontWeight: 700,
    },

    robotTitle: {
        marginTop: 2,
        fontSize: 15,
        fontWeight: 650,
        color: "var(--studio-text)",
        maxWidth: 500,
        overflow: "hidden",
        textOverflow: "ellipsis",
        whiteSpace: "nowrap",
    },

    // Estado atual do Checkout mostrado no topo.
    checkoutState: {
        height: 26,
        padding: "0 9px",
        border: "1px solid var(--studio-border)",
        borderRadius: 5,
        display: "inline-flex",
        alignItems: "center",
        color: "var(--studio-text-secondary)",
        background: "var(--studio-surface-raised)",
        fontSize: 11,
        fontWeight: 600,
        whiteSpace: "nowrap",
    },


    // Botão utilizado para adquirir o Checkout.
    checkoutButton: {
        height: 30,
        padding: "0 11px",
        border: "1px solid var(--studio-accent)",
        borderRadius: 5,
        background: "var(--studio-accent)",
        color: "var(--studio-text-on-accent)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 12,
        fontWeight: 600,
    },


    // Botão utilizado para liberar o Checkout.
    checkinButton: {
        height: 30,
        padding: "0 11px",
        border: "1px solid var(--studio-border-strong)",
        borderRadius: 5,
        background: "var(--studio-surface-hover)",
        color: "var(--studio-text)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 12,
        fontWeight: 600,
    },


    // Ação administrativa separada do Checkin normal.
    forceReleaseButton: {
        height: 30,
        padding: "0 11px",
        border: "1px solid color-mix(in srgb, var(--studio-danger) 45%, var(--studio-border))",
        borderRadius: 5,
        background: "var(--studio-danger-soft)",
        color: "var(--studio-danger)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 12,
        fontWeight: 600,
    },


    secondaryAccessButton: {
        height: 34,
        padding: "0 13px",
        border: "1px solid var(--studio-border-strong)",
        borderRadius: 6,
        background: "var(--studio-surface-hover)",
        color: "var(--studio-text)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: 13,
        fontWeight: 600,
        cursor: "pointer",
    },

    iconButton: {
        width: 34,
        height: 34,
        border: "1px solid var(--studio-border)",
        borderRadius: 6,
        background: "var(--studio-surface-raised)",
        color: "var(--studio-text)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
    },

    primaryButton: {
        height: 34,
        padding: "0 13px",
        border: "1px solid var(--studio-accent)",
        borderRadius: 6,
        background: "var(--studio-accent)",
        color: "var(--studio-text-on-accent)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        gap: 7,
        fontSize: 13,
        fontWeight: 600,
        cursor: "pointer",
    },

    saveState: {
        fontSize: 12,
        whiteSpace: "nowrap",
    },

    workspace: {
        flex: 1,
        minHeight: 0,
        display: "flex",
    },

    sidebar: {
        width: 340,
        minWidth: 300,
        maxWidth: 380,
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        background: "var(--studio-surface)",
        borderRight: "1px solid var(--studio-surface-hover)",
    },

    sidebarHeader: {
        height: 36,
        minHeight: 36,
        get padding() { return "0 9px 0 13px"; },
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        color: "var(--studio-text-secondary)",
        fontSize: 11,
        fontWeight: 700,
        letterSpacing: "0.08em",
    },

    sidebarActions: {
        display: "flex",
        alignItems: "center",
        gap: 2,
    },

    smallIconButton: {
        width: 26,
        height: 26,
        padding: 0,
        border: "none",
        borderRadius: 4,
        background: "transparent",
        color: "var(--studio-text-secondary)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
    },

    libraryCreateButton: {
        height: 24,
        padding: "0 7px",
        border: "1px solid var(--studio-accent-soft)",
        borderRadius: 5,
        background: "var(--studio-accent-soft)",
        color: "color-mix(in srgb, var(--studio-accent) 28%, var(--studio-text))",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        gap: 4,
        fontSize: 10,
        fontWeight: 700,
        letterSpacing: "0.02em",
    },

    projectRoot: {
        width: "100%",
        height: 30,
        padding: "0 8px",
        border: "none",
        color: "var(--studio-text)",
        display: "flex",
        alignItems: "center",
        gap: 6,
        fontSize: 12,
        cursor: "pointer",
        textAlign: "left",
    },

    tree: {
        flex: 1,
        minHeight: 0,
        overflow: "auto",
        paddingTop: 3,
    },


    treeItemRow: {
        width: "100%",
        height: 28,
        display: "flex",
        alignItems: "center",
        boxSizing: "border-box",
    },


    treeRowMain: {
        flex: 1,
        minWidth: 0,
        height: "100%",
        border: "none",
        background: "transparent",
        color: "var(--studio-text-secondary)",
        display: "flex",
        alignItems: "center",
        gap: 6,
        fontSize: 12.5,
        cursor: "pointer",
        textAlign: "left",
        boxSizing: "border-box",
    },


    treeItemActions: {
        height: "100%",
        display: "flex",
        alignItems: "center",
        gap: 1,
        paddingRight: 4,
        flexShrink: 0,
    },


    treeActionButton: {
        width: 24,
        height: 24,
        padding: 0,
        border: "none",
        borderRadius: 4,
        background: "transparent",
        color: "var(--studio-text-secondary)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
    },

    treeChevron: {
        width: 14,
        minWidth: 14,
        height: 14,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
    },

    treeLabel: {
        minWidth: 0,
        overflow: "hidden",
        textOverflow: "ellipsis",
        whiteSpace: "nowrap",
    },

    libraryIdentity: {
        minWidth: 0,
        flex: 1,
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        gap: 1,
        overflow: "hidden",
    },

    libraryName: {
        minWidth: 0,
        overflow: "hidden",
        textOverflow: "ellipsis",
        whiteSpace: "nowrap",
        color: "var(--studio-text)",
        fontSize: 12.5,
        fontWeight: 600,
        lineHeight: 1.05,
    },

    libraryState: {
        minWidth: 0,
        overflow: "hidden",
        textOverflow: "ellipsis",
        whiteSpace: "nowrap",
        fontSize: 9.5,
        lineHeight: 1.05,
    },

    fileIcon: {
        width: 15,
        minWidth: 15,
        height: 15,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
    },

    sidebarFooter: {
        minHeight: 42,
        get padding() { return "8px 12px"; },
        borderTop: "1px solid var(--studio-surface-hover)",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        gap: 2,
        color: "var(--studio-text-muted)",
        fontSize: 10,
    },

    center: {
        flex: 1,
        minWidth: 0,
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        background: "var(--studio-surface)",
    },

    tabs: {
        minHeight: 35,
        height: 35,
        display: "flex",
        alignItems: "stretch",
        overflowX: "auto",
        overflowY: "hidden",
        background: "var(--studio-surface-raised)",
        borderBottom: "1px solid var(--studio-surface-raised)",
    },

    tab: {
        minWidth: 120,
        maxWidth: 220,
        height: 35,
        display: "flex",
        alignItems: "center",
        borderRight: "1px solid var(--studio-surface)",
        boxSizing: "border-box",
    },

    tabMain: {
        flex: 1,
        minWidth: 0,
        height: "100%",
        get padding() { return "0 7px 0 10px"; },
        border: "none",
        background: "transparent",
        color: "var(--studio-text-secondary)",
        display: "flex",
        alignItems: "center",
        gap: 7,
        fontSize: 12,
        cursor: "pointer",
    },

    tabClose: {
        width: 26,
        minWidth: 26,
        height: 26,
        border: "none",
        borderRadius: 4,
        background: "transparent",
        color: "var(--studio-text-muted)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
        marginRight: 3,
    },

    dirtyDot: {
        marginLeft: "auto",
        fontSize: 8,
        color: "var(--studio-text-secondary)",
    },

    editorArea: {
        flex: 1,
        minHeight: 0,
        position: "relative",
    },

    editorEmpty: {
        height: "100%",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        color: "var(--studio-text-muted)",
        textAlign: "center",
        gap: 8,
    },

    output: {
        height: 165,
        minHeight: 110,
        display: "flex",
        flexDirection: "column",
        background: "var(--studio-canvas)",
        borderTop: "1px solid var(--studio-surface-hover)",
    },

    outputHeader: {
        minHeight: 34,
        height: 34,
        get padding() { return "0 8px 0 13px"; },
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        borderBottom: "1px solid var(--studio-surface)",
    },

    outputTitle: {
        display: "flex",
        alignItems: "center",
        gap: 7,
        fontSize: 11,
        fontWeight: 700,
        color: "var(--studio-text-secondary)",
        letterSpacing: "0.05em",
    },

    outputBody: {
        flex: 1,
        minHeight: 0,
        overflow: "auto",
        get padding() { return "8px 12px"; },
        fontFamily: "Consolas, 'Courier New', monospace",
        fontSize: 12,
        lineHeight: 1.55,
        color: "var(--studio-text-secondary)",
    },

    outputCollapsed: {
        height: 30,
        minHeight: 30,
        border: "none",
        borderTop: "1px solid var(--studio-surface-hover)",
        background: "var(--studio-canvas)",
        color: "var(--studio-text-secondary)",
        display: "flex",
        alignItems: "center",
        gap: 7,
        padding: "0 12px",
        fontSize: 11,
        fontWeight: 700,
        cursor: "pointer",
    },

    modalBackdrop: {
        position: "fixed",
        inset: 0,
        zIndex: 1000,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
        background: "var(--modal-backdrop-color)",
        backdropFilter: "var(--modal-backdrop-filter)",
    },

    modalCard: {
        get width() { return "min(520px, calc(100vw - 40px))"; },
        border: "1px solid var(--modal-border)",
        borderRadius: "var(--modal-radius)",
        background: "var(--modal-surface)",
        boxShadow: "var(--modal-shadow)",
        overflow: "hidden",
    },

    modalHeader: {
        get padding() { return "20px 22px 16px"; },
        display: "flex",
        alignItems: "flex-start",
        justifyContent: "space-between",
        gap: 18,
        borderBottom: "1px solid var(--studio-surface-hover)",
    },

    modalEyebrow: {
        marginBottom: 6,
        color: "var(--studio-accent-hover)",
        fontSize: 10,
        fontWeight: 800,
        letterSpacing: "0.12em",
    },

    modalTitle: {
        margin: 0,
        color: "var(--studio-text)",
        fontSize: 18,
        fontWeight: 700,
    },

    modalSubtitle: {
        margin: "7px 0 0",
        color: "var(--studio-text-muted)",
        fontSize: 12,
        lineHeight: 1.55,
    },

    modalClose: {
        width: 30,
        height: 30,
        flexShrink: 0,
        border: "1px solid var(--studio-border)",
        borderRadius: 6,
        background: "var(--studio-surface-raised)",
        color: "var(--studio-text-secondary)",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        cursor: "pointer",
    },

    modalBody: {
        get padding() { return "18px 22px 20px"; },
        display: "flex",
        flexDirection: "column",
        gap: 15,
    },

    modalField: {
        display: "flex",
        flexDirection: "column",
        gap: 7,
        color: "var(--studio-text-secondary)",
        fontSize: 12,
        fontWeight: 650,
    },

    modalInput: {
        width: "100%",
        height: 38,
        padding: "0 11px",
        border: "1px solid var(--studio-border)",
        borderRadius: 7,
        outline: "none",
        background: "var(--studio-canvas)",
        color: "var(--studio-text)",
        fontSize: 13,
        boxSizing: "border-box",
    },

    modalTextarea: {
        width: "100%",
        minHeight: 82,
        resize: "vertical",
        get padding() { return "10px 11px"; },
        border: "1px solid var(--studio-border)",
        borderRadius: 7,
        outline: "none",
        background: "var(--studio-canvas)",
        color: "var(--studio-text)",
        fontSize: 13,
        lineHeight: 1.5,
        boxSizing: "border-box",
        fontFamily: "inherit",
    },

    modalHint: {
        color: "var(--studio-text-muted)",
        fontSize: 10.5,
        fontWeight: 500,
        lineHeight: 1.45,
    },

    modalError: {
        get padding() { return "9px 11px"; },
        border: "1px solid color-mix(in srgb, var(--studio-danger) 45%, var(--studio-border))",
        borderRadius: 7,
        background: "var(--studio-danger-soft)",
        color: "var(--studio-danger)",
        fontSize: 11.5,
        lineHeight: 1.45,
    },

    modalFooter: {
        get padding() { return "14px 22px"; },
        display: "flex",
        justifyContent: "flex-end",
        gap: 9,
        borderTop: "1px solid var(--studio-surface-hover)",
        background: "var(--studio-canvas)",
    },

    modalSecondaryButton: {
        height: 34,
        padding: "0 13px",
        border: "1px solid var(--studio-border-strong)",
        borderRadius: 6,
        background: "var(--studio-surface-raised)",
        color: "var(--studio-text)",
        fontSize: 12,
        fontWeight: 650,
        cursor: "pointer",
    },

    modalPrimaryButton: {
        height: 34,
        padding: "0 14px",
        border: "1px solid var(--studio-accent)",
        borderRadius: 6,
        background: "var(--studio-accent)",
        color: "var(--studio-text-on-accent)",
        fontSize: 12,
        fontWeight: 700,
        cursor: "pointer",
    },

    // ========================================================
    // GERENCIAMENTO DE BIBLIOTECAS
    // ========================================================

    modalCardWide: {
        get width() { return "min(760px, calc(100vw - 40px))"; },
        get maxHeight() { return "min(760px, calc(100vh - 48px))"; },
        display: "flex",
        flexDirection: "column",
        border: "1px solid var(--modal-border)",
        borderRadius: "var(--modal-radius)",
        background: "var(--modal-surface)",
        boxShadow: "var(--modal-shadow)",
        overflow: "hidden",
    },


    libraryChoiceGrid: {
        padding: 22,

        display: "grid",

        gridTemplateColumns:
            "repeat(3, minmax(0, 1fr))",

        gap: 12,
    },


    libraryChoiceButton: {
        minHeight: 124,
        padding: 16,
        border: "1px solid var(--studio-border)",
        borderRadius: 10,
        background: "var(--studio-canvas)",
        color: "var(--studio-text)",
        display: "flex",
        alignItems: "flex-start",
        gap: 13,
        textAlign: "left",
    },


    libraryChoiceIcon: {
        width: 38,
        minWidth: 38,
        height: 38,
        borderRadius: 8,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        background: "var(--studio-accent-soft)",
        color: "var(--studio-accent-hover)",
    },


    existingLibrariesBody: {
        minHeight: 180,
        get padding() { return "16px 20px"; },
        display: "flex",
        flexDirection: "column",
        gap: 12,
        overflow: "hidden",
    },


    existingLibrariesList: {
        display: "flex",
        flexDirection: "column",
        gap: 9,
        maxHeight: 440,
        overflowY: "auto",
        paddingRight: 4,
    },


    existingLibraryRow: {
        padding: 13,
        border: "1px solid var(--studio-border)",
        borderRadius: 9,
        display: "flex",
        flexDirection: "column",
        gap: 10,
        transition:
            "border-color 120ms ease, background 120ms ease",
    },


    existingLibraryMain: {
        display: "flex",
        alignItems: "flex-start",
        gap: 11,
    },


    libraryCheckbox: {
        width: 16,
        height: 16,
        marginTop: 3,
        accentColor: "var(--studio-accent)",
        cursor: "pointer",
    },


    existingLibraryInfo: {
        flex: 1,
        minWidth: 0,
        display: "flex",
        flexDirection: "column",
        gap: 4,
    },


    existingLibraryNameRow: {
        display: "flex",
        alignItems: "center",
        flexWrap: "wrap",
        gap: 8,
        color: "var(--studio-text)",
        fontSize: 13,
    },


    existingLibraryDescription: {
        color: "var(--studio-text-muted)",
        fontSize: 11,
        lineHeight: 1.4,
    },


    libraryAlreadyBadge: {
        get padding() { return "2px 6px"; },
        border: "1px solid var(--studio-border-strong)",
        borderRadius: 999,
        color: "var(--studio-text-secondary)",
        fontSize: 9,
        fontWeight: 800,
        letterSpacing: "0.05em",
    },


    existingLibraryVersionArea: {
        marginLeft: 27,
        display: "grid",
        gridTemplateColumns: "70px minmax(180px, 1fr)",
        alignItems: "center",
        gap: 10,
        color: "var(--studio-text-secondary)",
        fontSize: 11,
    },


    libraryVersionSelect: {
        width: "100%",
        height: 34,
        padding: "0 9px",
        border: "1px solid var(--studio-border-strong)",
        borderRadius: 6,
        outline: "none",
        background: "var(--studio-canvas)",
        color: "var(--studio-text)",
        fontSize: 12,
    },


    productionVersionInfo: {
        marginLeft: 27,
        color: "var(--studio-accent-hover)",
        fontSize: 10.5,
    },


    oldVersionWarning: {
        marginLeft: 27,
        get padding() { return "8px 10px"; },
        border: "1px solid color-mix(in srgb, var(--studio-warning) 45%, var(--studio-border))",
        borderRadius: 6,
        display: "flex",
        flexDirection: "column",
        gap: 3,
        background: "var(--studio-warning-soft)",
        color: "var(--studio-warning)",
        fontSize: 10.5,
        lineHeight: 1.45,
    },


    libraryEmptyState: {
        minHeight: 150,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        border: "1px dashed var(--studio-border)",
        borderRadius: 8,
        color: "var(--studio-text-muted)",
        fontSize: 12,
    },


    librarySelectionCount: {
        marginRight: "auto",
        display: "flex",
        alignItems: "center",
        color: "var(--studio-text-muted)",
        fontSize: 11,
    },
    statusBar: {
        height: 23,
        minHeight: 23,
        padding: "0 10px",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        background: "color-mix(in srgb, var(--studio-accent) 72%, var(--studio-canvas))",
        color: "var(--studio-text-on-accent)",
        fontSize: 11,
        boxSizing: "border-box",
    },
};
