// Configurações da própria ferramenta, em abas. As de IA ficam no menu dela.
import { Mail } from "lucide-react";
import EmailSettingsPanel from "../components/settings/EmailSettingsPanel";
import AccessModeBadge from "../components/ui/AccessModeBadge";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import { TableSkeleton } from "../components/ui/Skeletons";
import { useAuth } from "../context/useAuth";
import { useEmailSettings } from "../hooks/settings/useEmailSettings";

export default function Settings() {
  const { can } = useAuth();
  const canManage = can("Settings:manage");
  const { settings, loadError, retry, save, sendTest } = useEmailSettings();

  return (
    <div className="page-container settings-page">
      <PageHeader
        eyebrow="SAVANNAZ · ADMINISTRAÇÃO"
        title="Configurações"
        description="Ajustes que valem para toda a ferramenta."
        actions={canManage ? undefined : <AccessModeBadge />}
      />
      <div className="baboon-tabs" role="tablist" aria-label="Áreas das configurações">
        <button type="button" role="tab" id="settings-tab-email" aria-selected="true" aria-controls="settings-panel-email" className="baboon-tab is-active">
          <Mail size={17} strokeWidth={1.8} aria-hidden="true" />
          <span><strong>E-mail</strong><small>Envio da ferramenta e código do login</small></span>
        </button>
      </div>
      <div role="tabpanel" id="settings-panel-email" aria-labelledby="settings-tab-email">
        {loadError && (
          <FeedbackBanner tone="error" title="Configuração indisponível" message={loadError} action={{ label: "Tentar novamente", onClick: retry }} />
        )}
        {!settings && !loadError && <TableSkeleton />}
        {settings && <EmailSettingsPanel settings={settings} canManage={canManage} onSave={save} onTest={sendTest} />}
      </div>
    </div>
  );
}
