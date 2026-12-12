<script setup lang="ts">
import { onMounted, ref } from "vue";
import { label, date, money } from "../format";
import { request } from "../api.mjs";
import type { User } from "../types";
interface BuyerOrder {
  id: number;
  status: string;
  desired_date: string;
  total: string;
  is_paid: boolean;
  photo_url: string | null;
}
const user = ref<User | null>(null),
  orders = ref<BuyerOrder[]>([]),
  error = ref(""),
  loading = ref(true);
const mockup = import.meta.env.DEV && sessionStorage.getItem("mockup") === "1";
onMounted(async () => {
  try {
    user.value = await request("/auth/me");
    orders.value = await request("/orders");
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
});
async function logout() {
  try {
    await request("/auth/logout", { method: "POST" });
    user.value = null;
    orders.value = [];
  } catch (e) {
    error.value = (e as Error).message;
  }
}
</script>
<template>
  <div class="wrap section">
    <div class="page-head">
      <div>
        <h1>Личный кабинет</h1>
        <p>Ваши заказы и фотографии готовых букетов.</p>
      </div>
      <button v-if="user" class="button secondary" @click="logout">
        Выйти
      </button>
    </div>
    <p v-if="loading">Загружаем…</p>
    <template v-else-if="user"
      ><div class="account-bar">
        <div>
          <strong>{{ mockup ? "Покупатель" : user.name }}</strong>
          <p>{{ mockup ? "Телефон покупателя" : user.phone }}</p>
        </div>
        <RouterLink
          v-if="user.role === 'SELLER'"
          class="button secondary"
          to="/admin"
          >Панель хозяйства</RouterLink
        >
      </div>
      <section class="notice space">
        <h2>Уведомления о заказах</h2>
        <p>
          {{
            user.telegram_linked
              ? "Telegram подключён."
              : "Telegram не подключён."
          }}
          Управляйте уведомлениями в настройках чата с ботом Telegram.
        </p>
        <a
          v-if="user.telegram_url"
          class="button secondary"
          :href="user.telegram_url"
          target="_blank"
          rel="noopener noreferrer"
          >Открыть бота в Telegram</a
        >
      </section>
      <h2>Заказы</h2>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <template v-if="mockup"
        ><article v-for="n in ['1', '2', '…', 'N']" :key="n" class="order-row">
          <strong>Заказ № {{ n }}</strong>
          <p>Дата получения · Статус · Сумма</p>
        </article></template
      ><template v-else
        ><p v-if="!orders.length" class="empty">
          У вас пока нет заказов.
          <RouterLink to="/catalog">Посмотреть каталог</RouterLink>
        </p>
        <article v-for="o in orders" :key="o.id" class="order-row">
          <div>
            <h3>Заказ № {{ o.id }}</h3>
            <p>
              Статус: {{ label(o.status) }} · Получение:
              {{ date(o.desired_date) }}
            </p>
            <p>
              Итого {{ money(o.total) }} ·
              {{ o.is_paid ? "Оплачен" : "Ожидает оплаты" }}
            </p>
            <img
              v-if="o.photo_url"
              class="order-photo"
              :src="o.photo_url"
              alt="Фото готового букета"
            />
          </div></article></template
    ></template>
    <div v-else>
      <p v-if="error" class="error">{{ error }}</p>
      <RouterLink class="button" to="/login">Войти</RouterLink>
    </div>
  </div>
</template>
