import { languageFromFilename } from "./robotStudioFiles";
import { styles } from "./robotStudioStyles";
import type { WorkspaceController } from "./robotStudioControllers";
import { t } from "../../../i18n/index.ts";

type StudioFooterProps =
    Pick<WorkspaceController, "activeFile">
    & {
        projectId: string | undefined;
    };

function StudioFooter({
    projectId,
    activeFile,
}: StudioFooterProps) {

    return (
        <>
            {/* =================================================
                STATUS BAR
            ================================================= */}
            <footer style={styles.statusBar}>
                <span>{t("SAVANNAZ WEAVER")}</span>
                <span>{t("Project ID: {projectId}", { projectId: projectId || "-" })}</span>
                <span>
                    {activeFile && activeFile.type === "file"
                        ? languageFromFilename(activeFile.name)
                        : "—"}
                </span>
            </footer>
        </>
    );
}

export default StudioFooter;
