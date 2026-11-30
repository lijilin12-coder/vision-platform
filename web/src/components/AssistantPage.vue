<script setup lang="ts">
import { computed, inject, onMounted, onUnmounted, ref } from "vue";
import { changeText, conclusionLine, evaluationText, interrupted, needsTemplate, num, overfitWarning, probeText, progressLine, roundResultText, sessionLabel, sessionTone, sharingNote } from "../assistant";
import type { Assistant } from "../assistant";
import type { AssistEvaluation } from "../platform/types";

// 方案助手页面：左边是会话的列表；右边要么是任务书表单，要么是一个会话的详情（进度、逐轮的记录、报告）。
// 这里只做显示：状态和操作在 assistant.ts 里。
//
// 注意：顾问的理由（rationale）可能是大模型写的，是从外面来的内容。
// 只用 {{ }} 当纯文字显示，不要用 v-html——那样等于让外面来的文字变成页面的一部分。
const assistant = inject<Assistant>("assistant")!;
const state = assistant.state;
const emit = defineEmits<{ (e: "open-recipe", recipeId: string): void }>();

const session = computed(() => state.current);
const workflow = computed(() => assistant.selectedWorkflow());
const advisor = computed(() => assistant.selectedAdvisor());
const goldenSet = computed(() => state.goldenSets.find((g) => g.id === state.form.goldenSetId) ?? null);
const blocked = computed(() => assistant.cannotStart());
const rounds = computed(() => [...(session.value?.roundList ?? [])].reverse()); // 新的一轮在最上面
const showBudget = ref(false);
const workflowFile = ref<HTMLInputElement | null>(null);

// 留出多少作盲测：表单里填百分数，任务书里是小数
const blindPercent = computed({
  get: () => Math.round(state.form.blindFraction * 100),
  set: (v: number) => (state.form.blindFraction = Math.min(90, Math.max(0, Number(v) || 0)) / 100),
});

let timer: ReturnType<typeof setInterval> | null = null;
onMounted(() => {
  void assistant.refresh();
  timer = setInterval(() => void assistant.poll(), 1000);
});
onUnmounted(() => timer && clearInterval(timer));

async function onWorkflowFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = ""; // 同一个文件再选一次也要触发
  if (file) await assistant.importWorkflow(await file.text());
}

const time = (ms: number) => (ms > 0 ? new Date(ms).toLocaleString() : "");
const rate = (e: AssistEvaluation) => `${e.total} 个用例（合格 ${e.truthOk}，不合格 ${e.truthNg}）`;
</script>

<template>
  <div class="page">
    <aside class="list">
      <button class="primary wide" data-assist-new @click="assistant.newBrief()">新的任务书</button>
      <h3>会话</h3>
      <div v-for="s in state.sessions" :key="s.sessionId" class="item" :class="{ active: s.sessionId === session?.sessionId }" :data-assist-session="s.sessionId" @click="assistant.select(s.sessionId)">
        <div class="title">
          <span class="name">{{ s.workflowName }}</span>
          <span class="tag" :class="sessionTone(s)" :data-assist-label="sessionLabel(s)">{{ sessionLabel(s) }}</span>
        </div>
        <div class="muted small">{{ s.goal || "（没有写要检测什么）" }}</div>
        <div class="muted small">{{ time(s.startedAtMs) }} · {{ s.rounds }} 轮</div>
      </div>
      <p v-if="state.sessions.length === 0" class="muted">还没有会话。</p>
    </aside>

    <section class="detail">
      <div v-if="state.error" class="message" data-assist-error @click="assistant.dismiss()">{{ state.error }} <span class="close">点一下关闭</span></div>
      <div v-if="state.notice" class="message ok" data-assist-notice @click="assistant.dismiss()">{{ state.notice }} <span class="close">点一下关闭</span></div>

      <!-- ===== 任务书表单 ===== -->
      <template v-if="!session">
        <div class="box">
          <h4>检测任务书</h4>
          <p class="muted">告诉助手要检测什么、拿哪些图像当标准答案、按哪个工作流来做。助手会搭出一个候选方案，一轮一轮地调参数，最后给你一份报告——采纳还是放弃由你决定。</p>

          <label class="field">
            <span>要检测什么</span>
            <input v-model="state.form.goal" placeholder="例如：检出零件表面的亮斑，一个都不允许；灰尘不算缺陷" data-assist-goal />
          </label>

          <label class="field">
            <span>基准图集</span>
            <select v-model="state.form.goldenSetId" data-assist-golden>
              <option v-for="g in state.goldenSets" :key="g.id" :value="g.id">{{ g.name }}</option>
            </select>
          </label>
          <p v-if="goldenSet" class="hint muted">{{ goldenSet.cases }} 个用例（合格 {{ goldenSet.truthOk }}，不合格 {{ goldenSet.truthNg }}）。验收标准：漏检 ≤ {{ goldenSet.criteria.maxMisses }}，误报率 ≤ {{ num(goldenSet.criteria.maxFalseAlarmRate * 100) }}%，出错 ≤ {{ goldenSet.criteria.maxErrors }}</p>
          <p v-else class="hint muted">还没有基准图集：到“上线包”页面里建一个（两个目录：合格的图像、不合格的图像）。</p>

          <label class="field">
            <span>工作流</span>
            <select v-model="state.form.workflowId" data-assist-workflow>
              <option v-for="w in state.workflows" :key="w.id" :value="w.id" :disabled="needsTemplate(w)">{{ w.name }}{{ needsTemplate(w) ? "（需要匹配模板，现在只能用命令行）" : "" }}</option>
            </select>
            <input ref="workflowFile" type="file" accept=".json,application/json" hidden data-assist-workflow-file @change="onWorkflowFile" />
            <button @click="workflowFile?.click()">导入工作流…</button>
          </label>
          <div v-if="workflow" class="hint">
            <p class="muted">{{ workflow.description }}</p>
            <p class="muted">结构是固定的：{{ workflow.nodes.map((n) => n.key).join(" → ") }}。助手只调下面这些参数：</p>
            <table>
              <tr><th>可调项</th><th>范围</th><th>初始值</th><th>说明</th></tr>
              <tr v-for="t in workflow.tunables" :key="t.name">
                <td><code>{{ t.name }}</code></td><td>{{ num(t.min) }} ～ {{ num(t.max) }}</td><td>{{ num(t.initial) }}</td><td class="muted">{{ t.hint }}</td>
              </tr>
            </table>
          </div>
          <p v-else-if="state.workflows.length === 0" class="hint muted">还没有工作流：点“导入工作流…”，选仓库里 samples/workflows 下的一个文件（例如 bright-spot.json）。</p>

          <label class="field">
            <span>顾问</span>
            <select v-model="state.form.advisorId" data-assist-advisor>
              <option v-for="a in state.advisors" :key="a.id" :value="a.id" :disabled="!a.available">{{ a.name }}{{ a.available ? "" : "（不可用：" + a.unavailableReason + "）" }}</option>
            </select>
          </label>
          <p class="hint muted">顾问每一轮回答一个问题：“下一步建议怎么改？”它的提议要先通过规则检查、再实际运行，有没有变好由运行的结果说了算。大模型顾问要在启动服务时用 --llm 配置。</p>

          <!-- 只有会把数据发到外面的顾问，才需要选发什么 -->
          <template v-if="advisor?.external">
            <label class="field">
              <span>数据外发</span>
              <select v-model="state.form.dataSharing" data-assist-sharing>
                <option value="no-images">不发图像（只发判定结果和统计数字）</option>
                <option value="thumbnails">发缩略图</option>
                <option value="originals">发原图</option>
              </select>
            </label>
            <p class="hint warn" data-assist-sharing-note>{{ sharingNote(advisor, state.form.dataSharing) }}</p>
          </template>

          <label class="field">
            <span>盲测集</span>
            <span>留出 <input v-model.number="blindPercent" type="number" min="0" max="90" step="5" class="num" /> % 的用例</span>
          </label>
          <p class="hint muted">盲测集的图像助手和顾问都看不到，只在最后评估一次：用来检查调出来的参数是不是只对调参用的那些图像有效。</p>

          <p><a class="link" @click="showBudget = !showBudget">{{ showBudget ? "收起预算" : "预算（一般不用改）" }}</a></p>
          <div v-if="showBudget" class="row">
            <label>最多 <input v-model.number="state.form.maxRounds" type="number" min="1" class="num" data-assist-rounds /> 轮</label>
            <label>最长 <input v-model.number="state.form.maxSeconds" type="number" min="1" class="num" /> 秒</label>
            <label>达标之后再加固 <input v-model.number="state.form.hardeningRounds" type="number" min="0" class="num" /> 轮（0 表示达标就结束）</label>
          </div>

          <div class="row">
            <button class="primary" :disabled="state.starting || blocked !== null" data-assist-start @click="assistant.start()">{{ state.starting ? "正在开始…" : "开始" }}</button>
            <span v-if="blocked" class="muted" data-assist-blocked>{{ blocked }}</span>
          </div>
        </div>
      </template>

      <!-- ===== 一个会话的详情 ===== -->
      <template v-else>
        <div class="box">
          <h4>{{ session.workflowName }} <span class="tag" :class="sessionTone(session)" data-assist-status>{{ sessionLabel(session) }}</span></h4>
          <p>{{ session.goal || "（没有写要检测什么）" }}</p>
          <p class="muted small">顾问：{{ session.advisor }} · 数据外发：{{ session.dataSharing }} · {{ time(session.startedAtMs) }}</p>

          <!-- 进行中，或者被中断了 -->
          <template v-if="session.status === 'in-progress'">
            <p class="progress" data-assist-progress>{{ progressLine(session) }}</p>
            <div class="row">
              <button v-if="session.running" :disabled="session.cancelRequested" data-assist-cancel @click="assistant.cancel()">{{ session.cancelRequested ? "正在停下…" : "取消" }}</button>
              <button v-if="interrupted(session)" class="danger" data-assist-abandon @click="assistant.abandon()">放弃</button>
            </div>
          </template>

          <!-- 结束了 -->
          <template v-else>
            <p class="verdict" :class="session.tuningMeetsCriteria ? 'passed' : 'failed'" data-assist-conclusion>{{ conclusionLine(session) }}</p>
            <p v-if="session.failure" class="warn">出错的原因：{{ session.failure }}</p>
            <p v-if="session.phase !== 'done'" class="muted">{{ progressLine(session) }}</p>
            <p v-if="overfitWarning(session)" class="warn strong" data-assist-overfit>{{ overfitWarning(session) }}</p>

            <table v-if="session.tuning" data-assist-report>
              <tr><th></th><th>用例</th><th>漏检</th><th>误报</th><th>出错</th><th>达标</th></tr>
              <tr v-if="session.baseline">
                <td>调参之前（工作流的初始参数）</td><td>{{ rate(session.baseline) }}</td>
                <td>{{ session.baseline.misses }}</td><td>{{ session.baseline.falseAlarms }}</td><td>{{ session.baseline.errors }}</td>
                <td>{{ session.baseline.meetsCriteria ? "是" : "否" }}</td>
              </tr>
              <tr>
                <td><strong>调参集</strong>（助手看得到的）</td><td>{{ rate(session.tuning) }}</td>
                <td :class="{ over: session.tuning.misses > 0 }">{{ session.tuning.misses }}</td>
                <td :class="{ over: session.tuning.falseAlarms > 0 }">{{ session.tuning.falseAlarms }}</td>
                <td :class="{ over: session.tuning.errors > 0 }">{{ session.tuning.errors }}</td>
                <td>{{ session.tuning.meetsCriteria ? "是" : "否" }}</td>
              </tr>
              <tr v-if="session.blind">
                <td><strong>盲测集</strong>（助手没见过的）</td><td>{{ rate(session.blind) }}</td>
                <td :class="{ over: session.blind.misses > 0 }">{{ session.blind.misses }}</td>
                <td :class="{ over: session.blind.falseAlarms > 0 }">{{ session.blind.falseAlarms }}</td>
                <td :class="{ over: session.blind.errors > 0 }">{{ session.blind.errors }}</td>
                <td data-assist-blind>{{ session.blind.meetsCriteria ? "是" : "否" }}</td>
              </tr>
            </table>

            <template v-if="session.robustness.length > 0">
              <h5>稳健性检查</h5>
              <p class="muted">把调参集的图像故意变亮、变暗、加噪声之后再检测一遍：生产上的图像不会和调参时的一模一样。</p>
              <table>
                <tr><th>扰动</th><th>漏检 / 误报 / 出错</th><th>结果</th><th v-if="session.robustnessWhenFirstMet.length > 0">刚达标时</th></tr>
                <tr v-for="(r, i) in session.robustness" :key="i">
                  <td>{{ probeText(r) }}</td><td>{{ r.misses }} / {{ r.falseAlarms }} / {{ r.errors }}</td>
                  <td :class="{ over: !r.meetsCriteria }">{{ r.meetsCriteria ? "通过" : "没通过" }}</td>
                  <td v-if="session.robustnessWhenFirstMet.length > 0" class="muted">{{ session.robustnessWhenFirstMet[i] ? (session.robustnessWhenFirstMet[i].meetsCriteria ? "通过" : "没通过") : "" }}</td>
                </tr>
              </table>
            </template>

            <h5>参数</h5>
            <table>
              <tr><th>可调项</th><th>范围</th><th>初始值</th><th>最终</th></tr>
              <tr v-for="t in session.tunables" :key="t.name">
                <td><code>{{ t.name }}</code></td><td>{{ num(t.min) }} ～ {{ num(t.max) }}</td><td>{{ num(t.initial) }}</td>
                <td :class="{ changed: t.best !== t.initial }">{{ num(t.best) }}</td>
              </tr>
            </table>

            <template v-if="session.notes.length > 0">
              <h5>提示和已知的局限</h5>
              <ul><li v-for="(n, i) in session.notes" :key="i">{{ n }}</li></ul>
            </template>

            <div class="row actions">
              <button data-assist-open @click="emit('open-recipe', session.candidateRecipeId)">在编辑器里查看</button>
              <button v-if="session.status === 'ended' && session.phase === 'done'" class="primary" data-assist-adopt @click="assistant.adopt()">采纳</button>
              <button v-if="session.status === 'ended'" class="danger" data-assist-abandon @click="assistant.abandon()">放弃</button>
              <a class="link" :href="assistant.reportUrl(session.sessionId)" data-assist-report-link>下载完整报告（Markdown）</a>
            </div>
            <p v-if="session.status === 'ended'" class="muted small">采纳不是发布：采纳之后候选方案成为你的一份普通草稿，要用于生产仍然需要你自己发布、做成上线包、通过验收。</p>
          </template>
        </div>

        <div class="box">
          <h4>每一轮</h4>
          <p v-if="rounds.length === 0" class="muted">还没有开始第一轮。</p>
          <table v-else class="rounds" data-assist-rounds-table>
            <tr><th>轮</th><th>阶段</th><th>改了什么</th><th>顾问的理由</th><th>结果</th><th>漏检 / 误报 / 出错</th></tr>
            <tr v-for="r in rounds" :key="r.index" :data-assist-round="r.index">
              <td>{{ r.index }}</td>
              <td>{{ r.hardening ? "加固" : "调参" }}</td>
              <td><div v-for="(c, i) in r.changes" :key="i"><code>{{ changeText(c) }}</code></div></td>
              <td class="rationale">{{ r.rationale }}</td>
              <td :class="{ kept: r.decision === 'kept', over: r.outcome === 'rejected' }">{{ roundResultText(r) }}</td>
              <td>{{ evaluationText(r.evaluation) }}<span v-if="r.evaluation?.meetsCriteria" class="kept"> 达标</span></td>
            </tr>
          </table>
        </div>
      </template>
    </section>
  </div>
</template>

<style scoped>
.page { display: grid; grid-template-columns: 300px 1fr; height: 100%; min-height: 0; }
.list { background: var(--panel); border-right: 1px solid var(--border); padding: 10px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
.wide { width: 100%; }
.item { padding: 6px 8px; border-radius: 4px; cursor: pointer; }
.item:hover, .item.active { background: #eff6ff; }
.title { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.name { font-weight: 600; }
.small { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { font-size: 12px; font-weight: 400; padding: 1px 6px; border-radius: 10px; background: #e5e7eb; white-space: nowrap; }
.tag.good { background: #dcfce7; color: #15803d; }
.tag.bad { background: #fee2e2; color: #b91c1c; }
.tag.busy { background: #dbeafe; color: var(--accent); }
.detail { padding: 12px 16px; display: flex; flex-direction: column; gap: 12px; overflow-y: auto; min-width: 0; }
.message { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; border-radius: 4px; padding: 6px 10px; cursor: pointer; }
.message.ok { background: #f0fdf4; color: #15803d; border-color: #bbf7d0; }
.close { float: right; opacity: 0.6; font-size: 11px; }
.box { background: var(--panel); border: 1px solid var(--border); border-radius: 6px; padding: 10px 14px; display: flex; flex-direction: column; gap: 8px; }
h4, h5, p, ul { margin: 0; }
h5 { margin-top: 6px; font-size: 13px; }
ul { padding-left: 18px; }
.field { display: flex; align-items: center; gap: 10px; }
.field > span:first-child { flex: 0 0 84px; color: var(--muted); }
.field > input, .field > select { flex: 1; max-width: 560px; }
.hint { margin-left: 94px; }
.hint p + p, .hint table { margin-top: 4px; }
.num { width: 64px; }
.row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.actions { margin-top: 6px; }
.link { color: var(--accent); cursor: pointer; text-decoration: none; }
.link:hover { text-decoration: underline; }
.warn { color: #b45309; }
.strong { font-weight: 600; background: #fffbeb; border: 1px solid #fde68a; border-radius: 4px; padding: 6px 10px; }
.progress { font-weight: 600; color: var(--accent); }
.verdict { font-weight: 600; padding: 6px 10px; border-radius: 4px; }
.verdict.passed { background: #dcfce7; color: #15803d; }
.verdict.failed { background: #fee2e2; color: #b91c1c; }
table { border-collapse: collapse; max-width: 860px; }
th, td { text-align: left; padding: 4px 14px 4px 0; border-bottom: 1px solid #eef0f3; vertical-align: top; }
td.over { color: var(--ng); font-weight: 600; }
td.changed { font-weight: 600; }
.kept { color: var(--ok); font-weight: 600; }
.rounds { max-width: none; width: 100%; }
.rationale { max-width: 420px; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--muted); }
code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
</style>
