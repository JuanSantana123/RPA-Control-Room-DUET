import operations from "./operations.ts";
import shell from "./shell.ts";

const catalog = { ...shell, ...operations };
export type Catalog = typeof catalog;
export default catalog;
