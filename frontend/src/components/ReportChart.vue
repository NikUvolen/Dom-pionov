<script setup lang="ts">
import {onMounted,onUnmounted,ref,watch} from 'vue';import * as echarts from 'echarts/core';import {LineChart} from 'echarts/charts';import {GridComponent,TooltipComponent} from 'echarts/components';import {CanvasRenderer} from 'echarts/renderers';import {date} from '../format';import {chartCaption} from '../report-ui.mjs';
echarts.use([LineChart,GridComponent,TooltipComponent,CanvasRenderer]);
const props=defineProps<{series:unknown[];view:string}>();const el=ref<HTMLDivElement|null>(null);let chart:echarts.ECharts|undefined;
function draw(){if(!chart)return;const rows=props.series as Record<string,unknown>[];chart.setOption({tooltip:{trigger:'axis'},grid:{left:70,right:15,top:32,bottom:45},xAxis:{type:'category',data:rows.map(r=>date(String(r.date??r.label??'')))},yAxis:{type:'value',name:chartCaption(props.view),nameLocation:'end',nameGap:14},series:[{type:'line',data:rows.map(r=>r.revenue??r.value??0),smooth:false,lineStyle:{color:getComputedStyle(document.documentElement).getPropertyValue('--rose').trim()}}]});}onMounted(()=>{if(el.value){chart=echarts.init(el.value);draw();window.addEventListener('resize',resize);}});function resize(){chart?.resize();}watch(()=>props.series,draw,{deep:true});onUnmounted(()=>{window.removeEventListener('resize',resize);chart?.dispose();});
</script><template><section><h2 class="chart-title">{{chartCaption(view)}}</h2><div ref="el" class="chart" role="img" :aria-label="`Динамика: ${chartCaption(view)}`"></div></section></template>

<style scoped>
.chart-title { overflow-wrap: break-word; min-width: 0; }
</style>
