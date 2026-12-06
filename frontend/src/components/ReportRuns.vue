<script setup lang="ts">
import {computed,onMounted,reactive,ref,watch} from 'vue';
import {useRoute} from 'vue-router';
import {request} from '../api.mjs';
import ReportRunChart from './ReportRunChart.vue';
type Column={key:string;label:string;unit:string|null};
type Chart={key:string;title:string;unit:string;series:{key:string;label:string;style:string;points:{x:string|number;value:string|number|null}[]}[]};
type Result={id:string;type:string;filters:{start?:string;end?:string;as_of?:string;year?:number;version?:number;mode?:string};metrics:{key:string;label:string;value:string|number|null;unit:string|null}[];charts:Chart[];tables:{key:string;title:string;columns:Column[];rows:Record<string,unknown>[];totals:Record<string,unknown>|null}[];forecast_details?:{status:string}};
const route=useRoute();const today=new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Irkutsk'});const mode=ref(route.query.view==='plan'?'PLAN_ACTUAL':'ANALYTICS');
const views=[['SALES','Продажи'],['VARIETIES','Сорта'],['CUSTOMERS','Покупатели'],['BOUQUETS','Виды букетов'],['MATERIALS','Расходные материалы'],['HARVEST','Срезка и потери'],['PAYMENTS','Платежи'],['CHANNELS','Каналы заказов'],['PREORDERS_RECOMMENDATIONS','Предзаказы и подбор']];
const f=reactive({start:today.slice(0,4)+'-01-01',end:today,view:'SALES',group_by:'day',basis:'completed',mode:'PER_PERIOD',variety_id:'',customer_id:'',plot_id:'',kind:'',channel:'',status:'',years:[] as number[],alignment:'SEASON_DAY',comparisonMetric:'FLOWER_REVENUE',plan_id:String(route.query.plan_id||''),version:String(route.query.version||''),as_of:today,metric:'FLOWER_REVENUE'});
type Measure={key:string;label:string};
const availableMeasures=ref<Measure[]>([]);
const selectedMeasures=ref<string[]>([]);
const hasMeasureSelection=ref(false);
const historicalSeasons=ref<any[]>([]);
const seasonYears=computed(()=>[...new Set([...plans.value.map(p=>p.year),...historicalSeasons.value.map(p=>p.year)])].sort((a,b)=>b-a));
const plans=ref<any[]>([]),versions=ref<any[]>([]),varieties=ref<any[]>([]),customers=ref<any[]>([]),plots=ref<any[]>([]),result=ref<Result|null>(null),error=ref(''),busy=ref(false);
const paymentFilters=['customer_id','channel','status'];
const filterSet=computed(()=>{
 if(f.mode==='SEASON_COMPARISON')return new Set(['variety_id','plot_id']);
 if(f.view==='PAYMENTS'||(f.view==='SALES'&&f.basis==='paid'))return new Set(paymentFilters);
 return new Set(({SALES:['variety_id','customer_id','plot_id','kind','channel','status'],VARIETIES:['variety_id','plot_id'],CUSTOMERS:['customer_id','channel'],BOUQUETS:['kind'],HARVEST:['variety_id','plot_id'],CHANNELS:['channel','status'],PREORDERS_RECOMMENDATIONS:['variety_id','plot_id','channel','status']} as Record<string,string[]>)[f.view]||[]);
});
function show(v: unknown) {
 if (v === null || v === undefined) return '—';
 if (typeof v === 'number') return new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2}).format(v);
 if (typeof v === 'string' && /^-?\d+\.\d+$/.test(v)) {
  const [whole, fraction=''] = v.split('.');
  const decimals = fraction.replace(/0+$/, '');
  return whole!.replace(/\B(?=(\d{3})+(?!\d))/g, '\u202f') + (decimals ? ',' + decimals : '');
 }
 return String(v);
}
async function loadVersions(){versions.value=[];if(!f.plan_id)return;try{versions.value=await request('/admin/planning/seasons/'+f.plan_id+'/versions');if(!versions.value.some(v=>String(v.version)===f.version))f.version=String(versions.value[0]?.version||'');}catch(e){error.value=(e as Error).message;}}
watch(()=>f.plan_id,loadVersions);
function resetMeasures(){
 availableMeasures.value=[];
 selectedMeasures.value=[];
 hasMeasureSelection.value=false;
}
watch([()=>f.view,()=>f.basis,()=>f.mode,()=>f.variety_id,()=>f.customer_id,()=>f.plot_id,()=>f.kind,()=>f.channel,()=>f.status,()=>f.start,()=>f.end],()=>{
 resetMeasures();
 if(!['SALES','VARIETIES','PAYMENTS'].includes(f.view) || (f.view==='PAYMENTS' && f.mode==='SEASON_COMPARISON'))f.mode='PER_PERIOD';
 if(f.view==='PAYMENTS')f.basis='paid';
 else if(f.basis==='paid'&&f.view!=='SALES')f.basis='completed';
});
watch(()=>mode.value,()=>{f.variety_id='';result.value=null;error.value='';resetMeasures();});
onMounted(async()=>{try{[plans.value,varieties.value,customers.value,plots.value,historicalSeasons.value]=await Promise.all([request('/admin/planning/seasons'),request('/admin/varieties'),request('/admin/customers'),request('/admin/plots'),request('/admin/historical-seasons')]);await loadVersions();}catch(e){error.value=(e as Error).message;}});
async function generate(){
 busy.value=true;error.value='';result.value=null;
 try{
  let payload:Record<string,unknown>;
  if(mode.value==='PLAN_ACTUAL')payload={type:'PLAN_ACTUAL',plan_id:Number(f.plan_id),version:Number(f.version),as_of:f.as_of,metric:f.metric,...(f.variety_id?{variety_id:Number(f.variety_id)}:{})};
  else{
   if(hasMeasureSelection.value&&!selectedMeasures.value.length){
    throw Error('Выберите хотя бы один показатель.');
   }
   payload={type:'ANALYTICS',start:f.start,end:f.end,view:f.view,group_by:f.group_by,basis:f.view==='PAYMENTS'?'paid':f.mode==='SEASON_COMPARISON'?'completed':f.basis,mode:f.mode};
   for(const key of ['variety_id','customer_id','plot_id','kind','channel','status'] as const)if(filterSet.value.has(key)&&f[key])payload[key]=['variety_id','customer_id','plot_id'].includes(key)?Number(f[key]):f[key];
   if(hasMeasureSelection.value)payload.measures=[...selectedMeasures.value];
   if(f.mode==='SEASON_COMPARISON')payload.comparison={years:f.years,alignment:f.alignment,metric:f.comparisonMetric};
  }
  result.value=await request('/admin/report-runs',{method:'POST',body:JSON.stringify(payload)});
  if(mode.value==='ANALYTICS'&&!hasMeasureSelection.value && result.value?.metrics.length){
   availableMeasures.value=result.value.metrics.map(({key,label})=>({key,label}));
   selectedMeasures.value=availableMeasures.value.map(m=>m.key);
   hasMeasureSelection.value=true;
  }
 }catch(e){error.value=(e as Error).message;}finally{busy.value=false;}
}
</script>
<template>
 <section class="editor report-runs">
  <div class="tabs"><button type="button" :disabled="busy" :class="{active:mode==='ANALYTICS'}" @click="mode='ANALYTICS';result=null">Аналитический отчёт</button><button type="button" :disabled="busy" :class="{active:mode==='PLAN_ACTUAL'}" @click="mode='PLAN_ACTUAL';result=null">План-факт</button></div>
  <form class="form-stack" @submit.prevent="generate"><fieldset :disabled="busy" class="report-parameters"><div class="form-grid">
   <template v-if="mode==='ANALYTICS'">
    <label v-if="f.mode!=='SEASON_COMPARISON'">Начало периода<input v-model="f.start" type="date" required></label><label v-if="f.mode!=='SEASON_COMPARISON'">Конец периода<input v-model="f.end" type="date" required></label>
    <label>Вид отчёта<select v-model="f.view"><option v-for="v in views" :key="v[0]" :value="v[0]">{{v[1]}}</option></select></label>
    <label v-if="f.mode!=='SEASON_COMPARISON' && !['HARVEST','MATERIALS','PREORDERS_RECOMMENDATIONS'].includes(f.view)">Группировка<select v-model="f.group_by"><option value="day">Дни</option><option value="week">Недели</option><option value="month">Месяцы</option></select></label>
    <label v-if="f.mode!=='SEASON_COMPARISON' && ['SALES','VARIETIES','CUSTOMERS','BOUQUETS','CHANNELS'].includes(f.view)">Основание даты<select v-model="f.basis" :disabled="f.view==='PAYMENTS'"><option value="completed">Выполненные продажи</option><option value="created">Оформленные заказы</option><option v-if="f.view==='SALES'" value="paid">Полученные платежи</option></select></label>
    <label v-if="['SALES','VARIETIES','PAYMENTS'].includes(f.view)">Динамика<select v-model="f.mode"><option value="PER_PERIOD">За период</option><option value="CUMULATIVE">Нарастающим итогом</option><option v-if="f.view!=='PAYMENTS'" value="SEASON_COMPARISON">Сравнение сезонов</option></select></label>
    <template v-if="f.mode==='SEASON_COMPARISON' && ['SALES','VARIETIES'].includes(f.view)"><fieldset><legend>Сравниваемые сезоны</legend><label v-for="year in seasonYears" :key="year" class="check"><input v-model="f.years" type="checkbox" :value="year">{{year}}</label><span v-if="!seasonYears.length">Добавьте прошлые сезоны в архиве продаж.</span></fieldset><label>Сопоставление<select v-model="f.alignment"><option value="SEASON_DAY">День сезона</option><option value="CALENDAR">Календарная дата</option></select></label><label>Показатель<select v-model="f.comparisonMetric"><option value="FLOWER_REVENUE">Выручка от цветов</option><option value="SOLD_STEMS">Проданные цветы</option></select></label></template>
   </template>
   <template v-else><label>Сезон<select v-model="f.plan_id" required><option value="">Выберите сезон</option><option v-for="p in plans.filter(p=>p.latest_version)" :key="p.id" :value="String(p.id)">{{p.year}}</option></select></label><label>Версия<select v-model="f.version" required><option value="">Выберите версию</option><option v-for="v in versions" :key="v.version" :value="String(v.version)">{{v.version}}</option></select></label><label>На дату<input v-model="f.as_of" type="date" required></label><label>Показатель<select v-model="f.metric"><option value="FLOWER_REVENUE">Выручка от цветов</option><option value="SOLD_STEMS">Проданные цветы</option><option value="CUT_STEMS">Срезанные цветы</option></select></label></template>
   <label v-if="mode==='PLAN_ACTUAL'||filterSet.has('variety_id')">Сорт<select v-model="f.variety_id"><option value="">Все сорта</option><option v-for="v in varieties" :key="v.id" :value="String(v.id)">{{v.nameRu||v.name}}</option></select></label>
   <label v-if="mode==='ANALYTICS'&&filterSet.has('customer_id')">Покупатель<select v-model="f.customer_id"><option value="">Все покупатели</option><option v-for="c in customers" :key="c.id" :value="String(c.id)">{{c.name}}</option></select></label>
   <label v-if="mode==='ANALYTICS'&&filterSet.has('plot_id')">Участок<select v-model="f.plot_id"><option value="">Все участки</option><option v-for="p in plots" :key="p.id" :value="String(p.id)">{{p.code}}</option></select></label>
   <label v-if="mode==='ANALYTICS'&&filterSet.has('kind')">Тип продажи<select v-model="f.kind"><option value="">Все типы</option><option value="STEMS">Поштучно</option><option value="READY">Готовый букет</option><option value="CUSTOM">Индивидуальный букет</option></select></label>
   <label v-if="mode==='ANALYTICS'&&filterSet.has('channel')">Канал<select v-model="f.channel"><option value="">Все каналы</option><option value="WEB">Сайт</option><option value="PHONE">Телефон</option><option value="TELEGRAM">Telegram</option><option value="IN_PERSON">Лично</option></select></label>
   <label v-if="mode==='ANALYTICS'&&filterSet.has('status')">Статус<select v-model="f.status"><option value="">Все статусы</option><option value="COMPLETED">Выполнен</option><option value="CANCELLED">Отменён</option><option value="AWAITING_PREPAYMENT">Ожидает предоплаты</option><option value="CONFIRMED">Подтверждён</option></select></label>
  </div><fieldset v-if="mode==='ANALYTICS' && availableMeasures.length"><legend>Показатели</legend><label v-for="measure in availableMeasures" :key="measure.key" class="check"><input v-model="selectedMeasures" type="checkbox" :value="measure.key">{{measure.label}}</label></fieldset><button class="button" :disabled="busy">{{busy?'Формируем…':'Сформировать отчёт'}}</button></fieldset></form>
  <p v-if="error" class="error" role="alert">{{error}}</p>
  <template v-if="result"><h2 class="report-result-heading">{{result.type === 'PLAN_ACTUAL' ? 'План-факт' : 'Аналитический отчёт'}}</h2>
   <p v-if="result.type === 'PLAN_ACTUAL'">Сезон {{result.filters.year}} · версия {{result.filters.version}} · на {{result.filters.as_of}}</p>
   <p v-else-if="result.filters.mode!=='SEASON_COMPARISON'">{{result.filters.start}} — {{result.filters.end}}</p>
   <div class="actions"><a class="button secondary" :href="'/api/v1/admin/report-runs/'+result.id+'/pdf'">PDF</a><a class="button secondary" :href="'/api/v1/admin/report-runs/'+result.id+'/xlsx'">Excel</a></div>
   <div class="stats"><div v-for="m in result.metrics" :key="m.key"><span>{{m.label}}</span><strong>{{show(m.value)}}<template v-if="m.value!==null && m.unit">&nbsp;{{m.unit}}</template></strong></div></div>
   <p v-if="result.forecast_details?.status==='INSUFFICIENT_DATA'">Недостаточно данных для прогноза.</p>
   <p v-else-if="result.forecast_details?.status==='SEASON_ENDED'">Сезон завершён.</p>
   <p v-else-if="result.forecast_details?.status==='AVAILABLE'">Прогноз основан на данных прошлых сезонов.</p>
   <ReportRunChart v-for="chart in result.charts" :key="chart.key" :title="chart.title" :unit="chart.unit" :series="chart.series"/>
   <section v-for="table in result.tables" :key="table.key"><h3>{{table.title}}</h3><div class="table-wrap"><table><thead><tr><th v-for="column in table.columns" :key="column.key">{{column.label}}{{column.unit?' ('+column.unit+')':''}}</th></tr></thead><tbody><tr v-for="(row,i) in table.rows" :key="i"><td v-for="column in table.columns" :key="column.key" :class="{positive:column.key==='deviation' && Number(row[column.key])>0,negative:column.key==='deviation' && Number(row[column.key])<0}">{{show(row[column.key])}}</td></tr></tbody><tfoot v-if="table.totals"><tr><td v-for="column in table.columns" :key="column.key">{{show(table.totals[column.key])}}</td></tr></tfoot></table></div></section>
  </template>
 </section>
</template>

<style scoped>
.report-parameters { min-width: 0; border: 0; padding: 0; margin: 0; display: grid; gap: 1rem; }
.report-parameters > button { justify-self: start; }
.report-result-heading { margin-top: 1.5rem; }
.report-runs .stats { grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); }
.positive { color: var(--sage); }
.negative { color: var(--error); }
</style>
