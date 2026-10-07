import { SavannazMark, type SavannazMarkProps } from "./SavannazMark";

/** Compatibility wrapper retained while existing shell consumers migrate. */
export function BrandMark(props: SavannazMarkProps) {
  return <SavannazMark {...props} />;
}
