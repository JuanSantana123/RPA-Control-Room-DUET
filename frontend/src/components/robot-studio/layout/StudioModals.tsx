import DevelopmentLibraryImportModal from
    "../libraries/DevelopmentLibraryImportModal";
import LibraryActionsModal from "../libraries/LibraryActionsModal";
import AddExistingLibrariesModal from "../libraries/AddExistingLibrariesModal";
import CreateLibraryModal from "../libraries/CreateLibraryModal";
import { styles } from "./robotStudioStyles";
import type { LibrariesController } from "./robotStudioControllers";

type StudioModalsProps =
    Pick<
        LibrariesController,
        | "showLibraryActions"
        | "setShowLibraryActions"
        | "showAddExistingLibraries"
        | "setShowAddExistingLibraries"
        | "availableLibraries"
        | "selectedExistingLibraries"
        | "selectedExistingVersions"
        | "loadingAvailableLibraries"
        | "addingExistingLibraries"
        | "existingLibraryError"
        | "showCreateLibrary"
        | "setShowCreateLibrary"
        | "libraryName"
        | "setLibraryName"
        | "libraryImportName"
        | "setLibraryImportName"
        | "libraryImportTouched"
        | "setLibraryImportTouched"
        | "libraryDescription"
        | "setLibraryDescription"
        | "libraryCreateError"
        | "setLibraryCreateError"
        | "creatingLibrary"
        | "showImportLibrary"
        | "setShowImportLibrary"
        | "importingLibrary"
        | "importLibraryError"
        | "setImportLibraryError"
        | "suggestImportName"
        | "abrirCriacaoBiblioteca"
        | "criarBibliotecaProjeto"
        | "abrirImportacaoBiblioteca"
        | "importarBibliotecaProjeto"
        | "abrirBibliotecasExistentes"
        | "alternarBibliotecaExistente"
        | "selecionarVersaoBibliotecaExistente"
        | "adicionarBibliotecasExistentes"
    >
    & {
        canCreateLibrary: boolean;
        canViewLibraries: boolean;
        canUseLibrary: boolean;
    };

function StudioModals({
    showLibraryActions,
    setShowLibraryActions,
    showAddExistingLibraries,
    setShowAddExistingLibraries,
    availableLibraries,
    selectedExistingLibraries,
    selectedExistingVersions,
    loadingAvailableLibraries,
    addingExistingLibraries,
    existingLibraryError,
    showCreateLibrary,
    setShowCreateLibrary,
    libraryName,
    setLibraryName,
    libraryImportName,
    setLibraryImportName,
    libraryImportTouched,
    setLibraryImportTouched,
    libraryDescription,
    setLibraryDescription,
    libraryCreateError,
    setLibraryCreateError,
    creatingLibrary,
    showImportLibrary,
    setShowImportLibrary,
    importingLibrary,
    importLibraryError,
    setImportLibraryError,
    suggestImportName,
    abrirCriacaoBiblioteca,
    criarBibliotecaProjeto,
    abrirImportacaoBiblioteca,
    importarBibliotecaProjeto,
    abrirBibliotecasExistentes,
    alternarBibliotecaExistente,
    selecionarVersaoBibliotecaExistente,
    adicionarBibliotecasExistentes,
    canCreateLibrary,
    canViewLibraries,
    canUseLibrary,
}: StudioModalsProps) {

    return (
        <>
            <LibraryActionsModal
                open={showLibraryActions}
                canCreateLibrary={canCreateLibrary}
                canViewLibraries={canViewLibraries}
                canUseLibrary={canUseLibrary}
                styles={styles}

                onClose={() =>
                    setShowLibraryActions(false)
                }

                onCreateLibrary={
                    abrirCriacaoBiblioteca
                }

                onImportLibrary={
                    abrirImportacaoBiblioteca
                }

                onAddExistingLibraries={
                    abrirBibliotecasExistentes
                }
            />

            <AddExistingLibrariesModal
                open={showAddExistingLibraries}
                availableLibraries={availableLibraries}
                selectedExistingLibraries={selectedExistingLibraries}
                selectedExistingVersions={selectedExistingVersions}
                loadingAvailableLibraries={loadingAvailableLibraries}
                addingExistingLibraries={addingExistingLibraries}
                existingLibraryError={existingLibraryError}
                styles={styles}
                onClose={() => setShowAddExistingLibraries(false)}
                onToggleLibrary={alternarBibliotecaExistente}
                onSelectVersion={selecionarVersaoBibliotecaExistente}
                onAddLibraries={adicionarBibliotecasExistentes}
            />

            <CreateLibraryModal
                open={showCreateLibrary}
                libraryName={libraryName}
                libraryImportName={libraryImportName}
                libraryImportTouched={libraryImportTouched}
                libraryDescription={libraryDescription}
                libraryCreateError={libraryCreateError}
                creatingLibrary={creatingLibrary}
                styles={styles}
                onClose={() => setShowCreateLibrary(false)}
                onLibraryNameChange={setLibraryName}
                onLibraryImportNameChange={setLibraryImportName}
                onLibraryImportTouchedChange={setLibraryImportTouched}
                onLibraryDescriptionChange={setLibraryDescription}
                onClearError={() => setLibraryCreateError("")}
                onSuggestImportName={suggestImportName}
                onCreateLibrary={criarBibliotecaProjeto}
            />

            <DevelopmentLibraryImportModal
                open={showImportLibrary}
                busy={importingLibrary}
                error={importLibraryError}
                suggestImportName={suggestImportName}
                onCancel={() => {

                    if (importingLibrary) {
                        return;
                    }

                    setImportLibraryError("");

                    setShowImportLibrary(false);
                }}
                onImport={importarBibliotecaProjeto}
            />

                        <DevelopmentLibraryImportModal
                open={
                    showImportLibrary
                }

                busy={
                    importingLibrary
                }

                error={
                    importLibraryError
                }

                suggestImportName={
                    suggestImportName
                }

                onCancel={() => {

                    if (
                        importingLibrary
                    ) {
                        return;
                    }

                    setImportLibraryError(
                        ""
                    );

                    setShowImportLibrary(
                        false
                    );
                }}

                onImport={
                    importarBibliotecaProjeto
                }
            />
        </>
    );
}

export default StudioModals;
