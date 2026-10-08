import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";

const root = process.cwd();
const productIds = ["lion", "cheetah", "weaver", "rhino", "meerkat"];
const read = (relativePath) => readFile(path.join(root, relativePath), "utf8");

const collectTextFiles = async (relativeDirectory) => {
  const directory = path.join(root, relativeDirectory);
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const relativePath = path.join(relativeDirectory, entry.name);
    if (entry.isDirectory()) {
      files.push(...await collectTextFiles(relativePath));
    } else if (/\.(?:css|html|svg|ts|tsx)$/i.test(entry.name)) {
      files.push(relativePath);
    }
  }
  return files;
};

const [types, registry, savannazMark, productMark, compatibilityMark] = await Promise.all([
  read("src/brand/types.ts"),
  read("src/brand/registry.ts"),
  read("src/components/brand/SavannazMark.tsx"),
  read("src/components/brand/ProductMark.tsx"),
  read("src/components/brand/BrandMark.tsx"),
]);

assert.match(types, /export type ProductId\s*=\s*"lion"\s*\|\s*"cheetah"\s*\|\s*"weaver"\s*\|\s*"rhino"\s*\|\s*"meerkat"/);
assert.match(types, /export interface ProductDefinition/);
assert.match(registry, /Record<ProductId, ProductDefinition>/);

for (const productId of productIds) {
  assert.match(registry, new RegExp(`${productId}:\\s*\\{`), `missing ${productId} registry entry`);
  assert.match(productMark, new RegExp(`${productId}:\\s*[^,]+`), `missing ${productId} symbol path`);
  const asset = await read(`public/brand/${productId}.svg`);
  assert.match(asset, new RegExp(`aria-label="SAVANNAZ ${productId[0].toUpperCase()}${productId.slice(1)}`));
  assert.match(asset, /<path\b/);
  assert.match(asset, /data-brand-family="horizon-circuit"/);
  assert.ok((asset.match(/<path\b/g) ?? []).length >= 2, `${productId} needs primary and signal layers`);
}

const [circuitSection = "", signalSection = ""] = [
  productMark.match(/const SYMBOL_PATHS[^=]*=\s*\{([\s\S]*?)\n\};/)?.[1],
  productMark.match(/const SIGNAL_PATHS[^=]*=\s*\{([\s\S]*?)\n\};/)?.[1],
];
const collectPaths = (section) => [...section.matchAll(/\b(?:lion|cheetah|weaver|rhino|meerkat):\s*"([^"]+)"/g)].map((match) => match[1]);
const circuitDefinitions = collectPaths(circuitSection);
const signalDefinitions = collectPaths(signalSection);
assert.equal(circuitDefinitions.length, productIds.length);
assert.equal(signalDefinitions.length, productIds.length);
assert.equal(new Set(circuitDefinitions).size, productIds.length, "product circuits must use unique paths");
assert.equal(new Set(signalDefinitions).size, productIds.length, "product signals must use unique paths");
assert.match(savannazMark, /aria-label="SAVANNAZ"/);
assert.match(savannazMark, /compact/);
assert.match(savannazMark, /tone/);
assert.match(savannazMark, /data-brand-geometry="horizon-circuit-v2"/);
assert.match(compatibilityMark, /SavannazMark/);

const publicAssets = await Promise.all([
  read("public/brand/savannaz-mark.svg"),
  read("public/brand/savannaz-mark-monochrome.svg"),
  read("public/favicon.svg"),
]);
const publicText = [types, registry, savannazMark, productMark, compatibilityMark, ...publicAssets].join("\n");
assert.doesNotMatch(publicText, /[🦁🐆🦏🦒🐘🐾]/u, "brand contract must not use generic animal emoji");
assert.ok(publicAssets.every((asset) => asset.includes("<svg")));

const forbiddenPurple = /\b(?:purple|violet|indigo)\b|#(?:594ec7|5a52d6|6a5ee0|7c3aed|8900ff|8b5cf6|9135ff|968ceb|a78bfa|b0a8ff|bdb6ff|c2bcff|c4b5fd|ebe9f9|eee6ff)|rgba\(\s*(?:89\s*,\s*78\s*,\s*199|109\s*,\s*93\s*,\s*252|124\s*,\s*58\s*,\s*237|139\s*,\s*92\s*,\s*246)/i;
const visualFiles = [
  ...await collectTextFiles("src"),
  ...await collectTextFiles("public"),
];
const purpleResidues = [];
const coloredShadowResidues = [];
for (const relativePath of visualFiles) {
  const contents = await read(relativePath);
  if (forbiddenPurple.test(contents)) purpleResidues.push(relativePath.replaceAll("\\", "/"));
  if (/box-shadow\s*:[^;]*(?:var\(--color-primary\)|rgba\(\s*(?:37\s*,\s*99\s*,\s*235|59\s*,\s*130\s*,\s*246|13\s*,\s*111\s*,\s*115|105\s*,\s*200\s*,\s*191))/is.test(contents)) {
    coloredShadowResidues.push(relativePath.replaceAll("\\", "/"));
  }
}
assert.deepEqual(
  purpleResidues,
  [],
  `Horizon Circuit must not contain purple interaction residues: ${purpleResidues.join(", ")}`,
);
assert.deepEqual(
  coloredShadowResidues,
  [],
  `Elevation must be neutral; use the shared focus token for focus rings: ${coloredShadowResidues.join(", ")}`,
);

const globalStyles = await read("src/index.css");
assert.match(globalStyles, /::selection\s*\{[^}]*var\(--selection-text\)[^}]*var\(--selection-background\)/s);

console.log("SAVANNAZ brand contract passed for five products and master mark.");
