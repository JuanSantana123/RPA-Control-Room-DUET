// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - EDITOR
// ============================================================
//
// Modal de criação e edição de uma variável global.
//
// - o nome só é escolhido na criação: depois ele fica travado,
//   porque os Robots o leem no código (os.getenv);
// - o comentário explica para que a variável serve;
// - "Esconder valor" guarda o valor criptografado e a lista mostra
//   ••••••. Editando uma variável escondida, o campo vem vazio e,
//   se continuar vazio, o valor gravado fica. Mostrar de novo exige
//   a permissão Variables:reveal;
// - o erro do servidor (nome inválido, nome repetido, valor
//   grande demais) aparece dentro do modal, que continua aberto.
// ============================================================

import { Plus, Save, Variable, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import { getApiErrorMessage } from "../../utils/apiErrors";
import {
    VARIABLE_COMMENT_MAX_LENGTH,
    VARIABLE_NAME_MAX_LENGTH,
    VARIABLE_NAME_PATTERN,
    VARIABLE_VALUE_MAX_LENGTH,
    type GlobalVariable,
} from "../../types/variables";
import { Button, IconButton } from "../ui/Button";
import FeedbackBanner from "../ui/FeedbackBanner";
import { Switch } from "../ui/Switch";
import { TextAreaField } from "../ui/TextAreaField";
import { TextField } from "../ui/TextField";
import { t } from "../../i18n/index.ts";

export interface VariableEditorValues {
    name: string;
    /** undefined: manter o valor gravado (variável escondida sem valor novo). */
    value: string | undefined;
    comment: string;
    hidden: boolean;
}

interface VariableEditorDialogProps {
    /** Variável em edição; ausente quando é uma criação. */
    variable?: GlobalVariable;
    /** Variables:reveal: só assim uma variável escondida pode ser mostrada de novo. */
    canReveal: boolean;
    onSubmit: (values: VariableEditorValues) => Promise<void>;
    onCancel: () => void;
}

const ID_PREFIX = "variable-editor";

export default function VariableEditorDialog({ variable, canReveal, onSubmit, onCancel }: VariableEditorDialogProps) {
    const isCreate = !variable;
    const wasHidden = Boolean(variable?.hidden);
    const [name, setName] = useState(variable?.name ?? "");
    const [value, setValue] = useState(variable?.value ?? "");
    const [comment, setComment] = useState(variable?.comment ?? "");
    const [hidden, setHidden] = useState(wasHidden);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [nameTouched, setNameTouched] = useState(false);

    const dialogRef = useDialogFocus<HTMLDivElement>({
        open: true,
        onClose: onCancel,
        closeOnEscape: !busy,
    });

    const trimmedName = name.trim();
    const nameError = isCreate && nameTouched && trimmedName && !VARIABLE_NAME_PATTERN.test(trimmedName)
        ? t("Comece com uma letra e use só letras sem acento, números e _ (até 64 caracteres).")
        : undefined;
    const canSubmit = !busy && Boolean(trimmedName) && !nameError;

    const submit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setNameTouched(true);
        if (!canSubmit || (isCreate && !VARIABLE_NAME_PATTERN.test(trimmedName))) return;
        setBusy(true);
        setError("");
        try {
            const keepValue = wasHidden && value === "";
            await onSubmit({ name: trimmedName, value: keepValue ? undefined : value, comment, hidden });
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível salvar a variável.")));
            setBusy(false);
        }
    };

    return createPortal(
        <div
            className="variable-dialog-overlay ui-modal-backdrop"
            role="presentation"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget && !busy) onCancel();
            }}
        >
            <div
                ref={dialogRef}
                className="variable-dialog ui-modal-surface"
                role="dialog"
                aria-modal="true"
                aria-labelledby={`${ID_PREFIX}-title`}
                aria-describedby={`${ID_PREFIX}-description`}
                tabIndex={-1}
            >
                <header className="variable-dialog__header ui-modal-header">
                    <span className="variable-dialog__icon" aria-hidden="true">
                        <Variable size={20} strokeWidth={1.8} />
                    </span>
                    <div className="variable-dialog__heading">
                        <h2 id={`${ID_PREFIX}-title`}>{isCreate ? t("Nova variável") : t("Editar variável")}</h2>
                        <p id={`${ID_PREFIX}-description`}>
                            {isCreate
                                ? t("O nome é o mesmo que o robô lê no código: os.getenv(\"nome\").")
                                : t("A mudança vale para as próximas execuções de todos os robôs que usam esta variável.")}
                        </p>
                    </div>
                    <IconButton
                        className="variable-dialog__close"
                        label={t("Fechar edição de variável")}
                        icon={<X size={17} aria-hidden="true" />}
                        disabled={busy}
                        onClick={onCancel}
                    />
                </header>

                <form className="variable-dialog__form" onSubmit={(event) => void submit(event)}>
                    <div className="variable-dialog__body">
                        {error && <FeedbackBanner tone="error" title={t("A variável não foi salva")} message={error} />}

                        <TextField
                            id={`${ID_PREFIX}-name`}
                            label={t("Nome")}
                            description={isCreate ? t("Ex.: Financeiro_Email. O nome não pode ser mudado depois.") : t("O nome não muda: os robôs o declaram no código.")}
                            value={name}
                            required={isCreate}
                            disabled={!isCreate || busy}
                            maxLength={VARIABLE_NAME_MAX_LENGTH}
                            autoComplete="off"
                            spellCheck={false}
                            className="variable-dialog__mono"
                            error={nameError}
                            data-autofocus={isCreate ? true : undefined}
                            onBlur={() => setNameTouched(true)}
                            onChange={(event) => setName(event.target.value)}
                        />

                        <TextField
                            id={`${ID_PREFIX}-value`}
                            label={t("Valor")}
                            description={wasHidden
                                ? t("O valor atual está escondido. Deixe em branco para mantê-lo ou digite um valor novo.")
                                : t("Não guarde senhas aqui — use o Vault.")}
                            placeholder={wasHidden ? "••••••" : undefined}
                            value={value}
                            disabled={busy}
                            maxLength={VARIABLE_VALUE_MAX_LENGTH}
                            autoComplete="off"
                            spellCheck={false}
                            className="variable-dialog__mono"
                            data-autofocus={isCreate ? undefined : true}
                            onChange={(event) => setValue(event.target.value)}
                        />

                        <Switch
                            id={`${ID_PREFIX}-hidden`}
                            label={t("Esconder valor")}
                            description={wasHidden && !canReveal
                                ? t("Só quem pode revelar valores pode mostrar esta variável de novo.")
                                : t("A lista mostra •••••• e o valor fica criptografado. Os robôs recebem o valor normal.")}
                            checked={hidden}
                            disabled={busy || (wasHidden && !canReveal)}
                            onChange={(event) => setHidden(event.target.checked)}
                        />

                        <TextAreaField
                            id={`${ID_PREFIX}-comment`}
                            label={t("Comentário")}
                            description={t("Para que serve esta variável?")}
                            value={comment}
                            disabled={busy}
                            rows={3}
                            maxLength={VARIABLE_COMMENT_MAX_LENGTH}
                            counter={`${comment.length}/${VARIABLE_COMMENT_MAX_LENGTH}`}
                            onChange={(event) => setComment(event.target.value)}
                        />
                    </div>

                    <footer className="variable-dialog__actions ui-modal-footer">
                        <Button variant="ghost" onClick={onCancel} disabled={busy}>
                            {t("Cancelar")}
                        </Button>
                        <Button
                            type="submit"
                            variant="primary"
                            busy={busy}
                            loadingLabel={isCreate ? t("Criando variável") : t("Salvando variável")}
                            disabled={!canSubmit}
                        >
                            {isCreate
                                ? <Plus size={16} strokeWidth={2} aria-hidden="true" />
                                : <Save size={16} strokeWidth={1.8} aria-hidden="true" />}
                            {isCreate ? t("Criar variável") : t("Salvar")}
                        </Button>
                    </footer>
                </form>
            </div>
        </div>,
        document.body,
    );
}
