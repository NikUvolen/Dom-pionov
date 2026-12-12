const assert = require("node:assert/strict");
async function daily(page, shot) {
  const go = async (name) => {
    await page.goto("/admin/" + name + "?mockup=0");
    await page.locator(".owner-tabs").waitFor();
  };
  const b = (name) => page.getByRole("button", { name, exact: true });
  const d = page.getByRole("dialog"),
    save = async (name) => {
      await b(name).click();
      await page.locator(".owner-message.success").waitFor();
      await page.locator(".owner-tabs").waitFor();
    };
  const state = async () =>
    await (await page.request.get("/api/v1/admin/state")).json();
  const initial = await state(),
    n = initial.bushes.length;
  const testName = "Лиловая бумага " + (initial.materials.length + 1);
  await go("garden");
  const map = page.locator(".owner-map");
  await map.click({ position: { x: 12, y: 12 } });
  await d.getByLabel("Год посадки").fill("2020");
  await save("Посадить");
  const one = (await state()).bushes.at(-1);
  assert.equal(one.planted_year, 2020);
  assert((await state()).bushes.length === n + 1);
  const plant = page.locator(".owner-bush").last();
  await plant.click();
  await b("Пересадить").click();
  await map.click({ position: { x: 62, y: 12 } });
  await save("Сохранить куст");
  assert.notEqual((await state()).bushes.at(-1).x_norm, one.x_norm);
  await plant.click();
  await page
    .getByLabel("Статус", { exact: false })
    .last()
    .selectOption({ label: "Удалён" });
  await save("Сохранить куст");
  assert(!(await state()).bushes.at(-1).is_active);
  await go("assortment");
  await b("Материалы").click();
  await b("+ Добавить материал").click();
  await d.getByLabel("Название").fill(testName);
  await d.getByLabel("Вид").fill("Подарочная бумага");
  await d.locator("select").first().selectOption("PAPER");
  await d.getByLabel("Цвет").fill("#ad96d0");
  await d.getByLabel("Единица").fill("лист");
  await d.getByLabel("Цена продажи").fill("85");
  await d.getByLabel("Начальный остаток").fill("16");
  await save("Сохранить");
  const material = (await state()).materials.find((m) => m.name === testName);
  assert(material?.color_ref?.hex_code === "#ad96d0");
  await page.goto("/constructor");
  await b("Добавить сорт").click();
  await page
    .locator("label")
    .filter({ hasText: "Упаковка" })
    .locator("select")
    .last()
    .selectOption({ label: testName });
  await page.locator(".builder canvas").waitFor();
  assert.equal(
    await page
      .locator(".material-swatch")
      .first()
      .evaluate((x) => getComputedStyle(x).backgroundColor),
    "rgb(173, 150, 208)",
  );
  await go("assortment");
  await b("Готовые букеты").click();
  await b("+ Добавить букет").click();
  const title = "Майское утро " + (initial.templates.length + 1);
  await d.getByLabel("Название").fill(title);
  await d.getByLabel("Опубликован").check();
  await d
    .locator("input[type=file]")
    .setInputFiles("frontend/public/assets/peony-pink.jpg");
  await d.locator("img").waitFor();
  await d.getByText("+ Добавить сорт").click();
  await d.getByText("+ Добавить материал").click();
  await d.locator("select").last().selectOption({ label: testName });
  await save("Сохранить букет");
  assert.equal(
    Number((await state()).materials.find((m) => m.id === material.id).stock),
    16,
  );
  await page.goto("/catalog");
  await b("Готовые букеты").click();
  await page.getByText(title, { exact: true }).waitFor();
  await go("orders");
  await b("+ Создать заказ").click();
  await d.getByLabel("Имя покупателя").fill("Заявка на неделю");
  await d.getByLabel("Телефон", { exact: true }).fill("+79995550123");
  await d.getByLabel("Предзаказ").check();
  await save("Создать заказ");
  await b("Предзаказы").click();
  const preorder = page
    .locator("tr")
    .filter({ hasText: "Заявка на неделю" })
    .first();
  const available = async () =>
    (await state()).batches.reduce((a, r) => a + Number(r.available), 0);
  const initialStock = await available();
  await preorder.getByText("Открыть").click();
  await save("Подтвердить заказ");
  assert.equal(await available(), initialStock - 1);
  await preorder.getByText("Открыть").click();
  await save("Отменить заказ");
  assert.equal(await available(), initialStock);
  await go("reports");
  if (!(await page.locator(".line").count()))
    await b("+ Добавить сорт").click();
  await page.getByLabel("План стеблей").fill("120");
  await save("Сохранить план");
  await b("План-факт").click();
  await page.locator(".owner-chart canvas").waitFor();
  const plan = await (
    await page.request.get(
      "/api/v1/admin/plan?year=" + new Date().getFullYear(),
    )
  ).json();
  assert.equal(plan.lines[0].quantity, 120);
  assert.equal(plan.planned_revenue, plan.lines[0].unit_price * 120);
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of [
    "/admin/garden",
    "/admin/orders",
    "/admin/assortment",
    "/admin/reports",
    "/catalog",
    "/constructor",
  ]) {
    await page.goto(path);
    await page.waitForTimeout(450);
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
      path,
    );
  }
}
module.exports = { daily };
