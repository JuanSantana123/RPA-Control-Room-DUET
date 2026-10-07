import type { ProductId } from "../../brand/types";

export function resolveProductForPath(pathname: string): ProductId {
  const path = pathname.toLowerCase().replace(/\/+$/, "") || "/";

  if (path === "/agents" || path.startsWith("/agents/")) return "cheetah";
  if (["/executions", "/history", "/logs"].some((route) => path === route || path.startsWith(`${route}/`))) return "meerkat";
  if (path === "/vault" || path.startsWith("/vault/")) return "rhino";
  if (
    path === "/templates"
    || path === "/development"
    || path.startsWith("/development/")
    || path === "/automations/build"
    || path.startsWith("/automations/build/")
    || path === "/automations/catalog/libraries"
    || path.startsWith("/automations/catalog/libraries/")
  ) return "weaver";

  return "lion";
}
