const { chromium } = require("playwright"),
  fs = require("node:fs"),
  assert = require("node:assert/strict");
const root = ".runtime/kiosk/",
  url = "http://127.0.0.1:5179",
  scenario = process.argv[2] || "shop";
async function shot(page, id) {
  if (["03", "15", "manual"].includes(id))
    await page.setViewportSize({
      width: 1380,
      height: id === "03" ? 1350 : id === "manual" ? 1280 : 1170,
    });
  if (id === "06") await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(id === "07" || id === "17" ? 1400 : 350);
  const frame = await page.evaluate(() => ({
    w: document.documentElement.scrollWidth,
    h: document.documentElement.scrollHeight,
    wrong: /Choose File|No file chosen|\d{4}-\d\d-\d\d/.test(
      document.body.innerText,
    ),
  }));
  console.log(id, frame);
  await page.screenshot({
    path: root + "shots/" + id + ".png",
    animations: "disabled",
    fullPage: ["08", "09", "12", "18"].includes(id),
  });
  if (["03", "15", "manual"].includes(id))
    await page.setViewportSize({ width: 1380, height: 890 });
  assert(!frame.wrong);
}
(async () => {
  const browser = await chromium.launch({
    args: ["--enable-unsafe-swiftshader"],
  });
  const page = await browser.newPage({
    baseURL: url,
    viewport: { width: 1380, height: 890 },
    deviceScaleFactor: 2,
    locale: "ru-RU",
    storageState: scenario === "shop" ? root + "testbuyer.json" : undefined,
  });
  page.setDefaultTimeout(7500);
  const errors = [];
  page.on("pageerror", (e) => {
    errors.push(e.message);
    console.log(e.message.slice(0, 200));
  });
  page.on("response", (r) => {
    if (r.status() >= 400 && r.status() !== 401)
      console.log(r.status(), r.url().slice(0, 95));
  });
  try {
    if (scenario !== "shop") {
      await page.goto("/login");
      await page.getByLabel("Телефон", { exact: true }).fill("+79990000001");
      const pass = page.getByLabel("Пароль", { exact: true });
      const login = page.getByRole("button", { name: "Войти", exact: true });
      if (scenario === "owner") {
        await pass.fill("ошибка");
        await login.click();
        await page.getByText("Неверный номер телефона или пароль").waitFor();
        await shot(page, "01");
      }
      await pass.fill(
        process.env.DEMO_SELLER_PASSWORD ||
          fs.readFileSync(root + "pass", "utf8").trim(),
      );
      await login.click();
      await page.waitForURL("**/admin");
      const state = await page.request.get("/api/v1/admin/state");
      assert(
        (await state.json()).plots.some(
          (x) => x.note === "Условная расстановка кустов",
        ),
        "Не учебная база",
      );
    }
    await require("./" + scenario + "-smoke.cjs")[scenario](page, shot);
    assert.deepEqual(errors, []);
    console.log(scenario, "OK");
  } catch (e) {
    console.error(
      e.message.slice(0, 550),
      e.stack
        .split("\n")
        .filter((l) => l.includes(".cjs"))
        .slice(-3),
    );
    await page.screenshot({ path: root + "problem.png" });
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
