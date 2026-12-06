<script setup lang="ts">
import {onMounted,onUnmounted,ref,watch} from 'vue';
import * as echarts from 'echarts/core';
import {LineChart,BarChart} from 'echarts/charts';
import {GridComponent,TooltipComponent,LegendComponent,MarkAreaComponent} from 'echarts/components';
import {CanvasRenderer} from 'echarts/renderers';
echarts.use([LineChart,BarChart,GridComponent,TooltipComponent,LegendComponent,MarkAreaComponent,CanvasRenderer]);
type Series={key:string;label:string;style:string;points:{x:string|number;value:string|number|null}[]};
const props=defineProps<{title:string;unit:string;series:Series[]}>();
const el=ref<HTMLDivElement|null>(null);let chart:echarts.ECharts|undefined;
function draw(){
 if(!chart)return;
 const xs=[...new Set(props.series.flatMap(s=>s.points.map(p=>p.x)))];
 const chronological = props.series.some(s=>s.style!=='bar') || xs.every(x=>typeof x==='string' && /^\d{4}-\d{2}-\d{2}$/.test(x));
 if(chronological) xs.sort((a,b)=>typeof a==='number' && typeof b==='number'?a-b:String(a).localeCompare(String(b)));
 const palette=['#657359','#ba7485','#8c7557','#676783','#587985','#995e4b'];
 chart.setOption({tooltip:{trigger:'axis'},legend:{top:0,type:'scroll'},grid:{left:65,right:24,top:55,bottom:70,containLabel:true},
 xAxis:{type:'category',data:xs,axisLabel:{rotate:xs.length>8?35:0}},yAxis:{type:'value',name:props.unit},
 series:props.series.map((s,i)=>{const points=new Map(s.points.map(p=>[p.x,p.value]));const color=s.style==='forecast'?'#bd8291':s.style==='target'||s.key==='plan'?'#9c9993':s.key==='actual'?'#657359':palette[i%palette.length];return {
 name:s.label,type:s.style==='bar'?'bar':'line',data:xs.map(x=>points.get(x)??null),connectNulls:false,
 lineStyle:{type:s.style==='forecast'?'dashed':'solid',color},
 itemStyle:{color},showSymbol:xs.length<45,
 ...(s.style==='forecast'&&s.points.length>1?{markArea:{silent:true,itemStyle:{color:'rgba(189,130,145,.08)'},data:[[{xAxis:s.points[0]?.x},{xAxis:s.points.at(-1)?.x}]]}}:{})
 };})},true);
}
function resize(){chart?.resize();}
onMounted(()=>{if(el.value){chart=echarts.init(el.value);draw();window.addEventListener('resize',resize);}});
watch(()=>props.series,draw,{deep:true});onUnmounted(()=>{window.removeEventListener('resize',resize);chart?.dispose();});
</script>
<template><section><h3>{{title}}</h3><div ref="el" class="chart" role="img" :aria-label="title"></div></section></template>
