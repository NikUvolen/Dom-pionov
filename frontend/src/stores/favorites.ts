import { defineStore } from 'pinia';
import { request } from '../api.mjs';
import { safeStorage } from '../cart-storage.mjs';
import {
  clearGuestFavorites,
  loadGuestFavorites,
  normalizeFavoriteIds,
  saveGuestFavorites,
} from '../favorites-storage.mjs';
import type { User } from '../types';

function hostStorage() {
  return safeStorage(typeof window === 'undefined' ? undefined : window);
}

let inFlightSync: Promise<void> | null = null;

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
      const task = (async () => {
        const storage = hostStorage();
        this.error = '';
        if (!user) {
          this.userId = null;
          this.ids = loadGuestFavorites(storage);
          return;
        }
        const guestIds = loadGuestFavorites(storage);
        if (guestIds.length) {
          for (const id of guestIds) {
            try {
              await request(`/favorites/${id}`, { method: 'POST' });
            } catch {
              /* Ignore inactive or deleted cultivars during guest merge. */
            }
          }
          clearGuestFavorites(storage);
        }
        try {
          const serverIds = await request('/favorites');
          this.userId = user.id;
          this.ids = normalizeFavoriteIds(serverIds);
        } catch (e) {
          this.error = (e as Error).message;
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
      if (inFlightSync) {
        await inFlightSync;
      }
      this.error = '';
      const exists = this.ids.includes(varietyId);
      const storage = hostStorage();
      if (this.userId !== null) {
        try {
          await request(`/favorites/${varietyId}`, {
            method: exists ? 'DELETE' : 'POST',
          });
          this.ids = exists
            ? this.ids.filter((id) => id !== varietyId)
            : normalizeFavoriteIds([...this.ids, varietyId]);
        } catch (e) {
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
