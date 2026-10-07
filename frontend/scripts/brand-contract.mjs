import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import path from "node:path";

const root = process.cwd();
const productIds = ["lion", "cheetah", "weaver", "rhino", "meerkat"];
const read = (relativePath) => readFile(path.join(root, relativePath), "utf8");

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
}

const pathDefinitions = [...productMark.matchAll(/\b(?:lion|cheetah|weaver|rhino|meerkat):\s*"([^"]+)"/g)].map((match) => match[1]);
assert.equal(pathDefinitions.length, productIds.length);
assert.equal(new Set(pathDefinitions).size, productIds.length, "product symbols must use unique paths");
assert.match(savannazMark, /aria-label="SAVANNAZ"/);
assert.match(savannazMark, /compact/);
assert.match(savannazMark, /tone/);
assert.match(compatibilityMark, /SavannazMark/);

const publicAssets = await Promise.all([
  read("public/brand/savannaz-mark.svg"),
  read("public/brand/savannaz-mark-monochrome.svg"),
  read("public/favicon.svg"),
]);
const publicText = [types, registry, savannazMark, productMark, compatibilityMark, ...publicAssets].join("\n");
assert.doesNotMatch(publicText, /[🦁🐆🦏🦒🐘🐾]/u, "brand contract must not use generic animal emoji");
assert.ok(publicAssets.every((asset) => asset.includes("<svg")));

console.log("SAVANNAZ brand contract passed for five products and master mark.");
