import { LockKeyhole } from "lucide-react";
import { t } from "../../i18n/index.ts";

interface AccessModeBadgeProps {
    label?: string;
    title?: string;
}

export default function AccessModeBadge({
    label = t("Somente leitura"),
    title = t("Você pode consultar estes dados, mas não possui permissão para alterá-los."),
}: AccessModeBadgeProps) {
    return (
        <span className="access-mode-badge" title={title}>
            <LockKeyhole size={12} strokeWidth={2} aria-hidden="true" />
            {label}
        </span>
    );
}
