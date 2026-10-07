export type ProductId = "lion" | "cheetah" | "weaver" | "rhino" | "meerkat";

export interface ProductDefinition {
  id: ProductId;
  name: string;
  role: string;
  description: string;
  accent: string;
  routes: readonly string[];
}
