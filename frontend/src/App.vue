<script setup lang="ts">
import { ref, watch } from "vue";
import { useRoute } from "vue-router";
import { request } from "./api.mjs";
import { useCart } from "./stores/cart";
import { useFavorites } from "./stores/favorites";
import type { User } from "./types";

const cart = useCart();
const favorites = useFavorites();
const user = ref<User | null>(null);
const route = useRoute();
const mockup = import.meta.env.DEV && sessionStorage.getItem("mockup") === "1";

let authGeneration = 0;
watch(
  () => route.fullPath,
  async () => {
    const current = ++authGeneration;
    let resolved: User | null = null;
    try {
      resolved = await request("/auth/me");
    } catch {
      resolved = null;
    }
    if (current !== authGeneration) return;
    user.value = resolved;
    await favorites.syncForUser(resolved);
  },
  { immediate: true },
);
</script>
<template>
  <a class="skip" href="#main">Перейти к содержанию</a>
  <header class="site-header">
    <div class="wrap header-inner">
      <RouterLink to="/" class="brand">
        <img src="/assets/logo-mark.png" alt="" />
        <span>
          <strong>Дом пионов</strong>
          <small>Цветы, которые делают дом счастливее</small>
        </span>
      </RouterLink>
      <nav aria-label="Основная навигация">
        <RouterLink to="/catalog">Каталог</RouterLink>
        <RouterLink to="/quiz">Подобрать букет</RouterLink>
        <RouterLink to="/constructor">Конструктор</RouterLink>
        <RouterLink to="/account">Мои заказы</RouterLink>
      </nav>
      <div class="header-actions">
        <RouterLink class="quiet" :to="user ? '/account' : '/login'">
          {{ user ? (mockup ? "Личный кабинет" : user.name) : "Войти" }}
        </RouterLink>
        <RouterLink class="header-fav" to="/favorites" aria-label="Избранное">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path
              d="M12 20.5s-7.5-4.7-9.6-9.1C.8 8.1 2.6 4.5 6.3 4.5c2.1 0 4 1.1 5.7 3 1.7-1.9 3.6-3 5.7-3 3.7 0 5.5 3.6 3.9 6.9-2.1 4.4-9.6 9.1-9.6 9.1Z"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
              :fill="favorites.count > 0 ? 'currentColor' : 'none'"
            />
          </svg>
          <span class="fav-count">{{ favorites.count }}</span>
        </RouterLink>
        <RouterLink class="button" to="/cart">
          Корзина <span v-if="cart.items.length">{{ cart.items.length }}</span>
        </RouterLink>
      </div>
    </div>
  </header>
  <main id="main"><RouterView /></main>
  <footer class="footer">
    <div class="wrap footer-inner">
      <div>
        <strong class="serif">Дом пионов</strong>
        <p>Семейное хозяйство в Иркутске</p>
      </div>
      <nav aria-label="Ссылки в подвале">
        <RouterLink to="/catalog">Каталог</RouterLink>
        <RouterLink to="/favorites">Избранное</RouterLink>
        <RouterLink to="/account">Мои заказы</RouterLink>
        <RouterLink to="/admin">Панель хозяйства</RouterLink>
      </nav>
    </div>
  </footer>
</template>
