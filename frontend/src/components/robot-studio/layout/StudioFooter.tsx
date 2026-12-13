import { languageFromFilename } from "./robotStudioFiles";
import { styles } from "./robotStudioStyles";
import type { WorkspaceController } from "./robotStudioControllers";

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
                <span>SAVANNAZ WEAVER</span>
                <span>Project ID: {projectId || "-"}</span>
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
