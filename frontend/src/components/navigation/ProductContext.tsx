import type { ReactNode } from "react";
import { PRODUCTS } from "../../brand/registry";
import { resolveProductForPath } from "./productRouting";
import { ProductContext } from "./productContextDefinition";

export function ProductProvider({ pathname, children }: { pathname: string; children: ReactNode }) {
  const productId = resolveProductForPath(pathname);
  return (
    <ProductContext.Provider value={{ productId, product: PRODUCTS[productId] }}>
      {children}
    </ProductContext.Provider>
  );
}
