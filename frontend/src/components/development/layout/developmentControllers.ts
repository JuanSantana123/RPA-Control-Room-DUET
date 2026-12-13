// ============================================================
// DEVELOPMENT - TIPOS DOS CONTROLADORES
// ============================================================
//
// Os componentes de layout recebem valores vindos dos hooks
// especializados. Os tipos derivam do retorno de cada hook para
// que a página e os componentes não divirjam.
// ============================================================

import type useDevelopmentData from "../../../hooks/development/useDevelopmentData";
import type useDevelopmentExecution from "../../../hooks/development/useDevelopmentExecution";
import type useExternalIde from "../../../hooks/development/useExternalIde";
import type useDevelopmentCheckoutOverview from "../../../hooks/development/useDevelopmentCheckoutOverview";
import type useProjectCheckoutHistory from "../../../hooks/development/useProjectCheckoutHistory";
import type useDevelopmentTrash from "../../../hooks/development/useDevelopmentTrash";
import type useDevelopmentProjectActions from "../../../hooks/development/useDevelopmentProjectActions";
import type useDevelopmentKanban from "../../../hooks/development/useDevelopmentKanban";
import type useDevelopmentProjectCreation from "../../../hooks/development/useDevelopmentProjectCreation";
import type useDevelopmentProjectImport from "../../../hooks/development/useDevelopmentProjectImport";
import type useDevelopmentCardDetails from "../../../hooks/development/useDevelopmentCardDetails";
import type useDevelopmentRelease from "../../../hooks/development/useDevelopmentRelease";
import type useDevelopmentFilters from "../../../hooks/development/useDevelopmentFilters";
import type useDevelopmentNavigation from "../../../hooks/development/useDevelopmentNavigation";

export type DataController = ReturnType<typeof useDevelopmentData>;
export type ExecutionController = ReturnType<typeof useDevelopmentExecution>;
export type ExternalIdeController = ReturnType<typeof useExternalIde>;
export type CheckoutOverviewController = ReturnType<typeof useDevelopmentCheckoutOverview>;
export type CheckoutHistoryController = ReturnType<typeof useProjectCheckoutHistory>;
export type TrashController = ReturnType<typeof useDevelopmentTrash>;
export type ProjectActionsController = ReturnType<typeof useDevelopmentProjectActions>;
export type KanbanController = ReturnType<typeof useDevelopmentKanban>;
export type CreationController = ReturnType<typeof useDevelopmentProjectCreation>;
export type ImportController = ReturnType<typeof useDevelopmentProjectImport>;
export type CardDetailsController = ReturnType<typeof useDevelopmentCardDetails>;
export type ReleaseController = ReturnType<typeof useDevelopmentRelease>;
export type FiltersController = ReturnType<typeof useDevelopmentFilters>;
export type NavigationController = ReturnType<typeof useDevelopmentNavigation>;
