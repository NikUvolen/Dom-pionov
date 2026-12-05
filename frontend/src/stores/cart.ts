import { defineStore } from 'pinia';
import type { Bouquet } from '../types';
import {serializeBouquet,loadCart,saveCart,safeStorage} from '../cart-storage.mjs';
export const useCart = defineStore('cart', {
  state: () => {
    const storage = safeStorage(typeof window === 'undefined' ? undefined : window);
    return {
      items: (storage ? loadCart(storage) : []) as Bouquet[],
      preferredDate: '' as string,
    };
  },
  actions: {
    add(item: Bouquet) {
      this.items.push(serializeBouquet(item) as Bouquet);
    },
    setPreferredDate(date: string) {
      this.preferredDate = date;
    },
    remove(index: number) {
      this.items.splice(index, 1);
    },
    clear() {
      this.items = [];
    },
  },
});
export function persistCart(cart:ReturnType<typeof useCart>){cart.$subscribe((_mutation,state)=>{const storage=safeStorage(typeof window==='undefined'?undefined:window);if(storage)saveCart(storage,state.items);},{detached:true,flush:'sync'});}
