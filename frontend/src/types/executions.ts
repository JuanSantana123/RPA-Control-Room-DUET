// ============================================================
// SAVANNAZ CORE - EXECUTIONS - TYPES
// ============================================================
//
// Contratos compartilhados do domínio de Execuções.
//
// Este módulo centraliza as estruturas utilizadas pela página
// de Execuções, hooks e componentes visuais.
//
// Responsabilidade:
// - representar uma execução retornada pelo Control Room.
//
// Este arquivo NÃO:
// - realiza chamadas HTTP;
// - contém estado React;
// - formata dados;
// - renderiza componentes.
//
// A interface abaixo preserva o contrato anteriormente
// declarado diretamente em pages/Executions.tsx.
// ============================================================


/**
 * Representa uma execução de Robot registrada pelo
 * Control Room.
 */
export interface Execution {

    // Identificação da execução.
    id: number;


    // ========================================================
    // ROBOT
    // ========================================================

    // Identificação permanente do Robot.
    robot_id: number | null;
    robot_version: number | null;
    project_id: number | null;
    source_type: string;

    // Nome do Robot.
    robot_name: string;

    // Nome do arquivo/pacote executado.
    filename: string;


    // ========================================================
    // AGENT
    // ========================================================

    // Identificação técnica do Agent responsável.
    agent_id: string;

    // Nome apresentado para o Agent.
    agent_name: string;

    schedule_id: number | null;
    schedule_run_id: string | null;


    // ========================================================
    // USUÁRIO
    // ========================================================

    // Usuário que iniciou a execução.
    user_id: number | null;

    // Username/login do usuário.
    username: string | null;

    // Nome amigável do usuário.
    user_name: string | null;


    // ========================================================
    // LOCALIZAÇÃO DO ROBOT
    // ========================================================

    // Caminho completo da pasta onde o Robot está cadastrado.
    // null representa a pasta raiz.
    folder_name: string | null;


    // ========================================================
    // PROCESSO / STATUS
    // ========================================================

    // PID do processo no Agent, quando disponível.
    pid: number | null;

    // Status atual da execução.
    status: string;

    // Ordenação operacional enquanto aguarda na fila.
    priority: "low" | "normal" | "high" | "urgent";
    queued_at: string | null;
    queue_position: number | null;

    // Por que ainda espera. Nulo até a fila avaliar a execução.
    queue_wait?: ExecutionQueueWait | null;


    // ========================================================
    // DATAS
    // ========================================================

    // Momento em que a execução foi iniciada.
    started_at: string | null;

    // Momento em que a execução foi finalizada.
    finished_at: string | null;


    // ========================================================
    // ERRO
    // ========================================================

    // Mensagem registrada quando ocorre erro.
    error_message: string | null;
}


// ============================================================
// MOTIVO DA ESPERA NA FILA
// ============================================================

export interface ExecutionQueueWait {
    reason:
        | "agent_offline"
        | "agent_maintenance"
        | "agent_workload_role"
        | "agent_unreachable"
        | "agent_status_http_error"
        | "agent_invalid_json"
        | "agent_busy"
        | "agent_reserved"
        | "unknown";

    // Execução que ocupa a máquina, quando conhecida.
    execution_id: number | null;

    // Falso quando a máquina segura uma execução já encerrada aqui.
    execution_active: boolean;
}


// ============================================================
// LIBERAR MÁQUINA
// ============================================================

export interface ExecutionReleaseResponse {
    status: "success" | "error";
    message: string;
    agent_id: string;
    execution_id: number;
    release_status: "released" | "stopping" | "database_only" | null;
    execution_status: string | null;
}
