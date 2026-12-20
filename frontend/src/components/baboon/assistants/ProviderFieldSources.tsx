// ============================================================
// SAVANNAZ BABOON - PROVEDOR DE IA: DE ONDE VÊM OS VALORES
// ============================================================
//
// - ProviderKeyFields: a chave de API é digitada ou vem de um
//   campo de uma credencial do Cofre.
// - VariableInsert: escreve {{global:NOME}} no campo, no ponto
//   do cursor. O Lion troca pelo valor só na hora de usar.
//
// A tela só recebe nomes (credencial, campo, variável). Nenhum
// valor chega aqui.
// ============================================================

import type { GlobalVariableOption, VaultCredentialOption } from "../../../types/baboonAssistants";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import type { KeyChoice, KeyOwner } from "./providerKeyChoice";
import { t } from "../../../i18n/index.ts";

export function ProviderKeyFields({
    current,
    choice,
    credentials,
    credentialsError,
    onChange,
    secretLabel = t("Chave de API"),
    typedHint = t("Só se o provedor pedir. Servidores locais costumam não pedir. No molde, ela entra onde estiver escrito {chave}."),
    fieldHint = t("No molde, a chave entra onde estiver escrito {chave}."),
}: {
    current: KeyOwner | null;
    choice: KeyChoice;
    credentials: VaultCredentialOption[] | null;
    credentialsError: string;
    onChange: (choice: KeyChoice) => void;
    // Banco de vetores PostgreSQL usa "Senha" e outras dicas.
    secretLabel?: string;
    typedHint?: string;
    fieldHint?: string;
}) {
    const secretLower = secretLabel.toLocaleLowerCase();
    const hasTypedKey = Boolean(current?.has_api_key && !current.vault_field_name);
    const replacesTypedKey = hasTypedKey && choice.source === "credential";
    const list = credentials ?? [];
    const fields = list.find((item) => item.id === choice.credentialId)?.fields ?? [];
    const credentialListed = list.some((item) => item.id === choice.credentialId);

    const chooseCredential = (id: number | null) => {
        const options = list.find((item) => item.id === id)?.fields ?? [];
        onChange({ ...choice, credentialId: id, fieldName: options.length === 1 ? options[0] ?? "" : "" });
    };

    return (
        <>
            <div className="ui-field">
                <label className="ui-field__label" htmlFor="assistant-provider-key-source">{secretLabel}</label>
                <PremiumSelect
                    id="assistant-provider-key-source"
                    aria-label={t("De onde vem a {secretLower}", { secretLower })}
                    value={choice.source}
                    onChange={(event) => onChange({ ...choice, source: event.target.value === "credential" ? "credential" : "typed" })}
                >
                    <option value="typed">{t("Digitar a {secretLower} aqui (ou sem {secretLower})", { secretLower })}</option>
                    <option value="credential">{t("Usar uma credencial do Cofre")}</option>
                </PremiumSelect>
                <p className="ui-field__description">
                    {t("Com credencial, trocar a {secretLower} no Cofre já vale no próximo uso, sem mexer neste cadastro.", { secretLower })}
                </p>
            </div>
            {choice.source === "typed" ? (
                <TextField
                    id="assistant-provider-key"
                    label={t("{secretLabel} digitada (opcional)", { secretLabel })}
                    description={hasTypedKey
                        ? t("Há uma {secretLower} salva. Deixe vazio para manter; preencha só para trocar.", { secretLower })
                        : typedHint}
                    type="password"
                    autoComplete="new-password"
                    spellCheck={false}
                    maxLength={400}
                    value={choice.typed}
                    onChange={(event) => onChange({ ...choice, typed: event.target.value })}
                />
            ) : (
                <>
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-provider-credential">{t("Credencial do Cofre")}</label>
                        <PremiumSelect
                            id="assistant-provider-credential"
                            aria-label={t("Credencial do Cofre com a {secretLower}", { secretLower })}
                            value={choice.credentialId === null ? "" : String(choice.credentialId)}
                            onChange={(event) => chooseCredential(event.target.value ? Number(event.target.value) : null)}
                        >
                            <option value="">{t("Escolha a credencial")}</option>
                            {choice.credentialId !== null && !credentialListed && (
                                <option value={choice.credentialId}>{current?.vault_credential_name ?? t("Credencial atual")}</option>
                            )}
                            {list.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                        </PremiumSelect>
                        <p className="ui-field__description">
                            {credentialsError || t("Só credenciais de automação. O valor nunca aparece nesta tela.")}
                        </p>
                    </div>
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-provider-credential-field">{t("Campo com a {secretLower}", { secretLower })}</label>
                        <PremiumSelect
                            id="assistant-provider-credential-field"
                            aria-label={t("Campo da credencial com a {secretLower}", { secretLower })}
                            value={choice.fieldName}
                            disabled={choice.credentialId === null}
                            onChange={(event) => onChange({ ...choice, fieldName: event.target.value })}
                        >
                            <option value="">{t("Escolha o campo")}</option>
                            {choice.fieldName && !fields.includes(choice.fieldName) && (
                                <option value={choice.fieldName}>
                                    {credentials ? t("{fieldName} (não existe mais)", { fieldName: choice.fieldName }) : choice.fieldName}
                                </option>
                            )}
                            {fields.map((field) => <option key={field} value={field}>{field}</option>)}
                        </PremiumSelect>
                        <p className="ui-field__description">
                            {replacesTypedKey
                                ? t("Ao salvar, a {secretLower} digitada antes é apagada e vale a do Cofre.", { secretLower })
                                : fieldHint}
                        </p>
                    </div>
                </>
            )}
        </>
    );
}

export function VariableInsert({
    id,
    fieldLabel,
    variables,
    disabledReason,
    onInsert,
}: {
    id: string;
    fieldLabel: string;
    variables: GlobalVariableOption[];
    disabledReason?: string;
    onInsert: (text: string) => void;
}) {
    if (variables.length === 0) return null;
    return (
        <div className="assistant-variable-insert">
            <PremiumSelect
                id={id}
                aria-label={t("Inserir variável global em {fieldLabel}", { fieldLabel })}
                value=""
                disabled={Boolean(disabledReason)}
                onChange={(event) => {
                    if (event.target.value) onInsert(`{{global:${event.target.value}}}`);
                }}
            >
                <option value="">{t("Inserir variável global")}</option>
                {variables.map((item) => (
                    <option key={item.name} value={item.name}>{item.hidden ? t("{name} (escondida)", { name: item.name }) : item.name}</option>
                ))}
            </PremiumSelect>
            {disabledReason && <p className="ui-field__description">{disabledReason}</p>}
        </div>
    );
}
