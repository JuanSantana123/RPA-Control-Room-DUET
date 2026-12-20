// ============================================================
// SAVANNAZ BABOON - AGENTES - ABA "SERVIDORES MCP"
// ============================================================
//
// AITools:view vê; AITools:create cria e mexe só nos próprios;
// AITools:manage mexe em todos (o servidor manda can_edit em cada
// um). Servidores MCP de fora que os agentes
// chamam pelas máquinas de IA (Cheetah). Nada fica fixo no código:
// qualquer servidor MCP entra aqui.
//
// - Local (comando): a máquina de IA abre o programa (ex.: npx ...).
//   Login: nenhum, ou variáveis de ambiente vindas do Vault.
// - Remoto (URL): Streamable HTTP. Login: nenhum, token do Vault,
//   app da empresa (client credentials) ou conta de cada pessoa
//   (OAuth, conectada em "Contas conectadas").
//
// Segredos ficam só no Vault: aqui vão nomes de campos.
// Testar conecta numa máquina, lê as ferramentas e guarda a lista.
// Cada ferramenta começa em "Pede aprovação"; quem gerencia decide.
// As dicas do servidor (só lê / apaga) só informam.
// Excluir: só servidor sem agentes, com confirmação digitada.
// ============================================================

import { ArrowRight, CircleCheck, KeyRound, Pencil, Plug, Plus, RefreshCw, Server, Trash2, Unplug, Wrench } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    AiDeviceOption,
    McpAuthMode,
    McpServerItem,
    McpServerSave,
    McpToolPolicy,
    McpTransport,
    VaultCredentialOption,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextAreaField } from "../../ui/TextAreaField";
import { TextField } from "../../ui/TextField";
import { AgentActionMenu, AgentCard, AgentCatalogBar, AgentChip, AgentHeaderActions, AgentMeter, AgentSummary, type AgentViewMode } from "./agentUi";
import AssistantFormDialog from "./AssistantFormDialog";
import { CheckList } from "./AssistantFormParts";
import { formatAssistantDate } from "./assistantFormat";
import { MCP_POLICY_LABELS, mcpAnnotationHint, mcpReturnUri } from "./mcpFormat";

const MCP_VERSIONS = ["2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26"];

const TRANSPORT_LABELS: Record<McpTransport, string> = {
    stdio: "Local (comando na máquina de IA)",
    http: "Remoto (URL)",
};

const AUTH_LABELS: Record<McpAuthMode, string> = {
    none: "Sem login",
    vault: "Credencial do Vault",
    client_credentials: "App da empresa (client credentials)",
    oauth_user: "Conta de cada pessoa (OAuth)",
};

function linesOf(text: string): string[] {
    return text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
}

// "NOME=valor" por linha. O "=" separa só a primeira vez.
function parsePairs(text: string, what: string): { value: Record<string, string>; error: string } {
    const value: Record<string, string> = {};
    for (const line of linesOf(text)) {
        const at = line.indexOf("=");
        if (at <= 0) return { value, error: `${what}: use NOME=valor, um por linha.` };
        value[line.slice(0, at).trim()] = line.slice(at + 1).trim();
    }
    return { value, error: "" };
}

function formatPairs(map: Record<string, string> | null | undefined): string {
    return Object.entries(map ?? {}).map(([key, val]) => `${key}=${val}`).join("\n");
}

function authText(auth: Record<string, unknown>, key: string): string {
    const value = auth[key];
    return typeof value === "string" ? value : "";
}

function urlError(text: string, required: boolean): string {
    const value = text.trim();
    if (!value) return required ? "Obrigatório." : "";
    return /^https?:\/\/[^\s]+$/i.test(value) ? "" : "Use um endereço que comece com http:// ou https://.";
}

// Cadastro inteiro a partir do item salvo; o salvar substitui tudo.
function saveFromItem(item: McpServerItem): McpServerSave {
    return {
        name: item.name,
        description: item.description,
        transport: item.transport,
        command: item.command,
        args: item.args,
        env: item.env,
        url: item.url,
        headers: item.headers,
        auth_mode: item.auth_mode,
        auth: item.auth,
        vault_credential_id: item.vault_credential_id,
        secret_env: item.secret_env,
        timeout_seconds: item.timeout_seconds,
        protocol_version: null,
        device_ids: item.device_ids,
        tool_policies: null,
    };
}

function FieldSelect({
    id,
    label,
    description,
    value,
    options,
    placeholder,
    onChange,
}: {
    id: string;
    label: string;
    description?: string;
    value: string;
    options: Array<{ value: string; label: string }>;
    placeholder: string;
    onChange: (value: string) => void;
}) {
    return (
        <div className="ui-field">
            <label className="ui-field__label" htmlFor={id}>{label}</label>
            <PremiumSelect id={id} aria-label={label} value={value} onChange={(event) => onChange(event.target.value)}>
                <option value="">{placeholder}</option>
                {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
            </PremiumSelect>
            {description && <p className="ui-field__description">{description}</p>}
        </div>
    );
}

function McpServerDialog({
    current,
    credentials,
    credentialsError,
    aiDevices,
    onSave,
    onClose,
}: {
    current: McpServerItem | null;
    credentials: VaultCredentialOption[] | null;
    credentialsError: string;
    aiDevices: AiDeviceOption[];
    onSave: (payload: McpServerSave) => Promise<void>;
    onClose: () => void;
}) {
    const auth0 = current?.auth ?? {};
    const [name, setName] = useState(current?.name ?? "");
    const [description, setDescription] = useState(current?.description ?? "");
    const [transport, setTransport] = useState<McpTransport>(current?.transport ?? "http");
    const [command, setCommand] = useState(current?.command ?? "");
    const [argsText, setArgsText] = useState((current?.args ?? []).join("\n"));
    const [envText, setEnvText] = useState(formatPairs(current?.env));
    const [url, setUrl] = useState(current?.url ?? "");
    const [headersText, setHeadersText] = useState(formatPairs(current?.headers));
    const [authMode, setAuthMode] = useState<McpAuthMode>(current?.auth_mode ?? "none");
    const [credentialId, setCredentialId] = useState<number | null>(current?.vault_credential_id ?? null);
    const [secretEnvText, setSecretEnvText] = useState(formatPairs(current?.secret_env));
    const [tokenField, setTokenField] = useState(authText(auth0, "token_field"));
    const [header, setHeader] = useState(authText(auth0, "header"));
    const [prefix, setPrefix] = useState(authText(auth0, "prefix"));
    const [secretField, setSecretField] = useState(authText(auth0, "client_secret_field"));
    const [authorizationEndpoint, setAuthorizationEndpoint] = useState(authText(auth0, "authorization_endpoint"));
    const [tokenEndpoint, setTokenEndpoint] = useState(authText(auth0, "token_endpoint"));
    const [clientId, setClientId] = useState(authText(auth0, "client_id"));
    const [scopesText, setScopesText] = useState(Array.isArray(auth0.scopes) ? (auth0.scopes as string[]).join(" ") : "");
    const [resource, setResource] = useState(authText(auth0, "resource"));
    const [redirectUri, setRedirectUri] = useState(authText(auth0, "redirect_uri"));
    const [timeoutText, setTimeoutText] = useState(String(current?.timeout_seconds ?? 60));
    const [version, setVersion] = useState(current?.protocol_version ?? "");
    const [deviceIds, setDeviceIds] = useState<string[]>(current?.device_ids ?? []);
    const [discovering, setDiscovering] = useState(false);
    const [discoverMessage, setDiscoverMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);

    const local = transport === "stdio";
    const credential = (credentials ?? []).find((item) => item.id === credentialId) ?? null;
    const fieldOptions = (credential?.fields ?? []).map((field) => ({ value: field, label: field }));
    const envParsed = parsePairs(envText, "Variáveis de ambiente");
    const headersParsed = parsePairs(headersText, "Cabeçalhos");
    const secretEnvParsed = parsePairs(secretEnvText, "Variáveis do Vault");
    const timeout = Number(timeoutText);
    const timeoutError = Number.isInteger(timeout) && timeout >= 1 && timeout <= 3600 ? "" : "Use de 1 a 3600 segundos.";
    const urlProblem = local ? "" : urlError(url, true);
    const needsCredential = authMode === "vault" || authMode === "client_credentials";

    const authIncomplete = (() => {
        if (authMode === "none") return false;
        if (needsCredential && !credentialId) return true;
        if (authMode === "vault") return local ? Object.keys(secretEnvParsed.value).length === 0 || Boolean(secretEnvParsed.error) : !tokenField;
        if (authMode === "client_credentials") return !secretField || Boolean(urlError(tokenEndpoint, true)) || !clientId.trim();
        return Boolean(urlError(authorizationEndpoint, true)) || Boolean(urlError(tokenEndpoint, true)) || !clientId.trim()
            || Boolean(urlError(redirectUri, false));
    })();

    const incomplete = !name.trim() || Boolean(timeoutError) || authIncomplete
        || (local ? !command.trim() || Boolean(envParsed.error) : Boolean(urlProblem) || Boolean(headersParsed.error));

    const changeTransport = (next: McpTransport) => {
        setTransport(next);
        if (next === "stdio" && authMode !== "none" && authMode !== "vault") setAuthMode("none");
    };

    const discover = async () => {
        setDiscovering(true);
        setDiscoverMessage(null);
        try {
            const result = await baboonAssistantsApi.discoverMcpLogin({ url: url.trim(), agent_id: deviceIds[0] ?? null });
            if (!result.ok) {
                setDiscoverMessage({ tone: "error", text: result.message || "O servidor não informou como fazer login." });
                return;
            }
            if (result.authorization_endpoint) setAuthorizationEndpoint(result.authorization_endpoint);
            if (result.token_endpoint) setTokenEndpoint(result.token_endpoint);
            if (result.resource) setResource(result.resource);
            if (result.scopes_supported?.length && !scopesText.trim()) setScopesText(result.scopes_supported.join(" "));
            const notes = ["Endereços preenchidos. Confira antes de salvar."];
            if (result.pkce_s256 === false) notes.push("O servidor não anunciou PKCE S256; o login pode falhar.");
            if (result.registration_endpoint) notes.push("O servidor aceita cadastro automático de app, mas o Lion usa o ID do app informado aqui.");
            setDiscoverMessage({ tone: "success", text: notes.join(" ") });
        } catch (err) {
            setDiscoverMessage({ tone: "error", text: getApiErrorMessage(err, "Não foi possível descobrir o login.") });
        } finally {
            setDiscovering(false);
        }
    };

    const payload = (): McpServerSave => {
        const auth: Record<string, unknown> = {};
        if (authMode === "vault" && !local) {
            auth.token_field = tokenField;
            if (header.trim()) auth.header = header.trim();
            if (prefix) auth.prefix = prefix;
        }
        if (authMode === "client_credentials" || authMode === "oauth_user") {
            if (secretField) auth.client_secret_field = secretField;
            auth.token_endpoint = tokenEndpoint.trim();
            auth.client_id = clientId.trim();
            const scopes = scopesText.split(/[\s,]+/).filter(Boolean);
            if (scopes.length) auth.scopes = scopes;
            if (resource.trim()) auth.resource = resource.trim();
        }
        if (authMode === "oauth_user") {
            auth.authorization_endpoint = authorizationEndpoint.trim();
            if (redirectUri.trim()) auth.redirect_uri = redirectUri.trim();
        }
        const usesCredential = authMode !== "none" && credentialId !== null;
        return {
            name: name.trim(),
            description: description.trim() || null,
            transport,
            command: local ? command.trim() : null,
            args: local ? linesOf(argsText) : [],
            env: local ? envParsed.value : {},
            url: local ? null : url.trim(),
            headers: local ? {} : headersParsed.value,
            auth_mode: authMode,
            auth,
            vault_credential_id: usesCredential ? credentialId : null,
            secret_env: authMode === "vault" && local ? secretEnvParsed.value : {},
            timeout_seconds: timeout,
            protocol_version: version,
            device_ids: deviceIds,
            tool_policies: null,
        };
    };

    const credentialSelect = (optional: boolean) => (
        <>
            {credentialsError && <p className="mcp-role-picker__warning" role="status">{credentialsError}</p>}
            <FieldSelect
                id="assistant-mcp-credential"
                label={optional ? "Credencial do Vault (opcional)" : "Credencial do Vault"}
                description="Só o nome dos campos aparece aqui. O valor fica no Vault e vai cifrado para a máquina na hora da chamada."
                value={credentialId === null ? "" : String(credentialId)}
                options={(credentials ?? []).map((item) => ({ value: String(item.id), label: item.name }))}
                placeholder={optional ? "Sem credencial" : "Escolha a credencial"}
                onChange={(value) => setCredentialId(value ? Number(value) : null)}
            />
        </>
    );

    return (
        <AssistantFormDialog
            idPrefix="assistant-mcp-server"
            eyebrow={current ? "Editar servidor MCP" : "Novo servidor MCP"}
            title={current ? current.name : "Cadastrar servidor MCP"}
            description="Depois de salvar, use Testar para ler as ferramentas e escolha o que cada uma pode fazer."
            submitLabel={current ? "Salvar servidor" : "Cadastrar servidor"}
            errorTitle="Servidor MCP não salvo"
            submitDisabled={incomplete}
            wide
            onClose={onClose}
            onSubmit={() => onSave(payload())}
        >
            <TextField id="assistant-mcp-name" label="Nome" maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            <TextField id="assistant-mcp-description" label="Descrição (opcional)" maxLength={500} value={description} onChange={(event) => setDescription(event.target.value)} />
            <div className="ui-field">
                <label className="ui-field__label" htmlFor="assistant-mcp-transport">Tipo</label>
                <PremiumSelect
                    id="assistant-mcp-transport"
                    aria-label="Tipo"
                    value={transport}
                    onChange={(event) => changeTransport(event.target.value === "stdio" ? "stdio" : "http")}
                >
                    <option value="http">{TRANSPORT_LABELS.http}</option>
                    <option value="stdio">{TRANSPORT_LABELS.stdio}</option>
                </PremiumSelect>
                <p className="ui-field__description">
                    {local
                        ? "A máquina de IA abre o programa a cada chamada. O programa (node, python...) precisa estar instalado nela."
                        : "Servidor MCP com endereço (Streamable HTTP). A máquina de IA precisa alcançar o endereço."}
                </p>
            </div>

            {local ? (
                <>
                    <TextField
                        id="assistant-mcp-command"
                        label="Comando"
                        placeholder="npx"
                        maxLength={300}
                        required
                        autoComplete="off"
                        spellCheck={false}
                        value={command}
                        onChange={(event) => setCommand(event.target.value)}
                    />
                    <TextAreaField
                        id="assistant-mcp-args"
                        label="Argumentos (um por linha)"
                        rows={3}
                        spellCheck={false}
                        value={argsText}
                        onChange={(event) => setArgsText(event.target.value)}
                    />
                    <TextAreaField
                        id="assistant-mcp-env"
                        label="Variáveis de ambiente (NOME=valor, uma por linha)"
                        description="Sem segredos aqui: senhas e tokens vêm do Vault, no login."
                        rows={3}
                        spellCheck={false}
                        value={envText}
                        error={envParsed.error}
                        onChange={(event) => setEnvText(event.target.value)}
                    />
                </>
            ) : (
                <>
                    <TextField
                        id="assistant-mcp-url"
                        label="URL do servidor"
                        placeholder="https://servidor/mcp"
                        maxLength={500}
                        required
                        autoComplete="off"
                        spellCheck={false}
                        value={url}
                        error={url ? urlProblem : ""}
                        onChange={(event) => setUrl(event.target.value)}
                    />
                    <TextAreaField
                        id="assistant-mcp-headers"
                        label="Cabeçalhos fixos (Nome=valor, um por linha)"
                        description="Sem segredos aqui: tokens vêm do Vault, no login."
                        rows={2}
                        spellCheck={false}
                        value={headersText}
                        error={headersParsed.error}
                        onChange={(event) => setHeadersText(event.target.value)}
                    />
                </>
            )}

            <div className="ui-field">
                <label className="ui-field__label" htmlFor="assistant-mcp-auth">Login</label>
                <PremiumSelect
                    id="assistant-mcp-auth"
                    aria-label="Login"
                    value={authMode}
                    onChange={(event) => setAuthMode(event.target.value as McpAuthMode)}
                >
                    <option value="none">{AUTH_LABELS.none}</option>
                    <option value="vault">{AUTH_LABELS.vault}</option>
                    {!local && <option value="client_credentials">{AUTH_LABELS.client_credentials}</option>}
                    {!local && <option value="oauth_user">{AUTH_LABELS.oauth_user}</option>}
                </PremiumSelect>
                <p className="ui-field__description">
                    {authMode === "oauth_user"
                        ? "Cada pessoa entra com a própria conta em Contas conectadas. O servidor vê só o que a pessoa pode ver."
                        : authMode === "client_credentials"
                            ? "O Lion pede um token com o ID e o segredo do app. Todos usam a mesma conta do app."
                            : authMode === "vault"
                                ? local ? "Os campos da credencial viram variáveis de ambiente do programa." : "Um campo da credencial vai como token no cabeçalho."
                                : "O servidor não pede login."}
                </p>
            </div>

            {authMode === "vault" && (
                <>
                    {credentialSelect(false)}
                    {local ? (
                        <TextAreaField
                            id="assistant-mcp-secret-env"
                            label="Variáveis vindas do Vault (VARIAVEL=campo, uma por linha)"
                            description={credential ? `Campos desta credencial: ${credential.fields.join(", ") || "nenhum"}.` : "Escolha a credencial para ver os campos."}
                            rows={3}
                            spellCheck={false}
                            value={secretEnvText}
                            error={secretEnvParsed.error}
                            onChange={(event) => setSecretEnvText(event.target.value)}
                        />
                    ) : (
                        <>
                            <FieldSelect
                                id="assistant-mcp-token-field"
                                label="Campo do token"
                                value={tokenField}
                                options={fieldOptions}
                                placeholder="Escolha o campo"
                                onChange={setTokenField}
                            />
                            <TextField
                                id="assistant-mcp-header"
                                label="Cabeçalho (opcional)"
                                description="Vazio usa Authorization."
                                placeholder="Authorization"
                                maxLength={128}
                                autoComplete="off"
                                spellCheck={false}
                                value={header}
                                onChange={(event) => setHeader(event.target.value)}
                            />
                            <TextField
                                id="assistant-mcp-prefix"
                                label="Prefixo (opcional)"
                                description="Texto antes do token. Vazio usa Bearer."
                                placeholder="Bearer "
                                maxLength={40}
                                autoComplete="off"
                                spellCheck={false}
                                value={prefix}
                                onChange={(event) => setPrefix(event.target.value)}
                            />
                        </>
                    )}
                </>
            )}

            {authMode === "oauth_user" && (
                <div className="ui-field">
                    <span className="ui-field__label">Descobrir login</span>
                    <p className="ui-field__description">
                        Pergunta ao servidor os endereços de login (pela máquina de IA). Precisa da URL do servidor.
                    </p>
                    <div>
                        <Button variant="secondary" size="sm" busy={discovering} loadingLabel="Descobrindo" disabled={Boolean(urlProblem)} onClick={() => void discover()}>
                            Descobrir login
                        </Button>
                    </div>
                    {discoverMessage && (
                        <FeedbackBanner
                            tone={discoverMessage.tone}
                            title={discoverMessage.tone === "success" ? "Login encontrado" : "Login não encontrado"}
                            message={discoverMessage.text}
                            onDismiss={() => setDiscoverMessage(null)}
                        />
                    )}
                </div>
            )}

            {(authMode === "client_credentials" || authMode === "oauth_user") && (
                <>
                    {authMode === "oauth_user" && (
                        <TextField
                            id="assistant-mcp-authorization-endpoint"
                            label="Endereço de login"
                            maxLength={500}
                            required
                            autoComplete="off"
                            spellCheck={false}
                            value={authorizationEndpoint}
                            error={authorizationEndpoint ? urlError(authorizationEndpoint, true) : ""}
                            onChange={(event) => setAuthorizationEndpoint(event.target.value)}
                        />
                    )}
                    <TextField
                        id="assistant-mcp-token-endpoint"
                        label="Endereço do token"
                        maxLength={500}
                        required
                        autoComplete="off"
                        spellCheck={false}
                        value={tokenEndpoint}
                        error={tokenEndpoint ? urlError(tokenEndpoint, true) : ""}
                        onChange={(event) => setTokenEndpoint(event.target.value)}
                    />
                    <TextField
                        id="assistant-mcp-client-id"
                        label="ID do app"
                        maxLength={500}
                        required
                        autoComplete="off"
                        spellCheck={false}
                        value={clientId}
                        onChange={(event) => setClientId(event.target.value)}
                    />
                    {credentialSelect(authMode === "oauth_user")}
                    <FieldSelect
                        id="assistant-mcp-secret-field"
                        label={authMode === "oauth_user" ? "Campo do segredo do app (opcional)" : "Campo do segredo do app"}
                        description={authMode === "oauth_user" ? "Só se o app foi registrado com segredo." : undefined}
                        value={secretField}
                        options={fieldOptions}
                        placeholder={authMode === "oauth_user" ? "Sem segredo" : "Escolha o campo"}
                        onChange={setSecretField}
                    />
                    <TextField
                        id="assistant-mcp-scopes"
                        label="Escopos (opcional)"
                        description="Separados por espaço."
                        maxLength={2000}
                        autoComplete="off"
                        spellCheck={false}
                        value={scopesText}
                        onChange={(event) => setScopesText(event.target.value)}
                    />
                    <TextField
                        id="assistant-mcp-resource"
                        label="Recurso (opcional)"
                        description="Endereço do recurso protegido (RFC 8707). Vazio usa a URL do servidor."
                        maxLength={500}
                        autoComplete="off"
                        spellCheck={false}
                        value={resource}
                        onChange={(event) => setResource(event.target.value)}
                    />
                    {authMode === "oauth_user" && (
                        <TextField
                            id="assistant-mcp-redirect-uri"
                            label="Endereço de retorno (opcional)"
                            description={`Registre no app o endereço de retorno. Vazio usa ${mcpReturnUri()}.`}
                            placeholder={mcpReturnUri()}
                            maxLength={500}
                            autoComplete="off"
                            spellCheck={false}
                            value={redirectUri}
                            error={urlError(redirectUri, false)}
                            onChange={(event) => setRedirectUri(event.target.value)}
                        />
                    )}
                </>
            )}

            <TextField
                id="assistant-mcp-timeout"
                label="Tempo limite (segundos)"
                inputMode="numeric"
                maxLength={4}
                required
                value={timeoutText}
                error={timeoutError}
                onChange={(event) => setTimeoutText(event.target.value)}
            />
            <FieldSelect
                id="assistant-mcp-version"
                label="Versão do MCP"
                description="Vazio: o Lion tenta a mais nova e cai para as anteriores se o servidor pedir."
                value={version}
                options={MCP_VERSIONS.map((item) => ({ value: item, label: item }))}
                placeholder="O Lion escolhe"
                onChange={setVersion}
            />
            <CheckList<string, { id: string; name: string }>
                legend="Máquinas de IA"
                hint="Onde o servidor roda. Nenhuma marcada: usa as máquinas do agente que chamar."
                empty="Nenhuma máquina com Função IA. Cadastre em Dispositivos."
                items={[
                    ...aiDevices.map((device) => ({ id: device.agent_id, name: device.name })),
                    ...deviceIds.filter((id) => !aiDevices.some((device) => device.agent_id === id)).map((id) => ({ id, name: id })),
                ]}
                selected={deviceIds}
                onChange={setDeviceIds}
                noteFor={(item) => {
                    const device = aiDevices.find((entry) => entry.agent_id === item.id);
                    if (!device) return "Não tem mais Função IA: desmarque.";
                    return device.available ? "" : "Fora do ar agora.";
                }}
            />
        </AssistantFormDialog>
    );
}

function McpToolsDialog({ current, onSave, onClose }: {
    current: McpServerItem;
    onSave: (payload: McpServerSave) => Promise<void>;
    onClose: () => void;
}) {
    // Sem can_edit, o diálogo só mostra o que já foi escolhido.
    const readOnly = !current.can_edit;
    const [policies, setPolicies] = useState<Record<string, McpToolPolicy>>(
        () => Object.fromEntries(current.tools.map((tool) => [tool.name, tool.policy])),
    );
    return (
        <AssistantFormDialog
            idPrefix="assistant-mcp-tools"
            eyebrow="Ferramentas do servidor MCP"
            title={current.name}
            description="Desligada: nenhum agente usa. Pode usar: roda direto. Pede aprovação: só roda com Pode agir ligado e depois de Aprovar no chat."
            submitLabel="Salvar ferramentas"
            errorTitle="Ferramentas não salvas"
            wide
            onClose={onClose}
            onSubmit={readOnly ? undefined : () => onSave({ ...saveFromItem(current), tool_policies: policies })}
        >
            <ul className="mcp-tool-list">
                {current.tools.map((tool) => {
                    const hint = mcpAnnotationHint(tool.annotations);
                    const id = `assistant-mcp-policy-${tool.name.replace(/[^A-Za-z0-9_-]/g, "_")}`;
                    return (
                        <li key={tool.name} className="mcp-tool-row">
                            <div className="mcp-tool-row__identity">
                                <strong>{tool.title || tool.name}</strong>
                                <code>{tool.name}</code>
                                {tool.description && <p>{tool.description}</p>}
                                {hint && <p>{readOnly ? `Dica do servidor: ${hint}.` : `Dica do servidor: ${hint}. Quem decide é a escolha ao lado.`}</p>}
                            </div>
                            <div className="mcp-tool-row__actions">
                                {readOnly ? <span>{MCP_POLICY_LABELS[tool.policy]}</span> : (
                                    <PremiumSelect
                                        id={id}
                                        aria-label={`O que ${tool.name} pode fazer`}
                                        value={policies[tool.name] ?? "act"}
                                        onChange={(event) => setPolicies((prev) => ({ ...prev, [tool.name]: event.target.value as McpToolPolicy }))}
                                    >
                                        <option value="off">{MCP_POLICY_LABELS.off}</option>
                                        <option value="read">{MCP_POLICY_LABELS.read}</option>
                                        <option value="act">{MCP_POLICY_LABELS.act}</option>
                                    </PremiumSelect>
                                )}
                            </div>
                        </li>
                    );
                })}
            </ul>
        </AssistantFormDialog>
    );
}

type McpTab = "all" | "local" | "remote" | "untested";

const ICON_DATA = /^data:image\/(png|jpeg|webp);base64,/;

/** Ícone que o próprio servidor mandou; sem ele (ou se não abrir), o mesmo genérico para todos. */
function McpServerIcon({ src }: { src?: string | null }) {
    const [failed, setFailed] = useState(false);
    if (!src || failed || !ICON_DATA.test(src)) return <Plug size={22} strokeWidth={1.8} />;
    return <img className="mcp-server-icon" src={src} alt="" width={28} height={28} onError={() => setFailed(true)} />;
}

export default function AssistantMcpServersPanel({ canCreate }: { canCreate: boolean }) {
    const { confirm, notify } = useInteraction();
    const [editing, setEditing] = useState<McpServerItem | "new" | null>(null);
    const [toolsOf, setToolsOf] = useState<McpServerItem | null>(null);
    const [testingId, setTestingId] = useState<number | null>(null);
    const [actionError, setActionError] = useState("");
    const [tab, setTab] = useState<McpTab>("all");
    const [query, setQuery] = useState("");
    const [view, setView] = useState<AgentViewMode>("grid");
    const servers = useMcpResource(baboonAssistantsApi.listMcpServers, {
        enabled: true,
        errorMessage: "Não foi possível carregar os servidores MCP.",
    });
    const credentials = useMcpResource(baboonAssistantsApi.listVaultCredentials, {
        enabled: canCreate,
        errorMessage: "Não foi possível carregar as credenciais do Vault.",
    });
    const aiDevices = useMcpResource(baboonAssistantsApi.aiDeviceOptions, {
        enabled: canCreate,
        errorMessage: "Não foi possível carregar as máquinas de IA.",
    });
    const list = servers.data ?? [];

    const put = (saved: McpServerItem) => {
        servers.replace((current) => {
            const others = (current ?? []).filter((entry) => entry.id !== saved.id);
            return [...others, saved].sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
        });
    };

    const openDialog = (target: McpServerItem | "new") => {
        void credentials.reload();
        void aiDevices.reload();
        setEditing(target);
    };

    const test = async (item: McpServerItem) => {
        setTestingId(item.id);
        setActionError("");
        try {
            const result = await baboonAssistantsApi.testMcpServer(item.id, {});
            if (!result.ok) {
                setActionError(result.message || "O servidor MCP não respondeu como esperado.");
            } else {
                notify({
                    title: "Servidor MCP funcionando",
                    message: result.machine ? `${result.message} Máquina: ${result.machine}.` : result.message,
                    tone: "success",
                });
            }
            await servers.reload();
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível testar o servidor MCP."));
        } finally {
            setTestingId(null);
        }
    };

    const remove = async (item: McpServerItem) => {
        if (item.used_by.length > 0) {
            setActionError(`Tire o servidor destes agentes antes de excluir: ${item.used_by.map((agent) => agent.name).join(", ")}.`);
            return;
        }
        const accepted = await confirm({
            title: "Excluir servidor MCP?",
            description: "O cadastro, as escolhas das ferramentas e as contas conectadas das pessoas neste servidor serão apagados. Não dá para desfazer.",
            detail: item.name,
            confirmLabel: "Excluir servidor",
            tone: "danger",
            requireText: { expected: item.name, label: "Digite o nome do servidor para confirmar" },
        });
        if (!accepted) return;
        setActionError("");
        try {
            await baboonAssistantsApi.deleteMcpServer(item.id);
            servers.replace((current) => (current ?? []).filter((entry) => entry.id !== item.id));
            notify({ title: "Servidor MCP excluído", message: item.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível excluir o servidor MCP."));
        }
    };

    const counts = {
        all: list.length,
        local: list.filter((item) => item.transport === "stdio").length,
        remote: list.filter((item) => item.transport !== "stdio").length,
        untested: list.filter((item) => !item.tools_updated_at).length,
    };
    const activeTools = list.reduce((sum, item) => sum + item.tools.filter((tool) => tool.policy !== "off").length, 0);
    const needle = query.trim().toLocaleLowerCase("pt-BR");
    const visible = list.filter((item) => {
        if (tab === "local" && item.transport !== "stdio") return false;
        if (tab === "remote" && item.transport === "stdio") return false;
        if (tab === "untested" && item.tools_updated_at) return false;
        if (!needle) return true;
        return [item.name, item.description ?? "", item.url ?? "", item.command ?? ""]
            .some((value) => value.toLocaleLowerCase("pt-BR").includes(needle));
    });
    const filtered = tab !== "all" || needle.length > 0;

    return (
        <section className="agent-page-section" aria-label="Servidores MCP">
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" busy={servers.loading} loadingLabel="Atualizando" onClick={() => void servers.reload()}>
                    <RefreshCw size={15} aria-hidden="true" />Atualizar
                </Button>
                {canCreate && (
                    <Button variant="primary" size="sm" onClick={() => openDialog("new")}>
                        <Plus size={15} aria-hidden="true" />Novo servidor
                    </Button>
                )}
            </AgentHeaderActions>
            <p className="agent-page-lead">Ferramentas de fora que os agentes chamam pelas máquinas de IA. Cada ferramenta começa pedindo aprovação.</p>
            {servers.error && (
                <FeedbackBanner
                    tone="error"
                    title="Servidores MCP desatualizados"
                    message={servers.error}
                    action={{ label: "Tentar de novo", onClick: servers.reload, busy: servers.loading }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title="Ação não concluída" message={actionError} onDismiss={() => setActionError("")} />}

            {list.length > 0 && (
                <AgentSummary
                    label="Resumo dos servidores MCP"
                    metrics={[
                        { label: counts.all === 1 ? "Servidor" : "Servidores", value: counts.all, icon: <Server size={22} strokeWidth={1.8} /> },
                        { label: "Testados", value: counts.all - counts.untested, icon: <CircleCheck size={22} strokeWidth={1.8} /> },
                        { label: "Ferramentas ativas", value: activeTools, icon: <Wrench size={22} strokeWidth={1.8} /> },
                    ]}
                />
            )}

            {list.length > 0 && (
                <AgentCatalogBar<McpTab>
                    tabsLabel="Filtrar servidores"
                    tabs={[
                        { id: "all", label: "Todos", count: counts.all },
                        { id: "local", label: "Locais", count: counts.local },
                        { id: "remote", label: "Remotos", count: counts.remote },
                        { id: "untested", label: "Não testados", count: counts.untested },
                    ]}
                    activeTab={tab}
                    onTabChange={setTab}
                    searchLabel="Buscar servidor"
                    searchPlaceholder="Pesquisar servidores..."
                    query={query}
                    onQueryChange={setQuery}
                    view={view}
                    onViewChange={setView}
                />
            )}

            {!servers.loading && !servers.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<Unplug size={20} strokeWidth={1.8} />}
                    title="Nenhum servidor MCP"
                    description={canCreate ? "Cadastre um servidor MCP (local ou por URL) para os agentes usarem as ferramentas dele." : "Ninguém cadastrou um servidor MCP ainda."}
                    action={canCreate ? <Button variant="primary" size="sm" onClick={() => openDialog("new")}><Plus size={15} aria-hidden="true" />Novo servidor</Button> : undefined}
                />
            ) : !servers.loading && visible.length === 0 && filtered ? (
                <EmptyState
                    compact
                    icon={<Unplug size={20} strokeWidth={1.8} />}
                    title="Nenhum servidor com esses filtros"
                    description="Mude a busca ou a aba para ver mais servidores."
                    action={<Button variant="secondary" size="sm" onClick={() => { setTab("all"); setQuery(""); }}>Limpar filtros</Button>}
                />
            ) : (
                <ul className={`agent-grid agent-grid--${view}`} aria-busy={servers.loading} aria-label="Servidores MCP">
                    {visible.map((item) => {
                        const enabled = item.tools.filter((tool) => tool.policy !== "off").length;
                        const machines = (item.device_ids ?? []).length;
                        const usedBy = item.used_by ?? [];
                        return (
                            <AgentCard
                                key={item.id}
                                className="mcp-server-card"
                                busy={testingId === item.id}
                                icon={<McpServerIcon key={item.icon ?? ""} src={item.icon} />}
                                title={item.name}
                                description={item.description}
                                status={item.tools_updated_at
                                    ? { label: "Testado", tone: "success" }
                                    : { label: "Não testado", tone: "warning" }}
                                menu={item.can_edit ? (
                                    <AgentActionMenu
                                        label={`Mais ações de ${item.name}`}
                                        items={[
                                            { label: "Editar servidor", icon: <Pencil size={15} aria-hidden="true" />, onSelect: () => openDialog(item) },
                                            { label: "Excluir", icon: <Trash2 size={15} aria-hidden="true" />, danger: true, onSelect: () => void remove(item) },
                                        ]}
                                    />
                                ) : undefined}
                                details={(
                                    <div className="agent-entity__chips">
                                        <AgentChip>{item.transport === "stdio" ? "Local (stdio)" : "Remoto (HTTP)"}</AgentChip>
                                        <AgentChip icon={<Server size={13} aria-hidden="true" />}>
                                            {machines === 1 ? "1 máquina" : `${machines} máquinas`}
                                        </AgentChip>
                                        <AgentChip icon={<KeyRound size={13} aria-hidden="true" />}>{AUTH_LABELS[item.auth_mode]}</AgentChip>
                                        {item.protocol_version && <AgentChip>{`MCP ${item.protocol_version}`}</AgentChip>}
                                    </div>
                                )}
                                extra={(
                                    <>
                                        {item.tools_updated_at
                                            ? <AgentMeter label="Ferramentas ativas" name={item.name} value={enabled} total={item.tools.length} />
                                            : <p className="agent-entity__note">Teste a conexão para ler as ferramentas.</p>}
                                        {view === "list" && (
                                            <dl className="agent-entity__facts">
                                                <div><dt>{item.transport === "stdio" ? "Comando" : "Endereço"}</dt><dd><code>{item.transport === "stdio" ? [item.command, ...item.args].join(" ") : item.url}</code></dd></div>
                                                {item.vault_credential_name && <div><dt>Credencial</dt><dd>{item.vault_credential_name}</dd></div>}
                                                <div><dt>Ferramentas</dt><dd>{item.tools_updated_at ? `Lidas em ${formatAssistantDate(item.tools_updated_at)}` : "Teste para ler as ferramentas"}</dd></div>
                                                <div><dt>Usado por</dt><dd>{usedBy.length > 0 ? usedBy.map((agent) => agent.name).join(", ") : "Nenhum agente"}</dd></div>
                                            </dl>
                                        )}
                                    </>
                                )}
                                primary={item.can_edit ? (
                                    <Button
                                        variant="primary"
                                        size="sm"
                                        aria-label={`Testar conexão de ${item.name}`}
                                        busy={testingId === item.id}
                                        loadingLabel="Testando"
                                        onClick={() => void test(item)}
                                    >
                                        <Plug size={15} aria-hidden="true" />Testar conexão
                                    </Button>
                                ) : undefined}
                                actions={item.can_edit ? (
                                    <Button
                                        variant="secondary"
                                        size="sm"
                                        aria-label={`Gerenciar ${item.name}`}
                                        onClick={() => item.tools.length > 0 ? setToolsOf(item) : openDialog(item)}
                                    >
                                        Gerenciar<ArrowRight size={15} aria-hidden="true" />
                                    </Button>
                                ) : item.tools.length > 0 ? (
                                    <Button
                                        variant="secondary"
                                        size="sm"
                                        aria-label={`Ver ferramentas de ${item.name}`}
                                        onClick={() => setToolsOf(item)}
                                    >
                                        Ver ferramentas<ArrowRight size={15} aria-hidden="true" />
                                    </Button>
                                ) : undefined}
                            />
                        );
                    })}
                </ul>
            )}

            {editing && (aiDevices.data || aiDevices.error) && (
                <McpServerDialog
                    current={editing === "new" ? null : editing}
                    credentials={credentials.data}
                    credentialsError={credentials.error}
                    aiDevices={aiDevices.data ?? []}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createMcpServer(payload)
                            : await baboonAssistantsApi.updateMcpServer(editing.id, payload);
                        put(saved);
                        setEditing(null);
                        notify({
                            title: editing === "new" ? "Servidor MCP cadastrado" : "Servidor MCP salvo",
                            message: editing === "new" ? `${saved.name}. Agora use Testar para ler as ferramentas.` : saved.name,
                            tone: "success",
                        });
                    }}
                />
            )}

            {toolsOf && (
                <McpToolsDialog
                    current={toolsOf}
                    onClose={() => setToolsOf(null)}
                    onSave={async (payload) => {
                        const saved = await baboonAssistantsApi.updateMcpServer(toolsOf.id, payload);
                        put(saved);
                        setToolsOf(null);
                        notify({ title: "Ferramentas salvas", message: saved.name, tone: "success" });
                    }}
                />
            )}
        </section>
    );
}
