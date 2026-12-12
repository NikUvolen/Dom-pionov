const assert = require("node:assert/strict");

// Запускать только с авторизованным владельцем в отдельной учебной базе.
async function owner(page, shot) {
  const base = "http://127.0.0.1:5179";
  const go = async (section, mock = false) => {
    await page.goto(`${base}/admin/${section}?mockup=${mock ? 1 : 0}`);
    await page.locator(".owner-main .owner-header h1").waitFor();
    await page
      .locator(".owner-main")
      .getByText("Загрузка…")
      .waitFor({ state: "hidden" });
    const alert = page.locator('.owner-message[role="alert"]');
    if (await alert.count()) throw Error(await alert.first().innerText());
  };
  const button = (name) => page.getByRole("button", { name, exact: true });
  const selectTab = async (name) => button(name).click();
  const today = new Date();
  const displayDate = [
    String(today.getDate()).padStart(2, "0"),
    String(today.getMonth() + 1).padStart(2, "0"),
    today.getFullYear(),
  ].join(".");
  const checkSuccess = async () =>
    page
      .getByRole("status")
      .filter({ hasText: "Изменения сохранены" })
      .waitFor();

  await go("assortment");
  await button("Изменить").first().click();
  await shot(page, "02");
  await button("Закрыть").click();
  await go("dashboard", true);
  await shot(page, "10");
  await go("garden", true);
  await page.locator(".owner-bush").first().click();
  await shot(page, "11");
  await selectTab("Остатки");
  await shot(page, "12");
  await selectTab("Журнал срезки");
  await shot(page, "journal");
  await go("orders", true);
  await shot(page, "13");
  await button("Открыть").first().click();
  await shot(page, "14");
  await button("Закрыть").click();
  await go("assortment");
  await selectTab("Готовые букеты");
  await button("Изменить").first().click();
  await shot(page, "15");
  await button("Закрыть").click();
  await go("assortment", true);
  await selectTab("Материалы");
  await shot(page, "16");
  await go("customers", true);
  await shot(page, "clients");
  await go("reports", true);
  await button("+ Добавить сорт").click();
  await shot(page, "plan");
  await selectTab("План-факт");
  await shot(page, "17");
  await selectTab("Аналитический отчёт");
  await shot(page, "18");
  await go("garden");
  await button("Записать срезку").click();
  await page.getByLabel("Бутоны").fill("3");
  await button("+ Добавить сорт").click();
  await page
    .locator(".cutline")
    .last()
    .locator("select")
    .first()
    .selectOption({ index: 1 });
  await page.getByLabel("Раскрытые").last().fill("5");
  await shot(page, "cuts");
  await button("Сохранить срезку").click();
  await checkSuccess();
  await shot(page, "19b");
  await selectTab("Остатки");
  await button("Раскрылись").first().click();
  await button("Изменить стадию").click();
  await checkSuccess();
  await button("Списать").first().click();
  await page.getByLabel("Количество стеблей").fill("999999");
  await page.getByLabel("Причина").fill("Повреждение при хранении");
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Списать" }).click();
  await dialog
    .getByRole("alert")
    .filter({ hasText: "Недостаточно свободного остатка" })
    .waitFor();
  await shot(page, "19a");
  await page.getByLabel("Количество стеблей").fill("1");
  await dialog.getByRole("button", { name: "Списать" }).click();
  await checkSuccess();
  await go("assortment");
  await selectTab("Материалы");
  await selectTab("Движение");
  for (const name of ["Поступление", "Расход"]) {
    await button("+ Добавить движение").click();
    await dialog.locator("select").nth(1).selectOption({ label: name });
    await dialog
      .getByLabel("Количество", { exact: true })
      .fill(name === "Расход" ? "1" : "3");
    await button("Сохранить").click();
    await checkSuccess();
  }
  await go("orders");
  await button("+ Создать заказ").click();
  await page.getByLabel("Имя покупателя").fill("Проверочный покупатель");
  await page.getByLabel("Телефон", { exact: true }).fill("+79995550123");
  await dialog.getByText("+ Добавить сорт").click();
  await dialog
    .getByLabel("Сорт", { exact: true })
    .nth(1)
    .selectOption({ index: 1 });
  await dialog.getByText("+ Добавить материал").click();
  await page.getByLabel("Имя покупателя").fill("Покупатель");
  await page.getByLabel("Телефон", { exact: true }).fill("");
  await shot(page, "manual");
  await page.getByLabel("Имя покупателя").fill("Проверочный покупатель");
  await page.getByLabel("Телефон", { exact: true }).fill("+79995550123");
  const result = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/v1/orders") && r.request().method() === "POST",
  );
  await button("Создать заказ").click();
  const saved = (await (await result).json()).items[0];
  assert.equal(saved.flowers.length, 2);
  assert.equal(saved.materials.length, 1);
  await checkSuccess();
  const created = page
    .locator("tr")
    .filter({ hasText: "Проверочный покупатель" })
    .first();
  for (const name of [
    "Подтвердить заказ",
    "Начать сборку",
    "Готов к выдаче",
    "Завершить заказ",
  ]) {
    await created.getByRole("button", { name: "Открыть" }).click();
    if (name === "Начать сборку")
      await page.getByLabel("Оплачен", { exact: true }).check();
    await button(name).click();
    await checkSuccess();
  }
  await go("reports");
  await selectTab("Аналитический отчёт");
  for (const name of ["Скачать PDF", "Скачать XLSX"]) {
    const link = page.getByRole("link", { name });
    const href = await link.getAttribute("href");
    const response = await page.request.get(new URL(href, base).href);
    assert.equal(response.status(), 200, `${name}: ${response.status()}`);
    assert.ok((await response.body()).length > 100, `${name}: пустой файл`);
  }
}
module.exports = { owner };
