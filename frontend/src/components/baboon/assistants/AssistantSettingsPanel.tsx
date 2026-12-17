// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - ABA "CONFIGURAÇÕES"
// ============================================================
//
// Somente Assistants:manage. Limites que valem para todos os
// assistentes do modo ferramentas (a IA do Lion chama as funções
// das fontes). Um assistente pode ter exceção própria para
// consultas e tempo total, no editor dele.
//
// Os tetos são o máximo que qualquer valor pode ter. Ficam
// travados: para mudar, "Liberar edição" pede confirmação
// digitada e o servidor exige de novo a frase ao salvar. A
// mudança fica na auditoria.
// ============================================================

import { Lock, LockOpen, RefreshCw, Settings2 } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AssistantSettings, AssistantSettingsSave } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import { TextField } from "../../ui/TextField";
import { formatAssistantDate } from "./assistantFormat";

const CEILINGS_CONFIRMATION = "ALTERAR LIMITES";

type NumberKey = Exclude<keyof AssistantSettingsSave, "confirmation">;

const DEFAULT_FIELDS: Array<{ key: NumberKey; label: string; description: string; min: number }> = [
    {
        key: "max_tool_calls",
        label: "Consultas às fontes por pergunta",
        description: "Quantas vezes a IA pode chamar as funções das fontes para responder uma pergunta.",
        min: 1,
    },
    {
        key: "call_timeout_seconds",
        label: "Tempo por chamada à IA (segundos)",
        description: "Quanto a máquina de IA espera cada resposta do provedor. Não pode passar do tempo total.",
        min: 5,
    },
    {
        key: "answer_deadline_seconds",
        label: "Tempo total da pergunta (segundos)",
        description: "Tempo máximo para a pergunta inteira, somando consultas e respostas da IA.",
        min: 10,
    },
    {
        key: "max_response_mb",
        label: "Tamanho máximo da resposta da IA (MB)",
        description: "Respostas maiores são recusadas.",
        min: 1,
    },
    {
        key: "questions_per_minute",
        label: "Perguntas por minuto, por pessoa",
        description: "Acima disso, a pessoa espera um pouco antes de perguntar de novo.",
        min: 1,
    },
];

const SOURCE_FIELDS: Array<{ key: NumberKey; label: string; description: string; min: number }> = [
    {
        key: "source_tool_timeout_seconds",
        label: "Tempo de uma função da Fonte (segundos)",
        description: "Quanto a máquina de IA deixa cada função de uma Fonte rodar antes de encerrar.",
        min: 5,
    },
    {
        key: "source_answer_timeout_seconds",
        label: "Tempo da Fonte que responde sozinha (segundos)",
        description: "Para Fontes que respondem a pergunta inteira, sem a IA do provedor.",
        min: 5,
    },
    {
        key: "source_download_timeout_seconds",
        label: "Tempo para baixar um arquivo da Fonte (segundos)",
        description: "Quanto a máquina de IA espera a Fonte entregar um arquivo citado.",
        min: 5,
    },
];

const CEILING_FIELDS: Array<{ key: NumberKey; label: string; min: number }> = [
    { key: "ceiling_tool_calls", label: "Máximo de consultas por pergunta", min: 1 },
    { key: "ceiling_deadline_seconds", label: "Máximo de tempo total (segundos)", min: 10 },
    { key: "ceiling_response_mb", label: "Máximo de tamanho da resposta (MB)", min: 1 },
];

const ALL_KEYS: NumberKey[] = [...DEFAULT_FIELDS, ...SOURCE_FIELDS, ...CEILING_FIELDS].map((field) => field.key);

function toForm(settings: AssistantSettings): Record<NumberKey, string> {
    return Object.fromEntries(ALL_KEYS.map((key) => [key, String(settings[key])])) as Record<NumberKey, string>;
}

function fieldError(text: string, min: number): string {
    const trimmed = text.trim();
    if (!trimmed) return "Preencha este campo.";
    return /^\d+$/.test(trimmed) && Number(trimmed) >= min ? "" : `Use um número inteiro a partir de ${min}.`;
}

function SettingsForm({ settings, onSaved }: { settings: AssistantSettings; onSaved: (saved: AssistantSettings) => void }) {
    const { confirm, notify } = useInteraction();
    const [form, setForm] = useState(() => toForm(settings));
    const [unlocked, setUnlocked] = useState(false);
    const [saving, setSaving] = useState(false);
    const [saveError, setSaveError] = useState("");

    const min = Object.fromEntries([...DEFAULT_FIELDS, ...SOURCE_FIELDS, ...CEILING_FIELDS].map((field) => [field.key, field.min])) as Record<NumberKey, number>;
    const errors = Object.fromEntries(ALL_KEYS.map((key) => [key, fieldError(form[key], min[key])])) as Record<NumberKey, string>;
    const hasErrors = ALL_KEYS.some((key) => errors[key]);
    const changed = ALL_KEYS.some((key) => form[key].trim() !== String(settings[key]));
    const ceilingsChanged = CEILING_FIELDS.some(({ key }) => form[key].trim() !== String(settings[key]));

    const set = (key: NumberKey, value: string) => setForm((current) => ({ ...current, [key]: value }));

    const unlock = async () => {
        const accepted = await confirm({
            title: "Liberar edição dos tetos?",
            description: "Os tetos protegem o Lion de perguntas que demoram demais, consultam demais ou trazem respostas enormes. Valores altos prendem o servidor por mais tempo e podem aumentar o custo do provedor de IA. A mudança fica registrada na auditoria.",
            confirmLabel: "Liberar edição",
            tone: "danger",
            requireText: { expected: CEILINGS_CONFIRMATION, label: `Digite ${CEILINGS_CONFIRMATION} para confirmar` },
        });
        if (accepted) setUnlocked(true);
    };

    const lock = () => {
        setUnlocked(false);
        setForm((current) => ({
            ...current,
            ...Object.fromEntries(CEILING_FIELDS.map(({ key }) => [key, String(settings[key])])),
        }));
    };

    const save = async () => {
        setSaving(true);
        setSaveError("");
        const payload = Object.fromEntries(ALL_KEYS.map((key) => [key, Number(form[key].trim())])) as Record<NumberKey, number>;
        try {
            const saved = await baboonAssistantsApi.saveSettings({
                ...payload,
                confirmation: ceilingsChanged ? CEILINGS_CONFIRMATION : null,
            });
            notify({ title: "Configurações salvas", message: "Valem a partir da próxima pergunta.", tone: "success" });
            onSaved(saved);
        } catch (err) {
            setSaveError(getApiErrorMessage(err, "Não foi possível salvar as configurações."));
        } finally {
            setSaving(false);
        }
    };

    return (
        <div className="assistant-settings">
            {saveError && <FeedbackBanner tone="error" title="Configurações não salvas" message={saveError} onDismiss={() => setSaveError("")} />}

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-defaults">
                <h3 id="assistant-settings-defaults">Valores padrão</h3>
                <p>Valem para todos os assistentes do modo ferramentas. No editor de um assistente dá para usar outro número de consultas ou de tempo total.</p>
                {DEFAULT_FIELDS.map((field) => (
                    <TextField
                        key={field.key}
                        id={`assistant-settings-${field.key}`}
                        label={field.label}
                        description={field.description}
                        inputMode="numeric"
                        maxLength={6}
                        required
                        value={form[field.key]}
                        error={errors[field.key]}
                        onChange={(event) => set(field.key, event.target.value)}
                    />
                ))}
            </section>

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-sources">
                <h3 id="assistant-settings-sources">Tempos das Fontes</h3>
                <p>Limite de cada execução de uma Fonte. Ao passar dele, a execução é encerrada e a vaga da máquina fica livre.</p>
                {SOURCE_FIELDS.map((field) => (
                    <TextField
                        key={field.key}
                        id={`assistant-settings-${field.key}`}
                        label={field.label}
                        description={field.description}
                        inputMode="numeric"
                        maxLength={6}
                        required
                        value={form[field.key]}
                        error={errors[field.key]}
                        onChange={(event) => set(field.key, event.target.value)}
                    />
                ))}
            </section>

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-ceilings">
                <h3 id="assistant-settings-ceilings">Tetos</h3>
                <p>O máximo que qualquer valor pode ter, aqui ou num assistente. Ficam travados para evitar mudança por engano.</p>
                {unlocked && (
                    <FeedbackBanner
                        tone="warning"
                        title="Edição dos tetos liberada"
                        message="Valores altos prendem o servidor por mais tempo e podem aumentar o custo do provedor de IA. Ao salvar, a mudança fica na auditoria."
                    />
                )}
                {CEILING_FIELDS.map((field) => (
                    <TextField
                        key={field.key}
                        id={`assistant-settings-${field.key}`}
                        label={field.label}
                        inputMode="numeric"
                        maxLength={6}
                        required={unlocked}
                        readOnly={!unlocked}
                        description={unlocked ? undefined : "Travado. Use Liberar edição para mudar."}
                        className={unlocked ? undefined : "assistant-settings__locked"}
                        value={form[field.key]}
                        error={unlocked ? errors[field.key] : ""}
                        onChange={(event) => set(field.key, event.target.value)}
                    />
                ))}
                <div className="assistant-settings__actions">
                    {unlocked ? (
                        <Button variant="secondary" size="sm" onClick={lock}>
                            <Lock size={15} aria-hidden="true" />Travar de novo
                        </Button>
                    ) : (
                        <Button variant="secondary" size="sm" onClick={() => void unlock()}>
                            <LockOpen size={15} aria-hidden="true" />Liberar edição
                        </Button>
                    )}
                </div>
            </section>

            <div className="assistant-settings__actions">
                <p className="assistant-step__hint" role="status">
                    {settings.updated_at ? `Atualizado em ${formatAssistantDate(settings.updated_at)}` : "Usando os valores de fábrica."}
                </p>
                <Button
                    variant="primary"
                    busy={saving}
                    loadingLabel="Salvando"
                    disabled={!changed || hasErrors}
                    onClick={() => void save()}
                >
                    Salvar configurações
                </Button>
            </div>
        </div>
    );
}

export default function AssistantSettingsPanel() {
    const settings = useMcpResource(baboonAssistantsApi.getSettings, {
        enabled: true,
        errorMessage: "Não foi possível carregar as configurações.",
    });

    return (
        <section className="mcp-panel" aria-labelledby="assistant-settings-title">
            <PanelHeader
                titleId="assistant-settings-title"
                title="Configurações"
                description="Limites das perguntas aos assistentes que usam a IA do Lion."
                icon={<Settings2 size={18} strokeWidth={1.8} />}
                actions={(
                    <Button variant="ghost" size="sm" busy={settings.loading} loadingLabel="Atualizando" onClick={() => void settings.reload()}>
                        <RefreshCw size={15} aria-hidden="true" />Atualizar
                    </Button>
                )}
            />
            {settings.error && (
                <FeedbackBanner
                    tone="error"
                    title="Configurações desatualizadas"
                    message={settings.error}
                    action={{ label: "Tentar de novo", onClick: settings.reload, busy: settings.loading }}
                />
            )}
            {settings.data && (
                <SettingsForm
                    key={settings.data.updated_at ?? "padrao"}
                    settings={settings.data}
                    onSaved={(saved) => settings.replace(() => saved)}
                />
            )}
        </section>
    );
}
