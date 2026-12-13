<script setup>
import {computed, onMounted, onUnmounted, ref} from 'vue'
import {Landmark, PanelsTopLeft, GitBranch, Building2, UsersRound, Database, CalendarDays,
        Files, CircleCheckBig, Clock3, Inbox, ArrowRight, X, Info, SlidersHorizontal} from 'lucide-vue-next'
import Chart from './Chart.vue'
import DataTable from './DataTable.vue'
import SyncSettings from './SyncSettings.vue'

const pages = [
  ['领导总览', PanelsTopLeft], ['流程监控', GitBranch],
  ['部门效能', Building2], ['人员效能', UsersRound], ['数据同步', Database]
]
const tab = ref(location.hash==='#sync' ? 4 : 0), ownerView = ref(false), period = ref(30), department = ref('')
const source = ref(null), data = ref(null), error = ref(''), busy = ref(false)
const start = ref(''), end = ref(''), dates = ref(false), help = ref(false)
const draftStart = ref(''), draftEnd = ref('')
const byOwner = computed(() => tab.value === 3 || (tab.value === 2 && ownerView.value))
const fmt = n => n == null ? '—' : n.toLocaleString('zh-CN', {maximumFractionDigits:1})
const colors = ['#326af4','#0fb398','#8265e8','#f5a642','#58b9ec','#c4d0e4']
const originCols = [['name','发起部门'],['started','发起量',1],['completed','办结量',1],['hours','平均耗时 (h)',1],['samples','有效样本',1],['pending','当前待办',1]]
const workCols = [['handled','已办工作项',1],['hours','平均历时 (h)',1],['samples','有效样本',1],['pending','当前待办',1]]
const nodeCols = [['template','流程模板'],['name','审批节点'],['pending','当前待办',1],['longest','最长等待 (h)',1],...workCols.slice(0,2)]
const titles = ['部门业务概览','节点办理情况','部门明细','人员明细']
const table = computed(() => {
  const d = data.value
  if (tab.value === 1) return [d.nodes, nodeCols]
  if (tab.value === 3) return [d.people, [['name','匿名编号'],['department','办理部门'],...workCols]]
  if (byOwner.value) return [d.handling, [['name','办理部门'],...workCols]]
  return [d.origins, originCols]
})
const cards = computed(() => {
  const d = data.value, t = d.totals
  if (byOwner.value) {
    const rows = table.value[0]
    return [
      [tab.value === 3 ? '涉及人员' : '涉及部门',rows.length,UsersRound,tab.value===3?'人':'个'],
      ['已办工作项',t.handled,CircleCheckBig,'件'],
      ['平均办理历时',t.work_hours,Clock3,'小时'],
      [tab.value === 3 ? '已分配待办' : '当前待办',rows.reduce((n,r)=>n+r.pending,0),Inbox,'件']
    ]
  }
  return [['期间发起',t.started,Files,'件','按首次提交时间'],
    ['期间办结',t.completed,CircleCheckBig,'件','含跨期办结流程'],
    ['平均办结耗时',t.hours,Clock3,'小时','按自然时间计算'],
    ['待审批工作项',t.pending,Inbox,'项','涉及 '+fmt(t.pending_flows)+' 条流程']]
})

async function get(url) {
  const res = await fetch(url,{cache:'no-store'})
  if (!res.ok) throw new Error('数据读取失败，请检查本地快照和筛选范围。')
  return res.json()
}
let sequence = 0
async function load() {
  const id = ++sequence
  dates.value = false
  busy.value = true
  error.value = ''
  try {
    const result = await get('/api/dashboard?' + new URLSearchParams({start:start.value,end:end.value,department:department.value}))
    if (id === sequence && result.as_of !== source.value.as_of) return init()
    if (id === sequence) data.value = result
  } catch(e) {
    if (id === sequence) {data.value = null; error.value = e.message}
  } finally {
    if (id === sequence) busy.value = false
  }
}
function range(days) {
  period.value = days
  end.value = source.value.as_of.slice(0,10)
  const d = new Date(end.value)
  d.setUTCDate(d.getUTCDate() - days + 1)
  const first = d.toISOString().slice(0,10)
  start.value = first < source.value.first_day ? source.value.first_day : first
  load()
}
function editDates() {
  draftStart.value = start.value
  draftEnd.value = end.value
  dates.value = !dates.value
}
function applyDates() {
  start.value = draftStart.value
  end.value = draftEnd.value
  period.value = 0
  load()
}
function navigate(i) {
  history.replaceState(null,'',i===4?'#sync':location.pathname)
  if (byOwner.value !== (i===3) && department.value) {department.value=''; load()}
  tab.value=i
  ownerView.value=false
  window.scrollTo(0,0)
}
function swap(view) {
  if (ownerView.value !== view && department.value) {department.value=''; load()}
  ownerView.value = view
}
async function init() {
  try {
    source.value = await get('/api/source')
    department.value = ''
    range(period.value || 30)
  }
  catch(e) {error.value = e.message}
}
let refresh
onMounted(() => {
  init()
  refresh = setInterval(async () => {
    try {
      const latest = await get('/api/source')
      if (source.value?.as_of !== latest.as_of || source.value?.mode !== latest.mode) await init()
      else source.value = latest
    } catch { if (source.value) source.value.warning = '无法连接本地服务，数据可能已过期。' }
  }, 60000)
})
onUnmounted(() => clearInterval(refresh))

const trend = computed(() => {
  const rows = data.value.daily
  return {
    color: colors, tooltip:{trigger:'axis'},
    grid:{left:8, right:22, top:40, bottom:8, containLabel:true},
    legend:{top:0,right:4,icon:'circle',itemWidth:8,itemHeight:8,itemGap:18},
    xAxis:{type:'category',data:rows.map(r=>r.day),boundaryGap:false,
      axisLine:{show:false},axisTick:{show:false},axisLabel:{margin:16,hideOverlap:true,formatter:s=>rows.length>365?s.slice(0,7):s.slice(5).replace('-','/')}},
    yAxis:{type:'value',minInterval:1,splitLine:{lineStyle:{type:'dashed',color:'#e4eaf2'}}},
    series:['started','completed'].map((k,i)=>({
      name:i?'办结':'发起',data:rows.map(r=>r[k]),type:'line',smooth:0.23,
      showSymbol:rows.length<10,symbolSize:6,lineStyle:{width:2.5},
      areaStyle:{color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[
        {offset:0,color:colors[i]+'31'},{offset:1,color:colors[i]+'00'}]}}
    }))
  }
})
const slices = computed(() => {
  const items = data.value.templates.filter(r=>r.started)
  const list = items.slice(0,5).map(r=>({name:r.name,value:r.started}))
  if(items.length>5) list.push({name:'其他',value:items.slice(5).reduce((n,r)=>n+r.started,0)})
  return list
})
const pie = computed(() => ({
  color:colors, tooltip:{trigger:'item'},
  series:[{type:'pie',radius:['66%','92%'],data:slices.value,label:{show:false},
    itemStyle:{borderColor:'white',borderWidth:2,borderRadius:3}}]
}))
const bars = computed(() => {
  const prop = tab.value === 1 ? 'pending' : byOwner.value ? 'handled' : 'started'
  const rows = (tab.value === 1 ? data.value.templates : table.value[0])
    .filter(r=>r[prop]).sort((a,b)=>b[prop]-a[prop]).slice(0,8)
  return {
    tooltip:{trigger:'axis'},grid:{left:2,right:58,bottom:0,top:4,containLabel:true},
    xAxis:{type:'value',show:false},yAxis:{type:'category',inverse:true,axisLine:{show:false},axisTick:{show:false},
      axisLabel:{width:140,overflow:'truncate',align:'right'},data:rows.map(r=>r.name)},
    series:[{type:'bar',name:tab.value===1?'待办':byOwner.value?'已办':'发起',barWidth:12,
      data:rows.map(r=>r[prop]),label:{show:true,position:'right'},itemStyle:{color:colors[0],borderRadius:4}}]
  }
})
</script>

<template>
  <aside>
    <div class="brand"><div class="mark"><Landmark :size="24"/></div><strong>校务数据中心</strong></div>
    <div class="section-label">分析看板</div>
    <nav>
      <button v-for="([label,icon],i) in pages" :key="label" :class="{active:tab===i}" @click="navigate(i)">
        <component :is="icon" :size="19"/>{{label}}
      </button>
    </nav>
    <div class="source"><Database :size="17"/> {{source?.label || '数据来源'}}
      <div>{{ source?.as_of || '正在读取' }}</div>
    </div>
  </aside>
  <main>
    <div class="top"><div>校务运行分析 <span>/</span> {{pages[tab][0]}}</div>
      <button @click="help=true"><Info :size="16"/>指标说明</button></div>
    <article>
      <div class="headline"><h1>{{pages[tab][0]}}</h1>
        <div v-if="source" class="badge"><i></i> {{source.label}}截至 {{source.as_of}}</div>
      </div>
      <div v-if="source?.warning" class="warn">{{source.warning}} <button v-if="tab!==4" @click="navigate(4)">查看同步记录</button></div>
      <SyncSettings v-if="tab===4" :source="source" @refresh="init"/>
      <template v-else>
      <div class="filters" v-if="source">
        <div class="seg"><button v-for="n in [7,30,90]" :key="n" :class="{chosen:period===n}" @click="range(n)">近 {{n}} 天</button></div>
        <button class="picker" @click="editDates"><CalendarDays :size="16"/>{{start}} 至 {{end}}</button>
        <label class="dept"><SlidersHorizontal :size="15"/>{{byOwner?'办理':'发起'}}部门
          <select v-model="department" @change="load" aria-label="选择部门"><option value="">全部部门</option>
            <option v-for="d in source.departments" :key="d">{{d}}</option>
          </select>
        </label>
      </div>
      <form v-if="dates" class="dates" @submit.prevent="applyDates">
        <input type="date" v-model="draftStart" :min="source.first_day" :max="draftEnd" required aria-label="开始日期"> 至
        <input type="date" v-model="draftEnd" :min="draftStart" :max="source.as_of.slice(0,10)" required aria-label="结束日期">
        <button class="primary">应用日期</button>
      </form>
      <div v-if="error" class="empty">{{error}} <button @click="source ? load() : init()">重试</button></div>
      <div v-else-if="busy || !data" class="empty">正在读取快照统计…</div>
      <template v-else>
        <div v-if="tab===2" class="seg switch"><button :class="{chosen:!ownerView}" @click="swap(false)">发起部门</button><button :class="{chosen:ownerView}" @click="swap(true)">办理部门</button></div>
        <div class="metrics">
          <div class="panel kpi" v-for="([label,value,icon,unit,detail],i) in cards" :key="label" :style="{'--ink':colors[i]}">
            <div class="metric-icon"><component :is="icon" :size="21"/></div>
            <div class="metric-label">{{label}}</div>
            <strong>{{fmt(value)}}</strong><small>{{unit}}</small>
            <div class="metric-note" v-if="detail">{{detail}}</div>
          </div>
        </div>
        <div v-if="tab===0" class="charts">
          <section class="panel">
            <header><h2>流程运行趋势</h2><small v-if="end===source.as_of.slice(0,10)">末日仅统计至 {{source.as_of.slice(11,16)}}</small><small v-else>单位 · 件</small></header>
            <Chart :option="trend"/>
          </section>
          <section class="panel">
            <header><h2>发起流程分布</h2><button @click="navigate(1)">查看监控 <ArrowRight :size="14"/></button></header>
            <div class="pie-wrap" v-if="slices.length">
              <div class="ring"><Chart :option="pie"/><div><b>{{fmt(data.totals.started)}}</b>发起总量</div></div>
              <div class="legend">
                <div v-for="(s,i) in slices" :key="i"><i :style="{background:colors[i]}"></i><span :title="s.name">{{s.name}}</span><b>{{fmt(s.value)}}</b></div>
              </div>
            </div>
            <div v-else class="empty">期间无发起记录</div>
          </section>
        </div>
        <section v-else class="panel ranking">
          <header><h2>{{tab===1?'待办积压 · 按流程模板':byOwner?'已办工作项分布':'流程发起量分布'}}</h2><small>前 8 项</small></header>
          <Chart v-if="bars.series[0].data.length" :option="bars"/><div v-else class="empty">暂无相关记录</div>
        </section>
        <DataTable :key="tab+'-'+ownerView" :title="titles[tab]" :columns="table[1]" :rows="table[0]"/>
        <p class="hint">当前待办按快照时点统计，不随日期变化。{{byOwner?'办理部门按快照中的组织关系归属。':''}}{{tab===3?'人员已匿名，工作项历时不等同于个人投入工时。':''}}</p>
      </template>
      </template>
    </article>
  </main>
  <div v-if="help" class="overlay" @click.self="help=false" @keydown.esc="help=false">
    <section class="panel modal" role="dialog" aria-label="指标说明">
      <header><h2>指标说明</h2><button @click="help=false" aria-label="关闭"><X :size="20"/></button></header>
      <p v-for="line in source?.notes" :key="line">{{line}}</p>
    </section>
  </div>
</template>
