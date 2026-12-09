import { CircleCheck, ShieldCheck, Waypoints } from "lucide-react";
import { BrandMark } from "../brand/BrandMark";

export function AccessBrandPanel() {
  return (
    <section className="access-brand" aria-labelledby="access-product-title">
      <header className="access-brand__header">
        <BrandMark />
        <span className="access-brand__environment"><ShieldCheck size={14} /> Control Room privado</span>
      </header>
      <div className="access-brand__circuit" aria-hidden="true">
        <span /><span /><span /><span /><span />
      </div>
      <div className="access-brand__content">
        <span className="access-brand__kicker">Horizon Access Console</span>
        <h1 id="access-product-title">Seu ambiente.<br /><strong>Sob seu controle.</strong></h1>
        <p>Uma entrada segura para operar automações, dispositivos e credenciais críticas — desenhada para ambientes on-premises.</p>
        <div className="access-brand__signals">
          <article><ShieldCheck size={16} /><strong>Proteção local</strong><span>Credenciais permanecem na sua infraestrutura.</span></article>
          <article><CircleCheck size={16} /><strong>Acesso verificável</strong><span>Senha forte e autenticação em dois fatores.</span></article>
          <article><Waypoints size={16} /><strong>Trilha completa</strong><span>Eventos críticos registrados e auditáveis.</span></article>
        </div>
      </div>
      <footer className="access-brand__footer">
        <span className="access-brand__online">Control Room disponível</span>
        <span>Lion · ambiente local</span>
      </footer>
    </section>
  );
}
