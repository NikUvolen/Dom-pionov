<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { useRouter } from "vue-router";
import { request } from "../api.mjs";
const router = useRouter();
const phone = ref(""),
  password = ref(""),
  error = ref(""),
  telegramError = ref(""),
  busy = ref(false),
  waiting = ref(false);
let timer: ReturnType<typeof setTimeout> | undefined;
let generation = 0;
const telegramUrl = ref("");
async function submit() {
  error.value = "";
  busy.value = true;
  try {
    await request("/auth/login", {
      method: "POST",
      body: JSON.stringify({ phone: phone.value, password: password.value }),
    });
    await router.push("/admin");
  } catch (e) {
    error.value =
      (e as Error & { status?: number }).status === 401
        ? "Неверный номер телефона или пароль"
        : (e as Error).message;
  } finally {
    busy.value = false;
  }
}
async function startTelegram() {
  telegramError.value = "";
  waiting.value = true;
  const current = ++generation;
  try {
    const result = await request("/auth/telegram/start", {
      method: "POST",
      body: "{}",
    });
    telegramUrl.value = result.url;
    const check = async () => {
      if (current !== generation) return;
      try {
        const data = await request("/auth/telegram/check", {
          method: "POST",
          body: JSON.stringify({ token: result.token }),
        });
        if (data.user) {
          waiting.value = false;
          await router.push("/account");
          return;
        }
        timer = setTimeout(check, 2000);
      } catch (e) {
        waiting.value = false;
        telegramError.value = (e as Error).message;
      }
    };
    await check();
  } catch (e) {
    waiting.value = false;
    telegramError.value = (e as Error).message;
  }
}
onBeforeUnmount(() => {
  generation++;
  if (timer) clearTimeout(timer);
});
</script>
<template>
  <div class="wrap section auth-page">
    <div class="auth-intro">
      <span class="eyebrow">Дом пионов · Иркутск</span>
      <h1>Рады вас видеть</h1>
      <p>Войдите, чтобы оформить заказ и следить за его готовностью.</p>
    </div>
    <div class="auth-grid">
      <section class="auth-card">
        <span class="auth-number">01</span>
        <h2>Покупателям</h2>
        <p>Войдите через Telegram и подтвердите номер телефона в боте.</p>
        <button
          class="button"
          type="button"
          :disabled="waiting"
          @click="startTelegram"
        >
          {{
            waiting ? "Ожидаем подтверждения…" : "Войти через Telegram"
          }}</button
        ><a
          v-if="waiting && telegramUrl"
          class="button secondary"
          :href="telegramUrl"
          target="_blank"
          rel="noopener noreferrer"
          >Открыть бота</a
        >
        <p v-if="waiting" role="status">
          Откройте бота и поделитесь своим контактом. После подтверждения вход
          произойдёт автоматически.
        </p>
        <p v-if="telegramError" class="error" role="alert">
          {{ telegramError }}
        </p>
      </section>
      <section class="auth-card">
        <span class="auth-number">02</span>
        <h2>Владельцу хозяйства</h2>
        <p>Используйте номер телефона и пароль своей учётной записи.</p>
        <form class="form-stack" @submit.prevent="submit">
          <label
            >Телефон<input
              v-model="phone"
              type="tel"
              autocomplete="tel"
              placeholder="+7"
              required /></label
          ><label
            >Пароль<input
              v-model="password"
              type="password"
              autocomplete="current-password"
              required
          /></label>
          <p v-if="error" role="alert" class="error">{{ error }}</p>
          <button class="button secondary" :disabled="busy">
            {{ busy ? "Проверяем…" : "Войти" }}
          </button>
        </form>
      </section>
    </div>
  </div>
</template>
<style scoped>
.auth-page {
  max-width: 1050px;
}
.auth-intro {
  text-align: center;
  max-width: 600px;
  margin: 0 auto 2.5rem;
}
.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.13em;
  color: #9e6576;
  font-size: 0.75rem;
  font-weight: 700;
}
.auth-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
}
.auth-card {
  padding: 32px;
  background: #fff;
  border: 1px solid #e8dedc;
  border-radius: 20px;
  box-shadow: 0 12px 40px #5c473b0a;
}
.auth-card h2 {
  margin-top: 8px;
}
.auth-card > p {
  min-height: 3em;
}
.auth-number {
  color: #bd8697;
  letter-spacing: 0.1em;
  font-size: 0.8rem;
}
.auth-card .button {
  width: 100%;
  margin-top: 1rem;
}
@media (max-width: 700px) {
  .auth-grid {
    grid-template-columns: 1fr;
  }
  .auth-card {
    padding: 24px;
  }
}
</style>
