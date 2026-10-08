// ============================================================
// SAVANNAZ CORE - TEMPLATES PAGE
// ============================================================
//
// Administração dos Templates versionados utilizados como base
// para novos AutomationProjects.
//
// Conceito:
//     Template = origem inicial do projeto.
//
// Uma nova versão do Template NÃO atualiza projetos existentes.
// Cada versão permanece imutável e pode ser baixada ou novamente
// definida como a versão atual.
// ============================================================

import {
    useEffect,
    useMemo,
    useState,
} from "react";

import {
    Check,
    ChevronDown,
    ChevronUp,
    Download,
    Pencil,
    Upload,
} from "lucide-react";

import {
    Button,
} from "../components/ui/Button";
import TemplateDetails from "../components/templates/TemplateDetails";
import TemplateEditorDialog from "../components/templates/TemplateEditorDialog";
import TemplatesGrid from "../components/templates/TemplatesGrid";
import TemplatesHeader from "../components/templates/TemplatesHeader";
import TemplatesToolbar from "../components/templates/TemplatesToolbar";

import {
    TemplateLibrariesSelector,
} from "../components/templates/TemplateLibrariesSelector";

import {
    useAuth,
} from "../context/useAuth";

import {
    useTemplatesAdmin,
} from "../hooks/templates/useTemplatesAdmin";

import {
    useTemplateVersionLibraries,
} from "../hooks/templates/useTemplateVersionLibraries";

import type {
    AutomationTemplate,
    TemplateLibrarySelection,
} from "../types/development";

import "../styles/templates.css";


// ============================================================
// PÁGINA
// ============================================================

function Templates() {
    const { can } = useAuth();

    // Permissões específicas da administração de Templates.
    const canCreate = can("Templates:create");
    const canEdit = can("Templates:edit");
    const canPublish = can("Templates:publish");
    const canSetCurrent = can("Templates:set_current");
    const canDownload = can("Templates:download");

    const {
        templates,
        loading,
        busyAction,
        error,
        success,
        clearFeedback,
        createTemplate,
        publishVersion,
        saveMetadata,
        setTemplateActive,
        setCurrentVersion,
        downloadVersion,
    } = useTemplatesAdmin();

    const {
        librariesByVersionId,
        errorsByVersionId,
        isLoading: isLoadingVersionLibraries,
        loadVersionLibraries,
    } = useTemplateVersionLibraries();


    // ========================================================
    // CRIAÇÃO
    // ========================================================

    const [showCreate, setShowCreate] =
        useState(false);

    const [createName, setCreateName] =
        useState("");

    const [createDescription, setCreateDescription] =
        useState("");

    const [createFile, setCreateFile] =
        useState<File | null>(null);

    const [createFileKey, setCreateFileKey] =
        useState(0);

    const [createLibraries, setCreateLibraries] =
        useState<TemplateLibrarySelection[]>([]);

    const [createLibrariesValid, setCreateLibrariesValid] =
        useState(true);


    // ========================================================
    // PAINÉIS POR TEMPLATE
    // ========================================================

    const [expandedTemplateId, setExpandedTemplateId] =
        useState<number | null>(null);

    const [editingTemplateId, setEditingTemplateId] =
        useState<number | null>(null);

    const [editName, setEditName] =
        useState("");

    const [editDescription, setEditDescription] =
        useState("");

    const [versionTemplateId, setVersionTemplateId] =
        useState<number | null>(null);

    const [versionFile, setVersionFile] =
        useState<File | null>(null);

    const [versionFileKey, setVersionFileKey] =
        useState(0);

    const [versionLibraries, setVersionLibraries] =
        useState<TemplateLibrarySelection[]>([]);

    const [versionLibrariesValid, setVersionLibrariesValid] =
        useState(true);

    const [preparingVersionTemplateId, setPreparingVersionTemplateId] =
        useState<number | null>(null);

    const [versionPreparationError, setVersionPreparationError] =
        useState("");


    // ========================================================
    // RESUMO
    // ========================================================

    const summary = useMemo(() => {
        const active =
            templates.filter(
                (template) => template.is_active
            ).length;

        const totalVersions =
            templates.reduce(
                (total, template) =>
                    total + template.versions.length,
                0,
            );

        return {
            total: templates.length,
            active,
            inactive:
                templates.length - active,
            totalVersions,
        };
    }, [templates]);


    // ========================================================
    // HISTÓRICO - LIBRARIES SOB DEMANDA
    // ========================================================

    useEffect(() => {
        if (expandedTemplateId === null) {
            return;
        }

        const template =
            templates.find(
                (item) =>
                    item.id === expandedTemplateId
            );

        if (!template) {
            return;
        }

        for (const version of template.versions) {
            void loadVersionLibraries(
                template.id,
                version.id,
            );
        }
    }, [
        expandedTemplateId,
        loadVersionLibraries,
        templates,
    ]);


    // ========================================================
    // AÇÕES DE FORMULÁRIO
    // ========================================================

    const closeCreate = () => {
        if (busyAction === "create") {
            return;
        }

        setShowCreate(false);
        setCreateName("");
        setCreateDescription("");
        setCreateFile(null);
        setCreateLibraries([]);
        setCreateLibrariesValid(true);
        setCreateFileKey((value) => value + 1);
    };


    const handleCreate = async () => {
        if (
            !createName.trim() ||
            !createFile ||
            !createLibrariesValid ||
            busyAction === "create"
        ) {
            return;
        }

        const created =
            await createTemplate(
                createName,
                createDescription,
                createFile,
                createLibraries,
            );

        if (created) {
            closeCreate();
        }
    };


    const startEdit = (
        template: AutomationTemplate,
    ) => {
        clearFeedback();
        setVersionPreparationError("");
        setVersionTemplateId(null);
        setVersionFile(null);
        setVersionLibraries([]);
        setVersionLibrariesValid(true);

        setEditingTemplateId(template.id);
        setEditName(template.name);
        setEditDescription(
            template.description || ""
        );
    };


    const cancelEdit = () => {
        setEditingTemplateId(null);
        setEditName("");
        setEditDescription("");
    };


    const handleSaveMetadata = async (
        templateId: number,
    ) => {
        if (!editName.trim()) {
            return;
        }

        const saved =
            await saveMetadata(
                templateId,
                editName,
                editDescription,
            );

        if (saved) {
            cancelEdit();
        }
    };


    const startNewVersion = async (
        template: AutomationTemplate,
    ) => {
        if (preparingVersionTemplateId !== null) {
            return;
        }

        clearFeedback();
        setVersionPreparationError("");
        cancelEdit();

        const currentVersion =
            template.versions.find(
                (version) =>
                    version.id === template.current_version_id
            ) ||
            template.versions.find(
                (version) => version.is_current
            ) ||
            null;

        if (!currentVersion) {
            setVersionPreparationError(
                "O Template não possui uma versão atual para servir como base da nova publicação."
            );
            return;
        }

        setPreparingVersionTemplateId(
            template.id
        );

        try {
            const dependencies =
                await loadVersionLibraries(
                    template.id,
                    currentVersion.id,
                );

            if (dependencies === null) {
                setVersionPreparationError(
                    errorsByVersionId[currentVersion.id] ||
                    "Não foi possível carregar as Libraries da versão atual do Template."
                );
                return;
            }

            setVersionLibraries(
                dependencies.map((dependency) => ({
                    library_id:
                        dependency.library_id,
                    library_version_id:
                        dependency.library_version_id,
                }))
            );

            // Sem dependências a composição já é válida. Quando há
            // dependências o seletor confirma se as identidades/versões
            // continuam ativas antes de habilitar a publicação.
            setVersionLibrariesValid(
                dependencies.length === 0
            );

            setVersionTemplateId(template.id);
            setVersionFile(null);
            setVersionFileKey((value) => value + 1);

        } finally {
            setPreparingVersionTemplateId(null);
        }
    };


    const cancelNewVersion = () => {
        setVersionTemplateId(null);
        setVersionFile(null);
        setVersionLibraries([]);
        setVersionLibrariesValid(true);
        setVersionPreparationError("");
        setVersionFileKey((value) => value + 1);
    };


    const handlePublishVersion = async (
        templateId: number,
    ) => {
        if (
            !versionFile ||
            !versionLibrariesValid
        ) {
            return;
        }

        const published =
            await publishVersion(
                templateId,
                versionFile,
                versionLibraries,
            );

        if (published) {
            cancelNewVersion();
            setExpandedTemplateId(templateId);
        }
    };


    // ========================================================
    // INTERFACE
    // ========================================================

    return (
        <div className="templates-page">
            <TemplatesHeader
                canCreate={canCreate}
                onCreate={() => {
                    clearFeedback();
                    setVersionPreparationError("");
                    setShowCreate(true);
                }}
            />

            <TemplatesToolbar
                summary={summary}
                error={error || versionPreparationError || undefined}
                success={success || undefined}
            />

            <TemplateEditorDialog
                open={showCreate && canCreate}
                name={createName}
                description={createDescription}
                fileKey={createFileKey}
                file={createFile}
                libraries={createLibraries}
                librariesValid={createLibrariesValid}
                busy={busyAction === "create"}
                onNameChange={setCreateName}
                onDescriptionChange={setCreateDescription}
                onFileChange={setCreateFile}
                onLibrariesChange={setCreateLibraries}
                onLibrariesValidationChange={setCreateLibrariesValid}
                onSubmit={() => void handleCreate()}
                onClose={closeCreate}
            />

            <TemplatesGrid templates={templates} loading={loading}>
                {(template) => {
                            const expanded =
                                expandedTemplateId === template.id;

                            const editing =
                                editingTemplateId === template.id;

                            const publishing =
                                versionTemplateId === template.id;

                            return (
                                <TemplateDetails
                                    key={template.id}
                                    template={template}
                                    actions={<>
                                        <Button
                                            variant="secondary"
                                            type="button"
                                            onClick={() =>
                                                setExpandedTemplateId(
                                                    expanded
                                                        ? null
                                                        : template.id
                                                )
                                            }
                                        >
                                            {expanded ? (
                                                <ChevronUp size={15} aria-hidden="true" />
                                            ) : (
                                                <ChevronDown size={15} aria-hidden="true" />
                                            )}
                                            Histórico
                                        </Button>

                                        {canEdit && (
                                            <Button
                                                variant="secondary"
                                                type="button"
                                                disabled={busyAction !== null}
                                                onClick={() =>
                                                    startEdit(template)
                                                }
                                            >
                                                <Pencil size={15} aria-hidden="true" />
                                                Editar
                                            </Button>
                                        )}

                                        {canPublish && (
                                            <Button
                                                variant="secondary"
                                                type="button"
                                                busy={
                                                    preparingVersionTemplateId ===
                                                    template.id
                                                }
                                                loadingLabel="Preparando"
                                                disabled={
                                                    busyAction !== null ||
                                                    (
                                                        preparingVersionTemplateId !== null &&
                                                        preparingVersionTemplateId !== template.id
                                                    )
                                                }
                                                onClick={() =>
                                                    void startNewVersion(template)
                                                }
                                            >
                                                <Upload size={15} aria-hidden="true" />
                                                Nova versão
                                            </Button>
                                        )}

                                        {canEdit && (
                                            <Button
                                                variant="secondary"
                                                type="button"
                                                busy={
                                                    busyAction ===
                                                    `active:${template.id}`
                                                }
                                                disabled={
                                                    busyAction !== null &&
                                                    busyAction !==
                                                        `active:${template.id}`
                                                }
                                                onClick={() =>
                                                    void setTemplateActive(
                                                        template.id,
                                                        !template.is_active,
                                                    )
                                                }
                                            >
                                                {template.is_active
                                                    ? "Desativar"
                                                    : "Reativar"}
                                            </Button>
                                        )}
                                    </>}>


                                    {/* ==========================================
                                        EDIÇÃO DE METADADOS
                                        ========================================== */}

                                    {editing && canEdit && (
                                        <div className="template-inline-editor">
                                            <div className="templates-form-grid">
                                                <label className="templates-field">
                                                    <span>Nome</span>
                                                    <input
                                                        type="text"
                                                        value={editName}
                                                        disabled={
                                                            busyAction ===
                                                            `metadata:${template.id}`
                                                        }
                                                        onChange={(event) =>
                                                            setEditName(event.target.value)
                                                        }
                                                    />
                                                </label>

                                                <label className="templates-field templates-field--wide">
                                                    <span>Descrição</span>
                                                    <textarea
                                                        rows={3}
                                                        value={editDescription}
                                                        disabled={
                                                            busyAction ===
                                                            `metadata:${template.id}`
                                                        }
                                                        onChange={(event) =>
                                                            setEditDescription(event.target.value)
                                                        }
                                                    />
                                                </label>
                                            </div>

                                            <div className="templates-editor-actions">
                                                <Button
                                                    variant="secondary"
                                                    type="button"
                                                    disabled={
                                                        busyAction ===
                                                        `metadata:${template.id}`
                                                    }
                                                    onClick={cancelEdit}
                                                >
                                                    Cancelar
                                                </Button>

                                                <Button
                                                    variant="primary"
                                                    type="button"
                                                    busy={
                                                        busyAction ===
                                                        `metadata:${template.id}`
                                                    }
                                                    loadingLabel="Salvando"
                                                    disabled={!editName.trim()}
                                                    onClick={() =>
                                                        void handleSaveMetadata(
                                                            template.id
                                                        )
                                                    }
                                                >
                                                    <Check size={15} aria-hidden="true" />
                                                    Salvar
                                                </Button>
                                            </div>
                                        </div>
                                    )}


                                    {/* ==========================================
                                        NOVA VERSÃO
                                        ========================================== */}

                                    {publishing && canPublish && (
                                        <div className="template-inline-editor">
                                            <div className="template-version-upload-copy">
                                                <strong>
                                                    Publicar nova versão de {template.name}
                                                </strong>
                                                <span>
                                                    O próximo número será gerado automaticamente e esta versão passará a ser a Atual.
                                                </span>
                                            </div>

                                            <label className="templates-file-field">
                                                <span>Novo projeto-base (.zip)</span>
                                                <input
                                                    key={versionFileKey}
                                                    type="file"
                                                    accept=".zip,application/zip"
                                                    disabled={
                                                        busyAction ===
                                                        `publish:${template.id}`
                                                    }
                                                    onChange={(event) =>
                                                        setVersionFile(
                                                            event.target.files?.[0] || null
                                                        )
                                                    }
                                                />
                                            </label>

                                            <TemplateLibrariesSelector
                                                value={versionLibraries}
                                                onChange={setVersionLibraries}
                                                onValidationChange={setVersionLibrariesValid}
                                                disabled={
                                                    busyAction ===
                                                    `publish:${template.id}`
                                                }
                                                title="Libraries desta nova versão"
                                                description="A composição começa igual à versão Atual. Você pode adicionar, remover ou trocar versões antes de publicar; tudo será salvo no mesmo snapshot imutável."
                                            />

                                            <div className="templates-editor-actions">
                                                <Button
                                                    variant="secondary"
                                                    type="button"
                                                    disabled={
                                                        busyAction ===
                                                        `publish:${template.id}`
                                                    }
                                                    onClick={cancelNewVersion}
                                                >
                                                    Cancelar
                                                </Button>

                                                <Button
                                                    variant="primary"
                                                    type="button"
                                                    busy={
                                                        busyAction ===
                                                        `publish:${template.id}`
                                                    }
                                                    loadingLabel="Publicando"
                                                    disabled={
                                                        !versionFile ||
                                                        !versionLibrariesValid
                                                    }
                                                    onClick={() =>
                                                        void handlePublishVersion(
                                                            template.id
                                                        )
                                                    }
                                                >
                                                    <Upload size={15} aria-hidden="true" />
                                                    Publicar versão
                                                </Button>
                                            </div>
                                        </div>
                                    )}


                                    {/* ==========================================
                                        HISTÓRICO DE VERSÕES
                                        ========================================== */}

                                    {expanded && (
                                        <div className="template-version-history">
                                            <div className="template-version-history__heading">
                                                <strong>Histórico de versões</strong>
                                                <span>
                                                    Versões anteriores permanecem imutáveis.
                                                </span>
                                            </div>

                                            <div className="template-version-list">
                                                {template.versions.map((version) => (
                                                    <div
                                                        className={`template-version-row${
                                                            version.is_current
                                                                ? " template-version-row--current"
                                                                : ""
                                                        }`}
                                                        key={version.id}
                                                    >
                                                        <div className="template-version-row__content">
                                                            <div className="template-version-row__identity">
                                                                <span className="template-version-number">
                                                                    v{version.version}
                                                                </span>

                                                                <div>
                                                                    <strong>
                                                                        {version.filename}
                                                                    </strong>
                                                                    <small>
                                                                        {version.published_at
                                                                            ? new Date(
                                                                                version.published_at
                                                                            ).toLocaleString("pt-BR")
                                                                            : "Data não disponível"}
                                                                    </small>
                                                                </div>
                                                            </div>

                                                            <div className="template-version-libraries">
                                                                {isLoadingVersionLibraries(version.id) ? (
                                                                    <span className="template-version-libraries__state">
                                                                        Carregando Libraries...
                                                                    </span>
                                                                ) : errorsByVersionId[version.id] ? (
                                                                    <span className="template-version-libraries__state template-version-libraries__state--error">
                                                                        {errorsByVersionId[version.id]}
                                                                    </span>
                                                                ) : (librariesByVersionId[version.id] || []).length === 0 ? (
                                                                    <span className="template-version-libraries__state">
                                                                        Nenhuma Library
                                                                    </span>
                                                                ) : (
                                                                    <div className="template-version-libraries__chips">
                                                                        {(librariesByVersionId[version.id] || []).map((dependency) => (
                                                                            <span
                                                                                className="template-version-library-chip"
                                                                                key={dependency.dependency_id}
                                                                                title={`${dependency.import_name} · versão ${dependency.version}`}
                                                                            >
                                                                                <strong>{dependency.name}</strong>
                                                                                <span>{dependency.version}</span>
                                                                            </span>
                                                                        ))}
                                                                    </div>
                                                                )}
                                                            </div>
                                                        </div>

                                                        <div className="template-version-row__actions">
                                                            {version.is_current && (
                                                                <span className="template-current-badge">
                                                                    Atual
                                                                </span>
                                                            )}
                                                            {canDownload && (
                                                                <Button
                                                                    variant="secondary"
                                                                    type="button"
                                                                    busy={
                                                                        busyAction ===
                                                                        `download:${template.id}:${version.id}`
                                                                    }
                                                                    disabled={
                                                                        busyAction !== null &&
                                                                        busyAction !==
                                                                            `download:${template.id}:${version.id}`
                                                                    }
                                                                    onClick={() =>
                                                                        void downloadVersion(
                                                                            template,
                                                                            version,
                                                                        )
                                                                    }
                                                                >
                                                                    <Download size={14} aria-hidden="true" />
                                                                    Baixar
                                                                </Button>
                                                            )}

                                                            {canSetCurrent && !version.is_current && (
                                                                <Button
                                                                    variant="secondary"
                                                                    type="button"
                                                                    busy={
                                                                        busyAction ===
                                                                        `current:${template.id}:${version.id}`
                                                                    }
                                                                    disabled={busyAction !== null}
                                                                    onClick={() =>
                                                                        void setCurrentVersion(
                                                                            template.id,
                                                                            version.id,
                                                                        )
                                                                    }
                                                                >
                                                                    Definir como atual
                                                                </Button>
                                                            )}
                                                        </div>
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    )}
                                </TemplateDetails>
                            );
                        }}
            </TemplatesGrid>
        </div>
    );
}

export default Templates;
