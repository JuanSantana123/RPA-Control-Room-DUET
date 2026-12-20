// ============================================================
// SAVANNAZ BABOON - VOLTA DO LOGIN DE SERVIDOR MCP (OAUTH)
// ============================================================
//
// O servidor de login devolve a pessoa aqui com state e code
// (ou error). O Lion troca o code pelo token e guarda cifrado,
// ligado à pessoa. Depois volta para "Contas conectadas".
// O texto de erro vem de fora: mostrado só como texto.
// ============================================================

import { KeyRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { Button } from "../components/ui/Button";
import EmptyState from "../components/ui/EmptyState";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import { useInteraction } from "../context/useInteraction";
import { baboonAssistantsApi } from "../services/baboonAssistantsApi";
import { getApiErrorMessage } from "../utils/apiErrors";
import { t } from "../i18n/index.ts";

const BACK = "/agentes/ferramentas?aba=contas";

export default function McpLoginReturn() {
    const [params] = useSearchParams();
    const navigate = useNavigate();
    const { notify } = useInteraction();
    // Erro que já vem na URL: calculado no render, sem chamar o Lion.
    const state = params.get("state") ?? "";
    const code = params.get("code") ?? "";
    const remoteError = params.get("error");
    const remoteDetail = params.get("error_description");
    const urlError = remoteError
        ? (remoteDetail ? t("O login foi recusado ({remoteError}): {remoteDetail}", { remoteError: remoteError.slice(0, 80), remoteDetail: remoteDetail.slice(0, 300) }) : t("O login foi recusado ({remoteError}).", { remoteError: remoteError.slice(0, 80) }))
        : !state || !code ? t("O login voltou incompleto. Tente conectar de novo.") : "";
    const [completeError, setCompleteError] = useState("");
    const error = urlError || completeError;
    const started = useRef(false);

    useEffect(() => {
        if (urlError || started.current) return;
        started.current = true;
        baboonAssistantsApi.completeMcpLogin({ state, code })
            .then((result) => {
                notify({ title: t("Conta conectada"), message: result.name, tone: "success" });
                navigate(BACK, { replace: true });
            })
            .catch((err) => setCompleteError(getApiErrorMessage(err, t("Não foi possível concluir o login."))));
    }, [code, navigate, notify, state, urlError]);

    return (
        <div className="page-container baboon-page">
            <PageHeader eyebrow={t("SAVANNAZ · INTELIGÊNCIA ARTIFICIAL")} title={t("Conectar conta")} description={t("Concluindo o login no servidor MCP.")} />
            {error ? (
                <FeedbackBanner
                    tone="error"
                    title={t("Conta não conectada")}
                    message={error}
                    action={{ label: t("Voltar para Contas conectadas"), onClick: () => navigate(BACK, { replace: true }) }}
                />
            ) : (
                <EmptyState
                    compact
                    icon={<KeyRound size={20} strokeWidth={1.8} />}
                    title={t("Concluindo login")}
                    description={t("Guardando o acesso da sua conta. Isso leva alguns segundos.")}
                    action={<Button variant="secondary" size="sm" onClick={() => navigate(BACK, { replace: true })}>{t("Cancelar")}</Button>}
                />
            )}
        </div>
    );
}
