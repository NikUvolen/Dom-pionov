const assert = require("node:assert/strict");

// page содержит отдельную авторизованную сессию покупателя и тестовую базу.
async function shop(page, shot) {
  const base = "http://127.0.0.1:5179";
  await page.goto(base + "/catalog");
  await page.evaluate(() => {
    sessionStorage.setItem("mockup", "1");
    localStorage.removeItem("dom-pionov-cart-v1");
  });
  await page.reload();
  await page.getByRole("heading", { name: "Каталог пионов" }).waitFor();
  await page.locator(".variety-card").first().waitFor();
  await shot(page, "03");
  await page
    .getByRole("button", { name: "Готовые букеты", exact: true })
    .click();
  await page.locator(".product-grid .product").first().waitFor();
  await shot(page, "04");

  await page.goto(base + "/quiz");
  await page.getByRole("heading", { name: "Подберём ваш букет" }).waitFor();
  await shot(page, "05");
  await page.locator("main select").first().selectOption({ label: "Подарок" });
  await page.getByRole("button", { name: "Далее", exact: true }).click();
  await page.locator("main select").first().selectOption({ label: "Нежное" });
  await page.getByRole("button", { name: "Далее", exact: true }).click();
  await page.getByRole("button", { name: "Далее", exact: true }).click();
  await page.getByLabel("Сколько стеблей").fill("9");
  await page.getByRole("button", { name: "Далее", exact: true }).click();
  await page.getByLabel("Бюджет, ₽").fill("5000");
  await page.getByRole("button", { name: "Далее", exact: true }).click();
  await page.getByRole("button", { name: "Найти букет" }).click();
  await page.getByRole("button", { name: "Доработать в 3D" }).waitFor();
  await shot(page, "06");
  await page.getByRole("button", { name: "Доработать в 3D" }).click();
  await page.getByRole("heading", { name: "Соберите свой букет" }).waitFor();
  await page.locator(".builder-row").first().waitFor();
  await page.locator(".builder canvas").waitFor({ state: "visible" });
  await shot(page, "07");
  await page
    .getByRole("button", { name: "Добавить в корзину", exact: true })
    .click();
  await page.getByRole("link", { name: "Перейти в корзину" }).click();
  await page.getByRole("heading", { name: "Корзина" }).waitFor();
  const desired = new Date(Date.now() + 7 * 86400000);
  const displayDate = [
    String(desired.getDate()).padStart(2, "0"),
    String(desired.getMonth() + 1).padStart(2, "0"),
    desired.getFullYear(),
  ].join(".");
  await page.getByLabel("Дата", { exact: true }).fill(displayDate);
  await page.getByLabel("Имя получателя").fill("Покупатель");
  await page.getByLabel("Телефон получателя").fill("+79990000001");
  await shot(page, "08");
  await page.getByRole("button", { name: "Проверить стоимость" }).click();
  await page.getByRole("button", { name: "Подтвердить заказ" }).waitFor();
  await page.getByRole("button", { name: "Подтвердить заказ" }).click();
  await page.getByRole("heading", { name: /Заказ № .* создан/ }).waitFor();
  await page.getByRole("link", { name: "Посмотреть заказ" }).click();
  await page.getByRole("heading", { name: "Личный кабинет" }).waitFor();
  await page.getByText("Telegram подключён.", { exact: false }).waitFor();
  assert.equal(
    await page.getByText("Телефон покупателя", { exact: true }).count(),
    1,
  );
  await shot(page, "09");
}
module.exports = { shop };
