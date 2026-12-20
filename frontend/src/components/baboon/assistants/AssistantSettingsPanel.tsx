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
//
// "Telas novas de Agentes": chave global, desligada por padrão.
// Ligada, a aba Agentes mostra o catálogo novo e o editor em 7
// seções; desligada, as telas ficam como antes. Vale na hora.
//
// "Filtros": padrão da empresa do filtro de conteúdo (termos
// bloqueados e o que esconder). Vale para todos os agentes; cada
// agente só soma regras, na seção Proteções do editor.
//
// "Conhecimento e anexos": tamanho dos arquivos das bases, leitura
// dos sites e anexos do chat (tipos, tamanho, quantidade, prazo).
//
// "Leitura de PDF": onde o PDF é lido (Lion ou máquina de IA) e
// qual leitor (pypdf, pdfminer.six, pypdfium2 ou um provedor de
// documentos) ou um leitor próprio enviado em ZIP, que só roda na
// máquina de IA. Vale para as bases e para os anexos do chat.
//
// Antes de salvar uma mudança de consultas, tempo total ou tetos,
// a tela pergunta ao servidor quais agentes mudam de limite e
// mostra a lista para confirmar.
// ============================================================

import { Lock, LockOpen, RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { AffectedAgent, AssistantSettings, AssistantSettingsSave, PdfReader, PdfReaderLocation } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import PremiumSelect from "../../ui/PremiumSelect";
import { Switch } from "../../ui/Switch";
import { TextField } from "../../ui/TextField";
import { formatAssistantDate } from "./assistantFormat";
import { AgentHeaderActions } from "./agentUi";
import { CheckList } from "./AssistantFormParts";
import ContentFilterFields from "./ContentFilterFields";
import { contentFilterDraftError, sameMasks, sameTerms, termsFromText, termsToText, type ContentFilterDraft } from "./contentFilter";
import { effectiveLimits, readingCeiling, readingNotice, summarizeLimits } from "./readingLimits";
import { t } from "../../../i18n/index.ts";

// O servidor recebe sempre a mesma palavra; a pessoa digita a do idioma dela.
const CEILINGS_CONFIRMATION = "ALTERAR LIMITES";
const ceilingsWord = () => t("ALTERAR LIMITES");

// Os tipos de anexo são uma lista, não um número.
type NumberKey = Exclude<
    keyof AssistantSettingsSave,
    "confirmation" | "attachment_types" | "content_filter" | "pdf_reader_location" | "pdf_reader" | "pdf_reader_provider_id" | "pdf_reader_package_id"
>;

const PDF_LOCATIONS: Array<{ id: PdfReaderLocation; name: string; hint: string }> = [
    { id: "cheetah", get name() { return t("Na máquina de IA (Cheetah)"); }, get hint() { return t("Um Device com Função IA lê os arquivos e acessa os sites, fora do servidor. Sem máquina ligada, o documento da base espera e o chat avisa na hora. Arquivo acima de cerca de 1,4 MB exige Cheetah 1.0.14 ou mais novo."); } },
    { id: "lion", get name() { return t("No Lion (servidor)"); }, get hint() { return t("O servidor baixa e lê tudo. Funciona mesmo com as máquinas de IA desligadas."); } },
];

const PDF_READERS: Array<{ id: PdfReader; name: string; hint: string }> = [
    { id: "pypdf", get name() { return t("pypdf (padrão)"); }, get hint() { return t("Leve. Bom para PDF comum."); } },
    { id: "pdfminer", name: "pdfminer.six", get hint() { return t("Mantém melhor a ordem do texto em colunas e tabelas."); } },
    { id: "pypdfium2", name: "pypdfium2", get hint() { return t("Rápido. Usa o motor de PDF do Chrome."); } },
    { id: "externo", get name() { return t("Leitor externo (provedor de documentos)"); }, get hint() { return t("Um serviço por API, por exemplo para PDF escaneado. Configure em Provedores de IA, com a finalidade Documentos."); } },
    { id: "proprio", get name() { return t("Leitor próprio (ZIP)"); }, get hint() { return t("O código enviado em Ferramentas, aba Leitores de PDF. Só roda na máquina de IA."); } },
];

type NumberField = { key: NumberKey; label: string; description: string; min: number; max?: number };

const DEFAULT_FIELDS: NumberField[] = [
    {
        key: "max_tool_calls",
        get label() { return t("Consultas às fontes por pergunta"); },
        get description() { return t("Quantas vezes a IA pode chamar as funções das fontes para responder uma pergunta."); },
        min: 1,
    },
    {
        key: "call_timeout_seconds",
        get label() { return t("Tempo por chamada à IA (segundos)"); },
        get description() { return t("Quanto a máquina de IA espera cada resposta do provedor. Não pode passar do tempo total."); },
        min: 5,
    },
    {
        key: "answer_deadline_seconds",
        get label() { return t("Tempo total da pergunta (segundos)"); },
        get description() { return t("Tempo máximo para a pergunta inteira, somando consultas e respostas da IA."); },
        min: 10,
    },
    {
        key: "max_response_mb",
        get label() { return t("Tamanho máximo da resposta da IA (MB)"); },
        get description() { return t("Respostas maiores são recusadas."); },
        min: 1,
    },
    {
        key: "questions_per_minute",
        get label() { return t("Perguntas por minuto, por pessoa"); },
        get description() { return t("Acima disso, a pessoa espera um pouco antes de perguntar de novo."); },
        min: 1,
    },
];

const SOURCE_FIELDS: NumberField[] = [
    {
        key: "source_tool_timeout_seconds",
        get label() { return t("Tempo de uma função da Fonte (segundos)"); },
        get description() { return t("Quanto a máquina de IA deixa cada função de uma Fonte rodar antes de encerrar."); },
        min: 5,
    },
    {
        key: "source_answer_timeout_seconds",
        get label() { return t("Tempo da Fonte que responde sozinha (segundos)"); },
        get description() { return t("Para Fontes que respondem a pergunta inteira, sem a IA do provedor."); },
        min: 5,
    },
    {
        key: "source_download_timeout_seconds",
        get label() { return t("Tempo para baixar um arquivo da Fonte (segundos)"); },
        get description() { return t("Quanto a máquina de IA espera a Fonte entregar um arquivo citado."); },
        min: 5,
    },
];

const CEILING_FIELDS: Array<{ key: NumberKey; label: string; min: number; max?: number }> = [
    { key: "ceiling_tool_calls", get label() { return t("Máximo de consultas por pergunta"); }, min: 1 },
    { key: "ceiling_deadline_seconds", get label() { return t("Máximo de tempo total (segundos)"); }, min: 10 },
    { key: "ceiling_response_mb", get label() { return t("Máximo de tamanho da resposta (MB)"); }, min: 1 },
];

// Mesmas faixas que o servidor confere ao salvar.
const KNOWLEDGE_FIELDS: NumberField[] = [
    {
        key: "knowledge_max_file_mb",
        get label() { return t("Tamanho de um arquivo das bases (MB)"); },
        get description() { return t("Arquivos maiores são recusados ao subir numa base de Conhecimento."); },
        min: 1,
        max: 1024,
    },
    {
        key: "site_max_mb",
        get label() { return t("Tamanho de uma página de site (MB)"); },
        get description() { return t("Páginas maiores param de ser lidas e o site fica com falha."); },
        min: 1,
        max: 1024,
    },
    {
        key: "site_timeout_seconds",
        get label() { return t("Tempo para ler um site (segundos)"); },
        get description() { return t("Quanto esperar o site responder."); },
        min: 5,
        max: 600,
    },
    {
        key: "site_max_redirects",
        get label() { return t("Redirecionamentos de um site"); },
        get description() { return t("Quantas vezes o site pode mandar para outro endereço. 0 não segue nenhum."); },
        min: 0,
        max: 20,
    },
];

const PDF_TIMEOUT_FIELD: NumberField = {
    key: "pdf_reader_timeout_seconds",
    get label() { return t("Tempo para ler um PDF (segundos)"); },
    get description() { return t("Quanto a máquina de IA pode levar em cada PDF. OCR costuma precisar de mais. Enquanto um PDF da base é lido, os outros esperam. Não vale para leitura no Lion nem para o leitor externo: se ele responde depois, o tempo fica no molde do provedor, em espera."); },
    min: 30,
    max: 1200,
};

const ATTACHMENT_FIELDS: NumberField[] = [
    {
        key: "attachment_max_mb",
        get label() { return t("Tamanho de um anexo (MB)"); },
        get description() { return t("Anexos maiores são recusados no chat."); },
        min: 1,
        max: 1024,
    },
    {
        key: "attachment_max_files",
        get label() { return t("Anexos por pergunta"); },
        get description() { return t("Quantos arquivos a pessoa pode mandar numa pergunta."); },
        min: 1,
        max: 50,
    },
    {
        key: "attachment_expiry_days",
        get label() { return t("Dias até o anexo vencer"); },
        get description() { return t("Depois disso o anexo é apagado e some da conversa."); },
        min: 1,
        max: 3650,
    },
    {
        key: "attachment_text_max_chars",
        get label() { return t("Texto dos anexos por pergunta (caracteres)"); },
        get description() { return t("O que passar disso é cortado antes de ir para a IA."); },
        min: 1000,
        max: 5000000,
    },
];

// Mesma lista que o servidor aceita (baboon/knowledge_extract.py).
const ATTACHMENT_TYPES: Array<{ id: string; name: string }> = [
    { id: "pdf", name: "PDF" },
    { id: "docx", get name() { return t("Word (DOCX)"); } },
    { id: "xlsx", get name() { return t("Excel (XLSX)"); } },
    { id: "txt", get name() { return t("Texto (TXT)"); } },
    { id: "csv", name: "CSV" },
    { id: "md", get name() { return t("Markdown (MD)"); } },
    { id: "html", get name() { return t("Página (HTML)"); } },
];

const ALL_FIELDS = [...DEFAULT_FIELDS, ...SOURCE_FIELDS, ...CEILING_FIELDS, ...KNOWLEDGE_FIELDS, PDF_TIMEOUT_FIELD, ...ATTACHMENT_FIELDS];
const ALL_KEYS: NumberKey[] = ALL_FIELDS.map((field) => field.key);

// Campos que mudam o limite de verdade de um agente.
const AGENT_LIMIT_KEYS: NumberKey[] = ["max_tool_calls", "answer_deadline_seconds", "ceiling_tool_calls", "ceiling_deadline_seconds"];

function toForm(settings: AssistantSettings): Record<NumberKey, string> {
    return Object.fromEntries(ALL_KEYS.map((key) => [key, String(settings[key])])) as Record<NumberKey, string>;
}

function fieldError(text: string, min: number, max?: number): string {
    const trimmed = text.trim();
    if (!trimmed) return t("Preencha este campo.");
    const value = Number(trimmed);
    if (!/^\d+$/.test(trimmed) || value < min || (max !== undefined && value > max)) {
        return max === undefined ? t("Use um número inteiro a partir de {min}.", { min }) : t("Use um número inteiro entre {min} e {max}.", { min, max });
    }
    return "";
}

function affectedDetail(agents: AffectedAgent[]): string {
    return agents.map((agent) => `${agent.name}: ${agent.reasons.join("; ")}`).join("\n");
}

function sameTypes(a: string[], b: string[]): boolean {
    return a.length === b.length && a.every((type) => b.includes(type));
}

function SettingsForm({ settings, onSaved }: { settings: AssistantSettings; onSaved: (saved: AssistantSettings) => void }) {
    const { confirm, notify } = useInteraction();
    const [form, setForm] = useState(() => toForm(settings));
    const [types, setTypes] = useState<string[]>(() => settings.attachment_types);
    const [filter, setFilter] = useState<ContentFilterDraft>(() => ({
        blocked: termsToText(settings.content_filter.blocked_terms),
        mask: settings.content_filter.mask,
        topic: "",
    }));
    const [pdfLocation, setPdfLocation] = useState<PdfReaderLocation>(settings.pdf_reader_location);
    const [pdfReader, setPdfReader] = useState<PdfReader>(settings.pdf_reader);
    const [pdfProvider, setPdfProvider] = useState(settings.pdf_reader_provider_id ? String(settings.pdf_reader_provider_id) : "");
    const [pdfPackage, setPdfPackage] = useState(settings.pdf_reader_package_id ? String(settings.pdf_reader_package_id) : "");
    const ownReaders = useMcpResource(baboonAssistantsApi.listPdfReaders, {
        enabled: true,
        errorMessage: t("Não foi possível carregar os leitores de PDF próprios."),
    });
    const providers = useMcpResource(baboonAssistantsApi.listProviders, {
        enabled: true,
        errorMessage: t("Não foi possível carregar os provedores de documentos."),
    });
    const documentProviders = useMemo(
        () => (providers.data ?? []).filter((item) => item.purpose === "documentos"),
        [providers.data],
    );
    const [unlocked, setUnlocked] = useState(false);
    const [saving, setSaving] = useState(false);
    const [saveError, setSaveError] = useState("");

    const errors = Object.fromEntries(ALL_FIELDS.map((field) => [field.key, fieldError(form[field.key], field.min, field.max)])) as Record<NumberKey, string>;
    const typesError = types.length === 0 ? t("Escolha pelo menos um tipo.") : "";
    const filterError = contentFilterDraftError(filter, false);
    const pdfProviderError = pdfReader === "externo" && !pdfProvider ? t("Escolha o provedor de documentos.") : "";
    // Só cobra a escolha com a lista carregada: o leitor salvo pode ter sido excluído por outra pessoa.
    const pdfPackageError = pdfReader !== "proprio"
        ? ""
        : pdfLocation === "lion"
            ? t("O leitor próprio não roda no Lion. Em Onde ler, escolha Na máquina de IA (Cheetah).")
            : !pdfPackage || (ownReaders.data && !ownReaders.data.some((item) => String(item.id) === pdfPackage))
                ? t("Escolha um leitor enviado.")
                : "";
    const pdfPackageId = pdfReader === "proprio" && pdfPackage ? Number(pdfPackage) : null;
    const hasErrors = ALL_KEYS.some((key) => errors[key]) || Boolean(typesError) || Boolean(filterError) || Boolean(pdfProviderError) || Boolean(pdfPackageError);
    const pdfProviderId = pdfReader === "externo" && pdfProvider ? Number(pdfProvider) : null;
    const pdfChanged = pdfLocation !== settings.pdf_reader_location
        || pdfReader !== settings.pdf_reader
        || pdfPackageId !== (settings.pdf_reader === "proprio" ? settings.pdf_reader_package_id : null)
        || pdfProviderId !== (settings.pdf_reader === "externo" ? settings.pdf_reader_provider_id : null);
    const typesChanged = !sameTypes(types, settings.attachment_types);
    const filterChanged = !sameTerms(termsFromText(filter.blocked), settings.content_filter.blocked_terms)
        || !sameMasks(filter.mask, settings.content_filter.mask);
    const changed = typesChanged || filterChanged || pdfChanged || ALL_KEYS.some((key) => form[key].trim() !== String(settings[key]));
    const ceilingsChanged = CEILING_FIELDS.some(({ key }) => form[key].trim() !== String(settings[key]));

    const ceiling = readingCeiling(settings.reading_ceilings, pdfLocation, pdfReader);
    const limits = effectiveLimits({ base: form.knowledge_max_file_mb, attachment: form.attachment_max_mb, site: form.site_max_mb }, ceiling);
    const describe = (field: NumberField) => {
        const notice = field.key === "site_max_mb"
            ? readingNotice(form[field.key], ceiling?.site_max_mb, "página")
            : field.key === "knowledge_max_file_mb" || field.key === "attachment_max_mb"
                ? readingNotice(form[field.key], ceiling?.file_max_mb, "arquivo")
                : "";
        return notice ? `${field.description} ${notice}` : field.description;
    };

    const set = (key: NumberKey, value: string) => setForm((current) => ({ ...current, [key]: value }));

    const unlock = async () => {
        const accepted = await confirm({
            title: t("Liberar edição dos tetos?"),
            description: t("Os tetos protegem o Lion de perguntas que demoram demais, consultam demais ou trazem respostas enormes. Valores altos prendem o servidor por mais tempo e podem aumentar o custo do provedor de IA. A mudança fica registrada na auditoria."),
            confirmLabel: t("Liberar edição"),
            tone: "danger",
            requireText: { expected: ceilingsWord(), label: t("Digite {word} para confirmar", { word: ceilingsWord() }) },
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
        const numbers = Object.fromEntries(ALL_KEYS.map((key) => [key, Number(form[key].trim())])) as Record<NumberKey, number>;
        const payload: AssistantSettingsSave = {
            ...numbers,
            attachment_types: types,
            content_filter: { blocked_terms: termsFromText(filter.blocked), mask: filter.mask },
            pdf_reader_location: pdfLocation,
            pdf_reader: pdfReader,
            pdf_reader_provider_id: pdfProviderId,
            pdf_reader_package_id: pdfPackageId,
            confirmation: ceilingsChanged ? CEILINGS_CONFIRMATION : null,
        };
        try {
            if (AGENT_LIMIT_KEYS.some((key) => form[key].trim() !== String(settings[key]))) {
                const affected = await baboonAssistantsApi.affectedAgents(payload);
                if (affected.length > 0) {
                    const accepted = await confirm({
                        title: affected.length === 1 ? t("1 agente muda de limite") : t("{total} agentes mudam de limite", { total: affected.length }),
                        description: t("Estes agentes usam o valor padrão ou têm exceção acima do teto novo. A mudança vale a partir da próxima pergunta, no rascunho e na versão publicada."),
                        detail: affectedDetail(affected),
                        confirmLabel: t("Salvar mesmo assim"),
                    });
                    if (!accepted) return;
                }
            }
            const saved = await baboonAssistantsApi.saveSettings(payload);
            notify({ title: t("Configurações salvas"), message: t("Valem a partir da próxima pergunta."), tone: "success" });
            onSaved(saved);
        } catch (err) {
            setSaveError(getApiErrorMessage(err, t("Não foi possível salvar as configurações.")));
        } finally {
            setSaving(false);
        }
    };

    return (
        <div className="assistant-settings">
            {saveError && <FeedbackBanner tone="error" title={t("Configurações não salvas")} message={saveError} onDismiss={() => setSaveError("")} />}

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-defaults">
                <h3 id="assistant-settings-defaults">{t("Valores padrão")}</h3>
                <p>{t("Valem para todos os agentes do modo ferramentas. No editor de um agente dá para usar outro número de consultas ou de tempo total.")}</p>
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
                <h3 id="assistant-settings-sources">{t("Tempos das Fontes")}</h3>
                <p>{t("Limite de cada execução de uma Fonte. Ao passar dele, a execução é encerrada e a vaga da máquina fica livre.")}</p>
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

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-knowledge">
                <h3 id="assistant-settings-knowledge">{t("Conhecimento")}</h3>
                <p>{t("Limites dos arquivos e sites das bases de Conhecimento. Valem para o próximo arquivo ou site lido.")}</p>
                {KNOWLEDGE_FIELDS.map((field) => (
                    <TextField
                        key={field.key}
                        id={`assistant-settings-${field.key}`}
                        label={field.label}
                        description={describe(field)}
                        inputMode="numeric"
                        maxLength={7}
                        required
                        value={form[field.key]}
                        error={errors[field.key]}
                        onChange={(event) => set(field.key, event.target.value)}
                    />
                ))}
            </section>

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-pdf">
                <h3 id="assistant-settings-pdf">{t("Leitura dos arquivos e sites")}</h3>
                <p>{t("Onde ler vale para todos os arquivos (PDF, Word, Excel, TXT, CSV, MD e HTML) das bases e do chat, e para os sites das bases. O leitor vale só para PDF. Um documento que já falhou só é lido de novo com Reprocessar.")}</p>
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-settings-pdf-location">{t("Onde ler")}</label>
                    <PremiumSelect
                        id="assistant-settings-pdf-location"
                        aria-label={t("Onde ler")}
                        value={pdfLocation}
                        onChange={(change) => setPdfLocation(change.target.value as PdfReaderLocation)}
                    >
                        {PDF_LOCATIONS.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </PremiumSelect>
                    <p className="ui-field__description">{PDF_LOCATIONS.find((item) => item.id === pdfLocation)?.hint}</p>
                    {limits && <p className="ui-field__description" role="status">{summarizeLimits(limits)}</p>}
                </div>
                <div className="ui-field">
                    <label className="ui-field__label" htmlFor="assistant-settings-pdf-reader">{t("Leitor de PDF")}</label>
                    <PremiumSelect
                        id="assistant-settings-pdf-reader"
                        aria-label={t("Leitor de PDF")}
                        value={pdfReader}
                        onChange={(change) => setPdfReader(change.target.value as PdfReader)}
                    >
                        {PDF_READERS.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </PremiumSelect>
                    <p className="ui-field__description">{PDF_READERS.find((item) => item.id === pdfReader)?.hint}</p>
                </div>
                {pdfReader === "externo" && (
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-settings-pdf-provider">{t("Provedor de documentos")}</label>
                        <PremiumSelect
                            id="assistant-settings-pdf-provider"
                            aria-label={t("Provedor de documentos")}
                            value={pdfProvider}
                            onChange={(change) => setPdfProvider(change.target.value)}
                        >
                            <option value="">{t("Escolha um provedor")}</option>
                            {documentProviders.map((item) => (
                                <option key={item.id} value={String(item.id)}>{item.name}</option>
                            ))}
                        </PremiumSelect>
                        <p className="ui-field__description">
                            {providers.error
                                ? providers.error
                                : documentProviders.length === 0 && !providers.loading
                                    ? t("Nenhum provedor com a finalidade Documentos. Crie um em Provedores de IA.")
                                    : t("A chave fica guardada no provedor e nunca aparece aqui.")}
                        </p>
                        {pdfProviderError && <span className="ui-field__error" role="alert">{pdfProviderError}</span>}
                    </div>
                )}
                {pdfReader === "proprio" && (
                    <div className="ui-field">
                        <label className="ui-field__label" htmlFor="assistant-settings-pdf-package">{t("Leitor enviado")}</label>
                        <PremiumSelect
                            id="assistant-settings-pdf-package"
                            aria-label={t("Leitor enviado")}
                            value={pdfPackage}
                            onChange={(change) => setPdfPackage(change.target.value)}
                        >
                            <option value="">{t("Escolha um leitor")}</option>
                            {(ownReaders.data ?? []).map((item) => (
                                <option key={item.id} value={String(item.id)}>{item.name}</option>
                            ))}
                        </PremiumSelect>
                        <p className="ui-field__description">
                            {ownReaders.data?.length === 0
                                ? t("Nenhum leitor enviado.")
                                : t("Teste o leitor antes de salvar.")}
                        </p>
                        {pdfPackageError && <span className="ui-field__error" role="alert">{pdfPackageError}</span>}
                    </div>
                )}
                <TextField
                    id={`assistant-settings-${PDF_TIMEOUT_FIELD.key}`}
                    label={PDF_TIMEOUT_FIELD.label}
                    description={PDF_TIMEOUT_FIELD.description}
                    inputMode="numeric"
                    maxLength={4}
                    required
                    value={form[PDF_TIMEOUT_FIELD.key]}
                    error={errors[PDF_TIMEOUT_FIELD.key]}
                    onChange={(event) => set(PDF_TIMEOUT_FIELD.key, event.target.value)}
                />
                <p>
                    {t("Para enviar, testar ou excluir um leitor próprio, abra")} <Link to="/agentes/ferramentas?aba=leitores">{t("Ferramentas, aba Leitores de PDF")}</Link>.
                </p>
            </section>

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-attachments">
                <h3 id="assistant-settings-attachments">{t("Anexos do chat")}</h3>
                <p>{t("Arquivos que a pessoa manda junto com a pergunta. Só ela vê o anexo, e ele vence no prazo abaixo.")}</p>
                <CheckList
                    legend={t("Tipos aceitos")}
                    hint={typesError || t("Só estes tipos podem ser anexados.")}
                    empty=""
                    items={ATTACHMENT_TYPES}
                    selected={types}
                    onChange={setTypes}
                />
                {ATTACHMENT_FIELDS.map((field) => (
                    <TextField
                        key={field.key}
                        id={`assistant-settings-${field.key}`}
                        label={field.label}
                        description={describe(field)}
                        inputMode="numeric"
                        maxLength={7}
                        required
                        value={form[field.key]}
                        error={errors[field.key]}
                        onChange={(event) => set(field.key, event.target.value)}
                    />
                ))}
            </section>

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-filters">
                <h3 id="assistant-settings-filters">{t("Filtros")}</h3>
                <p>{t("Conferidos por código em toda pergunta e resposta, sem depender da IA. Valem para todos os agentes; um agente pode somar regras, nunca tirar.")}</p>
                <ContentFilterFields idPrefix="assistant-settings-filter" scope="company" draft={filter} readOnly={false} onChange={setFilter} />
            </section>

            <section className="assistant-settings__group" aria-labelledby="assistant-settings-ceilings">
                <h3 id="assistant-settings-ceilings">{t("Tetos")}</h3>
                <p>{t("O máximo que qualquer valor pode ter, aqui ou num agente. Ficam travados para evitar mudança por engano.")}</p>
                {unlocked && (
                    <FeedbackBanner
                        tone="warning"
                        title={t("Edição dos tetos liberada")}
                        message={t("Valores altos prendem o servidor por mais tempo e podem aumentar o custo do provedor de IA. Ao salvar, a mudança fica na auditoria.")}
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
                        description={unlocked ? undefined : t("Travado. Use Liberar edição para mudar.")}
                        className={unlocked ? undefined : "assistant-settings__locked"}
                        value={form[field.key]}
                        error={unlocked ? errors[field.key] : ""}
                        onChange={(event) => set(field.key, event.target.value)}
                    />
                ))}
                <div className="assistant-settings__actions">
                    {unlocked ? (
                        <Button variant="secondary" size="sm" onClick={lock}>
                            <Lock size={15} aria-hidden="true" />{t("Travar de novo")}
                        </Button>
                    ) : (
                        <Button variant="secondary" size="sm" onClick={() => void unlock()}>
                            <LockOpen size={15} aria-hidden="true" />{t("Liberar edição")}
                        </Button>
                    )}
                </div>
            </section>

            <div className="assistant-settings__actions">
                <p className="assistant-step__hint" role="status">
                    {settings.updated_at ? t("Atualizado em {updated_at}", { updated_at: formatAssistantDate(settings.updated_at) }) : t("Usando os valores de fábrica.")}
                </p>
                <Button
                    variant="primary"
                    busy={saving}
                    loadingLabel={t("Salvando")}
                    disabled={!changed || hasErrors}
                    onClick={() => void save()}
                >
                    {t("Salvar configurações")}
                </Button>
            </div>
        </div>
    );
}

function NewScreensSwitch({ value, onSave }: { value: boolean; onSave: (next: boolean) => Promise<void> }) {
    const { notify } = useInteraction();
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const change = async (next: boolean) => {
        setBusy(true);
        setError("");
        try {
            await onSave(next);
            notify({
                title: next ? t("Telas novas ligadas") : t("Telas novas desligadas"),
                message: next ? t("A página Agentes já mostra o catálogo novo.") : t("A página Agentes voltou às telas de antes."),
                tone: "success",
            });
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível mudar a chave das telas.")));
        } finally {
            setBusy(false);
        }
    };

    return (
        <section className="assistant-settings__group" aria-labelledby="assistant-settings-screens">
            <h3 id="assistant-settings-screens" className="assistant-step__title">{t("Telas")}</h3>
            {error && <FeedbackBanner tone="error" title={t("Chave não alterada")} message={error} onDismiss={() => setError("")} />}
            <Switch
                label={t("Telas novas de Agentes")}
                description={t("Ligada: catálogo com busca, filtros, favoritos e números, e editor em 7 seções. Desligada: as telas de antes. Vale para todas as pessoas, na hora; nenhum agente muda.")}
                checked={value}
                disabled={busy}
                aria-busy={busy || undefined}
                onChange={(event) => void change(event.target.checked)}
            />
        </section>
    );
}

export default function AssistantSettingsPanel({
    newScreens = false,
    onNewScreensChange,
}: {
    newScreens?: boolean;
    onNewScreensChange?: (next: boolean) => Promise<void>;
}) {
    const settings = useMcpResource(baboonAssistantsApi.getSettings, {
        enabled: true,
        errorMessage: t("Não foi possível carregar as configurações."),
    });

    return (
        <section className="agent-page-section agent-settings-page" aria-label={t("Configurações dos Agentes")}>
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" busy={settings.loading} loadingLabel={t("Atualizando")} onClick={() => void settings.reload()}>
                    <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                </Button>
            </AgentHeaderActions>
            {settings.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Configurações desatualizadas")}
                    message={settings.error}
                    action={{ label: t("Tentar de novo"), onClick: settings.reload, busy: settings.loading }}
                />
            )}
            {onNewScreensChange && <NewScreensSwitch value={newScreens} onSave={onNewScreensChange} />}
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
