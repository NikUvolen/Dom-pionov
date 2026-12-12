<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from "vue";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { date } from "../format";
echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer]);
const props = defineProps<{
  series: { date: string; revenue: number | string }[];
}>();
const el = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | undefined;
function draw() {
  chart?.setOption({
    tooltip: { trigger: "axis" },
    grid: { top: 28, left: 64, right: 25, bottom: 35 },
    xAxis: {
      type: "category",
      data: props.series.map((p) => date(p.date)),
      axisLine: { lineStyle: { color: "#d7cec9" } },
    },
    yAxis: {
      type: "value",
      name: "₽",
      splitLine: { lineStyle: { color: "#eee9e6" } },
    },
    series: [
      {
        type: "line",
        data: props.series.map((p) => Number(p.revenue)),
        smooth: true,
        symbolSize: 8,
        lineStyle: { color: "#a74f6c", width: 3 },
        itemStyle: { color: "#a74f6c" },
        areaStyle: { color: "rgba(196,125,146,.12)" },
      },
    ],
  });
}
function resize() {
  chart?.resize();
}
onMounted(() => {
  if (el.value) {
    chart = echarts.init(el.value);
    draw();
    window.addEventListener("resize", resize);
  }
});
watch(() => props.series, draw, { deep: true });
onBeforeUnmount(() => {
  window.removeEventListener("resize", resize);
  chart?.dispose();
});
</script>
<template>
  <div
    ref="el"
    class="owner-chart"
    role="img"
    aria-label="График динамики выручки"
  ></div>
</template>
