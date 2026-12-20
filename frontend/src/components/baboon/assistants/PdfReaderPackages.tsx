// ============================================================
// SAVANNAZ BABOON - AGENTES - LEITORES DE PDF PRÓPRIOS (ZIP)
// ============================================================
//
// Aba de Ferramentas. AITools:view vê; AITools:create envia, e
// testa e exclui só os próprios; AITools:manage mexe em todos (o
// servidor manda can_edit em cada um). O dev envia o código dele;
// quem roda é a máquina de IA (Cheetah), nunca o Lion. O SAVANNAZ
// não traz nenhum OCR pronto.
//
// Enviar, testar e excluir valem na hora. Passar a usar um leitor
// é escolha do campo "Leitor de PDF", em Configurações dos agentes
// (só Assistants:manage).
// ============================================================

import { FlaskConical, RefreshCw, Trash2, Upload } from "lucide-react";
import { useState } from "react";

import { useInteraction } from "../../../context/useInteraction";
import { useMcpResource } from "../../../hooks/baboon/useMcpResource";
import { baboonAssistantsApi } from "../../../services/baboonAssistantsApi";
import type { PdfReaderPackageItem, PdfReaderPackageTest } from "../../../types/baboonAssistants";
import { getApiErrorMessage } from "../../../utils/apiErrors";
import { Button } from "../../ui/Button";
import FeedbackBanner from "../../ui/FeedbackBanner";
import { FilePicker } from "../../ui/FilePicker";
import { TextField } from "../../ui/TextField";
import { AgentHeaderActions } from "./agentUi";
import { formatAssistantDate, formatBytes } from "./assistantFormat";
import { t } from "../../../i18n/index.ts";
import { serverText } from "../../../i18n/server.ts";

const MAX_ZIP_BYTES = 20 * 1024 * 1024;
const MAX_PDF_BYTES = 64 * 1024 * 1024;

const example = () => t("# leitor.py\ndef ler(arquivo, contexto):\n    # arquivo: caminho do PDF na máquina de IA\n    # devolva uma lista com o texto de cada página\n    return [\"texto da página 1\", \"texto da página 2\"]");

function testMessage(result: PdfReaderPackageTest): string {
    if (result.ok) {
        return result.pages === 0
            ? t("O leitor rodou, mas não achou texto neste PDF.")
            : (result.pages === 1 ? t("1 página com texto. Começo do texto abaixo.") : t("{pages} páginas com texto. Começo do texto abaixo.", { pages: result.pages }));
    }
    return [serverText(result.error), result.error_detail].filter(Boolean).join(` ${t("Detalhe:")} `);
}

function ReaderRow({ reader, onDeleted }: { reader: PdfReaderPackageItem; onDeleted: () => Promise<void> }) {
    const { confirm, notify } = useInteraction();
    const [testing, setTesting] = useState(false);
    const [pdf, setPdf] = useState<File | null>(null);
    const [busy, setBusy] = useState<"test" | "delete" | null>(null);
    const [result, setResult] = useState<PdfReaderPackageTest | null>(null);
    const [error, setError] = useState("");
    const pdfError = pdf && pdf.size > MAX_PDF_BYTES ? t("O PDF passa de {MAX_PDF_BYTES}.", { MAX_PDF_BYTES: formatBytes(MAX_PDF_BYTES) }) : "";

    const test = async () => {
        if (!pdf) return;
        setBusy("test");
        setError("");
        setResult(null);
        try {
            setResult(await baboonAssistantsApi.testPdfReader(reader.id, pdf));
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível testar o leitor.")));
        } finally {
            setBusy(null);
        }
    };

    const remove = async () => {
        const accepted = await confirm({
            title: t("Excluir o leitor \"{name}\"?", { name: reader.name }),
            description: t("O ZIP é apagado do Lion. Para usar de novo, será preciso enviar outra vez. Os documentos já lidos continuam como estão."),
            confirmLabel: t("Excluir leitor"),
            tone: "danger",
        });
        if (!accepted) return;
        setBusy("delete");
        setError("");
        try {
            await baboonAssistantsApi.deletePdfReader(reader.id);
            notify({ title: t("Leitor excluído"), message: reader.name, tone: "success" });
            await onDeleted();
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível excluir o leitor.")));
        } finally {
            setBusy(null);
        }
    };

    return (
        <li className="pdf-reader-item">
            <div className="pdf-reader-item__head">
                <div className="pdf-reader-item__identity">
                    <strong>{reader.name}</strong>
                    <span>
                        {reader.in_use ? t("Em uso · {size_bytes} · enviado por {created_by} em {created_at}", { size_bytes: formatBytes(reader.size_bytes), created_by: reader.created_by, created_at: formatAssistantDate(reader.created_at) }) : t("{size_bytes} · enviado por {created_by} em {created_at}", { size_bytes: formatBytes(reader.size_bytes), created_by: reader.created_by, created_at: formatAssistantDate(reader.created_at) })}
                    </span>
                </div>
                {reader.can_edit && (
                    <div className="pdf-reader-item__actions">
                        <Button
                            variant="secondary"
                            size="sm"
                            aria-expanded={testing}
                            aria-label={t("Testar leitor {name}", { name: reader.name })}
                            onClick={() => setTesting((open) => !open)}
                        >
                            <FlaskConical size={15} aria-hidden="true" />{t("Testar leitor")}
                        </Button>
                        <Button
                            variant="ghost"
                            size="sm"
                            busy={busy === "delete"}
                            loadingLabel={t("Excluindo")}
                            disabled={reader.in_use || busy !== null}
                            title={reader.in_use ? t("Em uso. Antes, escolha outro leitor em Configurações dos agentes.") : undefined}
                            aria-label={t("Excluir leitor {name}", { name: reader.name })}
                            onClick={() => void remove()}
                        >
                            <Trash2 size={15} aria-hidden="true" />{t("Excluir")}
                        </Button>
                    </div>
                )}
            </div>
            {error && <FeedbackBanner tone="error" title={t("Ação não concluída")} message={error} onDismiss={() => setError("")} />}
            {testing && (
                <div className="pdf-reader-item__test">
                    <FilePicker
                        label={t("PDF para o teste")}
                        description={t("Até {MAX_PDF_BYTES}. O PDF não é guardado. Na primeira vez a máquina de IA instala o requirements.txt, e isso pode levar alguns minutos.", { MAX_PDF_BYTES: formatBytes(MAX_PDF_BYTES) })}
                        accept=".pdf,application/pdf"
                        file={pdf}
                        onFileChange={(next) => { setPdf(next); setResult(null); }}
                        buttonLabel={t("Escolher PDF")}
                        emptyLabel={t("Nenhum PDF escolhido")}
                        error={pdfError}
                        disabled={busy !== null}
                    />
                    <div className="assistant-settings__actions">
                        <Button
                            variant="primary"
                            size="sm"
                            busy={busy === "test"}
                            loadingLabel={t("Lendo na máquina de IA")}
                            disabled={!pdf || Boolean(pdfError) || busy !== null}
                            onClick={() => void test()}
                        >
                            {t("Ler este PDF")}
                        </Button>
                    </div>
                    {result && (
                        <FeedbackBanner
                            tone={result.ok ? "success" : "error"}
                            title={result.ok ? t("O leitor funcionou") : t("O leitor falhou")}
                            message={testMessage(result)}
                        />
                    )}
                    {result?.preview && <pre className="pdf-reader-item__text" tabIndex={0} aria-label={t("Começo do texto lido")}>{result.preview}</pre>}
                </div>
            )}
        </li>
    );
}

export default function PdfReaderPackages({ canCreate }: { canCreate: boolean }) {
    const readers = useMcpResource(baboonAssistantsApi.listPdfReaders, {
        enabled: true,
        errorMessage: t("Não foi possível carregar os leitores de PDF."),
    });
    const { notify } = useInteraction();
    const [name, setName] = useState("");
    const [file, setFile] = useState<File | null>(null);
    const [sending, setSending] = useState(false);
    const [error, setError] = useState("");
    const fileError = file && file.size > MAX_ZIP_BYTES ? t("O ZIP passa de {MAX_ZIP_BYTES}.", { MAX_ZIP_BYTES: formatBytes(MAX_ZIP_BYTES) }) : "";
    const items = readers.data ?? [];

    const send = async () => {
        if (!file) return;
        setSending(true);
        setError("");
        try {
            const sent = await baboonAssistantsApi.uploadPdfReader(name.trim(), file);
            setName("");
            setFile(null);
            notify({ title: t("Leitor enviado"), message: t("Teste \"{name}\" antes de escolher em Configurações.", { name: sent.name }), tone: "success" });
            await readers.reload();
        } catch (err) {
            setError(getApiErrorMessage(err, t("Não foi possível enviar o leitor.")));
        } finally {
            setSending(false);
        }
    };

    return (
        <section className="agent-page-section agent-settings-page" aria-label={t("Leitores de PDF")}>
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" busy={readers.loading} loadingLabel={t("Atualizando")} onClick={() => void readers.reload()}>
                    <RefreshCw size={15} aria-hidden="true" />{t("Atualizar")}
                </Button>
            </AgentHeaderActions>
            <p className="agent-page-lead">
                {t("Código em Python que lê PDF, por exemplo com OCR. Roda na máquina de IA (Cheetah), num ambiente separado, e nunca no Lion. Quem gerencia os agentes escolhe o leitor em Configurações.")}
            </p>
            {readers.error && (
                <FeedbackBanner
                    tone="error"
                    title={t("Leitores desatualizados")}
                    message={readers.error}
                    action={{ label: t("Tentar de novo"), onClick: readers.reload, busy: readers.loading }}
                />
            )}
            <section className="assistant-settings__group" aria-labelledby="pdf-readers-sent">
                <h3 id="pdf-readers-sent">{t("Leitores de PDF próprios")}</h3>
                {items.length > 0
                    ? <ul className="pdf-reader-list" aria-busy={readers.loading}>{items.map((reader) => <ReaderRow key={reader.id} reader={reader} onDeleted={readers.reload} />)}</ul>
                    : !readers.loading && !readers.error && <p>{t("Nenhum leitor enviado.")}</p>}
            </section>
            {canCreate && (
                <section className="assistant-settings__group" aria-labelledby="pdf-readers-send">
                    <h3 id="pdf-readers-send">{t("Enviar um leitor")}</h3>
                    <p>{t("Envie só código em que você confia: ele roda com acesso à máquina. Quem enviou e quando ficam na auditoria.")}</p>
                    <div className="pdf-reader-help">
                        <strong>{t("O que vai no ZIP")}</strong>
                        <ul>
                            <li><code>{t("leitor.py")}</code> {t("na raiz, com a função")} <code>{t("ler(arquivo, contexto)")}</code>.</li>
                            <li><code>{t("requirements.txt")}</code>{t(", se usar bibliotecas. A máquina de IA instala sozinha.")}</li>
                            <li>{t("Programas que não são Python, como o Tesseract, precisam ser instalados antes em cada máquina de IA. No código, use o caminho completo do programa.")}</li>
                        </ul>
                        <pre tabIndex={0} aria-label={t("Exemplo de leitor.py")}>{example()}</pre>
                    </div>
                    {error && <FeedbackBanner tone="error" title={t("Leitor não enviado")} message={error} onDismiss={() => setError("")} />}
                    <TextField
                        id="pdf-reader-name"
                        label={t("Nome do leitor")}
                        description={t("Aparece na lista de leitores.")}
                        maxLength={80}
                        value={name}
                        onChange={(event) => setName(event.target.value)}
                    />
                    <FilePicker
                        label={t("ZIP do leitor")}
                        description={t("Até {MAX_ZIP_BYTES}.", { MAX_ZIP_BYTES: formatBytes(MAX_ZIP_BYTES) })}
                        accept=".zip,application/zip"
                        file={file}
                        onFileChange={setFile}
                        buttonLabel={t("Escolher ZIP")}
                        emptyLabel={t("Nenhum arquivo escolhido")}
                        error={fileError}
                        disabled={sending}
                    />
                    <div className="assistant-settings__actions">
                        <Button
                            variant="primary"
                            size="sm"
                            busy={sending}
                            loadingLabel={t("Enviando")}
                            disabled={!name.trim() || !file || Boolean(fileError)}
                            onClick={() => void send()}
                        >
                            <Upload size={15} aria-hidden="true" />{t("Enviar leitor")}
                        </Button>
                    </div>
                </section>
            )}
        </section>
    );
}
