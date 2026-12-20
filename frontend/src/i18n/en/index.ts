import automations from "./automations.ts";
import operations from "./operations.ts";
import shell from "./shell.ts";

const catalog = { ...shell, ...operations, ...automations };
export type Catalog = typeof catalog;
export default catalog;
