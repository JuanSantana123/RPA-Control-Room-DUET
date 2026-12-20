import { CircleCheck, ShieldCheck, Waypoints } from "lucide-react";
import { BrandMark } from "../brand/BrandMark";
import { t } from "../../i18n/index.ts";

export function AccessBrandPanel() {
  return (
    <section className="access-brand" aria-labelledby="access-product-title">
      <header className="access-brand__header">
        <BrandMark />
        <span className="access-brand__environment"><ShieldCheck size={14} /> {t("Control Room privado")}</span>
      </header>
      <div className="access-brand__circuit" aria-hidden="true">
        <span /><span /><span /><span /><span />
      </div>
      <div className="access-brand__content">
        <span className="access-brand__kicker">{t("Horizon Access Console")}</span>
        <h1 id="access-product-title">{t("Seu ambiente.")}<br /><strong>{t("Sob seu controle.")}</strong></h1>
        <p>{t("Uma entrada segura para operar automações, dispositivos e credenciais críticas — desenhada para ambientes on-premises.")}</p>
        <div className="access-brand__signals">
          <article><ShieldCheck size={16} /><strong>{t("Proteção local")}</strong><span>{t("Credenciais permanecem na sua infraestrutura.")}</span></article>
          <article><CircleCheck size={16} /><strong>{t("Acesso verificável")}</strong><span>{t("Senha forte e autenticação em dois fatores.")}</span></article>
          <article><Waypoints size={16} /><strong>{t("Trilha completa")}</strong><span>{t("Eventos críticos registrados e auditáveis.")}</span></article>
        </div>
      </div>
      <footer className="access-brand__footer">
        <span className="access-brand__online">{t("Control Room disponível")}</span>
        <span>{t("Lion · ambiente local")}</span>
      </footer>
    </section>
  );
}
