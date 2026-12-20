// ============================================================
// SAVANNAZ CORE - ROBOTS - PAGE HEADER
// ============================================================
//
// Responsabilidade:
// - renderizar exclusivamente o cabeçalho visual da página
//   de gerenciamento de Robots.
//
// Este componente NÃO:
// - mantém estado;
// - realiza chamadas HTTP;
// - conhece pastas, Robots ou Agents;
// - contém regras de negócio.
//
// A separação permite que Robots.tsx permaneça responsável
// apenas pela composição da página e coordenação dos módulos.
// ============================================================

import PageHeader from "../ui/PageHeader";
import { t } from "../../i18n/index.ts";

function RobotsHeader() {

    return <PageHeader eyebrow={t("GESTÃO DE AUTOMAÇÕES")} title={t("Robôs")} description={t("Gerencie pacotes publicados, versões e execução nos Devices conectados.")} />;
}


export default RobotsHeader;
