import { defineStore } from 'pinia';
import { safeStorage } from '../cart-storage.mjs';
import { loadGuestFavorites, normalizeFavoriteIds, saveGuestFavorites } from '../favorites-storage.mjs';
import type { User } from '../types';

function storage() { return safeStorage(typeof window === 'undefined' ? undefined : window); }
export const useFavorites = defineStore('favorites', {
  state: () => ({ ids: loadGuestFavorites(storage()) as number[], error: '' }),
  getters: { count: state => state.ids.length, has: state => (id: number) => state.ids.includes(id) },
  actions: {
    async syncForUser(_user: User | null) { this.ids = loadGuestFavorites(storage()); },
    async toggle(id: number) {
      this.ids = this.ids.includes(id) ? this.ids.filter(value => value !== id) : normalizeFavoriteIds([...this.ids, id]);
      saveGuestFavorites(storage(), this.ids);
    },
  },
});
