<script setup>
import {computed, ref, watch} from 'vue'
import {Search, ArrowDownUp, ChevronLeft, ChevronRight} from 'lucide-vue-next'

const props = defineProps({title:String, columns:Array, rows:Array})
const query = ref(''), sort = ref(''), descending = ref(true), page = ref(1)
const size = 10
const rows = computed(() => {
  const term = query.value.toLowerCase().trim()
  const data = props.rows.filter(r => [r.name, r.department, r.template].some(x => x?.toLowerCase().includes(term)))
  const k = sort.value
  if (k) data.sort((a,b) => {
    if (a[k] == null || b[k] == null) return Number(a[k] == null) - Number(b[k] == null)
    return (descending.value ? -1 : 1) * (a[k] - b[k])
  })
  return data
})
const pages = computed(() => Math.max(1, Math.ceil(rows.value.length / size)))
watch(rows, () => page.value = 1)
function order(key) {
  descending.value = sort.value === key ? !descending.value : true
  sort.value = key
}
</script>

<template>
  <section class="panel table-panel">
    <header><h2>{{title}} <small>{{rows.length.toLocaleString()}} 条</small></h2>
      <label class="search"><Search :size="15"/><input type="search" v-model="query" placeholder="搜索名称或编号" aria-label="表格搜索"></label>
    </header>
    <div class="scroll">
      <table>
        <thead><tr>
          <th v-for="[key, label, numeric] in columns" :key="key" :class="{num:numeric}">
            <button v-if="numeric" @click="order(key)" :class="{selected:sort===key}">{{label}}
              <span v-if="sort===key">{{descending?'↓':'↑'}}</span><ArrowDownUp v-else :size="12"/>
            </button>
            <span v-else>{{label}}</span>
          </th>
        </tr></thead>
        <tbody>
          <tr v-for="(row,i) in rows.slice((page-1)*size,page*size)" :key="i">
            <td v-for="[key,, numeric] in columns" :key="key" :class="{num:numeric}">
              <span :class="{highlight:key==='pending' && row[key]}">{{ row[key] == null ? '—' : row[key].toLocaleString('zh-CN',{maximumFractionDigits:1}) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="!rows.length" class="empty">没有符合条件的记录</div>
    <footer v-if="pages>1">
      <button :disabled="page===1" aria-label="上一页" @click="page--"><ChevronLeft :size="16"/></button>
      {{page}} / {{pages}}
      <button :disabled="page===pages" aria-label="下一页" @click="page++"><ChevronRight :size="16"/></button>
    </footer>
  </section>
</template>
