// ============================================================
// SAVANNAZ BABOON - AGENTES - ABA "CONHECIMENTO"
// ============================================================
//
// Bases de documentos que o Lion lê e busca por palavra. O agente
// que usa a base recebe os trechos achados e cita o documento.
//
// - Cada base tem 3 níveis por perfil: ler, contribuir (enviar,
//   revogar e reprocessar documentos) e promover (editar e excluir
//   a base). Quem cria a base fica com promover.
// - Documento: arquivo enviado aqui ou endereço de site. Estados:
//   pendente, processando, pronta, falha e revogada. A lista se
//   atualiza sozinha enquanto houver documento na fila.
// - Excluir a base apaga documentos e arquivos sem recuperação; só
//   depois de tirar a base de todos os agentes.
// - Busca por significado é opcional por base: quem cria ou gerencia
//   Agentes escolhe o provedor de embeddings, o modelo e o banco de
//   vetores. Trocar qualquer um refaz os vetores da base (com aviso).
//   Pasta numa máquina continua sendo uma Fonte do dev.
// ============================================================

import { Bot, BookOpen, Download, ExternalLink, FileText, Globe, Pencil, Plus, RefreshCw, RotateCcw, ShieldCheck, Sparkles, Trash2, Upload, XCircle } from "lucide-react";
import { useCallback, useMemo, useRef, useState, type FormEvent } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { usePollingTask } from "../../../hooks/async/usePollingTask";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type {
    KnowledgeBaseItem,
    KnowledgeBaseSave,
    KnowledgeDocumentItem,
    KnowledgeDocumentState,
    KnowledgeLevel,
    KnowledgeRole,
    KnowledgeSemanticOptions,
    KnowledgeVectorState,
    RoleOption,
} from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { downloadBlob } from "../../../utils/browserDownload";
import { Button, IconButton } from "../../ui/Button";
import { buttonClassName } from "../../ui/buttonClasses";
import EmptyState from "../../ui/EmptyState";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PanelHeader from "../../ui/PanelHeader";
import PremiumSelect from "../../ui/PremiumSelect";
import { TextField } from "../../ui/TextField";
import { Switch } from "../../ui/Switch";
import AssistantFormDialog from "./AssistantFormDialog";
import { AgentActionMenu, AgentCard, AgentCatalogBar, AgentChip, AgentHeaderActions } from "./agentUi";
import { formatAssistantDate, formatBytes } from "./assistantFormat";

// Mesmas faixas do servidor (baboon/knowledge_service.py).
const CHUNK_RANGE = [200, 20000] as const;
const TOP_K_RANGE = [1, 50] as const;
const DEFAULTS = { chunk_size: 1200, chunk_overlap: 150, top_k: 5 };
const POLL_MS = 4000;
const SAFE_URL = /^https?:\/\//i;

const LEVEL_LABELS: Record<KnowledgeLevel, string> = {
    ler: "Ler",
    contribuir: "Contribuir",
    promover: "Promover",
};

const STATE_LABELS: Record<KnowledgeDocumentState, string> = {
    pendente: "Na fila",
    processando: "Processando",
    pronta: "Pronta",
    falha: "Falha",
    revogada: "Revogada",
};

const STATE_TONE: Record<KnowledgeDocumentState, string> = {
    pendente: "warning",
    processando: "warning",
    pronta: "active",
    falha: "revoked",
    revogada: "off",
};

const STATE_ORDER: KnowledgeDocumentState[] = ["pronta", "pendente", "processando", "falha", "revogada"];

// Estado dos vetores (busca por significado). "desligada" não aparece.
const VECTOR_LABELS: Record<Exclude<KnowledgeVectorState, "desligada">, string> = {
    pendente: "Na fila",
    processando: "Processando",
    pronta: "Pronta",
    falha: "Falha",
};
const VECTOR_ORDER = ["pronta", "pendente", "processando", "falha"] as const;

const canContribute = (level: KnowledgeLevel | null) => level === "contribuir" || level === "promover";
const isBusy = (doc: KnowledgeDocumentItem) => doc.status === "pendente" || doc.status === "processando";
const vectorBusy = (doc: KnowledgeDocumentItem) => doc.vector_status === "pendente" || doc.vector_status === "processando";
const needsPolling = (doc: KnowledgeDocumentItem) => isBusy(doc) || vectorBusy(doc);

function countsLabel(base: KnowledgeBaseItem): string {
    const parts = STATE_ORDER
        .filter((state) => (base.documents[state] ?? 0) > 0)
        .map((state) => `${base.documents[state]} ${STATE_LABELS[state].toLowerCase()}`);
    return parts.length ? parts.join(" · ") : "Sem documentos";
}

function vectorsLabel(base: KnowledgeBaseItem): string {
    if (!base.semantic_enabled) return "Busca só por palavra";
    const parts = VECTOR_ORDER
        .filter((state) => (base.vectors[state] ?? 0) > 0)
        .map((state) => `${base.vectors[state]} ${VECTOR_LABELS[state].toLowerCase()}`);
    return `Significado: ${parts.length ? parts.join(" · ") : "sem vetores ainda"}`;
}

function semanticSummary(base: KnowledgeBaseItem): string {
    if (!base.semantic_enabled) return "Busca só por palavra.";
    const model = base.embedding_model ? ` (${base.embedding_model})` : "";
    return `Busca por palavra e por significado: ${base.embedding_provider_name ?? "provedor"}${model}, banco ${base.vector_store_name ?? "de vetores"}.`;
}

// Campo numérico opcional: vazio = padrão (criar) ou valor atual (editar).
function parseOptional(text: string): number | null | "invalid" {
    const value = text.trim();
    if (!value) return null;
    const number = Number(value);
    return Number.isInteger(number) ? number : "invalid";
}

export default function AssistantKnowledgePanel({ canCreate }: { canCreate: boolean }) {
    const { confirm, notify } = useInteraction();
    const bases = useMcpResource(baboonAssistantsApi.listKnowledgeBases, {
        enabled: true,
        errorMessage: "Não foi possível carregar as bases de conhecimento.",
    });
    // Perfis só para quem pode criar: a lista exige Assistants:create ou manage.
    const roles = useMcpResource(baboonAssistantsApi.listRoles, {
        enabled: canCreate,
        errorMessage: "Não foi possível carregar os perfis.",
    });
    // Provedores de embeddings e bancos: mesma permissão da lista de perfis.
    const semantic = useMcpResource(baboonAssistantsApi.knowledgeSemanticOptions, {
        enabled: canCreate,
        errorMessage: "Não foi possível carregar os provedores de embeddings e os bancos de vetores.",
    });
    const [query, setQuery] = useState("");
    const [tab, setTab] = useState<"all" | "semantic" | "word">("all");
    const [selectedId, setSelectedId] = useState<number | null>(null);
    const [editing, setEditing] = useState<KnowledgeBaseItem | "new" | null>(null);
    const [actionError, setActionError] = useState("");

    const list = useMemo(() => bases.data ?? [], [bases.data]);
    const filtered = useMemo(() => {
        const term = query.trim().toLocaleLowerCase("pt-BR");
        if (!term) return list;
        return list.filter((base) => `${base.name} ${base.description ?? ""}`.toLocaleLowerCase("pt-BR").includes(term));
    }, [list, query]);
    const selected = list.find((base) => base.id === selectedId) ?? null;

    const upsert = (item: KnowledgeBaseItem) => {
        bases.replace((current) => {
            const others = (current ?? []).filter((entry) => entry.id !== item.id);
            return [...others, item].sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
        });
    };

    const remove = async (base: KnowledgeBaseItem) => {
        setActionError("");
        if (base.used_by.length > 0) {
            setActionError(`Tire a base destes agentes antes de excluir: ${base.used_by.join(", ")}.`);
            return;
        }
        const accepted = await confirm({
            title: "Excluir base de conhecimento?",
            description: "Os documentos, os trechos e os arquivos guardados serão apagados. Não há como recuperar.",
            detail: base.name,
            confirmLabel: "Excluir base",
            tone: "danger",
            requireText: { expected: base.name, label: "Digite o nome da base para confirmar" },
        });
        if (!accepted) return;
        try {
            await baboonAssistantsApi.deleteKnowledgeBase(base.id);
            bases.replace((current) => (current ?? []).filter((entry) => entry.id !== base.id));
            if (selectedId === base.id) setSelectedId(null);
            notify({ title: "Base excluída", message: base.name, tone: "success" });
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível excluir a base."));
        }
    };

    const tabs = [
        { id: "all" as const, label: "Todas", count: list.length },
        { id: "semantic" as const, label: "Por significado", count: list.filter((base) => base.semantic_enabled).length },
        { id: "word" as const, label: "Só por palavra", count: list.filter((base) => !base.semantic_enabled).length },
    ];
    const visible = filtered.filter((base) => tab === "all" || (tab === "semantic") === base.semantic_enabled);
    const filtersActive = Boolean(query.trim()) || tab !== "all";

    return (
        <section className="agent-page-section" aria-label="Bases de conhecimento">
            <AgentHeaderActions>
                <Button
                    variant="ghost"
                    size="sm"
                    busy={bases.loading}
                    loadingLabel="Atualizando"
                    onClick={() => { void bases.reload(); if (canCreate) { void roles.reload(); void semantic.reload(); } }}
                >
                    <RefreshCw size={15} aria-hidden="true" />Atualizar
                </Button>
                {canCreate && (
                    <Button variant="primary" size="sm" disabled={!roles.data} onClick={() => setEditing("new")}>
                        <Plus size={15} aria-hidden="true" />Nova base
                    </Button>
                )}
            </AgentHeaderActions>
            <p className="agent-page-lead">Documentos e sites que o Lion lê. O agente que usa a base cita o documento e a página ou linha.</p>
            {(bases.error || roles.error || semantic.error) && (
                <FeedbackBanner
                    tone="error"
                    title="Bases desatualizadas"
                    message={bases.error || roles.error || semantic.error}
                    action={{
                        label: "Tentar de novo",
                        onClick: async () => {
                            await Promise.all([
                                bases.reload(),
                                canCreate ? roles.reload() : Promise.resolve(),
                                canCreate ? semantic.reload() : Promise.resolve(),
                            ]);
                        },
                    }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title="Ação não concluída" message={actionError} onDismiss={() => setActionError("")} />}
            <AgentCatalogBar
                tabsLabel="Tipo de busca"
                tabs={tabs}
                activeTab={tab}
                onTabChange={setTab}
                searchLabel="Buscar base"
                searchPlaceholder="Nome ou descrição"
                query={query}
                onQueryChange={setQuery}
            />
            {!bases.loading && !bases.error && list.length === 0 ? (
                <EmptyState
                    compact
                    icon={<BookOpen size={20} strokeWidth={1.8} />}
                    title="Nenhuma base"
                    description={canCreate ? "Crie uma base e envie os documentos." : "Nenhuma base foi liberada para o seu perfil."}
                    action={canCreate ? (
                        <Button variant="primary" size="sm" disabled={!roles.data} onClick={() => setEditing("new")}>
                            <Plus size={15} aria-hidden="true" />Nova base
                        </Button>
                    ) : undefined}
                />
            ) : visible.length === 0 && list.length > 0 ? (
                <EmptyState
                    compact
                    icon={<BookOpen size={20} strokeWidth={1.8} />}
                    title="Nenhuma base encontrada"
                    description="Tente outro nome ou outra aba."
                    action={filtersActive ? (
                        <Button variant="secondary" size="sm" onClick={() => { setQuery(""); setTab("all"); }}>Limpar filtros</Button>
                    ) : undefined}
                />
            ) : (
                <ul className="agent-grid agent-grid--grid" aria-busy={bases.loading} aria-label="Bases de conhecimento">
                    {visible.map((base) => {
                        const open = base.id === selectedId;
                        const promotes = base.my_level === "promover";
                        return (
                            <AgentCard
                                key={base.id}
                                className={`knowledge-base-card${open ? " is-selected" : ""}`}
                                icon={<BookOpen size={22} strokeWidth={1.8} />}
                                title={base.name}
                                description={base.description || countsLabel(base)}
                                status={base.semantic_enabled
                                    ? { label: "Significado", tone: "success" }
                                    : { label: "Só palavra", tone: "neutral" }}
                                menu={promotes ? (
                                    <AgentActionMenu
                                        label={`Mais ações de ${base.name}`}
                                        items={[{ label: "Excluir base", icon: <Trash2 size={15} aria-hidden="true" />, danger: true, onSelect: () => void remove(base) }]}
                                    />
                                ) : undefined}
                                details={(
                                    <div className="agent-entity__chips">
                                        <AgentChip icon={<FileText size={13} aria-hidden="true" />}>{countsLabel(base)}</AgentChip>
                                        {base.semantic_enabled && <AgentChip icon={<Sparkles size={13} aria-hidden="true" />}>{vectorsLabel(base).replace("Significado: ", "Vetores: ")}</AgentChip>}
                                        <AgentChip icon={<ShieldCheck size={13} aria-hidden="true" />}>{`Seu nível: ${base.my_level ? LEVEL_LABELS[base.my_level] : "Ler"}`}</AgentChip>
                                        <AgentChip icon={<Bot size={13} aria-hidden="true" />}>
                                            {base.used_by.length > 0 ? `${base.used_by.length} agente(s)` : "Nenhum agente usa"}
                                        </AgentChip>
                                    </div>
                                )}
                                primary={(
                                    <Button
                                        variant={open ? "primary" : "secondary"}
                                        size="sm"
                                        aria-expanded={open}
                                        aria-controls={open ? `knowledge-detail-${base.id}` : undefined}
                                        onClick={() => setSelectedId(open ? null : base.id)}
                                    >
                                        <FileText size={15} aria-hidden="true" />{open ? "Fechar" : "Documentos"}
                                    </Button>
                                )}
                                actions={promotes ? (
                                    <IconButton
                                        size="sm"
                                        label={`Editar ${base.name}`}
                                        tooltip="Editar"
                                        icon={<Pencil size={15} aria-hidden="true" />}
                                        onClick={() => setEditing(base)}
                                    />
                                ) : undefined}
                            />
                        );
                    })}
                </ul>
            )}

            {selected && (
                <section id={`knowledge-detail-${selected.id}`} className="agent-detail-panel knowledge-detail" aria-labelledby="knowledge-detail-title">
                    <BaseDetail
                        key={selected.id}
                        base={selected}
                        onEdit={() => setEditing(selected)}
                        onDelete={() => void remove(selected)}
                        onChanged={() => void bases.reload()}
                    />
                </section>
            )}

            {editing && (
                <BaseDialog
                    current={editing === "new" ? null : editing}
                    roles={roles.data}
                    semantic={canCreate ? semantic.data : null}
                    onClose={() => setEditing(null)}
                    onSave={async (payload) => {
                        const saved = editing === "new"
                            ? await baboonAssistantsApi.createKnowledgeBase(payload)
                            : await baboonAssistantsApi.updateKnowledgeBase(editing.id, payload);
                        upsert(saved);
                        setEditing(null);
                        setSelectedId(saved.id);
                        notify({ title: editing === "new" ? "Base criada" : "Base salva", message: saved.name, tone: "success" });
                    }}
                />
            )}
        </section>
    );
}

function BaseDetail({
    base,
    onEdit,
    onDelete,
    onChanged,
}: {
    base: KnowledgeBaseItem;
    onEdit: () => void;
    onDelete: () => void;
    onChanged: () => void;
}) {
    const { confirm, notify } = useInteraction();
    const loadDocs = useCallback((signal: AbortSignal) => baboonAssistantsApi.listKnowledgeDocuments(base.id, signal), [base.id]);
    const docs = useMcpResource(loadDocs, {
        enabled: true,
        errorMessage: "Não foi possível carregar os documentos.",
    });
    const [pollError, setPollError] = useState("");
    const [actionError, setActionError] = useState("");
    const [uploading, setUploading] = useState(false);
    const [siteUrl, setSiteUrl] = useState("");
    const [addingSite, setAddingSite] = useState(false);
    const [working, setWorking] = useState<number | null>(null);
    const fileInput = useRef<HTMLInputElement>(null);
    const list = docs.data ?? [];
    const contributes = canContribute(base.my_level);
    const promotes = base.my_level === "promover";
    const pending = list.some(needsPolling);

    // Enquanto houver documento na fila, relê a lista sem sobrepor
    // leituras. Erro mantém a última lista e mostra "tentar de novo".
    usePollingTask(async (signal) => {
        try {
            const fresh = await baboonAssistantsApi.listKnowledgeDocuments(base.id, signal);
            if (signal.aborted) return;
            docs.replace(() => fresh);
            setPollError("");
            if (!fresh.some(needsPolling)) onChanged();
        } catch (err) {
            if (!signal.aborted) setPollError(getApiErrorMessage(err, "Não foi possível atualizar os documentos."));
        }
    }, { enabled: pending, intervalMs: POLL_MS });

    const upsertDoc = (doc: KnowledgeDocumentItem) => {
        docs.replace((current) => {
            const others = (current ?? []).filter((entry) => entry.id !== doc.id);
            return [doc, ...others];
        });
    };

    const upload = async (files: FileList | null) => {
        const chosen = Array.from(files ?? []);
        if (!chosen.length) return;
        setActionError("");
        setUploading(true);
        let sent = 0;
        try {
            for (const file of chosen) {
                try {
                    upsertDoc(await baboonAssistantsApi.uploadKnowledgeFile(base.id, file));
                    sent += 1;
                } catch (err) {
                    setActionError(`${file.name}: ${getApiErrorMessage(err, "não foi possível enviar.")}`);
                    break;
                }
            }
        } finally {
            setUploading(false);
            if (fileInput.current) fileInput.current.value = "";
        }
        if (sent > 0) {
            notify({ title: sent === 1 ? "Arquivo enviado" : `${sent} arquivos enviados`, message: "O Lion vai ler e separar os trechos.", tone: "success" });
            onChanged();
        }
    };

    const addSite = async (event: FormEvent) => {
        event.preventDefault();
        const url = siteUrl.trim();
        if (!SAFE_URL.test(url)) {
            setActionError("O endereço do site precisa começar com http:// ou https://.");
            return;
        }
        setActionError("");
        setAddingSite(true);
        try {
            upsertDoc(await baboonAssistantsApi.addKnowledgeSite(base.id, url));
            setSiteUrl("");
            notify({ title: "Site adicionado", message: "O Lion vai abrir a página e separar os trechos.", tone: "success" });
            onChanged();
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível adicionar o site."));
        } finally {
            setAddingSite(false);
        }
    };

    const runAction = async (doc: KnowledgeDocumentItem, action: () => Promise<KnowledgeDocumentItem>, fallback: string) => {
        setActionError("");
        setWorking(doc.id);
        try {
            upsertDoc(await action());
            onChanged();
            return true;
        } catch (err) {
            setActionError(getApiErrorMessage(err, fallback));
            return false;
        } finally {
            setWorking(null);
        }
    };

    const revoke = async (doc: KnowledgeDocumentItem) => {
        const accepted = await confirm({
            title: "Revogar documento?",
            description: "Os agentes deixam de usar este documento. O arquivo continua guardado e pode voltar com Reprocessar.",
            detail: doc.title,
            confirmLabel: "Revogar",
            tone: "danger",
        });
        if (!accepted) return;
        if (await runAction(doc, () => baboonAssistantsApi.revokeKnowledgeDocument(doc.id), "Não foi possível revogar o documento.")) {
            notify({ title: "Documento revogado", message: doc.title, tone: "success" });
        }
    };

    const reprocess = (doc: KnowledgeDocumentItem) =>
        void runAction(doc, () => baboonAssistantsApi.reprocessKnowledgeDocument(doc.id), "Não foi possível reprocessar o documento.");

    const download = async (doc: KnowledgeDocumentItem) => {
        setActionError("");
        try {
            const result = await baboonAssistantsApi.downloadKnowledgeDocument(doc.id, doc.title);
            downloadBlob(result.blob, result.name);
        } catch (err) {
            setActionError(getApiErrorMessage(err, "Não foi possível baixar o documento."));
        }
    };

    return (
        <>
            <PanelHeader
                titleId="knowledge-detail-title"
                title={base.name}
                description={`Trechos de ${base.chunk_size} caracteres, ${base.chunk_overlap} repetidos entre um e outro; até ${base.top_k} trechos por pergunta.`}
                icon={<BookOpen size={18} strokeWidth={1.8} />}
                actions={(
                    <>
                        <Button variant="ghost" size="sm" busy={docs.loading} loadingLabel="Atualizando" onClick={() => void docs.reload()}>
                            <RefreshCw size={15} aria-hidden="true" />Atualizar
                        </Button>
                        {promotes && (
                            <>
                                <Button variant="secondary" size="sm" onClick={onEdit}><Pencil size={15} aria-hidden="true" />Editar</Button>
                                <Button variant="danger" size="sm" onClick={onDelete}><Trash2 size={15} aria-hidden="true" />Excluir</Button>
                            </>
                        )}
                    </>
                )}
            />
            {(docs.error || pollError) && (
                <FeedbackBanner
                    tone="error"
                    title="Documentos desatualizados"
                    message={docs.error || pollError}
                    action={{ label: "Tentar de novo", onClick: async () => { setPollError(""); await docs.reload(); } }}
                />
            )}
            {actionError && <FeedbackBanner tone="error" title="Ação não concluída" message={actionError} onDismiss={() => setActionError("")} />}
            <p className="knowledge-used-by">{semanticSummary(base)}</p>
            {base.used_by.length > 0 && <p className="knowledge-used-by">{`Usada por: ${base.used_by.join(", ")}`}</p>}

            {contributes ? (
                <div className="knowledge-add">
                    <input
                        ref={fileInput}
                        id={`knowledge-file-${base.id}`}
                        type="file"
                        multiple
                        hidden
                        accept=".pdf,.docx,.xlsx,.txt,.csv,.md,.json,.html,.htm"
                        onChange={(event) => void upload(event.target.files)}
                    />
                    <Button variant="secondary" size="sm" busy={uploading} loadingLabel="Enviando" onClick={() => fileInput.current?.click()}>
                        <Upload size={15} aria-hidden="true" />Enviar arquivos
                    </Button>
                    <form className="knowledge-add__site" onSubmit={(event) => void addSite(event)}>
                        <TextField
                            id={`knowledge-site-${base.id}`}
                            label="Endereço de site"
                            type="url"
                            inputMode="url"
                            placeholder="https://"
                            value={siteUrl}
                            onChange={(event) => setSiteUrl(event.target.value)}
                        />
                        <Button type="submit" variant="secondary" size="sm" busy={addingSite} loadingLabel="Adicionando" disabled={!siteUrl.trim()}>
                            <Globe size={15} aria-hidden="true" />Adicionar site
                        </Button>
                    </form>
                    <p className="ui-field__description">PDF, DOCX, XLSX, TXT, CSV, MD, JSON e HTML. Documento escaneado (só imagem) fica sem texto.</p>
                </div>
            ) : (
                <p className="knowledge-used-by">Seu nível nesta base é Ler: você vê os documentos, mas não envia nem muda.</p>
            )}

            {!docs.loading && !docs.error && list.length === 0 ? (
                <EmptyState
                    fill
                    icon={<BookOpen size={22} strokeWidth={1.8} />}
                    title="Nenhum documento"
                    description={contributes ? "Envie arquivos ou adicione um site." : "Ninguém enviou documentos ainda."}
                />
            ) : (
                <ul className="mcp-tool-list knowledge-doc-list" aria-busy={docs.loading} aria-live="polite">
                    {list.map((doc) => (
                        <li key={doc.id} className="mcp-tool-row knowledge-doc-row">
                            <div className="mcp-tool-row__identity">
                                <strong>{doc.title}</strong>
                                <p>
                                    {doc.kind === "site" ? `Site · ${doc.url ?? ""}` : `Arquivo · ${formatBytes(doc.size_bytes)}`}
                                    {doc.status === "pronta" ? ` · ${doc.chunk_count} trecho(s)` : ""}
                                </p>
                                {doc.status_detail && <p className="knowledge-doc-row__detail">{doc.status_detail}</p>}
                                {doc.vector_status !== "desligada" && doc.vector_detail && (
                                    <p className="knowledge-doc-row__detail">{`Significado: ${doc.vector_detail}`}</p>
                                )}
                                <p>{`Enviado ${formatAssistantDate(doc.created_at)}${doc.processed_at ? ` · Lido ${formatAssistantDate(doc.processed_at)}` : ""}`}</p>
                            </div>
                            <div className="mcp-tool-row__meta">
                                <span className={`mcp-status mcp-status--${STATE_TONE[doc.status]}`}>{STATE_LABELS[doc.status]}</span>
                                {doc.vector_status !== "desligada" && (
                                    <span className={`mcp-status mcp-status--${STATE_TONE[doc.vector_status]}`}>
                                        {`Significado: ${VECTOR_LABELS[doc.vector_status]}`}
                                    </span>
                                )}
                            </div>
                            <div className="mcp-tool-row__actions">
                                {doc.kind === "site" && doc.url && SAFE_URL.test(doc.url) ? (
                                    <a
                                        className={buttonClassName({ variant: "secondary", size: "sm" })}
                                        href={doc.url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                    >
                                        <ExternalLink size={15} aria-hidden="true" />Abrir<span className="sr-only"> (abre o site em outra aba)</span>
                                    </a>
                                ) : doc.kind === "arquivo" ? (
                                    <IconButton
                                        label={`Baixar ${doc.title}`}
                                        variant="secondary"
                                        size="sm"
                                        onClick={() => void download(doc)}
                                        icon={<Download size={15} aria-hidden="true" />}
                                    />
                                ) : null}
                                {contributes && !isBusy(doc) && (
                                    <IconButton
                                        label={`Reprocessar ${doc.title}`}
                                        variant="secondary"
                                        size="sm"
                                        busy={working === doc.id}
                                        onClick={() => reprocess(doc)}
                                        icon={<RotateCcw size={15} aria-hidden="true" />}
                                    />
                                )}
                                {contributes && !isBusy(doc) && doc.status !== "revogada" && (
                                    <IconButton
                                        label={`Revogar ${doc.title}`}
                                        variant="danger"
                                        size="sm"
                                        disabled={working === doc.id}
                                        onClick={() => void revoke(doc)}
                                        icon={<XCircle size={15} aria-hidden="true" />}
                                    />
                                )}
                            </div>
                        </li>
                    ))}
                </ul>
            )}
        </>
    );
}

function BaseDialog({
    current,
    roles,
    semantic,
    onSave,
    onClose,
}: {
    current: KnowledgeBaseItem | null;
    roles: RoleOption[] | null;
    semantic: KnowledgeSemanticOptions | null;
    onSave: (payload: KnowledgeBaseSave) => Promise<void>;
    onClose: () => void;
}) {
    const [name, setName] = useState(current?.name ?? "");
    const [description, setDescription] = useState(current?.description ?? "");
    const [chunkText, setChunkText] = useState(current ? String(current.chunk_size) : "");
    const [overlapText, setOverlapText] = useState(current ? String(current.chunk_overlap) : "");
    const [topKText, setTopKText] = useState(current ? String(current.top_k) : "");
    const [levels, setLevels] = useState<Map<number, KnowledgeLevel>>(
        () => new Map((current?.roles ?? []).map((role) => [role.role_id, role.level])),
    );

    const [semanticOn, setSemanticOn] = useState(current?.semantic_enabled ?? false);
    const [providerId, setProviderId] = useState<number | null>(current?.embedding_provider_id ?? null);
    const [model, setModel] = useState(current?.embedding_model ?? "");
    const [storeId, setStoreId] = useState<number | null>(current?.vector_store_id ?? null);

    const chunk = parseOptional(chunkText);
    const overlap = parseOptional(overlapText);
    const topK = parseOptional(topKText);
    const effectiveChunk = typeof chunk === "number" ? chunk : current?.chunk_size ?? DEFAULTS.chunk_size;
    const chunkError = chunk === "invalid" || (typeof chunk === "number" && (chunk < CHUNK_RANGE[0] || chunk > CHUNK_RANGE[1]))
        ? `Use um número inteiro de ${CHUNK_RANGE[0]} a ${CHUNK_RANGE[1]}.` : "";
    const overlapError = overlap === "invalid" || (typeof overlap === "number" && (overlap < 0 || overlap > Math.floor(effectiveChunk / 2)))
        ? `Use um número inteiro de 0 a ${Math.floor(effectiveChunk / 2)} (metade do trecho).` : "";
    const topKError = topK === "invalid" || (typeof topK === "number" && (topK < TOP_K_RANGE[0] || topK > TOP_K_RANGE[1]))
        ? `Use um número inteiro de ${TOP_K_RANGE[0]} a ${TOP_K_RANGE[1]}.` : "";

    const setLevel = (roleId: number, value: string) => setLevels((map) => {
        const next = new Map(map);
        if (value) next.set(roleId, value as KnowledgeLevel);
        else next.delete(roleId);
        return next;
    });

    const providers = semantic?.providers ?? [];
    const stores = semantic?.vector_stores ?? [];
    const provider = providers.find((item) => item.id === providerId) ?? null;
    const store = stores.find((item) => item.id === storeId) ?? null;
    const modelOptions = provider
        ? Array.from(new Set([provider.model, ...provider.model_options, model].map((item) => item.trim()).filter(Boolean)))
        : [];

    const chooseProvider = (value: string) => {
        const next = providers.find((item) => String(item.id) === value) ?? null;
        setProviderId(next?.id ?? null);
        setModel(next?.model ?? "");
    };

    const toggleSemantic = (on: boolean) => {
        setSemanticOn(on);
        if (!on) return;
        // Ao ligar sem nada escolhido, sugere o primeiro provedor e o primeiro banco disponível.
        if (providerId === null && providers[0]) {
            setProviderId(providers[0].id);
            setModel(providers[0].model);
        }
        if (storeId === null) {
            const firstAvailable = stores.find((item) => item.available);
            if (firstAvailable) setStoreId(firstAvailable.id);
        }
    };

    const semanticChanged = semanticOn !== (current?.semantic_enabled ?? false)
        || (semanticOn && (
            providerId !== (current?.embedding_provider_id ?? null)
            || model.trim() !== (current?.embedding_model ?? "")
            || storeId !== (current?.vector_store_id ?? null)
        ));
    const modelError = semanticOn && semantic && model.trim() && (model.trim().length > 80 || /\s/.test(model.trim()))
        ? "Use de 1 a 80 caracteres, sem espaços." : "";
    const semanticIncomplete = Boolean(semantic) && semanticOn && semanticChanged
        && (!provider || !model.trim() || !store || !store.available || Boolean(modelError));
    const readyDocs = current?.documents.pronta ?? 0;
    let semanticNotice = "";
    if (current && semanticChanged) {
        if (!semanticOn) {
            semanticNotice = "Desligar apaga os vetores desta base no banco. A busca volta a ser só por palavra.";
        } else if (current.semantic_enabled) {
            semanticNotice = `Trocar o provedor, o modelo ou o banco refaz os vetores de ${readyDocs} documento(s) pronto(s). Isso gasta chamadas do provedor de embeddings.`;
        } else if (readyDocs > 0) {
            semanticNotice = `Os ${readyDocs} documento(s) pronto(s) vão passar pelo provedor de embeddings. Isso gasta chamadas do provedor.`;
        }
    }

    // Só manda os campos de significado quando algo mudou: quem não
    // carrega as opções (sem Assistants:create) mantém como está.
    const semanticPayload: Partial<KnowledgeBaseSave> = semantic && semanticChanged
        ? {
            semantic_enabled: semanticOn,
            embedding_provider_id: semanticOn ? providerId : null,
            embedding_model: semanticOn ? model.trim() : null,
            vector_store_id: semanticOn ? storeId : null,
        }
        : {};

    // Sem a lista de perfis (quem só promove a base), mantém os níveis atuais.
    const rolesPayload: KnowledgeRole[] = Array.from(levels, ([role_id, level]) => ({ role_id, level }));

    return (
        <AssistantFormDialog
            idPrefix="knowledge-base"
            eyebrow={current ? "Editar base" : "Nova base"}
            title={current ? current.name : "Criar base de conhecimento"}
            description="Depois de salvar, envie os arquivos ou adicione sites na base."
            submitLabel={current ? "Salvar base" : "Criar base"}
            errorTitle="Base não salva"
            submitDisabled={!name.trim() || Boolean(chunkError || overlapError || topKError) || semanticIncomplete}
            wide
            onClose={onClose}
            onSubmit={() => onSave({
                name: name.trim(),
                description: description.trim() || null,
                chunk_size: typeof chunk === "number" ? chunk : null,
                chunk_overlap: typeof overlap === "number" ? overlap : null,
                top_k: typeof topK === "number" ? topK : null,
                roles: rolesPayload,
                ...semanticPayload,
            })}
        >
            <TextField id="knowledge-base-name" label="Nome" maxLength={80} required value={name} onChange={(event) => setName(event.target.value)} />
            <TextField
                id="knowledge-base-description"
                label="Descrição"
                maxLength={500}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
            />
            <div className="knowledge-base-numbers">
                <TextField
                    id="knowledge-base-chunk"
                    label="Tamanho do trecho (caracteres)"
                    inputMode="numeric"
                    placeholder={`${DEFAULTS.chunk_size} (padrão)`}
                    value={chunkText}
                    error={chunkError}
                    onChange={(event) => setChunkText(event.target.value)}
                />
                <TextField
                    id="knowledge-base-overlap"
                    label="Repetição entre trechos"
                    inputMode="numeric"
                    placeholder={`${DEFAULTS.chunk_overlap} (padrão)`}
                    value={overlapText}
                    error={overlapError}
                    onChange={(event) => setOverlapText(event.target.value)}
                />
                <TextField
                    id="knowledge-base-topk"
                    label="Trechos por pergunta"
                    inputMode="numeric"
                    placeholder={`${DEFAULTS.top_k} (padrão)`}
                    value={topKText}
                    error={topKError}
                    onChange={(event) => setTopKText(event.target.value)}
                />
            </div>
            {current && (chunkText !== String(current.chunk_size) || overlapText !== String(current.chunk_overlap)) && (
                <p className="ui-field__description">Mudar o trecho faz o Lion ler de novo todos os documentos da base.</p>
            )}
            <fieldset className="knowledge-semantic">
                <legend>Busca por significado</legend>
                {semantic ? (
                    <>
                        <Switch
                            id="knowledge-base-semantic"
                            label="Buscar também por significado"
                            description="Acha trechos com outras palavras e o mesmo sentido. Cada documento passa uma vez pelo provedor de embeddings."
                            checked={semanticOn}
                            onChange={(event) => toggleSemantic(event.target.checked)}
                        />
                        {semanticOn && (
                            providers.length === 0 ? (
                                <p className="ui-field__description">
                                    Nenhum provedor de embeddings cadastrado. Em Provedores, crie um com o uso "Embeddings".
                                </p>
                            ) : (
                                <div className="knowledge-semantic__fields">
                                    <div className="ui-field">
                                        <label className="ui-field__label" htmlFor="knowledge-base-embedding-provider">Provedor de embeddings</label>
                                        <PremiumSelect
                                            id="knowledge-base-embedding-provider"
                                            aria-label="Provedor de embeddings"
                                            value={providerId === null ? "" : String(providerId)}
                                            onChange={(event) => chooseProvider(event.target.value)}
                                        >
                                            <option value="">Escolha o provedor</option>
                                            {providers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                                        </PremiumSelect>
                                    </div>
                                    {provider && modelOptions.length > 1 ? (
                                        <div className="ui-field">
                                            <label className="ui-field__label" htmlFor="knowledge-base-embedding-model">Modelo de embeddings</label>
                                            <PremiumSelect
                                                id="knowledge-base-embedding-model"
                                                aria-label="Modelo de embeddings"
                                                value={model.trim()}
                                                onChange={(event) => setModel(event.target.value)}
                                            >
                                                {modelOptions.map((item) => <option key={item} value={item}>{item}</option>)}
                                            </PremiumSelect>
                                        </div>
                                    ) : (
                                        <TextField
                                            id="knowledge-base-embedding-model"
                                            label="Modelo de embeddings"
                                            maxLength={80}
                                            value={model}
                                            error={modelError}
                                            disabled={!provider}
                                            onChange={(event) => setModel(event.target.value)}
                                        />
                                    )}
                                    <div className="ui-field">
                                        <label className="ui-field__label" htmlFor="knowledge-base-vector-store">Banco de vetores</label>
                                        <PremiumSelect
                                            id="knowledge-base-vector-store"
                                            aria-label="Banco de vetores"
                                            value={storeId === null ? "" : String(storeId)}
                                            aria-describedby={store && !store.available ? "knowledge-base-vector-store-reason" : undefined}
                                            onChange={(event) => setStoreId(event.target.value ? Number(event.target.value) : null)}
                                        >
                                            <option value="">Escolha o banco</option>
                                            {stores.map((item) => (
                                                <option key={item.id} value={item.id}>
                                                    {item.available ? item.name : `${item.name} (indisponível)`}
                                                </option>
                                            ))}
                                        </PremiumSelect>
                                        {store && !store.available && (
                                            <p id="knowledge-base-vector-store-reason" className="ui-field__error">
                                                {`Indisponível: ${store.unavailable_reason ?? "sem detalhe."}`}
                                            </p>
                                        )}
                                    </div>
                                </div>
                            )
                        )}
                        {semanticNotice && <p className="ui-field__description" role="status">{semanticNotice}</p>}
                    </>
                ) : (
                    <p className="ui-field__description">
                        {current ? semanticSummary(current) : "Busca só por palavra."} Só quem cria ou gerencia Agentes muda a busca por significado.
                    </p>
                )}
            </fieldset>
            {roles ? (
                <fieldset className="knowledge-roles">
                    <legend>Quem acessa esta base</legend>
                    <p className="ui-field__description">
                        Ler: o agente usa e a pessoa vê os documentos. Contribuir: também envia, revoga e reprocessa.
                        Promover: também edita e exclui a base.
                    </p>
                    {roles.map((role) => (
                        <div key={role.id} className="knowledge-roles__row">
                            <label htmlFor={`knowledge-role-${role.id}`}>{role.name}</label>
                            <PremiumSelect
                                id={`knowledge-role-${role.id}`}
                                aria-label={`Nível do perfil ${role.name}`}
                                value={levels.get(role.id) ?? ""}
                                onChange={(event) => setLevel(role.id, event.target.value)}
                            >
                                <option value="">Sem acesso</option>
                                <option value="ler">Ler</option>
                                <option value="contribuir">Contribuir</option>
                                <option value="promover">Promover</option>
                            </PremiumSelect>
                        </div>
                    ))}
                </fieldset>
            ) : (
                <p className="ui-field__description">Os perfis com acesso continuam os mesmos. Só quem cria ou gerencia Agentes muda essa lista.</p>
            )}
        </AssistantFormDialog>
    );
}
