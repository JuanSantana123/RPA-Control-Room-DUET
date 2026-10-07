import { createContext } from "react";
import type { ProductDefinition, ProductId } from "../../brand/types";

export interface ProductContextValue {
  productId: ProductId;
  product: ProductDefinition;
}

export const ProductContext = createContext<ProductContextValue | null>(null);
