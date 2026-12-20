import { Boxes, FolderTree, PackageCheck, Server } from "lucide-react";
import { t } from "../../i18n/index.ts";

interface RobotsOverviewProps {
  folderCount: number;
  robotCount: number;
  availableAgentCount: number;
  selectedLocation: string;
}

const metrics = [
  { key: "robots", get label() { return t("Robôs nesta localização"); }, icon: PackageCheck },
  { key: "folders", get label() { return t("Pastas organizacionais"); }, icon: FolderTree },
  { key: "agents", get label() { return t("Dispositivos disponíveis"); }, icon: Server },
] as const;

export default function RobotsOverview({ folderCount, robotCount, availableAgentCount, selectedLocation }: RobotsOverviewProps) {
  const values = { robots: robotCount, folders: folderCount, agents: availableAgentCount };

  return (
    <section className="robots-overview" aria-label={t("Resumo do catálogo de automações")}>
      <div className="robots-overview__context">
        <span className="robots-overview__icon"><Boxes size={18} aria-hidden="true" /></span>
        <div>
          <small>{t("Localização atual")}</small>
          <strong>{selectedLocation}</strong>
        </div>
      </div>
      <div className="robots-overview__metrics">
        {metrics.map(({ key, label, icon: Icon }) => (
          <div className="robots-overview__metric" key={key}>
            <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
            <strong>{values[key]}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
