import { useEffect } from "react";
import api from "../../services/api";

// ============================================================
// USO REAL DA SESSÃO DO NAVEGADOR
// ============================================================
//
// A sessão expira depois de 30 minutos sem uso. Só ações reais
// da pessoa (clique, toque, tecla, rolagem) contam: este hook
// avisa o backend por POST /auth/activity, no máximo uma vez por
// minuto. As atualizações automáticas das telas não chamam essa
// rota, então não mantêm aberta uma sessão abandonada.
//
// Para a tela não continuar mostrando dados depois que a sessão
// expirou, o hook confere /auth/me quando passa o prazo sem uso.
// O 401 dessa conferência leva de volta à tela de login.
// ============================================================

const ACTIVITY_THROTTLE_MS = 60_000;
const IDLE_CHECK_INTERVAL_MS = 60_000;
const DEFAULT_IDLE_TIMEOUT_MS = 30 * 60_000;
const IDLE_CHECK_MARGIN_MS = 15_000;
const RETRY_AFTER_FAILURE_MS = 10_000;

const ACTIVITY_EVENTS = ["pointerdown", "keydown", "wheel", "touchstart"] as const;

export function useSessionActivity(active: boolean): void {
    useEffect(() => {
        if (!active) return undefined;

        let lastReported = 0;
        let idleTimeoutMs = DEFAULT_IDLE_TIMEOUT_MS;
        let reporting = false;

        const report = () => {
            if (reporting) return;
            reporting = true;
            lastReported = Date.now();
            api.post("/auth/activity")
                .then((response) => {
                    const seconds = Number(response.data?.idle_timeout_seconds);
                    if (Number.isFinite(seconds) && seconds > 0) {
                        idleTimeoutMs = seconds * 1000;
                    }
                })
                // Um 401 já é tratado pelo cliente HTTP. Outras falhas
                // são tentadas de novo na próxima ação depois de 10 s,
                // sem desligar a conferência de inatividade.
                .catch(() => {
                    lastReported = Date.now() - ACTIVITY_THROTTLE_MS + RETRY_AFTER_FAILURE_MS;
                })
                .finally(() => {
                    reporting = false;
                });
        };

        const onActivity = () => {
            if (Date.now() - lastReported >= ACTIVITY_THROTTLE_MS) {
                report();
            }
        };

        const idleCheck = window.setInterval(() => {
            if (lastReported && Date.now() - lastReported > idleTimeoutMs + IDLE_CHECK_MARGIN_MS) {
                api.get("/auth/me").catch(() => undefined);
            }
        }, IDLE_CHECK_INTERVAL_MS);

        // Abrir ou recarregar o Lion também é uso.
        report();
        ACTIVITY_EVENTS.forEach((name) => {
            window.addEventListener(name, onActivity, { passive: true, capture: true });
        });

        return () => {
            window.clearInterval(idleCheck);
            ACTIVITY_EVENTS.forEach((name) => {
                window.removeEventListener(name, onActivity, { capture: true });
            });
        };
    }, [active]);
}
