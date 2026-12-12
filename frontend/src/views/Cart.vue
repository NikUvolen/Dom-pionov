<script setup lang="ts">
import { ref, computed, watch, onMounted } from "vue";
import FlowerPortrait from "../components/FlowerPortrait.vue";
import type { Variety } from "../types";
import { request } from "../api.mjs";
import { russianDateToIso } from "../russian-date.mjs";
import { useCart } from "../stores/cart";
const loggedIn = ref(false);
onMounted(async () => {
  try {
    loggedIn.value = !!(await request("/auth/me"));
  } catch {
    loggedIn.value = false;
  }
});
const varieties = ref<Variety[]>([]);
onMounted(async () => {
  try {
    varieties.value = await request("/catalog/varieties");
  } catch {
    /* Состав остаётся доступен при недоступном каталоге. */
  }
});
const cart = useCart(),
  fulfillment = ref<"PICKUP" | "TAXI">("PICKUP"),
  desired = ref(
    cart.preferredDate ? cart.preferredDate.split("-").reverse().join(".") : "",
  ),
  recipient_name = ref(""),
  recipient_phone = ref(""),
  address = ref(""),
  comment = ref(""),
  is_preorder = ref(false),
  quote = ref<any>(null),
  order = ref<any>(null),
  error = ref(""),
  busy = ref(false);
const dateIso = computed(() => russianDateToIso(desired.value));
const payload = computed(() => ({
  items: cart.items.map(({ recommendation_id, ...item }) => item),
  fulfillment: fulfillment.value,
  desired_date: dateIso.value,
  recipient_name: recipient_name.value,
  recipient_phone: recipient_phone.value,
  comment: [
    fulfillment.value === "TAXI" ? `Адрес доставки: ${address.value}` : "",
    comment.value,
  ]
    .filter(Boolean)
    .join("\n"),
  is_preorder: is_preorder.value,
}));
watch(
  payload,
  () => {
    quote.value = null;
  },
  { deep: true, flush: "sync" },
);
async function calculate() {
  error.value = "";
  if (!dateIso.value) {
    error.value = "Укажите корректную дату в формате ДД.ММ.ГГГГ.";
    return;
  }
  busy.value = true;
  try {
    const snapshot = JSON.stringify(payload.value);
    const result = await request("/orders/quote", {
      method: "POST",
      body: snapshot,
    });
    if (snapshot === JSON.stringify(payload.value)) quote.value = result;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
let checkoutKey = "";
watch(
  payload,
  () => {
    checkoutKey = "";
  },
  { deep: true },
);
async function submit() {
  if (!quote.value || busy.value) return;
  checkoutKey ||= crypto.randomUUID();
  error.value = "";
  busy.value = true;
  try {
    order.value = await request("/orders", {
      method: "POST",
      headers: { "X-Operation": checkoutKey },
      body: JSON.stringify({
        ...payload.value,
        expected_total: quote.value.total,
      }),
    });
    cart.clear();
  } catch (e) {
    quote.value = null;
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="wrap section">
    <h1>Корзина</h1>
    <div v-if="order" class="notice">
      <h2>Заказ № {{ order.id }} создан</h2>
      <p>Сумма: {{ order.total }} ₽.</p>
      <RouterLink to="/account">Посмотреть заказ</RouterLink>
    </div>
    <p v-else-if="!cart.items.length" class="empty">
      Корзина пуста. <RouterLink to="/catalog">Выбрать пионы</RouterLink>
    </p>
    <div v-else class="checkout-layout">
      <div>
        <article v-for="(item, i) in cart.items" :key="i" class="cart-row">
          <div>
            <p class="display-title">
              {{
                item.kind === "STEMS"
                  ? "Пионы"
                  : item.kind === "READY"
                    ? "Готовый букет"
                    : "Индивидуальный букет"
              }}
            </p>
            <div
              v-for="(flower, j) in item.flowers"
              :key="j"
              class="cart-flower"
            >
              <FlowerPortrait
                v-if="varieties.find((v) => v.id === flower.variety_id)"
                class="cart-flower-portrait"
                :variety="varieties.find((v) => v.id === flower.variety_id)!"
                :stage="flower.stage"
              />
              <p>
                {{
                  varieties.find((v) => v.id === flower.variety_id)?.nameRu ||
                  varieties.find((v) => v.id === flower.variety_id)?.name ||
                  `Сорт № ${flower.variety_id}`
                }}, {{ flower.stage === "BUD" ? "бутон" : "раскрытый" }}
                <label
                  >Количество
                  <input
                    v-model.number="flower.quantity"
                    type="number"
                    min="1"
                    required
                    class="quantity"
                    :disabled="item.kind === 'READY'"
                /></label>
              </p>
            </div>
          </div>
          <button class="link-button" @click="cart.remove(i)">Удалить</button>
        </article>
      </div>
      <form
        class="checkout-form"
        @submit.prevent="quote ? submit() : calculate()"
      >
        <h2>Получение</h2>
        <label
          >Дата<input
            v-model="desired"
            type="text"
            inputmode="numeric"
            placeholder="ДД.ММ.ГГГГ"
            maxlength="10"
            required /></label
        ><label
          >Способ<select v-model="fulfillment">
            <option value="PICKUP">Самовывоз</option>
            <option value="TAXI">Отправка на такси</option>
          </select></label
        ><label>Имя получателя<input v-model="recipient_name" required /></label
        ><label
          >Телефон получателя<input
            v-model="recipient_phone"
            type="tel"
            required /></label
        ><label v-if="fulfillment === 'TAXI'"
          >Адрес<input v-model="address" required /></label
        ><label>Комментарий<textarea v-model="comment"></textarea></label>
        <p>Если нужного количества пока нет в наличии, оформите предзаказ.</p>
        <label class="check"
          ><input v-model="is_preorder" type="checkbox" /> Предзаказ</label
        >
        <p v-if="is_preorder">Наличие и дату получения подтвердит владелец.</p>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <div v-if="quote" class="quote">
          <p>Цветы: {{ quote.flower_total }} ₽</p>
          <p>Скидка: {{ quote.discount_amount }} ₽</p>
          <p>Оформление: {{ quote.material_total }} ₽</p>
          <p>
            Итого: <strong>{{ quote.total }} ₽</strong>
          </p>
        </div>
        <button class="button" :disabled="busy">
          {{
            busy
              ? "Подождите…"
              : quote
                ? "Подтвердить заказ"
                : "Проверить стоимость"
          }}
        </button>
        <p v-if="!loggedIn">
          <RouterLink to="/login">Войдите через Telegram</RouterLink>, чтобы
          отправить заказ.
        </p>
      </form>
    </div>
  </div>
</template>
<style scoped>
.cart-flower {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}
.cart-flower-portrait {
  width: 4rem;
  height: 4rem;
  object-fit: contain;
}
</style>
