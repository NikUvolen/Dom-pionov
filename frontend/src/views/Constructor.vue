<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import {validateBouquet} from '../checkout.mjs';
import {request} from '../api.mjs';
import {safeStorage} from '../cart-storage.mjs';
import {loadDraft,saveDraft,clearDraft,categoryLabel} from '../visual-ui.mjs';
import {useCart} from '../stores/cart';
import {useFavorites} from '../stores/favorites';
import type {Flower,Variety,Material} from '../types';
import BouquetPreview from '../components/BouquetPreview.vue';
import FlowerPortrait from '../components/FlowerPortrait.vue';

const varieties=ref<Variety[]>([]),materials=ref<Material[]>([]),flowers=ref<Flower[]>([]),packaging=ref<number|undefined>(),ribbon=ref<number|undefined>(),error=ref(''),loading=ref(true),added=ref(false),draftSaved=ref(false),category=ref(''),onlyFavorites=ref(false);
const packagingOptions = computed(() => materials.value.filter(m => ['FILM', 'PAPER'].includes(m.kind_code ?? m.kind)));
const ribbonOptions = computed(() => materials.value.filter(m => (m.kind_code ?? m.kind) === 'RIBBON'));
const selectedPackaging = computed(() => packagingOptions.value.find(m => m.id === packaging.value));
const selectedRibbon = computed(() => ribbonOptions.value.find(m => m.id === ribbon.value));
const unavailableDecoration = computed(() =>
 (packaging.value !== undefined && !(Number(selectedPackaging.value?.available) > 0)) ||
 (ribbon.value !== undefined && !(Number(selectedRibbon.value?.available) > 0)),
);
const cart=useCart();
const favorites=useFavorites();
const storage=safeStorage(typeof window==='undefined'?undefined:window);
const groupedVarieties=computed(()=>varieties.value.filter(v=>(!category.value||v.visualProfile?.category===category.value)&&(!onlyFavorites.value||favorites.has(v.id))));
function optionsFor(id:number){return varieties.value.filter(v=>v.id===id||((!category.value||v.visualProfile?.category===category.value)&&(!onlyFavorites.value||favorites.has(v.id))));}
onMounted(async()=>{
 try{
  [varieties.value,materials.value]=await Promise.all([request('/catalog/varieties'),request('/catalog/materials')]);
  const draft=storage&&loadDraft(storage);
  if(draft){flowers.value=draft.flowers;packaging.value=draft.packaging;ribbon.value=draft.ribbon;draftSaved.value=true;}
 }catch(e){error.value=(e as Error).message;}finally{loading.value=false;}
});
watch([flowers,packaging,ribbon],()=>{
 if(loading.value||!storage)return;
 draftSaved.value=saveDraft(storage,{flowers:flowers.value,packaging:packaging.value,ribbon:ribbon.value});
},{deep:true,flush:'sync'});
function addFlower(){const variety=groupedVarieties.value[0];if(variety)flowers.value.push({variety_id:variety.id,stage:'BUD',quantity:1});}
function resetDraft(){flowers.value=[];packaging.value=undefined;ribbon.value=undefined;if(storage)clearDraft(storage);draftSaved.value=false;added.value=false;}
function add(){if(unavailableDecoration.value)return;if(!validateBouquet(flowers.value)){error.value='Укажите положительное целое количество стеблей.';return;}error.value='';cart.add({kind:'CUSTOM',source:'CONSTRUCTOR',flowers:flowers.value,packaging_id:packaging.value,ribbon_id:ribbon.value});added.value=true;}
</script>
<template>
<div class="wrap section">
 <div class="page-head"><div><h1>Соберите свой букет</h1><p>Выберите состав и оформление. Стоимость проверим перед заказом.</p></div></div>
 <p v-if="loading">Загружаем ассортимент…</p><p v-else-if="error && !varieties.length" role="alert" class="error">{{error}}</p>
 <div v-else class="builder">
  <div>
   <p v-if="error" role="alert" class="error">{{error}}</p>
   <p v-if="!varieties.length" class="empty">Сорта пока не добавлены в каталог.</p>
   <div v-if="varieties.length" class="builder-filters">
    <label>Группа сортов<select v-model="category"><option value="">Все группы</option><option v-for="group in ['LIGHT','PINK','RED','OTHER']" :key="group" :value="group">{{categoryLabel(group)}}</option></select></label>
    <label class="check"><input v-model="onlyFavorites" type="checkbox"> Только избранные ({{favorites.count}})</label>
   </div>
   <p v-if="varieties.length && onlyFavorites && !groupedVarieties.length" class="empty">В избранном пока нет сортов. <RouterLink to="/catalog">Выбрать в каталоге</RouterLink></p>
   <div v-for="(flower,i) in flowers" :key="i" class="builder-row">
    <FlowerPortrait v-if="varieties.find(v=>v.id===flower.variety_id)" :variety="varieties.find(v=>v.id===flower.variety_id)!" :stage="flower.stage" class="builder-flower-portrait" />
    <label>Сорт<select v-model.number="flower.variety_id"><option v-if="!varieties.some(v=>v.id===flower.variety_id)" :value="flower.variety_id">Сорт недоступен</option><option v-for="v in optionsFor(flower.variety_id)" :key="v.id" :value="v.id">{{v.nameRu || v.name}}</option></select></label>
    <label>Раскрытие<select v-model="flower.stage"><option value="BUD">Бутон</option><option value="OPEN">Раскрытый</option></select></label>
    <label>Стеблей<input v-model.number="flower.quantity" type="number" min="1" required></label><button class="link-button" @click="flowers.splice(i,1)">Удалить</button>
   </div>
   <button class="button secondary" :disabled="!groupedVarieties.length" @click="addFlower">Добавить сорт</button>
   <div class="form-stack space">
    <label>
     <span>Упаковка <span v-if="selectedPackaging?.color_ref" class="material-swatch" :style="{backgroundColor: selectedPackaging.color_ref.hex_code}" aria-hidden="true"></span></span>
     <select v-model="packaging">
      <option :value="undefined">Без упаковки</option>
      <option v-if="packaging && !selectedPackaging" :value="packaging" disabled>Упаковка недоступна</option>
      <option v-for="m in packagingOptions" :key="m.id" :value="m.id" :disabled="Number(m.available) <= 0">
       {{ m.name }}{{ Number(m.available) <= 0 ? ' — нет в наличии' : '' }}
      </option>
     </select>
    </label>
    <label>
     <span>Лента <span v-if="selectedRibbon?.color_ref" class="material-swatch" :style="{backgroundColor: selectedRibbon.color_ref.hex_code}" aria-hidden="true"></span></span>
     <select v-model="ribbon">
      <option :value="undefined">Без ленты</option>
      <option v-if="ribbon && !selectedRibbon" :value="ribbon" disabled>Лента недоступна</option>
      <option v-for="m in ribbonOptions" :key="m.id" :value="m.id" :disabled="Number(m.available) <= 0">
       {{ m.name }}{{ Number(m.available) <= 0 ? ' — нет в наличии' : '' }}
      </option>
     </select>
    </label>
    <p v-if="unavailableDecoration">Выберите доступное оформление.</p>
    <button class="button" :disabled="!flowers.length || unavailableDecoration" @click="add">Добавить в корзину</button>
    <p v-if="added" role="status">Букет добавлен. <RouterLink to="/cart">Перейти в корзину</RouterLink></p>
    <p v-if="draftSaved" role="status">Черновик сохранён на этом устройстве.</p>
    <button v-if="flowers.length || draftSaved" type="button" class="link-button" @click="resetDraft">Очистить черновик</button>
   </div>
  </div>
  <BouquetPreview :flowers="flowers" :varieties="varieties" :packaging="selectedPackaging" :ribbon="selectedRibbon" />
 </div>
</div>
</template>
<style scoped>
.builder-filters { display: flex; gap: 16px; align-items: end; flex-wrap: wrap; margin-bottom: 16px; }
.builder-filters > label:first-child { flex: 1; min-width: 180px; }
.builder-row { grid-template-columns: 4.5rem minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr) auto; }
@media (max-width: 600px) { .builder-row { grid-template-columns: 1fr 1fr; } }
.builder-flower-portrait { width: 4.5rem; height: 4.5rem; flex: none; }
.material-swatch { display: inline-block; width: .9em; height: .9em; border: 1px solid var(--rule); border-radius: 50%; vertical-align: middle; }
</style>
