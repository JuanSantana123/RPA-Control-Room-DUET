import type { CSSProperties } from "react";
import { PRODUCTS } from "../../brand/registry";
import type { ProductId } from "../../brand/types";

const SYMBOL_PATHS: Record<ProductId, string> = {
  lion: "M9 31V17l15-8 15 8v14l-15 8L9 31Zm15-22v30M9 17l15 8 15-8",
  cheetah: "M7 35c9-16 19-23 34-23l-8 8 8 5c-13 0-21 4-28 14L7 35Z",
  weaver: "M8 12c9 0 11 24 20 24 5 0 8-4 12-10M8 36c9 0 11-24 20-24 5 0 8 4 12 10",
  rhino: "M24 7 39 14v10c0 9-6 14-15 18C15 38 9 33 9 24V14L24 7Zm0 9v17",
  meerkat: "M10 35V18l14-9 14 9v17M17 35V24h14v11M13 17h22",
};

const SIGNAL_PATHS: Record<ProductId, string> = {
  lion: "M16 31 24 25l8 6",
  cheetah: "M10 28h12M16 21h12M24 15h11",
  weaver: "M11 24h26",
  rhino: "m18 24 4 4 8-9",
  meerkat: "M24 16v4m-7 1 3 3m11-3-3 3",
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
      <svg viewBox="0 0 48 48" aria-hidden="true" focusable="false" data-brand-family="horizon-circuit">
        <path className="product-mark__circuit" d={SYMBOL_PATHS[product]} />
        <path className="product-mark__signal" d={SIGNAL_PATHS[product]} />
        <circle cx="39" cy="9" r="2.4" className="product-mark__node" />
      </svg>
    </span>
  );
}
