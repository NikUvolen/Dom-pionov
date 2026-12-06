<script setup lang="ts">
import {computed, onMounted, ref, watch} from 'vue';
import {request} from '../api.mjs';

type Row = {variety_id:number; variety_name:string; bush_count:number; opening_stems:number; planned_cut_stems:number; planned_sold_stems:number; revenue_override:string|null; planned_revenue:string};
type Plan = {id:number; year:number; start_date:string|null; end_date:string|null; status:string; per_bush:string; bush_count:number; planned_revenue:string; latest_version:number|null; draft_token:string|null; rows:Row[]|null};
type Version = {version:number; approved_at:string};
type Snapshot = Pick<Plan, "year"|"start_date"|"end_date"|"per_bush"|"bush_count"|"planned_revenue"|"rows"> & Version;
const plans=ref<Plan[]>([]), plan=ref<Plan|null>(null), versions=ref<Version[]>([]), selectedVersion=ref<number|null>(null);
const history=ref<Snapshot|null>(null);
const historyError=ref('');
const historicalReport=computed(()=>history.value && {path:'/admin/reports',query:{view:'plan',plan_id:String(plan.value?.id),version:String(history.value.version),year:String(history.value.year),start:history.value.start_date || undefined,end:history.value.end_date || undefined}});
const loading=ref(false), busy=ref(false), error=ref(''), message=ref(''), dirty=ref(false);
const year=ref(new Date().getFullYear()), start=ref(''), end=ref(''), perBush=ref('5000');
const rows=computed(()=>plan.value?.rows || []);
const totalCut=computed(()=>rows.value.reduce((sum,row)=>sum+Number(row.planned_cut_stems||0),0));
const totalSold=computed(()=>rows.value.reduce((sum,row)=>sum+Number(row.planned_sold_stems||0),0));
const totalRevenue=computed(()=>rows.value.reduce((sum,row)=>sum+(row.revenue_override !== null && row.revenue_override !== '' ? Number(row.revenue_override) : row.bush_count * Number(plan.value?.per_bush||0)),0));
const money=(value:number|string)=>new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(Number(value)||0);
const url='/admin/planning/seasons';
async function list(){plans.value=await request(url);}
async function open(id:number){loading.value=true; error.value=''; try { plan.value=await request(`${url}/${id}`); versions.value=await request(`${url}/${id}/versions`); selectedVersion.value=plan.value?.latest_version ?? null; dirty.value=false; } catch(e){error.value=(e as Error).message;} finally{loading.value=false;}}
async function perform(action:()=>Promise<void>){busy.value=true;error.value='';message.value='';try{await action();}catch(e){error.value=(e as Error).message;}finally{busy.value=false;}}
async function create(){await perform(async()=>{const result=await request(url,{method:'POST',body:JSON.stringify({year:year.value,start_date:start.value,end_date:end.value,per_bush:perBush.value})});await list();await open(result.id);message.value='План создан.';});}
async function save(){if(!plan.value)return;await perform(async()=>{const p=plan.value!;await request(`${url}/${p.id}`,{method:'PATCH',body:JSON.stringify({draft_token:p.draft_token,start_date:p.start_date,end_date:p.end_date,per_bush:p.per_bush,rows:rows.value.map(r=>({variety_id:r.variety_id,opening_stems:Number(r.opening_stems),planned_cut_stems:Number(r.planned_cut_stems),planned_sold_stems:Number(r.planned_sold_stems),revenue_override:r.revenue_override === '' ? null : r.revenue_override}))})});await list();await open(p.id);message.value='План сохранён.';});}
async function approve(){if(!plan.value || dirty.value)return;await perform(async()=>{const p=plan.value!;await request(`${url}/${p.id}/approve`,{method:'POST',body:JSON.stringify({draft_token:p.draft_token})});await list();await open(p.id);message.value='План утверждён.';});}
async function revise(){if(!plan.value)return;await perform(async()=>{const p=plan.value!;await request(`${url}/${p.id}/revisions`,{method:'POST',body:JSON.stringify({base_version:p.latest_version})});await list();await open(p.id);message.value='Черновик создан.';});}
watch(() => [plan.value?.id, selectedVersion.value] as const, async ([id, version], _, onCleanup) => {
 let current = true;
 onCleanup(() => { current = false; });
 history.value = null;
 historyError.value = '';
 if (!id || !version) return;
 try {
  const snapshot = await request(`${url}/${id}/versions/${version}`);
  if (current) history.value = snapshot;
 } catch (e) {
  if (current) historyError.value = (e as Error).message;
 }
});
async function choose(event:Event){const id=Number((event.target as HTMLSelectElement).value);if(dirty.value&&!window.confirm('Оставить несохранённые изменения?')){(event.target as HTMLSelectElement).value=String(plan.value?.id||'');return;} if(id)await open(id);else {plan.value=null;dirty.value=false;versions.value=[];selectedVersion.value=null;}}
onMounted(async()=>{loading.value=true;try{await list();}catch(e){error.value=(e as Error).message;}finally{loading.value=false;}});
</script>

<template>
 <section class="editor planning">
  <p v-if="error" class="error" role="alert">{{error}}</p><p v-if="message" role="status">{{message}}</p>
  <p v-if="loading">Загружаем планы…</p>
  <template v-else>
   <label v-if="plans.length">Сезон<select :value="plan?.id || ''" @change="choose"><option value="">Выберите план</option><option v-for="p in plans" :key="p.id" :value="p.id">{{p.year}} — {{p.status === 'DRAFT' ? 'Черновик' : 'Утверждён'}}</option></select></label>
   <details v-if="!dirty"><summary>Создать план</summary><form class="form-grid space" @submit.prevent="create"><label>Год<input v-model.number="year" type="number" min="2000" max="2100" required></label><label>Начало сезона<input v-model="start" type="date" required></label><label>Окончание сезона<input v-model="end" type="date" required></label><label>План на куст, ₽<input v-model="perBush" type="number" min="0" step="0.01" required></label><button class="button" :disabled="busy">Создать план</button></form></details>
   <template v-if="plan">
    <h2>План на {{plan.year}} год</h2><p>Статус: {{plan.status === 'DRAFT' ? 'Черновик' : 'Утверждён'}}</p>
    <form @submit.prevent="save" @input="dirty=true" @change="dirty=true">
     <fieldset :disabled="plan.status !== 'DRAFT' || busy">
      <div class="form-grid"><label>Начало сезона<input v-model="plan.start_date" type="date" required></label><label>Окончание сезона<input v-model="plan.end_date" type="date" required></label><label>План на куст, ₽<input v-model="plan.per_bush" type="number" min="0" step="0.01" required></label></div>
      <p>Активных кустов: {{plan.bush_count}}</p>
      <div class="table-wrap"><table><thead><tr><th>Сорт</th><th>Кустов</th><th>Начальный остаток</th><th>План срезки, шт.</th><th>План продаж, шт.</th><th>Плановая выручка, ₽</th></tr></thead><tbody><tr v-for="row in rows" :key="row.variety_id"><td>{{row.variety_name}}</td><td>{{row.bush_count ?? '—'}}</td><td><input v-if="plan.status==='DRAFT'" v-model.number="row.opening_stems" type="number" min="0" step="1" :aria-label="'Начальный остаток '+row.variety_name" required><span v-else>{{row.opening_stems ?? '—'}}</span></td><td><input v-if="plan.status==='DRAFT'" v-model.number="row.planned_cut_stems" type="number" min="0" step="1" :aria-label="'План срезки '+row.variety_name" required><span v-else>{{row.planned_cut_stems ?? '—'}}</span></td><td><input v-if="plan.status==='DRAFT'" v-model.number="row.planned_sold_stems" type="number" min="0" step="1" :aria-label="'План продаж '+row.variety_name" required><span v-else>{{row.planned_sold_stems ?? '—'}}</span></td><td><input v-if="plan.status==='DRAFT'" v-model="row.revenue_override" type="number" min="0" step="0.01" :placeholder="money(row.bush_count*Number(plan.per_bush))" :aria-label="'Выручка '+row.variety_name"><span v-else>{{money(row.planned_revenue)}}</span></td></tr></tbody><tfoot v-if="rows.length"><tr><th>Итого</th><td>{{plan.bush_count}}</td><td></td><td>{{totalCut}}</td><td>{{totalSold}}</td><td>{{money(plan.status==='DRAFT'?totalRevenue:plan.planned_revenue)}}</td></tr></tfoot></table></div>
      <p v-if="!rows.length">Нет данных по сортам.</p><p>Плановая выручка хозяйства: {{money(plan.status==='DRAFT' && rows.length ? totalRevenue : plan.planned_revenue)}} ₽</p>
      <button v-if="plan.status==='DRAFT'" class="button" :disabled="busy">Сохранить</button>
     </fieldset>
    </form>
    <div class="actions space"><button v-if="plan.status==='DRAFT'" class="button secondary" :disabled="busy || dirty" @click="approve">Утвердить план</button><button v-else class="button secondary" :disabled="busy" @click="revise">Редактировать план</button>
    <RouterLink v-if="historicalReport" class="button secondary" :to="historicalReport">Отчёт план-факт</RouterLink></div>
    <details v-if="versions.length">
     <summary>Утверждённые версии</summary>
     <label>Версия<select v-model.number="selectedVersion"><option v-for="v in versions" :key="v.version" :value="v.version">{{v.version}}</option></select></label>
     <p v-if="historyError" role="alert" class="error">{{historyError}}</p>
     <template v-if="history">
      <p>{{history.start_date ?? '—'}} — {{history.end_date ?? '—'}}</p>
      <p>Кустов: {{history.bush_count}} · Плановая выручка: {{money(history.planned_revenue)}} ₽</p>
      <div v-if="history.rows?.length" class="table-wrap">
       <table><thead><tr><th>Сорт</th><th>Кустов</th><th>План срезки, шт.</th><th>План продаж, шт.</th><th>Плановая выручка, ₽</th></tr></thead>
        <tbody><tr v-for="row in history.rows" :key="row.variety_id"><td>{{row.variety_name}}</td><td>{{row.bush_count}}</td><td>{{row.planned_cut_stems ?? '—'}}</td><td>{{row.planned_sold_stems ?? '—'}}</td><td>{{money(row.planned_revenue)}}</td></tr></tbody>
       </table>
      </div>
     </template>
    </details>
    <p v-if="dirty">Сохраните изменения перед утверждением.</p>
   </template>
  </template>
 </section>
</template>
<style scoped>
.planning details { margin: 1rem 0; }
.planning fieldset { border: 0; padding: 0; margin: 0; min-width: 0; }
.planning table { min-width: 760px; }
.planning td input { min-width: 85px; width: 100%; }
</style>
