import type { ProductId } from "../../brand/types";

export function resolveProductForPath(pathname: string): ProductId {
  const path = pathname.toLowerCase().replace(/\/+$/, "") || "/";

  if (path === "/devices" || path.startsWith("/devices/")) return "cheetah";
  if (["/executions", "/history", "/logs"].some((route) => path === route || path.startsWith(`${route}/`))) return "meerkat";
  if (path === "/vault" || path.startsWith("/vault/")) return "rhino";
  if (
    path === "/templates"
    || path === "/automations/catalog/libraries"
    || path.startsWith("/automations/catalog/libraries/")
  ) return "elephant";
  if (
    path === "/development"
    || path.startsWith("/development/")
    || path === "/automations/build"
    || path.startsWith("/automations/build/")
  ) return "weaver";

  return "lion";
}
