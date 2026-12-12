const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({
      baseURL: "http://127.0.0.1:" + process.argv[2],
      viewport: { width: 390, height: 844 },
      locale: "ru-RU",
    });
    page.setDefaultTimeout(10000);
    await page.goto("/login");
    await page.getByText("Войти через Telegram", { exact: true }).click();
    const href = await page
      .getByText("Открыть бота", { exact: true })
      .getAttribute("href");
    const link = new URL(href);
    assert.equal(link.pathname, "/kiosk_test_bot");
    console.log(link.searchParams.get("start"));
    await page.waitForURL("**/account");
    await page.getByText("Telegram подключён.", { exact: false }).waitFor();
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      390,
    );
    assert.equal(
      (await (await page.request.get("/api/v1/auth/me")).json()).role,
      "BUYER",
    );
    await page
      .context()
      .storageState({ path: ".runtime/kiosk/testbuyer.json" });
  } finally {
    await browser.close();
  }
})();
