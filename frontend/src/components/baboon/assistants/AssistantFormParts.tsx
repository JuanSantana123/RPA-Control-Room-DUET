// ============================================================
// SAVANNAZ BABOON - AGENTES - PEÇAS DOS FORMULÁRIOS
// ============================================================
//
// Lista de marcar e bloco de passo, iguais no formulário de antes
// (7 passos) e no editor novo (7 seções).
// ============================================================

import type { ReactNode } from "react";
import { t } from "../../../i18n/index.ts";

export function CheckList<K extends number | string, T extends { id: K; name: string }>({
    legend,
    hint,
    empty,
    items,
    selected,
    onChange,
    isDisabled,
    noteFor,
}: {
    legend: string;
    hint: string;
    empty: string;
    items: T[];
    selected: K[];
    onChange: (next: K[]) => void;
    isDisabled?: (item: T) => boolean;
    noteFor?: (item: T) => string;
}) {
    return (
        <fieldset className="mcp-role-picker">
            <legend>{legend}</legend>
            <p className="mcp-role-picker__hint">{hint}</p>
            {items.length === 0 ? (
                <p className="mcp-role-picker__hint">{empty}</p>
            ) : (
                <div className="mcp-role-picker__options">
                    {items.map((item) => (
                        <label key={item.id} className="mcp-role-option">
                            <input
                                type="checkbox"
                                disabled={!selected.includes(item.id) && Boolean(isDisabled?.(item))}
                                checked={selected.includes(item.id)}
                                onChange={(event) => onChange(
                                    event.target.checked
                                        ? [...selected, item.id]
                                        : selected.filter((id) => id !== item.id),
                                )}
                            />
                            <span>
                                {item.name}
                                {noteFor?.(item) && <small className="assistant-option-note">{noteFor(item)}</small>}
                            </span>
                        </label>
                    ))}
                </div>
            )}
        </fieldset>
    );
}

export function FormStep({ number, title, hint, children }: { number: number; title: string; hint?: string; children: ReactNode }) {
    return (
        <section className="assistant-step" aria-label={t("Passo {number}: {title}", { number, title })}>
            <h3 className="assistant-step__title">
                <span className="assistant-step__number" aria-hidden="true">{number}</span>
                {title}
            </h3>
            {hint && <p className="assistant-step__hint">{hint}</p>}
            {children}
        </section>
    );
}
