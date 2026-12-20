import { t } from "../i18n/index.ts";

/**
 * Nome da etapa no idioma atual. As etapas que o Lion cria na instalação vêm do
 * banco em português; etapa com nome escrito pela empresa fica como está.
 */
export function stageName(name: string): string {
  switch (name) {
    case "Em desenvolvimento": return t("Em desenvolvimento");
    case "Pronto para testes": return t("Pronto para testes");
    case "Em testes": return t("Em testes");
    case "Homologação": return t("Homologação");
    case "Aprovado": return t("Aprovado");
    case "Publicado": return t("Publicado");
    default: return name;
  }
}
