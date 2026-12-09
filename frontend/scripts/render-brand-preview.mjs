import { readFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright-core";

const root = process.cwd();
const output = path.resolve(root, "../output/brand");
const browserPaths = [
  process.env.SAVANNAZ_BRAND_BROWSER,
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
].filter(Boolean);

const products = [
  ["savannaz", "SAVANNAZ", "Ecossistema"],
  ["lion", "LION", "Control Room"],
  ["cheetah", "CHEETAH", "Runner"],
  ["weaver", "WEAVER", "Studio"],
  ["rhino", "RHINO", "Vault"],
  ["meerkat", "MEERKAT", "Observabilidade"],
  ["elephant", "ELEPHANT", "Knowledge"],
];

const markData = new Map(await Promise.all(products.map(async ([id]) => {
  const png = await readFile(path.join(root, "public/brand/products", `${id}-mark.png`));
  return [id, `data:image/png;base64,${png.toString("base64")}`];
})));

await mkdir(output, { recursive: true });
let browser;
for (const executablePath of browserPaths) {
  try {
    browser = await chromium.launch({ executablePath, headless: true });
    break;
  } catch {
    // Tenta o próximo navegador instalado.
  }
}
if (!browser) throw new Error("Edge ou Chrome não encontrado para renderizar as marcas.");

try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 920 }, deviceScaleFactor: 1 });
  const cards = products.map(([id, name, role]) => `
    <article><img src="${markData.get(id)}" alt="${name}"/><div><strong>${name}</strong><span>${role}</span></div></article>
  `).join("");
  await page.setContent(`<!doctype html><html lang="pt-BR"><meta charset="utf-8"/><style>
    *{box-sizing:border-box}body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#101b18}
    main{display:grid;grid-template-columns:1fr 1fr;width:1280px;height:920px}
    section{padding:50px}section.dark{background:#081310;color:#f3f8f6}section.light{background:#f5f8f5;color:#202c27}
    h1{font-size:16px;letter-spacing:.14em;margin:0 0 12px}p{margin:0 0 30px;color:#8fa9a0;font-size:14px}section.light p{color:#62776e}
    .grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}article{display:flex;align-items:center;gap:15px;min-height:98px;padding:14px;border:1px solid #284039;border-radius:14px;background:#10201b}
    section.light article{border-color:#d7e3dc;background:#fff}img{width:66px;height:66px;flex:none;object-fit:contain;filter:drop-shadow(0 2px 2px #0004)}
    strong,span{display:block}strong{font-size:14px;letter-spacing:.07em}span{margin-top:4px;font-size:12px;opacity:.68}
  </style><main>
    <section class="dark"><h1>SAVANNAZ · FAMÍLIA OFICIAL</h1><p>Uma plataforma. Seis produtos. Tema escuro.</p><div class="grid">${cards}</div></section>
    <section class="light"><h1>SAVANNAZ · FAMÍLIA OFICIAL</h1><p>Uma plataforma. Seis produtos. Tema claro.</p><div class="grid">${cards}</div></section>
  </main></html>`);
  await page.screenshot({ path: path.join(output, "savannaz-brand-sheet.png") });

  for (const id of ["lion", "cheetah"]) {
    await page.setViewportSize({ width: 256, height: 256 });
    await page.setContent(`<!doctype html><html><style>*{box-sizing:border-box}body{margin:0;width:256px;height:256px;display:grid;place-items:center;background:transparent}.tile{width:256px;height:256px;display:grid;place-items:center;background:#081310;border-radius:54px}.tile img{width:228px;height:228px;object-fit:contain}</style><div class="tile"><img src="${markData.get(id)}"/></div></html>`);
    await page.screenshot({ path: path.join(output, `${id}-windows-icon.png`), omitBackground: true });
  }
} finally {
  await browser.close();
}

console.log(output);
