<script setup>
import {computed, onMounted, onUnmounted, ref} from 'vue'
import {Database, ShieldCheck, RefreshCw, CalendarClock, History, LockKeyhole} from 'lucide-vue-next'

defineProps({source:Object})
const emit = defineEmits(['refresh'])
const blank = {host:'', port:1433, database:'EKP', username:'', password:'', enabled:false}
const form = ref({...blank})
const state = ref({config:{}, history:[]})
const action = ref(''), notice = ref(''), failed = ref(false), confirmReset = ref(false)
const saved = computed(() => Boolean(state.value.config.host))
const sameAccount = computed(() => saved.value && ['host','port','database','username'].every(k=>form.value[k]===state.value.config[k]))
const dirty = computed(() => !sameAccount.value || !!form.value.password || form.value.enabled!==state.value.config.enabled)
const locked = computed(() => Boolean(action.value || state.value.busy))
const latest = computed(() => state.value.history[0])

async function request(path='', body) {
  const options = {cache:'no-store',headers:{'X-OA-Settings':'1'}}
  if (path) {
    options.method='POST'
    options.headers['Content-Type']='application/json'
    options.body=JSON.stringify(body || {})
  }
  const res = await fetch('/api/sync'+path,options)
  const data = await res.json()
  if (!res.ok) throw new Error(data.detail)
  return data
}
async function read(reset=false) {
  try {
    const result = await request()
    if (state.value.busy && !result.busy) emit('refresh')
    state.value=result
    if (reset) form.value={...blank,...result.config}
  } catch {
    failed.value=true
    notice.value='无法获取同步状态，请确认本机看板服务已启动。'
  }
}
async function submit(kind) {
  if (locked.value) return
  failed.value=false
  confirmReset.value=false
  action.value=kind
  notice.value=kind==='run'?'正在提取和校验，原快照仍可查看。':'正在处理…'
  try {
    const result=await request('/'+kind, ['test','config'].includes(kind)?form.value:null)
    notice.value=result.message
    if (kind==='config' || kind==='reset') form.value.password=''
  } catch(e) {
    failed.value=true
    notice.value=e.message
  } finally {
    await read(!failed.value && ['config','reset'].includes(kind))
    if (kind!=='test') emit('refresh')
    action.value=''
  }
}
let timer
onMounted(() => {
  read(true)
  timer=setInterval(()=>{if (!action.value) read()},15000)
})
onUnmounted(()=>clearInterval(timer))
</script>

<template>
  <div class="settings">
    <section class="panel">
      <header><h2><Database :size="18"/>只读数据库连接</h2><span>SQL Server</span></header>
      <form @submit.prevent="submit('config')" autocomplete="off" @input="notice='';confirmReset=false">
        <fieldset :disabled="locked">
          <div class="pair">
            <label>服务器地址<input v-model.trim="form.host" placeholder="服务器域名或 IP" required maxlength="253"></label>
            <label>端口<input v-model.number="form.port" type="number" min="1" max="65535" required></label>
          </div>
          <label>数据库名称<input v-model.trim="form.database" maxlength="128" required></label>
          <label>只读账号<input v-model.trim="form.username" placeholder="SQL Server 专用账号" maxlength="128" required></label>
          <label>密码<input v-model="form.password" type="password" autocomplete="new-password"
            :required="!sameAccount" :placeholder="sameAccount?'已保存，留空沿用原密码':'输入数据库密码'"></label>
          <p class="explain"><LockKeyhole :size="15"/>强制 TLS 证书校验。密码由当前 Windows 账户加密保存。</p>
          <label class="check"><input v-model="form.enabled" type="checkbox">启用每日 04:00 自动同步</label>
          <div class="actions">
            <button type="button" class="secondary" @click="submit('test')"><ShieldCheck :size="16"/>测试连接</button>
            <button class="primary">保存配置</button>
          </div>
        </fieldset>
      </form>
      <p v-if="notice" role="status" :class="['result',{failed}]">{{notice}}</p>
    </section>
    <section class="panel schedule">
      <header><h2><CalendarClock :size="18"/>同步状态</h2><span :class="{on:state.config.enabled}">{{state.config.enabled?'已启用':'未启用自动同步'}}</span></header>
      <dl>
        <dt>当前数据</dt><dd>{{source?.label || '—'}}</dd>
        <dt>数据截至</dt><dd>{{source?.as_of || '—'}}</dd>
        <dt>目标库</dt><dd>{{saved ? state.config.host+' / '+state.config.database : '尚未配置'}}</dd>
        <dt>最近同步</dt><dd>{{locked && (action==='run'||!action)?'执行中':latest?.stamp || '暂无记录'}}</dd>
      </dl>
      <p>每日 04:00（北京时间）提取看板所需字段，校验通过后发布。请保持本机和看板服务运行。</p>
      <p>07:00 前可补跑。自动同步失败后每隔 15 分钟重试，最多重试 2 次。失败保留原数据。</p>
      <button class="primary wide" :disabled="!saved || dirty || locked" @click="submit('run')">
        <RefreshCw :size="16"/>{{action==='run'?'正在同步…':'立即同步'}}
      </button>
      <p class="hint" v-if="!saved || dirty">请先保存连接配置，再立即同步。</p>
      <template v-if="saved">
        <button v-if="!confirmReset" class="reset" :disabled="locked" @click="confirmReset=true">清除配置并恢复初始快照</button>
        <div v-else class="confirm">
          <p>将停用自动同步、移除已存凭据并恢复初始快照。保留历史记录。</p>
          <button @click="confirmReset=false">取消</button>
          <button class="reset" @click="submit('reset')">确认切回</button>
        </div>
      </template>
    </section>
    <section class="panel records">
      <header><h2><History :size="18"/>同步记录</h2><small>最近 30 次</small></header>
      <div v-if="!state.history.length" class="none">尚未执行同步，连接测试不会替换看板数据。</div>
      <div v-else class="scroll">
        <table>
          <thead><tr><th>执行时间</th><th>触发方式</th><th>结果</th><th>统计日</th><th>发起 / 办结</th><th>快照待办</th></tr></thead>
          <tbody><tr v-for="(item,i) in state.history" :key="i">
            <td>{{item.stamp}}</td><td>{{item.automatic?'定时':'手动'}}</td>
            <td :class="item.ok?'on':'failed'">{{item.message}}</td>
            <td>{{item.summary?.day || '—'}}</td>
            <td>{{item.ok?item.summary.started+' / '+item.summary.completed:'—'}}</td>
            <td>{{item.summary?.pending?.toLocaleString() ?? '—'}}</td>
          </tr></tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.settings{display:grid;grid-template-columns:1.25fr 1fr;gap:16px;margin-top:18px}
.panel{padding:22px}
h2,.actions,.explain,.check{display:flex;align-items:center;gap:9px}
h2 svg{color:var(--blue)}
header span{font-size:12px;border-radius:6px;padding:4px 9px;background:#f1f5fb;color:#64768c}
fieldset{border:0;margin:0;padding:0;min-width:0}
label{display:block;font-size:13px;margin-bottom:12px;color:#405774}
input:not([type=checkbox]){width:100%;height:37px;border-radius:7px;border:1px solid #d6dfed;padding:0 11px;margin-top:5px;display:block}
input:focus{outline:2px solid #b8d2ff}
input[type=checkbox]{margin:0;accent-color:var(--blue);width:16px;height:16px}
.pair{display:grid;grid-template-columns:minmax(0,1fr) 90px;gap:13px}
.explain{font-size:12px;color:var(--muted)}
.check{display:flex;border-top:1px solid var(--line);padding-top:16px;margin:16px 0}
.secondary,.primary{min-height:37px;padding:6px 16px;border-radius:7px;font-size:13px}
.secondary{border:1px solid #ccdaed;color:var(--blue)}
.wide{width:100%;margin-top:6px}
.result{font-size:13px;line-height:1.6;margin-bottom:0;background:#f3f7fe;padding:10px;border-radius:8px;color:#305eb8}
.schedule p,.none{font-size:13px;color:var(--muted);line-height:1.85}
dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:14px 12px;background:#f6f9fd;border-radius:9px;padding:16px;font-size:13px}
dt{color:#65758c}
dd{text-align:right;margin:0;overflow-wrap:anywhere}
.reset{font-size:13px;color:#ab4242;margin:16px 0 0 10px}
.records{grid-column:1/-1}
.none{text-align:center;padding:20px 0}
.on{color:#078069}
.failed{color:#b33b34}
td:not(.num){min-width:80px}
@media(max-width:850px){.settings{grid-template-columns:1fr}.panel{padding:16px}.actions{flex-wrap:wrap}}
</style>
