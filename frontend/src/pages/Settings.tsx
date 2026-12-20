// Configurações da própria ferramenta, em abas. As de IA ficam no menu dela.
import { useState, type KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Languages, Mail } from "lucide-react";
import EmailSettingsPanel from "../components/settings/EmailSettingsPanel";
import LocaleSettingsPanel from "../components/settings/LocaleSettingsPanel";
import AccessModeBadge from "../components/ui/AccessModeBadge";
import FeedbackBanner from "../components/ui/FeedbackBanner";
import PageHeader from "../components/ui/PageHeader";
import { TableSkeleton } from "../components/ui/Skeletons";
import { useAuth } from "../context/useAuth";
import { useEmailSettings } from "../hooks/settings/useEmailSettings";
import { useLocaleSettings } from "../hooks/settings/useLocaleSettings";
import { t } from "../i18n/index.ts";

type SettingsTab = "email" | "idioma";

const TABS: { id: SettingsTab; label: string; description: string; icon: typeof Mail }[] = [
  { id: "email", get label() { return t("E-mail"); }, get description() { return t("Envio da ferramenta e código do login"); }, icon: Mail },
  { id: "idioma", get label() { return t("Idioma"); }, get description() { return t("Português ou inglês para a empresa"); }, icon: Languages },
];

function EmailTab({ canManage }: { canManage: boolean }) {
  const { settings, loadError, retry, save, sendTest } = useEmailSettings();
  return (
    <>
      {loadError && (
        <FeedbackBanner tone="error" title={t("Configuração indisponível")} message={loadError} action={{ label: t("Tentar novamente"), onClick: retry }} />
      )}
      {!settings && !loadError && <TableSkeleton />}
      {settings && <EmailSettingsPanel settings={settings} canManage={canManage} onSave={save} onTest={sendTest} />}
    </>
  );
}

function LocaleTab({ canManage }: { canManage: boolean }) {
  const { defaultLocale, loadError, retry, save } = useLocaleSettings();
  return (
    <>
      {loadError && (
        <FeedbackBanner tone="error" title={t("Configuração indisponível")} message={loadError} action={{ label: t("Tentar novamente"), onClick: retry }} />
      )}
      {!defaultLocale && !loadError && <TableSkeleton />}
      {defaultLocale && <LocaleSettingsPanel defaultLocale={defaultLocale} canManage={canManage} onSave={save} />}
    </>
  );
}

export default function Settings() {
  const { can } = useAuth();
  const canManage = can("Settings:manage");
  const [searchParams, setSearchParams] = useSearchParams();
  const [focusTarget, setFocusTarget] = useState<SettingsTab | null>(null);
  const active: SettingsTab = searchParams.get("aba") === "idioma" ? "idioma" : "email";

  const select = (tab: SettingsTab) => setSearchParams(tab === "email" ? {} : { aba: tab }, { replace: true });

  // Setas movem entre as abas, como no padrão de tablist.
  const onTabKeyDown = (event: KeyboardEvent, index: number) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const last = TABS.length - 1;
    const next = event.key === "Home" ? 0
      : event.key === "End" ? last
        : event.key === "ArrowRight" ? (index === last ? 0 : index + 1)
          : (index === 0 ? last : index - 1);
    const tab = TABS[next]?.id;
    if (!tab) return;
    select(tab);
    setFocusTarget(tab);
  };

  return (
    <div className="page-container settings-page">
      <PageHeader
        eyebrow={t("SAVANNAZ · ADMINISTRAÇÃO")}
        title={t("Configurações")}
        description={t("Ajustes que valem para toda a ferramenta.")}
        actions={canManage ? undefined : <AccessModeBadge />}
      />
      <div className="baboon-tabs" role="tablist" aria-label={t("Áreas das configurações")}>
        {TABS.map(({ id, icon: Icon, ...tab }, index) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`settings-tab-${id}`}
            aria-selected={active === id}
            aria-controls={`settings-panel-${id}`}
            tabIndex={active === id ? 0 : -1}
            className={`baboon-tab${active === id ? " is-active" : ""}`}
            ref={(element) => {
              if (element && focusTarget === id) {
                element.focus();
                setFocusTarget(null);
              }
            }}
            onClick={() => select(id)}
            onKeyDown={(event) => onTabKeyDown(event, index)}
          >
            <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
            <span><strong>{tab.label}</strong><small>{tab.description}</small></span>
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`settings-panel-${active}`} aria-labelledby={`settings-tab-${active}`}>
        {active === "email" ? <EmailTab canManage={canManage} /> : <LocaleTab canManage={canManage} />}
      </div>
    </div>
  );
}
