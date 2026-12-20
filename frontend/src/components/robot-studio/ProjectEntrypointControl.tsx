// ============================================================
// SAVANNAZ CORE - ROBOT STUDIO - ENTRYPOINT CONTROL
// ============================================================
// Componente puramente visual. Usa somente tokens já existentes
// do Studio; não cria paleta própria.
// ============================================================

import type {
    ProjectEntrypointState,
} from "../../services/projectEntrypointApi";
import PremiumSelect from "../ui/PremiumSelect";
import { t } from "../../i18n/index.ts";

interface ProjectEntrypointControlProps {
    state: ProjectEntrypointState | null;
    pythonFiles: string[];
    loading: boolean;
    saving: boolean;
    canWrite: boolean;
    onChange: (
        path: string
    ) => void | Promise<void>;
}

export default function ProjectEntrypointControl({
    state,
    pythonFiles,
    loading,
    saving,
    canWrite,
    onChange,
}: ProjectEntrypointControlProps) {
    const path =
        state?.entrypoint_path || "main.py";

    const missing = Boolean(
        state &&
        (!state.valid || !state.exists)
    );

    const hasCurrentOption =
        pythonFiles.includes(path);

    return (
        <label
            title={
                missing
                    ? t("O arquivo de entrada configurado não existe. Selecione outro .py antes de executar ou publicar.")
                    : t("Arquivo Python usado na execução oficial do projeto")
            }
            style={{
                display: "flex",
                alignItems: "center",
                gap: 7,
                minWidth: 0,
                color: missing
                    ? "var(--studio-warning)"
                    : "var(--studio-text-secondary)",
                fontSize: 12,
            }}
        >
            <span
                style={{
                    whiteSpace: "nowrap",
                }}
            >
                {t("Entrada")}
            </span>

            <PremiumSelect
                className="studio-entrypoint-select"
                value={path}
                disabled={
                    loading ||
                    saving ||
                    !canWrite
                }
                onChange={(event) => {
                    void onChange(
                        event.target.value
                    );
                }}
                aria-label={t("Arquivo de entrada do projeto")}
            >
                {!hasCurrentOption && (
                    <option value={path}>
                        {path}
                        {missing
                            ? ` ${t("(não encontrado)")}`
                            : ""}
                    </option>
                )}

                {pythonFiles.map((file) => (
                    <option
                        key={file}
                        value={file}
                    >
                        {file}
                    </option>
                ))}
            </PremiumSelect>
        </label>
    );
}
