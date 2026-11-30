import { reactive } from "vue";
import type { PlatformClient } from "./platform/PlatformClient";
import type { Advisor, AssistEvaluation, AssistRobustness, AssistRound, AssistSession, AssistSummary, GoldenSet, NewAssistSession, Workflow } from "./platform/types";

// “方案助手”页面的状态和操作（docs/ddd/19-assistant-web.md）。
//
// 方案助手：给它一份检测任务书（要检测什么、用哪个基准图集、按哪个工作流），它搭出一个候选方案，
// 一轮一轮地调参数、在图像上实际运行、看结果，最后交出候选方案和一份报告。
// 采纳还是放弃由人决定；采纳之后它才是一份普通的方案草稿，发布仍然是人的事。
//
// 助手在后端的后台运行。这里隔一小会儿问一次进度（poll），和工位页面是同一个办法。
// 规则都在后端：任务书合不合格、什么时候能采纳，都由后端说了算，这里只负责把原因显示清楚。

export interface AssistantState {
  workflows: Workflow[];
  advisors: Advisor[];
  goldenSets: GoldenSet[];
  sessions: AssistSummary[]; // 左边的列表，新的在前
  form: NewAssistSession; // 正在填的任务书
  current: AssistSession | null; // 右边显示的会话；null 时显示任务书表单
  starting: boolean;
  error: string | null;
  notice: string | null;
}

const emptyForm = (): NewAssistSession => ({
  goal: "", goldenSetId: "", workflowId: "", advisorId: "search", dataSharing: "no-images", maxRounds: 30, maxSeconds: 300, hardeningRounds: 8, blindFraction: 0.3,
});

// 界面上还不支持的工作流：它需要匹配模板（要在图像上框一块），现在只能用命令行
export const needsTemplate = (w: Workflow) => w.templateSlots.length > 0;

export function createAssistant(client: PlatformClient) {
  const state = reactive<AssistantState>({ workflows: [], advisors: [], goldenSets: [], sessions: [], form: emptyForm(), current: null, starting: false, error: null, notice: null });
  let polling = false;

  async function attempt(action: () => Promise<void>): Promise<boolean> {
    state.error = null;
    state.notice = null;
    try {
      await action();
      return true;
    } catch (e) {
      state.error = e instanceof Error ? e.message : String(e);
      return false;
    }
  }

  // 表单里选着的东西如果已经不存在了（或者还没选），换成第一个能用的
  function fixSelections() {
    const f = state.form;
    if (!state.goldenSets.some((g) => g.id === f.goldenSetId)) f.goldenSetId = state.goldenSets[0]?.id ?? "";
    if (!state.workflows.some((w) => w.id === f.workflowId && !needsTemplate(w))) f.workflowId = state.workflows.find((w) => !needsTemplate(w))?.id ?? "";
    if (!state.advisors.some((a) => a.id === f.advisorId && a.available)) f.advisorId = state.advisors.find((a) => a.available)?.id ?? "";
  }

  async function load() {
    [state.workflows, state.advisors, state.goldenSets, state.sessions] = await Promise.all([
      client.listWorkflows(), client.listAdvisors(), client.listGoldenSets(), client.listAssistSessions(),
    ]);
    fixSelections();
  }

  // 把后端给的会话收下来：右边的详情和左边列表里的那一项一起更新
  function absorb(session: AssistSession) {
    state.current = session;
    const i = state.sessions.findIndex((s) => s.sessionId === session.sessionId);
    if (i >= 0) state.sessions[i] = session;
    else state.sessions.unshift(session);
  }

  const selectedWorkflow = () => state.workflows.find((w) => w.id === state.form.workflowId) ?? null;
  const selectedAdvisor = () => state.advisors.find((a) => a.id === state.form.advisorId) ?? null;
  const runningSession = () => state.sessions.find((s) => s.running) ?? null;

  // 现在为什么不能开始；能开始时是 null。只是给人的提示——真正的检查在后端
  function cannotStart(): string | null {
    if (runningSession()) return "已经有一个会话在运行：等它结束，或者先取消它";
    if (state.goldenSets.length === 0) return "还没有基准图集：先到“上线包”页面里建一个";
    if (state.workflows.length === 0) return "还没有工作流：先导入一个（samples/workflows 里有示例）";
    if (!state.form.workflowId) return "选一个工作流";
    if (!state.form.goldenSetId) return "选一个基准图集";
    if (!state.form.advisorId) return "没有能用的顾问";
    return null;
  }

  return {
    state,
    selectedWorkflow,
    selectedAdvisor,
    runningSession,
    cannotStart,

    refresh: () => attempt(load),

    // 回到任务书表单
    newBrief() {
      state.current = null;
      state.error = null;
      state.notice = null;
    },

    async select(sessionId: string) {
      return attempt(async () => absorb(await client.getAssistSession(sessionId)));
    },

    async importWorkflow(jsonText: string) {
      return attempt(async () => {
        const imported = await client.importWorkflow(jsonText);
        await load();
        if (!needsTemplate(imported)) state.form.workflowId = imported.id; // 刚导入的那个，接下来多半就是要用它
        state.notice = `已导入工作流“${imported.name}”`;
      });
    },

    async start() {
      if (state.starting || cannotStart()) return false;
      state.starting = true;
      const brief: NewAssistSession = { ...state.form, goal: state.form.goal.trim() };
      // 不外发数据的顾问：外发策略没有意义，一律按“不发图像”
      if (!selectedAdvisor()?.external) brief.dataSharing = "no-images";
      const ok = await attempt(async () => absorb(await client.startAssistSession(brief)));
      state.starting = false;
      return ok;
    },

    // 隔一小会儿调用一次（页面上的定时器）。只有正在看的会话还在运行时才真的去问
    async poll() {
      const session = state.current;
      if (!session?.running || polling) return;
      polling = true;
      try {
        const latest = await client.getAssistSession(session.sessionId);
        if (state.current?.sessionId === latest.sessionId) absorb(latest); // 等结果的时候换了会话：这一份不要了
      } catch (e) {
        state.error = e instanceof Error ? e.message : String(e);
      } finally {
        polling = false;
      }
    },

    async cancel() {
      const id = state.current?.sessionId;
      if (!id) return false;
      return attempt(async () => absorb(await client.cancelAssistSession(id)));
    },

    // 采纳：只有人可以采纳（规则 A8）——这个函数只在人点了按钮之后调用
    async adopt() {
      const id = state.current?.sessionId;
      if (!id) return false;
      return attempt(async () => {
        absorb(await client.adoptAssistSession(id));
        state.notice = "已采纳。候选方案现在是你的一份普通草稿：在“方案编辑”里能打开它。要用于生产，仍然需要你自己发布、做成上线包、通过验收";
      });
    },

    async abandon() {
      const id = state.current?.sessionId;
      if (!id) return false;
      return attempt(async () => absorb(await client.abandonAssistSession(id)));
    },

    reportUrl: (sessionId: string) => client.assistReportUrl(sessionId),

    dismiss() {
      state.error = null;
      state.notice = null;
    },
  };
}

export type Assistant = ReturnType<typeof createAssistant>;

// ---- 给人看的文字。纯函数 ----

// 数字：整数就写整数，小数最多两位（180、0.75、12.5）
export const num = (x: number) => String(Math.round(x * 100) / 100);

// 会话记录里写着“进行中”，但后端没有线程在跑它：服务在它运行的时候被关掉过
export const interrupted = (s: AssistSummary) => s.status === "in-progress" && !s.running;

// 列表里的小标签
export function sessionLabel(s: AssistSummary): string {
  if (s.status === "adopted") return "已采纳";
  if (s.status === "abandoned") return "已放弃";
  if (s.running) return "进行中";
  if (interrupted(s)) return "已中断";
  return s.tuningMeetsCriteria ? "达标" : "没达标";
}

// 标签的颜色类别
export function sessionTone(s: AssistSummary): "good" | "bad" | "busy" | "plain" {
  if (s.running) return "busy";
  if (s.status === "abandoned" || interrupted(s)) return "plain";
  return s.tuningMeetsCriteria ? "good" : "bad";
}

export function endReasonText(s: AssistSummary): string {
  switch (s.endReason) {
    case "criteria-met": return "调参集上达到了验收标准";
    case "budget-exhausted": return "预算用完了（轮数或时间）";
    case "advisor-finished": return "顾问认为不必再改了";
    case "cancelled": return "被取消了";
    case "failed": return "出错了";
    default: return "";
  }
}

// 进行中的一句话：到哪一步了
export function progressLine(s: AssistSession): string {
  if (interrupted(s)) return "这次会话被中断了：服务在它运行的时候被关掉过。它不会接着跑，只能放弃";
  if (s.running && s.cancelRequested) return `已经请它停下：等第 ${Math.max(s.rounds, 1)} 轮做完就结束，然后出报告`;
  if (s.phase === "finishing") return "调参结束了，正在做盲测集评估和稳健性检查";
  const phase = s.phase === "hardening" ? `加固阶段（调参集已经达标，正在让它更稳）` : "调参阶段";
  return `${phase}，第 ${s.rounds} 轮 / 最多 ${s.maxRounds} 轮`;
}

// 结论：一句话说清达标了没有、为什么结束
export function conclusionLine(s: AssistSession): string {
  const verdict = s.tuningMeetsCriteria ? "调参集上达标" : "调参集上没有达标";
  const why = endReasonText(s);
  return `${verdict}。结束的原因：${why || "—"}；用了 ${s.rounds} 轮（保留 ${s.kept}，回退 ${s.rolledBack}，被拒绝 ${s.rejected}）`;
}

export const changeText = (c: { name: string; from: number; to: number }) => `${c.name}：${num(c.from)} → ${num(c.to)}`;

export function roundResultText(r: AssistRound): string {
  if (r.outcome === "pending") return "正在进行";
  if (r.outcome === "rejected") return `被拒绝：${r.rejectReason}`;
  if (r.outcome === "finished") return "顾问建议结束";
  if (r.outcome === "abandoned") return "没做完（会话在这一轮进行中结束了）";
  if (r.decision === "kept") return r.evaluation?.meetsCriteria ? "保留（达标）" : "保留（变好了）";
  if (r.decision === "rolled-back") return "回退（没有变好）";
  return "已应用";
}

// 评估的三个数字。没有评估时是一个横线
export const evaluationText = (e: AssistEvaluation | null) => (e ? `${e.misses} / ${e.falseAlarms} / ${e.errors}` : "—");

// 稳健性检查的一项是什么扰动
export function probeText(r: AssistRobustness): string {
  if (r.kind === "brightness") return r.level < 1 ? `变暗（亮度 × ${num(r.level)}）` : `变亮（亮度 × ${num(r.level)}）`;
  if (r.kind === "noise") return `加噪声（标准差 ${num(r.level)}）`;
  return `${r.kind} ${num(r.level)}`;
}

// 调参集达标而盲测集没达标：很可能只是“对着考卷调参”。没有这个问题时是 null
export function overfitWarning(s: AssistSession): string | null {
  if (!s.blind) return null;
  if (s.overfitSuspected || (s.tuningMeetsCriteria && !s.blind.meetsCriteria)) {
    return "调参集上达标，盲测集上却没有达标：这组参数很可能只是适应了调参用的那些图像，换一批图像就不行。不建议直接采纳";
  }
  return null;
}

// 选了会把数据发到外面的顾问时，说清楚发什么、发到哪。不外发时是 null
export function sharingNote(advisor: Advisor | null, dataSharing: string): string | null {
  if (!advisor?.external) return null;
  const what = dataSharing === "originals" ? "调参集的原图、判定结果和统计数字" : dataSharing === "thumbnails" ? "调参集图像的缩略图、判定结果和统计数字" : "判定结果和统计数字（不含图像）";
  return `${what}会发送到 ${advisor.endpoint}。盲测集的任何内容都不会发出去`;
}
