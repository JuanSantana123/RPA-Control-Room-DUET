import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const baseUrl = process.env.SAVANNAZ_FRONTEND_URL ?? "http://127.0.0.1:5188";
const executablePath = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await chromium.launch({ executablePath, headless: true });

try {
  const context = await browser.newContext({ locale: "pt-BR" });
  await context.route("**/auth/me", (route) => route.fulfill({
    status: 401,
    contentType: "application/json",
    body: "{}",
  }));

  let loginRequestUrl = "";
  await context.route("**/auth/login", (route) => {
    loginRequestUrl = route.request().url();
    return route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Credencial de teste recusada." }),
    });
  });

  const page = await context.newPage();
  await page.goto(`${baseUrl}/login`, { waitUntil: "networkidle" });
  await page.getByLabel("Usuário").fill("contract-user");
  await page.locator("#password").fill("contract-password");
  await page.getByRole("button", { name: "Entrar com segurança" }).click();
  await page.waitForFunction(() => document.querySelector("[role='alert']"));

  const expected = new URL("/auth/login", baseUrl).toString();
  assert.equal(
    loginRequestUrl,
    expected,
    `O frontend empacotado deve autenticar em ${expected}, sem prefixo implícito /api.`,
  );
  console.log("runtime API contract: POST /auth/login");
} finally {
  await browser.close();
}
