import assert from "node:assert/strict";

import { effectiveLimits, readingCeiling, readingNotice, summarizeLimits } from "../src/components/baboon/assistants/readingLimits.ts";

const ceilings = [
    { location: "lion", reader: "pypdf", file_max_mb: null, site_max_mb: null },
    { location: "cheetah", reader: "pypdf", file_max_mb: 64, site_max_mb: 50 },
    { location: "cheetah", reader: "externo", file_max_mb: 40, site_max_mb: 50 },
];
const cheetah = readingCeiling(ceilings, "cheetah", "pypdf");
const lion = readingCeiling(ceilings, "lion", "pypdf");

// O teto muda com o lugar e com o leitor.
assert.equal(cheetah?.file_max_mb, 64);
assert.equal(readingCeiling(ceilings, "cheetah", "externo")?.file_max_mb, 40);
assert.equal(readingCeiling(ceilings, "cheetah", "desconhecido"), null);
// Servidor antigo, sem os tetos: nada a avisar.
assert.equal(readingCeiling(undefined, "cheetah", "pypdf"), null);

// Aviso só quando o teto é menor que o campo.
assert.equal(readingNotice("200", cheetah?.file_max_mb, "arquivo"), "Nesta opção, arquivo acima de 64 MB não será lido.");
assert.equal(readingNotice("200", cheetah?.site_max_mb, "página"), "Nesta opção, página acima de 50 MB não será lida.");
assert.equal(readingNotice("64", cheetah?.file_max_mb, "arquivo"), "");
assert.equal(readingNotice("50", cheetah?.file_max_mb, "arquivo"), "");
assert.equal(readingNotice("200", lion?.file_max_mb, "arquivo"), "");
assert.equal(readingNotice("", cheetah?.file_max_mb, "arquivo"), "");
assert.equal(readingNotice("abc", cheetah?.file_max_mb, "arquivo"), "");

// O resumo mostra o menor entre o campo e o teto.
assert.deepEqual(effectiveLimits({ base: "200", attachment: "20", site: "80" }, cheetah), { base: 64, attachment: 20, site: 50 });
assert.deepEqual(effectiveLimits({ base: "200", attachment: "20", site: "80" }, lion), { base: 200, attachment: 20, site: 80 });
assert.equal(
    summarizeLimits({ base: 64, attachment: 20, site: 50 }),
    "Nesta opção são lidos: arquivo das bases até 64 MB, anexo do chat até 20 MB e página de site até 50 MB.",
);
// Campo com erro: o resumo some em vez de mostrar um número inventado.
assert.equal(effectiveLimits({ base: "", attachment: "20", site: "80" }, cheetah), null);

console.log("reading limits contract: ok");
