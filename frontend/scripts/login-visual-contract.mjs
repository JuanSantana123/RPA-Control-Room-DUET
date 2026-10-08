import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const baseUrl = process.env.SAVANNAZ_FRONTEND_URL ?? "http://127.0.0.1:5188";
const executablePath = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await chromium.launch({ executablePath, headless: true });

try {
  for (const viewport of [{ width: 320, height: 640 }, { width: 1440, height: 900 }]) {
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
    await page.getByRole("heading", { name: "Entre no SAVANNAZ Lion" }).waitFor();

    const result = await page.evaluate(() => {
      const submit = document.querySelector(".login-submit");
      const pageRect = document.querySelector(".login-page")?.getBoundingClientRect();
      const submitRect = submit?.getBoundingClientRect();
      const themeRect = document.querySelector(".login-topbar .theme-switcher")?.getBoundingClientRect();
      return {
        skeletonSeen: Boolean(globalThis.__savannazLoginSkeletonSeen),
        horizontalOverflow: document.documentElement.scrollWidth > innerWidth,
        submitReachable: Boolean(submitRect && submitRect.top >= 0 && submitRect.bottom <= innerHeight),
        viewportHeightLayout: Boolean(pageRect && pageRect.height <= innerHeight + 1),
        themeSwitcherComplete: Boolean(themeRect && themeRect.left >= 0 && themeRect.right <= innerWidth && themeRect.width >= 94),
      };
    });

    assert.equal(result.skeletonSeen, false, `${viewport.width}px não deve exibir skeleton de módulo`);
    assert.equal(result.horizontalOverflow, false, `${viewport.width}px não deve ter overflow horizontal`);
    assert.equal(result.submitReachable, true, `${viewport.width}px deve manter a ação principal acima da dobra`);
    assert.equal(result.viewportHeightLayout, true, `${viewport.width}px deve usar uma composição de uma viewport`);
    assert.equal(result.themeSwitcherComplete, true, `${viewport.width}px deve exibir as três opções de tema sem recorte`);
    await context.close();
  }
  console.log("login visual contract: 2/2");
} finally {
  await browser.close();
}
