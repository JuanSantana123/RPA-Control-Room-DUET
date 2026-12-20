// ============================================================
// DEVELOPMENT PROJECT TOOLBAR
// ============================================================
//
// Responsabilidade:
//     Renderiza o cabeçalho e a barra de navegação da área
//     principal de Desenvolvimento do SAVANNAZ CORE.
//
// Este componente apresenta:
//     - título contextual da visualização atual;
//     - descrição contextual;
//     - alternância entre Projetos e Kanban;
//     - acesso à Lixeira;
//     - botão de Nova pasta;
//     - botão de Novo projeto;
//     - campo de pesquisa;
//     - contador contextual de registros.
//
// Arquitetura:
//     Este componente é exclusivamente visual.
//
// Este arquivo NÃO deve:
//     - carregar projetos;
//     - carregar o Kanban;
//     - carregar a Lixeira;
//     - alterar rotas;
//     - criar projetos;
//     - chamar APIs;
//     - controlar permissões por conta própria.
//
// Development.tsx continua responsável por:
//     - permissões;
//     - estados;
//     - alternância real das visualizações;
//     - carregamento do Kanban;
//     - carregamento da Lixeira;
//     - abertura do formulário de criação;
//     - valor e filtragem da pesquisa.
//
// DevelopmentProjectToolbar.tsx apenas recebe esses dados
// e encaminha as ações através de callbacks.
// ============================================================

import {
    ArrowLeft,
    Columns3,
    Folder,
    LayoutGrid,
    Plus,
    Trash2,
    Upload,
} from "lucide-react";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { Button } from "../../ui/Button";
import SearchField from "../../ui/SearchField";


import type {
    DevelopmentViewMode,
} from "../../../types/development";
import { t } from "../../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface DevelopmentProjectToolbarProps {

    // ========================================================
    // VISUALIZAÇÃO
    // ========================================================

    // Visualização principal atualmente selecionada.
    viewMode:
        DevelopmentViewMode;


    // true:
    //     usuário está visualizando a Lixeira.
    //
    // false:
    //     usuário está na área de projetos ativos.
    showTrash:
        boolean;

    creationOpen:
        boolean;


    // ========================================================
    // PERMISSÕES
    // ========================================================

    canViewTrash:
        boolean;


    canCreateDevelopment:
        boolean;


    // ========================================================
    // FEEDBACK DA PÁGINA
    // ========================================================

    // Erro global das operações de Desenvolvimento.
    error:
        string;


    // Confirmação apresentada depois que uma execução
    // é aceita ou colocada na fila pelo Control Room.
    executionMessage:
        string;

    // ========================================================
    // PESQUISA
    // ========================================================

    search:
        string;


    onSearchChange:
        (
            value: string
        ) => void;


    // ========================================================
    // CONTADORES
    // ========================================================

    // Quantidade total de projetos ativos.
    projectCount:
        number;


    // Quantidade total de projetos presentes na Lixeira.
    trashProjectCount:
        number;


    // Quantidade atualmente visível no Kanban após pesquisa.
    kanbanProjectCount:
        number;


    // ========================================================
    // NAVEGAÇÃO / AÇÕES
    // ========================================================

    onShowProjects:
        () => void;


    onShowKanban:
        () => void | Promise<void>;


    onOpenTrash:
        () => void | Promise<void>;


    onBackFromTrash:
        () => void | Promise<void>;


    onCreateProject:
        () => void;


    onImportProject:
        () => void;
}


// ============================================================
// COMPONENTE
// ============================================================

function DevelopmentProjectToolbar({
    viewMode,
    showTrash,
    creationOpen,

    canViewTrash,
    canCreateDevelopment,

    error,
    executionMessage,

    search,
    onSearchChange,

    projectCount,
    trashProjectCount,
    kanbanProjectCount,

    onShowProjects,
    onShowKanban,
    onOpenTrash,
    onBackFromTrash,
    onCreateProject,
    onImportProject,
}: DevelopmentProjectToolbarProps) {

    // ========================================================
    // TÍTULO DA ÁREA
    // ========================================================

    const title =
        showTrash
            ? t("Lixeira de projetos")
            : (
                viewMode === "kanban"
                    ? t("Workflow de desenvolvimento")
                    : t("Projetos de automação")
            );


    // ========================================================
    // DESCRIÇÃO DA ÁREA
    // ========================================================

    const description =
        showTrash
            ? t("Projetos removidos que ainda podem ser restaurados.")
            : (
                viewMode === "kanban"
                    ? t("Acompanhe e mova os projetos entre as etapas oficiais do desenvolvimento.")
                    : t("Workspaces editáveis usados para desenvolvimento e testes.")
            );


    // ========================================================
    // PLACEHOLDER DA PESQUISA
    // ========================================================

    const searchPlaceholder =
        showTrash
            ? t("Pesquisar na Lixeira...")
            : (
                viewMode === "kanban"
                    ? t("Pesquisar no Kanban...")
                    : t("Pesquisar projetos...")
            );


    // ========================================================
    // CONTADOR
    // ========================================================

    const count =
        showTrash
            ? trashProjectCount
            : (
                viewMode === "kanban"
                    ? kanbanProjectCount
                    : projectCount
            );


    const countLabel =
        showTrash
            ? t("na lixeira")
            : (
                viewMode === "kanban"
                    ? t("no quadro")
                    : "projetos"
            );


    // ========================================================
    // RENDERIZAÇÃO
    // ========================================================

    return (
        <>
            {/* =================================================
                CABEÇALHO DO PAINEL
            ================================================= */}

            <div className="content-panel-header ui-panel-header">

                {/* =============================================
                    IDENTIFICAÇÃO DA ÁREA
                ============================================= */}

                <div className="section-heading-group ui-panel-header__identity">

                    <div className="section-icon ui-panel-header__icon">

                        <Folder
                            size={18}
                            strokeWidth={1.8}
                        />

                    </div>


                    <div>

                        <h2>
                            {title}
                        </h2>


                        <p>
                            {description}
                        </p>

                    </div>

                </div>


                {/* =============================================
                    AÇÕES
                ============================================= */}

                <div className="panel-header-meta development-toolbar-actions ui-panel-header__actions">

                    {showTrash ? (

                        // =========================================
                        // LIXEIRA
                        // =========================================

                        <Button
                            onClick={() => {
                                void onBackFromTrash();
                            }}
                        >

                            <ArrowLeft
                                size={15}
                                strokeWidth={1.9}
                            />

                            {t("Voltar aos projetos")}

                        </Button>

                    ) : (

                        // =========================================
                        // PROJETOS ATIVOS
                        // =========================================

                        <>
                            {/* =================================
                                SELETOR PROJETOS / KANBAN
                            ================================= */}

                            <div className="development-view-switcher" role="group" aria-label={t("Visualização do desenvolvimento")}>

                                <button
                                    type="button"
                                    aria-pressed={viewMode === "projects"}

                                    onClick={
                                        onShowProjects
                                    }

                                >
                                    <span className="development-view-switcher__icon"><LayoutGrid size={15} strokeWidth={1.9} aria-hidden="true" /></span>
                                    <span>{t("Projetos")}</span>
                                    <small>{projectCount}</small>
                                </button>


                                <button
                                    type="button"
                                    aria-pressed={viewMode === "kanban"}

                                    onClick={() => {
                                        void onShowKanban();
                                    }}

                                >
                                    <span className="development-view-switcher__icon"><Columns3 size={15} strokeWidth={1.9} aria-hidden="true" /></span>
                                    <span>{t("Kanban")}</span>
                                    <small>{kanbanProjectCount}</small>
                                </button>

                                {canViewTrash && (
                                    <button
                                        type="button"
                                        aria-pressed="false"
                                        onClick={() => void onOpenTrash()}
                                    >
                                        <span className="development-view-switcher__icon"><Trash2 size={15} strokeWidth={1.9} aria-hidden="true" /></span>
                                        <span>{t("Lixeira")}</span>
                                        <small>{trashProjectCount}</small>
                                    </button>
                                )}

                            </div>


                            {/* =================================
                                IMPORTAR PROJETO
                            ================================= */}

                            {canCreateDevelopment && (
                                <Button
                                    disabled={creationOpen}
                                    onClick={
                                        onImportProject
                                    }
                                >
                                    <Upload
                                        size={15}
                                        strokeWidth={1.9}
                                    />

                                    {t("Importar projeto")}
                                </Button>
                            )}


                            {/* =================================
                                NOVO PROJETO
                            ================================= */}

                            {canCreateDevelopment && (

                                <Button
                                    variant="primary"
                                    onClick={
                                        onCreateProject
                                    }
                                >

                                    <Plus
                                        size={15}
                                        strokeWidth={2}
                                    />

                                    {t("Novo projeto")}

                                </Button>
                            )}

                        </>
                    )}

                </div>

            </div>


            {/* =================================================
                FEEDBACK DA PÁGINA
            ================================================= */}

            {error && (
                <FeedbackBanner
                    tone="error"
                    title={t("A operação de desenvolvimento não foi concluída")}
                    message={error}
                    hint={t("Seu trabalho local foi preservado. Revise os dados, permissões e tente novamente.")}
                />
            )}


            {executionMessage && (
                <FeedbackBanner
                    tone="success"
                    title={t("Operação confirmada pelo Control Room")}
                    message={executionMessage}
                />
            )}


            {/* =================================================
                PESQUISA
            ================================================= */}

            {!creationOpen && <div className="development-toolbar-search">
                <SearchField
                    label={searchPlaceholder}
                    containerClassName="development-toolbar-search__field"
                    value={search}
                    placeholder={searchPlaceholder}
                    onValueChange={onSearchChange}
                />


                {/* =============================================
                    CONTADOR
                ============================================= */}

                <div className="panel-header-meta development-count">
                    <span className="panel-count">
                        {count}
                    </span>

                    <span className="panel-count-label">
                        {countLabel}
                    </span>
                </div>

            </div>}
        </>
    );
}


export default DevelopmentProjectToolbar;
