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

const MAX_ZIP_BYTES = 20 * 1024 * 1024;
const MAX_PDF_BYTES = 64 * 1024 * 1024;

const EXAMPLE = `# leitor.py
def ler(arquivo, contexto):
    # arquivo: caminho do PDF na máquina de IA
    # devolva uma lista com o texto de cada página
    return ["texto da página 1", "texto da página 2"]`;

function testMessage(result: PdfReaderPackageTest): string {
    if (result.ok) {
        return result.pages === 0
            ? "O leitor rodou, mas não achou texto neste PDF."
            : `${result.pages === 1 ? "1 página com texto" : `${result.pages} páginas com texto`}. Começo do texto abaixo.`;
    }
    return [result.error, result.error_detail].filter(Boolean).join(" Detalhe: ");
}

function ReaderRow({ reader, onDeleted }: { reader: PdfReaderPackageItem; onDeleted: () => Promise<void> }) {
    const { confirm, notify } = useInteraction();
    const [testing, setTesting] = useState(false);
    const [pdf, setPdf] = useState<File | null>(null);
    const [busy, setBusy] = useState<"test" | "delete" | null>(null);
    const [result, setResult] = useState<PdfReaderPackageTest | null>(null);
    const [error, setError] = useState("");
    const pdfError = pdf && pdf.size > MAX_PDF_BYTES ? `O PDF passa de ${formatBytes(MAX_PDF_BYTES)}.` : "";

    const test = async () => {
        if (!pdf) return;
        setBusy("test");
        setError("");
        setResult(null);
        try {
            setResult(await baboonAssistantsApi.testPdfReader(reader.id, pdf));
        } catch (err) {
            setError(getApiErrorMessage(err, "Não foi possível testar o leitor."));
        } finally {
            setBusy(null);
        }
    };

    const remove = async () => {
        const accepted = await confirm({
            title: `Excluir o leitor "${reader.name}"?`,
            description: "O ZIP é apagado do Lion. Para usar de novo, será preciso enviar outra vez. Os documentos já lidos continuam como estão.",
            confirmLabel: "Excluir leitor",
            tone: "danger",
        });
        if (!accepted) return;
        setBusy("delete");
        setError("");
        try {
            await baboonAssistantsApi.deletePdfReader(reader.id);
            notify({ title: "Leitor excluído", message: reader.name, tone: "success" });
            await onDeleted();
        } catch (err) {
            setError(getApiErrorMessage(err, "Não foi possível excluir o leitor."));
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
                        {reader.in_use ? "Em uso · " : ""}{formatBytes(reader.size_bytes)} · enviado por {reader.created_by} em {formatAssistantDate(reader.created_at)}
                    </span>
                </div>
                {reader.can_edit && (
                    <div className="pdf-reader-item__actions">
                        <Button
                            variant="secondary"
                            size="sm"
                            aria-expanded={testing}
                            aria-label={`Testar leitor ${reader.name}`}
                            onClick={() => setTesting((open) => !open)}
                        >
                            <FlaskConical size={15} aria-hidden="true" />Testar leitor
                        </Button>
                        <Button
                            variant="ghost"
                            size="sm"
                            busy={busy === "delete"}
                            loadingLabel="Excluindo"
                            disabled={reader.in_use || busy !== null}
                            title={reader.in_use ? "Em uso. Antes, escolha outro leitor em Configurações dos agentes." : undefined}
                            aria-label={`Excluir leitor ${reader.name}`}
                            onClick={() => void remove()}
                        >
                            <Trash2 size={15} aria-hidden="true" />Excluir
                        </Button>
                    </div>
                )}
            </div>
            {error && <FeedbackBanner tone="error" title="Ação não concluída" message={error} onDismiss={() => setError("")} />}
            {testing && (
                <div className="pdf-reader-item__test">
                    <FilePicker
                        label="PDF para o teste"
                        description={`Até ${formatBytes(MAX_PDF_BYTES)}. O PDF não é guardado. Na primeira vez a máquina de IA instala o requirements.txt, e isso pode levar alguns minutos.`}
                        accept=".pdf,application/pdf"
                        file={pdf}
                        onFileChange={(next) => { setPdf(next); setResult(null); }}
                        buttonLabel="Escolher PDF"
                        emptyLabel="Nenhum PDF escolhido"
                        error={pdfError}
                        disabled={busy !== null}
                    />
                    <div className="assistant-settings__actions">
                        <Button
                            variant="primary"
                            size="sm"
                            busy={busy === "test"}
                            loadingLabel="Lendo na máquina de IA"
                            disabled={!pdf || Boolean(pdfError) || busy !== null}
                            onClick={() => void test()}
                        >
                            Ler este PDF
                        </Button>
                    </div>
                    {result && (
                        <FeedbackBanner
                            tone={result.ok ? "success" : "error"}
                            title={result.ok ? "O leitor funcionou" : "O leitor falhou"}
                            message={testMessage(result)}
                        />
                    )}
                    {result?.preview && <pre className="pdf-reader-item__text" tabIndex={0} aria-label="Começo do texto lido">{result.preview}</pre>}
                </div>
            )}
        </li>
    );
}

export default function PdfReaderPackages({ canCreate }: { canCreate: boolean }) {
    const readers = useMcpResource(baboonAssistantsApi.listPdfReaders, {
        enabled: true,
        errorMessage: "Não foi possível carregar os leitores de PDF.",
    });
    const { notify } = useInteraction();
    const [name, setName] = useState("");
    const [file, setFile] = useState<File | null>(null);
    const [sending, setSending] = useState(false);
    const [error, setError] = useState("");
    const fileError = file && file.size > MAX_ZIP_BYTES ? `O ZIP passa de ${formatBytes(MAX_ZIP_BYTES)}.` : "";
    const items = readers.data ?? [];

    const send = async () => {
        if (!file) return;
        setSending(true);
        setError("");
        try {
            const sent = await baboonAssistantsApi.uploadPdfReader(name.trim(), file);
            setName("");
            setFile(null);
            notify({ title: "Leitor enviado", message: `Teste "${sent.name}" antes de escolher em Configurações.`, tone: "success" });
            await readers.reload();
        } catch (err) {
            setError(getApiErrorMessage(err, "Não foi possível enviar o leitor."));
        } finally {
            setSending(false);
        }
    };

    return (
        <section className="agent-page-section agent-settings-page" aria-label="Leitores de PDF">
            <AgentHeaderActions>
                <Button variant="ghost" size="sm" busy={readers.loading} loadingLabel="Atualizando" onClick={() => void readers.reload()}>
                    <RefreshCw size={15} aria-hidden="true" />Atualizar
                </Button>
            </AgentHeaderActions>
            <p className="agent-page-lead">
                Código em Python que lê PDF, por exemplo com OCR. Roda na máquina de IA (Cheetah), num ambiente separado, e nunca no Lion. Quem gerencia os agentes escolhe o leitor em Configurações.
            </p>
            {readers.error && (
                <FeedbackBanner
                    tone="error"
                    title="Leitores desatualizados"
                    message={readers.error}
                    action={{ label: "Tentar de novo", onClick: readers.reload, busy: readers.loading }}
                />
            )}
            <section className="assistant-settings__group" aria-labelledby="pdf-readers-sent">
                <h3 id="pdf-readers-sent">Leitores de PDF próprios</h3>
                {items.length > 0
                    ? <ul className="pdf-reader-list" aria-busy={readers.loading}>{items.map((reader) => <ReaderRow key={reader.id} reader={reader} onDeleted={readers.reload} />)}</ul>
                    : !readers.loading && !readers.error && <p>Nenhum leitor enviado.</p>}
            </section>
            {canCreate && (
                <section className="assistant-settings__group" aria-labelledby="pdf-readers-send">
                    <h3 id="pdf-readers-send">Enviar um leitor</h3>
                    <p>Envie só código em que você confia: ele roda com acesso à máquina. Quem enviou e quando ficam na auditoria.</p>
                    <div className="pdf-reader-help">
                        <strong>O que vai no ZIP</strong>
                        <ul>
                            <li><code>leitor.py</code> na raiz, com a função <code>ler(arquivo, contexto)</code>.</li>
                            <li><code>requirements.txt</code>, se usar bibliotecas. A máquina de IA instala sozinha.</li>
                            <li>Programas que não são Python, como o Tesseract, precisam ser instalados antes em cada máquina de IA. No código, use o caminho completo do programa.</li>
                        </ul>
                        <pre tabIndex={0} aria-label="Exemplo de leitor.py">{EXAMPLE}</pre>
                    </div>
                    {error && <FeedbackBanner tone="error" title="Leitor não enviado" message={error} onDismiss={() => setError("")} />}
                    <TextField
                        id="pdf-reader-name"
                        label="Nome do leitor"
                        description="Aparece na lista de leitores."
                        maxLength={80}
                        value={name}
                        onChange={(event) => setName(event.target.value)}
                    />
                    <FilePicker
                        label="ZIP do leitor"
                        description={`Até ${formatBytes(MAX_ZIP_BYTES)}.`}
                        accept=".zip,application/zip"
                        file={file}
                        onFileChange={setFile}
                        buttonLabel="Escolher ZIP"
                        emptyLabel="Nenhum arquivo escolhido"
                        error={fileError}
                        disabled={sending}
                    />
                    <div className="assistant-settings__actions">
                        <Button
                            variant="primary"
                            size="sm"
                            busy={sending}
                            loadingLabel="Enviando"
                            disabled={!name.trim() || !file || Boolean(fileError)}
                            onClick={() => void send()}
                        >
                            <Upload size={15} aria-hidden="true" />Enviar leitor
                        </Button>
                    </div>
                </section>
            )}
        </section>
    );
}
