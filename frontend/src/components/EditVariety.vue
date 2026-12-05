<script setup lang="ts">
import {ref,watch} from 'vue';
import {request} from '../api.mjs';
const props=defineProps<{row:Record<string,any>;colors:Record<string,any>[]}>();
const emit=defineEmits<{saved:[]}>();
const data=ref<Record<string,any>>({}), error=ref(''), busy=ref(false);
watch(()=>props.row, row=>{data.value=JSON.parse(JSON.stringify(row));data.value.nameRu ||= data.value.name;error.value='';},{immediate:true});
function createProfile(){
 const id=`custom-${data.value.id}`;
 data.value.visualProfileId=id;
 data.value.visualProfile={id,latinName:'',primaryColor:'#e5c4ca',secondaryColors:['#f4e3e5'],flowerForm:'DOUBLE',petalShape:'BROAD',petalDensity:80,centerType:'CLOSED',centerColor:'#f4e3e5',diameterCm:15,bloomStage:'OPEN',colorPattern:'NONE',category:'OTHER',preliminary:true,visualAsset:null,visualAssetBud:null,renderMode:'PARAMETRIC',visualVariants:[{id:'v0',seed:1},{id:'v1',seed:2},{id:'v2',seed:3}],shape:{outerPetals:12,layers:7,ruffle:0.35,cup:0.6,petalWidth:0.9,centerRadius:0.35}};
}
async function save(){
 error.value='';busy.value=true;
 try{
  const row=data.value;
  if(row.visualProfile){row.visualProfile.visualAsset=row.visualProfile.visualAsset?.trim()||null;row.visualProfile.visualAssetBud=row.visualProfile.visualAssetBud?.trim()||null;}
  await request(`/admin/varieties/${row.id}`,{method:'PATCH',body:JSON.stringify({name:row.nameRu||row.name,nameRu:row.nameRu||row.name,originalName:row.originalName||null,color:row.color,price:row.price,description:row.description||'',photo_url:row.photo_url||null,active:row.active,visualProfileId:row.visualProfileId||null,visualProfile:row.visualProfile||null})});
  emit('saved');
 }catch(e){error.value=(e as Error).message;}finally{busy.value=false;}
}
</script>
<template>
<form class="form-grid" @submit.prevent="save">
 <label>Название на русском<input v-model="data.nameRu" required></label>
 <label>Международное название<input v-model="data.originalName"></label>
 <label>Цвет<select v-model="data.color" required><option v-if="data.color && !colors.some(c=>c.name===data.color)" :value="data.color">{{data.color}}</option><option v-for="color in colors" :key="color.id" :value="color.name">{{color.name}}</option></select></label>
 <label>Цена, ₽<input v-model="data.price" type="number" min="0" step="0.01" required></label>
 <label>Описание<textarea v-model="data.description" rows="4"></textarea></label>
 <label>Ссылка на фото<input v-model="data.photo_url" type="url"></label>
 <label class="check"><input v-model="data.active" type="checkbox"> Активен</label>
 <template v-if="data.visualProfile">
  <label>Визуализация<select v-model="data.visualProfile.renderMode"><option value="ASSET">Индивидуальные изображения</option><option value="PARAMETRIC">Настраиваемая модель</option></select></label>
  <label>Изображение раскрытого цветка<input v-model="data.visualProfile.visualAsset" type="text" placeholder="/assets/…"></label>
  <label>Изображение бутона<input v-model="data.visualProfile.visualAssetBud" type="text" placeholder="/assets/…"></label>
  <label>Группа<select v-model="data.visualProfile.category"><option value="LIGHT">Пионы светлых тонов</option><option value="PINK">Пионы розовых тонов</option><option value="RED">Пионы красных тонов</option><option value="OTHER">Пионы других тонов</option></select></label>
  <label>Основной цвет<input v-model="data.visualProfile.primaryColor" @input="data.visualProfile.renderMode='PARAMETRIC'" type="color"></label>
  <label v-for="(_, index) in data.visualProfile.secondaryColors" :key="index">Дополнительный оттенок <input v-model="data.visualProfile.secondaryColors[index]" @input="data.visualProfile.renderMode='PARAMETRIC'" type="color"></label>
  <label>Цвет сердцевины<input v-model="data.visualProfile.centerColor" @input="data.visualProfile.renderMode='PARAMETRIC'" type="color"></label>
  <label>Диаметр цветка, см<input v-model.number="data.visualProfile.diameterCm" type="number" min="1" max="40" step="0.1" required></label>
  <label>Плотность лепестков<input v-model.number="data.visualProfile.petalDensity" @input="data.visualProfile.renderMode='PARAMETRIC'" type="number" min="1" max="400" required></label>
  <label>Форма цветка<select v-model="data.visualProfile.flowerForm" @input="data.visualProfile.renderMode='PARAMETRIC'"><option value="DOUBLE">Махровая</option><option value="BOMB">Бомбовидная</option><option value="JAPANESE">Японская</option><option value="ITO">ИТО-гибрид</option></select></label>
  <label>Форма лепестков<select v-model="data.visualProfile.petalShape" @input="data.visualProfile.renderMode='PARAMETRIC'"><option value="BROAD">Широкие</option><option value="ROUNDED">Округлые</option><option value="RUFFLED">Гофрированные</option><option value="WAVY">Волнистые</option></select></label>
  <label>Сердцевина<select v-model="data.visualProfile.centerType" @input="data.visualProfile.renderMode='PARAMETRIC'"><option value="CLOSED">Закрытая</option><option value="DOMED">Куполообразная</option><option value="LEMON">Лимонная</option><option value="STAMINODES">Стаминодии</option><option value="STAMENS">Тычинки</option><option value="LAYERED">Многослойная</option></select></label>
  <label>Рисунок<select v-model="data.visualProfile.colorPattern" @input="data.visualProfile.renderMode='PARAMETRIC'"><option value="NONE">Однотонный</option><option value="FLECKS">Вкрапления</option><option value="BLUSH">Румянец</option><option value="BASE_FLARES">Отметины у основания</option><option value="BANDED">Полосатый</option><option value="PALE_EDGE">Светлые края</option></select></label>
  <label>Внешних лепестков<input v-model.number="data.visualProfile.shape.outerPetals" @input="data.visualProfile.renderMode='PARAMETRIC'" type="number" min="3" max="40" required></label>
  <label>Слоёв лепестков<input v-model.number="data.visualProfile.shape.layers" @input="data.visualProfile.renderMode='PARAMETRIC'" type="number" min="1" max="12" required></label>
  <label>Волнистость<input v-model.number="data.visualProfile.shape.ruffle" @input="data.visualProfile.renderMode='PARAMETRIC'" type="number" min="0" max="1" step="0.05" required></label>
  <label>Ширина лепестков<input v-model.number="data.visualProfile.shape.petalWidth" @input="data.visualProfile.renderMode='PARAMETRIC'" type="number" min="0.1" max="2" step="0.05" required></label>
  <label>Глубина чаши<input v-model.number="data.visualProfile.shape.cup" @input="data.visualProfile.renderMode='PARAMETRIC'" type="number" min="0" max="1" step="0.05" required></label>
  <label>Размер сердцевины<input v-model.number="data.visualProfile.shape.centerRadius" @input="data.visualProfile.renderMode='PARAMETRIC'" type="number" min="0.05" max="0.8" step="0.05" required></label>
  <label class="check"><input v-model="data.visualProfile.preliminary" type="checkbox"> Характеристики предварительные</label>
 </template>
 <div v-else><p>Индивидуальные характеристики сорта пока не заданы.</p><button class="button secondary" type="button" @click="createProfile">Добавить характеристики</button></div>
 <p v-if="error" class="error" role="alert">{{error}}</p><button class="button" :disabled="busy">Сохранить сорт</button>
</form>
</template>
