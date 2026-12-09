import type { CSSProperties } from "react";
import { PRODUCTS } from "../../brand/registry";
import type { ProductId } from "../../brand/types";

const PRODUCT_MARKS: Record<ProductId, string> = {
  lion: "/brand/products/lion-mark.png",
  cheetah: "/brand/products/cheetah-mark.png",
  weaver: "/brand/products/weaver-mark.png",
  rhino: "/brand/products/rhino-mark.png",
  meerkat: "/brand/products/meerkat-mark.png",
  elephant: "/brand/products/elephant-mark.png",
};

const PRODUCT_SIGNATURES: Record<ProductId, string> = {
  lion: "/brand/products/lion-signature.png",
  cheetah: "/brand/products/cheetah-signature.png",
  weaver: "/brand/products/weaver-signature.png",
  rhino: "/brand/products/rhino-signature.png",
  meerkat: "/brand/products/meerkat-signature.png",
  elephant: "/brand/products/elephant-signature.png",
};

export interface ProductMarkProps {
  product: ProductId;
  size?: number;
  variant?: "mark" | "signature";
  className?: string;
}

export function ProductMark({ product, size = 32, variant = "mark", className = "" }: ProductMarkProps) {
  const definition = PRODUCTS[product];
  const source = variant === "signature" ? PRODUCT_SIGNATURES[product] : PRODUCT_MARKS[product];
  return (
    <span
      className={`product-mark product-mark--${product} product-mark--${variant}${className ? ` ${className}` : ""}`}
      style={{ "--product-mark-size": `${size}px` } as CSSProperties}
      title={`${definition.name} — ${definition.role}`}
      data-brand-family="savannaz-official"
      data-product-mark={product}
    >
      <img src={source} alt={definition.name} width={size} height={size} draggable="false" />
    </span>
  );
}
