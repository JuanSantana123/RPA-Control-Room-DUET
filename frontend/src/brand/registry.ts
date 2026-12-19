import type { ProductDefinition, ProductId } from "./types";

export const PRODUCTS: Record<ProductId, ProductDefinition> = {
  lion: {
    id: "lion",
    name: "SAVANNAZ Lion",
    role: "Governar e orquestrar",
    description: "Coordena automações, políticas, agendas e pessoas em um único centro de controle.",
    accent: "olive",
    routes: ["/", "/automations/overview", "/automations/catalog/robots", "/schedules", "/users", "/roles"],
  },
  cheetah: {
    id: "cheetah",
    name: "SAVANNAZ Cheetah",
    role: "Executar com velocidade",
    description: "Mantém runners, capacidade e disponibilidade operacional prontos para execução.",
    accent: "amber",
    routes: ["/devices"],
  },
  weaver: {
    id: "weaver",
    name: "SAVANNAZ Weaver",
    role: "Construir e evoluir",
    description: "Transforma demandas em automações por meio de projetos, código e componentes reutilizáveis.",
    accent: "horizon-teal",
    routes: ["/automations/build", "/development"],
  },
  rhino: {
    id: "rhino",
    name: "SAVANNAZ Rhino",
    role: "Proteger segredos",
    description: "Protege credenciais e limites de acesso usados pelas automações.",
    accent: "mineral",
    routes: ["/vault"],
  },
  meerkat: {
    id: "meerkat",
    name: "SAVANNAZ Meerkat",
    role: "Observar operações",
    description: "Reúne execuções, histórico, saúde e diagnóstico para resposta operacional rápida.",
    accent: "teal",
    routes: ["/executions", "/history", "/logs"],
  },
  elephant: {
    id: "elephant",
    name: "SAVANNAZ Elephant",
    role: "Organizar conhecimento",
    description: "Estrutura bibliotecas, modelos e conhecimento reutilizável para toda a operação.",
    accent: "amethyst",
    routes: ["/automations/catalog/libraries", "/templates"],
  },
};

export const PRODUCT_IDS = Object.freeze(Object.keys(PRODUCTS) as ProductId[]);
