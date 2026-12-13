<script setup>
import {onMounted, onUnmounted, ref, watch} from 'vue'
import {init, use} from 'echarts/core'
import {LineChart, PieChart, BarChart} from 'echarts/charts'
import {CanvasRenderer} from 'echarts/renderers'
import {GridComponent, LegendComponent, TooltipComponent} from 'echarts/components'

use([LineChart, PieChart, BarChart, CanvasRenderer, GridComponent, LegendComponent, TooltipComponent])
const props = defineProps({option: Object})
const el = ref()
let chart, observer
function render() {
  chart.setOption({
    animationDuration: 300,
    textStyle: {fontFamily: 'Microsoft YaHei, sans-serif', color:'#65758c'},
    ...props.option,
    tooltip: {renderMode:'richText', confine:true, ...props.option.tooltip}
  }, true)
}
onMounted(() => {
  chart = init(el.value)
  observer = new ResizeObserver(() => chart.resize())
  observer.observe(el.value)
  render()
})
watch(() => props.option, render)
onUnmounted(() => {observer.disconnect(); chart.dispose()})
</script>

<template><div ref="el" class="chart"></div></template>
