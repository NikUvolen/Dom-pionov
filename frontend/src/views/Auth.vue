<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { useRouter } from "vue-router";
import { request } from "../api.mjs";
const router = useRouter();
const mode = ref<"login" | "register">("login"),
  name = ref(""),
  phone = ref(""),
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
    const result =
      mode.value === "login"
        ? await request("/auth/login", {
            method: "POST",
            body: JSON.stringify({ phone: phone.value, password: password.value }),
          })
        : await request("/auth/register", {
            method: "POST",
            body: JSON.stringify({
              name: name.value,
              phone: phone.value,
              password: password.value,
            }),
          });
    await router.push(result.role === "SELLER" ? "/admin" : "/account");
  } catch (e) {
    const failed = e as Error & { status?: number };
    error.value =
      mode.value === "login" && failed.status === 401
        ? "Неверный номер телефона или пароль"
        : failed.message;
  } finally {
    busy.value = false;
  }
}
function switchMode() {
  mode.value = mode.value === "login" ? "register" : "login";
  error.value = "";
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
    <section class="auth-card">
      <span class="auth-number">Личный кабинет</span>
      <h2>{{ mode === "login" ? "Вход" : "Регистрация покупателя" }}</h2>
      <p class="auth-lead">
        {{
          mode === "login"
            ? "Одна форма для покупателей и владельца хозяйства: введите номер телефона и пароль."
            : "Укажите имя, номер телефона и пароль не короче восьми символов."
        }}
      </p>
      <form class="form-stack" @submit.prevent="submit">
        <label v-if="mode === 'register'"
          >Имя<input
            v-model="name"
            autocomplete="name"
            required /></label
        ><label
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
            :autocomplete="
              mode === 'login' ? 'current-password' : 'new-password'
            "
            :minlength="mode === 'register' ? 8 : undefined"
            required
        /></label>
        <p v-if="mode === 'register'" class="auth-hint">
          Не менее 8 символов.
        </p>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <button class="button" :disabled="busy">
          {{
            busy
              ? "Проверяем…"
              : mode === "login"
                ? "Войти"
                : "Зарегистрироваться"
          }}
        </button>
      </form>
      <button class="auth-switch" type="button" @click="switchMode">
        {{
          mode === "login"
            ? "Зарегистрироваться по телефону"
            : "У меня уже есть пароль"
        }}
      </button>
      <p class="auth-sep"><span>или</span></p>
      <button
        class="button secondary"
        type="button"
        :disabled="waiting"
        @click="startTelegram"
      >
        {{ waiting ? "Ожидаем подтверждения…" : "Войти через Telegram" }}</button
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
  </div>
</template>
<style scoped>
.auth-page {
  max-width: 620px;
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
.auth-card {
  max-width: 480px;
  margin: 0 auto;
  padding: 36px;
  background: #fff;
  border: 1px solid #e8dedc;
  border-radius: 20px;
  box-shadow: 0 12px 40px #5c473b0a;
}
.auth-card h2 {
  margin-top: 8px;
}
.auth-lead {
  min-height: 3em;
}
.auth-hint {
  margin: -0.25rem 0 0;
  color: #8b7a72;
  font-size: 0.85rem;
}
.auth-switch {
  display: block;
  width: 100%;
  margin-top: 0.9rem;
  padding: 0;
  border: 0;
  background: none;
  color: #a34d69;
  font: inherit;
  font-size: 0.9rem;
  text-align: center;
  cursor: pointer;
}
.auth-sep {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 1.1rem 0 0;
  color: #b09c94;
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}
.auth-sep::before,
.auth-sep::after {
  content: "";
  flex: 1;
  height: 1px;
  background: #e8dedc;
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
  .auth-card {
    padding: 24px;
  }
}
</style>
