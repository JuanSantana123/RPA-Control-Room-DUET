import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const baseUrl = process.env.SAVANNAZ_FRONTEND_URL ?? "http://127.0.0.1:5188";
const executablePath = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await chromium.launch({ executablePath, headless: true });

try {
  for (const viewport of [{ width: 320, height: 720 }, { width: 1440, height: 900 }, { width: 1920, height: 1080 }]) {
    const context = await browser.newContext({ viewport, colorScheme: "dark", locale: "pt-BR" });
    const page = await context.newPage();
    await page.addInitScript(() => {
      globalThis.__savannazLoginSkeletonSeen = false;
      new MutationObserver(() => {
        if (document.querySelector(".page-skeleton")) globalThis.__savannazLoginSkeletonSeen = true;
      }).observe(document.documentElement, { childList: true, subtree: true });
    });
    await page.route("**/auth/me", (route) => route.fulfill({ status: 401, contentType: "application/json", body: "{}" }));
    await page.goto(`${baseUrl}/login`, { waitUntil: "networkidle" });
    await page.getByRole("heading", { name: "Bem-vindo ao Lion." }).waitFor();

    const result = await page.evaluate(() => {
      const submitButton = document.querySelector(".access-view button[type='submit']");
      const submit = submitButton?.getBoundingClientRect();
      const pageRect = document.querySelector(".access-console")?.getBoundingClientRect();
      const themeRect = document.querySelector(".access-workspace__header .theme-switcher")?.getBoundingClientRect();
      const formRect = document.querySelector(".access-stage")?.getBoundingClientRect();
      const workspaceRect = document.querySelector(".access-workspace")?.getBoundingClientRect();
      const requiredCopy = [...document.querySelectorAll(".ui-field__required")]
        .some((node) => getComputedStyle(node).display !== "none");
      const workspaceCenter = workspaceRect ? (workspaceRect.left + workspaceRect.right) / 2 : 0;
      const formCenter = formRect ? (formRect.left + formRect.right) / 2 : -999;
      const themeLabels = [...document.querySelectorAll(".theme-switcher__option")]
        .map((node) => node.textContent?.trim())
        .filter(Boolean);
      const relativeLuminance = (color) => {
        const channels = color.match(/[\d.]+/g)?.slice(0, 3).map(Number) ?? [0, 0, 0];
        const linear = channels.map((value) => {
          const normalized = value / 255;
          return normalized <= .03928 ? normalized / 12.92 : ((normalized + .055) / 1.055) ** 2.4;
        });
        return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2];
      };
      const submitStyle = submitButton ? getComputedStyle(submitButton) : null;
      const foreground = submitStyle ? relativeLuminance(submitStyle.color) : 0;
      const background = submitStyle ? relativeLuminance(submitStyle.backgroundColor) : 1;
      const disabledContrast = (Math.max(foreground, background) + .05) / (Math.min(foreground, background) + .05);
      return {
        skeletonSeen: Boolean(globalThis.__savannazLoginSkeletonSeen),
        horizontalOverflow: document.documentElement.scrollWidth > innerWidth,
        submitReachable: Boolean(submit && submit.left >= 0 && submit.right <= innerWidth),
        fullHeight: Boolean(pageRect && pageRect.height >= innerHeight),
        themeSwitcherComplete: Boolean(themeRect && themeRect.left >= 0 && themeRect.right <= innerWidth),
        themeLabels,
        securityContextual: Boolean(document.querySelector(".access-view__meta .access-secure"))
          && !document.querySelector(".access-workspace__header .access-secure"),
        disabledContrast,
        formCentered: Math.abs(formCenter - workspaceCenter) < 4,
        requiredCopy,
        eyeAction: Boolean(document.querySelector("button[aria-label='Exibir senha'] svg")),
      };
    });

    assert.equal(result.skeletonSeen, false, `${viewport.width}px não deve exibir skeleton de módulo`);
    assert.equal(result.horizontalOverflow, false, `${viewport.width}px não deve ter overflow horizontal`);
    assert.equal(result.submitReachable, true, `${viewport.width}px deve manter a ação principal acessível`);
    assert.equal(result.fullHeight, true, `${viewport.width}px deve preencher a viewport`);
    assert.equal(result.themeSwitcherComplete, true, `${viewport.width}px deve exibir as opções de tema sem recorte`);
    assert.deepEqual(result.themeLabels, ["Claro", "Escuro", "Sistema"], `${viewport.width}px deve nomear cada opção de tema`);
    assert.equal(result.securityContextual, true, `${viewport.width}px deve posicionar a segurança junto ao contexto de acesso`);
    assert.ok(result.disabledContrast >= 4.5, `${viewport.width}px deve manter contraste legível no botão desabilitado`);
    assert.equal(result.formCentered, true, `${viewport.width}px deve centralizar o formulário no espaço disponível`);
    assert.equal(result.requiredCopy, false, `${viewport.width}px não deve repetir a palavra obrigatório`);
    assert.equal(result.eyeAction, true, `${viewport.width}px deve usar um ícone de olho real`);
    await context.close();
  }
  const context = await browser.newContext({ locale: "pt-BR" });
  const page = await context.newPage();
  await page.route("**/auth/me", (route) => route.fulfill({ status: 401, json: {} }));
  await page.route("**/auth/login", (route) => route.fulfill({
    json: { status: "password_change_required" },
  }));
  let passwordRequests = 0;
  await page.route("**/auth/first-access/password", (route) => {
    passwordRequests += 1;
    return passwordRequests === 1
      ? route.fulfill({
        status: 422,
        json: { detail: [{ loc: ["body", "new_password"], type: "string_too_short" }] },
      })
      : route.fulfill({ json: { status: "mfa_enrollment_required" } });
  });
  await page.route("**/auth/mfa/setup", (route) => route.fulfill({ json: {} }));

  await page.goto(`${baseUrl}/login`, { waitUntil: "networkidle" });
  await page.locator("#username").fill("qa-first-access");
  await page.locator("#password").fill("Temporary-qa-42!");
  await page.getByRole("button", { name: "Entrar com segurança" }).click();
  await page.getByRole("heading", { name: "Proteja sua conta." }).waitFor();
  const newPassword = page.locator("#new-password");
  const confirmation = page.locator("#password-confirmation");
  const save = page.getByRole("button", { name: "Salvar e ativar 2FA" });

  for (const [password, repeated] of [
    ["Qa!123abc", "Qa!123abc"],
    ["Qa!123abcdefgh", "Qa!123abcdefgX"],
    ["Qa!1" + "á".repeat(35), "Qa!1" + "á".repeat(35)],
    ["qa!123abcdefgh", "qa!123abcdefgh"],
  ]) {
    await newPassword.fill(password);
    await confirmation.fill(repeated);
    assert.equal(await save.isDisabled(), true, "os requisitos pendentes devem impedir o envio");
    await page.locator(".access-view form").evaluate((form) => form.requestSubmit());
    assert.equal(passwordRequests, 0);
  }

  await newPassword.fill("Qa!123abcdefgh");
  await confirmation.fill("Qa!123abcdefgh");
  await save.click();
  await page.getByRole("alert").getByText(/pelo menos 12 caracteres/).waitFor();
  await newPassword.fill("Qa!123abcdefghX");
  assert.equal(await page.getByRole("alert").count(), 0);
  await confirmation.fill("Qa!123abcdefghX");
  await save.click();
  await page.getByRole("heading", { name: "Adicione uma segunda camada." }).waitFor();
  assert.equal(passwordRequests, 2);
  await context.close();
  console.log("login visual contract: 3 viewports + first access");
} finally {
  await browser.close();
}
