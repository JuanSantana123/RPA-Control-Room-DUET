import baboon from "./baboon.ts";
import development from "./development.ts";
import administration from "./administration.ts";
import automations from "./automations.ts";
import operations from "./operations.ts";
import shell from "./shell.ts";

const catalog = { ...shell, ...operations, ...automations, ...administration, ...development, ...baboon };
export type Catalog = typeof catalog;
export default catalog;
