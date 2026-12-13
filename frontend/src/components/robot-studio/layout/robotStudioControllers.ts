// ============================================================
// ROBOT STUDIO - TIPOS DOS CONTROLADORES
// ============================================================
//
// Os componentes de layout recebem valores vindos dos hooks
// especializados. Os tipos derivam do retorno de cada hook para
// que a página e os componentes não divirjam.
// ============================================================

import type { useRobotStudioCheckout } from "../../../hooks/robot-studio/useRobotStudioCheckout";
import type { useRobotStudioWorkspace } from "../../../hooks/robot-studio/useRobotStudioWorkspace";
import type { useRobotStudioEntrypoint } from "../../../hooks/robot-studio/useRobotStudioEntrypoint";
import type { useRobotStudioLibraries } from "../../../hooks/robot-studio/useRobotStudioLibraries";
import type { useRobotStudioLibraryCheckout } from "../../../hooks/robot-studio/useRobotStudioLibraryCheckout";
import type { useRobotStudioWorkspaceAssets } from "../../../hooks/robot-studio/useRobotStudioWorkspaceAssets";

export type CheckoutController = ReturnType<typeof useRobotStudioCheckout>;
export type WorkspaceController = ReturnType<typeof useRobotStudioWorkspace>;
export type EntrypointController = ReturnType<typeof useRobotStudioEntrypoint>;
export type LibrariesController = ReturnType<typeof useRobotStudioLibraries>;
export type LibraryCheckoutController = ReturnType<typeof useRobotStudioLibraryCheckout>;
export type WorkspaceAssetsController = ReturnType<typeof useRobotStudioWorkspaceAssets>;
