import { defineStore } from 'pinia';
import { request } from '../api.mjs';
import { safeStorage } from '../cart-storage.mjs';
import {
  loadGuestFavorites,
  normalizeFavoriteIds,
  saveGuestFavorites,
} from '../favorites-storage.mjs';
import type { User } from '../types';

function hostStorage() {
  return safeStorage(typeof window === 'undefined' ? undefined : window);
}

let inFlightSync: Promise<void> | null = null;
let generation = 0;

export const useFavorites = defineStore('favorites', {
  state: () => ({
    ids: loadGuestFavorites(hostStorage()) as number[],
    userId: null as number | null,
    error: '' as string,
  }),
  getters: {
    count: (state) => state.ids.length,
    has: (state) => (varietyId: number) => state.ids.includes(varietyId),
  },
  actions: {
    async syncForUser(user: User | null) {
      const current = ++generation;
      const storage = hostStorage();
      this.error = '';
      this.userId = user?.id ?? null;
      this.ids = user ? [] : loadGuestFavorites(storage);
      const task = (async () => {
        if (!user) return;
        const guestIds = loadGuestFavorites(storage);
        const pending: number[] = [];
        for (const id of guestIds) {
          if (current !== generation) return;
          try {
            await request(`/favorites/${id}`, { method: 'POST' });
          } catch (e) {
            pending.push(id);
            if (current === generation) this.error = (e as Error).message;
          }
        }
        if (current !== generation) return;
        saveGuestFavorites(storage, pending);
        try {
          const serverIds = await request('/favorites');
          if (current !== generation) return;
          this.ids = normalizeFavoriteIds(serverIds);
        } catch (e) {
          if (current === generation) this.error = (e as Error).message;
        }
      })();
      inFlightSync = task;
      try {
        await task;
      } finally {
        if (inFlightSync === task) {
          inFlightSync = null;
        }
      }
    },
    async toggle(varietyId: number) {
      const current = generation;
      if (inFlightSync) {
        await inFlightSync;
      }
      if (current !== generation) return;
      this.error = '';
      const exists = this.ids.includes(varietyId);
      const storage = hostStorage();
      if (this.userId !== null) {
        try {
          await request(`/favorites/${varietyId}`, {
            method: exists ? 'DELETE' : 'POST',
          });
          if (current !== generation) return;
          this.ids = exists
            ? this.ids.filter((id) => id !== varietyId)
            : normalizeFavoriteIds([...this.ids, varietyId]);
        } catch (e) {
          if (current !== generation) return;
          this.error = (e as Error).message;
          throw e;
        }
      } else {
        this.ids = exists
          ? this.ids.filter((id) => id !== varietyId)
          : normalizeFavoriteIds([...this.ids, varietyId]);
        saveGuestFavorites(storage, this.ids);
      }
    },
  },
});
