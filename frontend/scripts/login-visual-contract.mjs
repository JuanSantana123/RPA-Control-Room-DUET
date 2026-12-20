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
  const save = page.getByRole("button", { name: "Salvar e continuar" });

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

  // Segundo passo por e-mail: código, reenvio com espera, erro do servidor e queda do envio.
  const emailContext = await browser.newContext({ locale: "pt-BR", viewport: { width: 320, height: 720 } });
  const emailPage = await emailContext.newPage();
  const emailStep = (overrides = {}) => ({
    status: "email_code_required", next_step: "email_code_required",
    message: "Enviamos um código para o seu e-mail.", email_hint: "A***@empresa.test",
    email_sent: true, resend_in: 2, code_expires_in: 600, ...overrides,
  });
  let signedIn = false;
  let resends = 0;
  const codes = [];
  await emailPage.route("**/auth/me", (route) => signedIn
    ? route.fulfill({ json: { status: "success", user: { id: 1, username: "ana", name: "Ana", is_active: 1, permissions: [] } } })
    : route.fulfill({ status: 401, json: {} }));
  await emailPage.route("**/auth/login", (route) => route.fulfill({ json: emailStep() }));
  await emailPage.route("**/auth/email-code/resend", (route) => {
    resends += 1;
    return route.fulfill({ json: emailStep({ email_sent: false, resend_in: 60, message: "Não foi possível enviar o código agora. Avise o administrador." }) });
  });
  await emailPage.route("**/auth/email-code/verify", (route) => {
    codes.push(route.request().postDataJSON().code);
    if (codes.length === 1) return route.fulfill({ status: 401, json: { detail: "Código inválido ou vencido." } });
    signedIn = true;
    return route.fulfill({ json: { status: "success" } });
  });
  await emailPage.goto(`${baseUrl}/login`, { waitUntil: "networkidle" });
  await emailPage.locator("#username").fill("ana");
  await emailPage.locator("#password").fill("Temporary-qa-42!");
  await emailPage.getByRole("button", { name: "Entrar com segurança" }).click();
  await emailPage.getByRole("heading", { name: "Confira seu e-mail." }).waitFor();
  await emailPage.getByText("A***@empresa.test").waitFor();
  await emailPage.getByText(/10 minutos/).waitFor();
  assert.equal(await emailPage.getByText(/autenticador/i).count(), 0, "o código por e-mail não fala em autenticador");
  const resend = emailPage.getByRole("button", { name: /Reenviar código/ });
  assert.equal(await resend.isDisabled(), true, "o reenvio espera o tempo do servidor");
  const verify = emailPage.getByRole("button", { name: "Verificar e continuar" });
  assert.equal(await verify.isDisabled(), true);
  await emailPage.locator("#email-code").fill("12a34 56");
  await verify.click();
  await emailPage.getByRole("alert").getByText("Código inválido ou vencido.").waitFor();
  await emailPage.getByRole("button", { name: "Reenviar código", exact: true }).click();
  await emailPage.getByText(/Não foi possível enviar o código agora/).waitFor();
  assert.equal(resends, 1);
  assert.equal(await resend.isDisabled(), true, "depois de reenviar, a espera recomeça");
  assert.equal(await emailPage.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth), false);
  // Sem e-mail, quem guardou códigos de recuperação ainda entra.
  await emailPage.getByRole("button", { name: "Usar um código de recuperação" }).click();
  await emailPage.locator("#email-code").fill("ab12-cd34-ef");
  assert.equal(await emailPage.locator("#email-code").inputValue(), "AB12-CD34-EF");
  assert.equal(await verify.isDisabled(), false);
  await emailPage.getByRole("button", { name: "Usar o código do e-mail" }).click();
  await emailPage.locator("#email-code").fill("654321");
  await verify.click();
  await emailPage.waitForURL((url) => url.pathname !== "/login");
  assert.deepEqual(codes, ["123456", "654321"]);
  await emailContext.close();
  console.log("login visual contract: 3 viewports + first access + e-mail code");
} finally {
  await browser.close();
}
