import type { CSSProperties } from "react";
import { PRODUCTS } from "../../brand/registry";
import type { ProductId } from "../../brand/types";

const SYMBOL_PATHS: Record<ProductId, string> = {
  lion: "M7 24c3-8 9-13 17-13s14 5 17 13c-3 8-9 13-17 13S10 32 7 24Zm9-2 8-6 8 16-8-6-8 6V22Z",
  cheetah: "M6 30c7-12 16-18 27-18h9l-7 6 7 4-10 2c-7 1-13 5-18 12L6 30Z",
  weaver: "M7 13h12l5 7 5-7h12L30 25l11 10H29l-5-7-5 7H7l11-10L7 13Z",
  rhino: "M6 29 14 15h19l9 8-9 2 4 10H17L6 29Zm27-14 8-5-3 10-5-5Z",
  meerkat: "M14 37V18l10-8 10 8v19h-7V25h-6v12h-7Zm3-21h14l-7-6-7 6Z",
};

export interface ProductMarkProps {
  product: ProductId;
  size?: number;
  className?: string;
}

export function ProductMark({ product, size = 32, className = "" }: ProductMarkProps) {
  const definition = PRODUCTS[product];
  return (
    <span
      className={`product-mark product-mark--${product}${className ? ` ${className}` : ""}`}
      style={{ "--product-mark-size": `${size}px` } as CSSProperties}
      role="img"
      aria-label={definition.name}
      title={`${definition.name} — ${definition.role}`}
    >
      <svg viewBox="0 0 48 48" aria-hidden="true" focusable="false">
        <path d={SYMBOL_PATHS[product]} />
        <circle cx="39" cy="9" r="2.4" className="product-mark__node" />
      </svg>
    </span>
  );
}
