// 界面和后端之间交换的数据的形状。和 docs/dev/http-api.md 一一对应。

export type ParamValue = number | boolean | string;

export interface PortDef {
  name: string;
  type: string; // image / region / blobs / number / bool / text / judgement / pose
  optional: boolean;
}

export interface ParamDef {
  name: string;
  type: "number" | "bool" | "text" | "choice" | "template" | "model";
  default: ParamValue;
  label: string;
  min?: number;
  max?: number;
  choices?: string[];
}

export interface OperatorMeta {
  id: string;
  majorVersion: number;
  displayName: string;
  category: string;
  description: string;
  inputs: PortDef[];
  outputs: PortDef[];
  params: ParamDef[];
  contributesToVerdict: boolean;
}

export interface Roi {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface RecipeNode {
  id: string;
  operatorId: string;
  params: Record<string, ParamValue>;
  roi: Roi | null;
}

export interface RecipeEdge {
  from: string; // "n1.image"
  to: string;
}

export interface RecipeTemplate {
  id: string;
  name: string;
  width: number;
  height: number;
}

export interface Recipe {
  id: string;
  name: string;
  nodes: RecipeNode[];
  edges: RecipeEdge[];
  templates: RecipeTemplate[];
}

export interface RecipeSummary {
  id: string;
  name: string;
  // 这个方案是某个还没被采纳的助手会话的候选方案时，是那个会话的 ID；否则是 null。
  // “打开方案”里不列候选方案：采纳之后它才是用户自己的草稿
  candidateOf?: string | null;
}

export interface UploadedImage {
  imageId: string;
  width: number;
  height: number;
  channels: number;
}

export interface OutputValue {
  type: string;
  summary?: string;
  statistics?: string;
  hasImage?: boolean;
  imageUrl?: string;
  width?: number;
  height?: number;
  value?: unknown;
}

export interface NodeRun {
  nodeId: string;
  operatorId: string;
  status: "succeeded" | "failed" | "skipped";
  durationMs: number;
  message: string;
  outputs: Record<string, OutputValue>;
}

export interface Defect {
  nodeId: string;
  category: string;
  centerX: number;
  centerY: number;
  left: number;
  top: number;
  width: number;
  height: number;
  area: number;
}

export interface Measurement {
  nodeId: string;
  name: string;
  value: number;
  unit: string;
  pass: boolean;
  lower?: number;
  upper?: number;
}

export interface PoseResult {
  nodeId: string;
  found: boolean;
  score: number;
  x: number;
  y: number;
  angle: number;
}

export interface DebugRun {
  runId: string;
  verdict: "OK" | "NG" | "ERROR";
  totalMs: number;
  reasons: { nodeId: string; pass: boolean; text: string }[];
  result: { defects: Defect[]; measurements: Measurement[]; poses: PoseResult[] };
  nodes: NodeRun[];
}

export interface ModelInfo {
  id: string;
  status: string;
  kind: string;
}

// 验收检查里判错的一个用例
export interface WrongCase {
  caseId: string;
  imageRef: string;
  truth: "OK" | "NG"; // 人确认的真实判定
  observed: "OK" | "NG" | "ERROR"; // 检测给出的
  kind: "miss" | "false_alarm" | "error"; // 漏检 / 误报 / 出错
}

// 验收记录：上线包在一个基准图集上跑了一遍，对照真实判定的结果
export interface Acceptance {
  releaseId: string;
  goldenSetId: string;
  goldenSetName: string;
  checkedAtMs: number;
  passed: boolean;
  criteria: { maxMisses: number; maxFalseAlarmRate: number; maxErrors: number };
  total: number;
  truthOk: number;
  truthNg: number;
  misses: number;
  falseAlarms: number;
  errors: number;
  falseAlarmRate: number;
  meanMs: number;
  maxMs: number;
  wrongCases: WrongCase[];
}

export interface Release {
  id: string;
  recipeVersionId: string;
  recipeName: string;
  withdrawn: boolean;
  acceptanceState: "none" | "passed" | "failed"; // 没验收 / 通过 / 没通过（没通过的不能部署）
  acceptance: Acceptance | null;
}

// 基准图集：带有真实判定的一组图像 + 验收标准
export interface GoldenSet {
  id: string;
  name: string;
  cases: number;
  truthOk: number;
  truthNg: number;
  criteria: { maxMisses: number; maxFalseAlarmRate: number; maxErrors: number };
}

export interface NewGoldenSet {
  name: string;
  okDirectory: string; // 后端那台机器上的目录：里面的图像真实判定是合格
  ngDirectory: string; // 里面的是不合格
  maxMisses: number;
  maxFalseAlarmRate: number; // 小数：0.02 就是 2%
  maxErrors: number;
}

// 工位上的一次检测
export interface InspectionRecord {
  sequence: number;
  frameName: string;
  verdict: "OK" | "NG" | "ERROR";
  releaseId: string;
  swapped: boolean; // 这次检测开始前发生了热切换
  totalMs: number;
  reasons: { nodeId: string; pass: boolean; text: string }[];
  result: { defects: Defect[]; measurements: Measurement[]; poses: PoseResult[] };
}

// 保存下来的检测记录：比上面多了编号、时间、当时的图像。程序重启之后还在
export interface SavedRecord extends InspectionRecord {
  id: string; // 记录的编号：越新的越大
  time: string; // 给人看的时间（UTC）
  recipeVersionId: string;
  // 当时的图像现在的情况：
  //   kept 长期保留着（判 NG、ERROR 的，以及复判过的）
  //   cached 在短期缓存里：现在看得到，过了保留期（默认 72 小时）会清掉；复判之后转成长期保留
  //   expired 已经清掉了；none 当时就没留
  imageState: "kept" | "cached" | "expired" | "none";
  review: Review | null; // 最近一次复判；还没复判过是 null
}

// 复判：人确认这一次检测实际是合格还是不合格
export interface Review {
  truth: "OK" | "NG";
  kind: "correct" | "false_alarm" | "miss" | "was_error"; // 系统判对了 / 误报 / 漏检 / 系统当时出错
  note: string;
  reviewer: string;
  time: string;
}

// 一个工位有记录以来的汇总
export interface QualitySummary {
  total: number;
  ok: number;
  ng: number;
  error: number;
  yield: number | null; // 良率：OK ÷ (OK + NG)。还没有可算的时候是 null
  defectsByCategory: Record<string, number>;
  // 复判：复判过多少条，其中系统判对了的、误报、漏检、系统当时出错的各多少
  reviewed: number;
  reviewedCorrect: number;
  falseAlarms: number;
  misses: number;
  reviewedErrors: number;
}

export interface RecordQuery {
  verdict?: "OK" | "NG" | "ERROR";
  review?: "unreviewed" | "misjudged"; // 还没复判的 / 复判确认判错了的
  before?: string; // 翻页：只要比这个编号更早的
  limit?: number;
}

export interface Station {
  id: string;
  name: string;
  state: "stopped" | "running" | "paused" | "faulted";
  activeRelease: string;
  pendingRelease: string;
  pendingReady: boolean;
  releaseHistory: string[];
  consecutiveErrors: number;
  sequence: number;
  imageSource: { kind: string; location: string };
  runner: { running: boolean; idle: boolean; ok: number; ng: number; error: number; unreadable: number; stoppedReason: string };
  recent: InspectionRecord[];
}

// 后端拒绝了一个操作（规则不允许、找不到……）。message 是给人看的，原样来自后端
export class PlatformError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
  ) {
    super(message);
  }
}

// ---- 方案助手（docs/ddd/19-assistant-web.md）----

// 工作流里声明的一个可调项；在会话里还带着“目前最好的值”
export interface AssistTunable {
  name: string; // “节点.参数”，例如 bin.value
  min: number;
  max: number;
  initial: number;
  best: number;
  hint: string;
}

// 工作流：针对一类检测任务的方案骨架。结构是固定的，助手只调它声明的可调项
export interface Workflow {
  id: string;
  version: number;
  name: string;
  description: string;
  nodes: { key: string; operatorId: string }[];
  tunables: AssistTunable[];
  templateSlots: { name: string; from: string; hint: string }[]; // 不为空：需要匹配模板，界面上还不支持
}

// 方案顾问：回答“下一步建议怎么改”的角色
export interface Advisor {
  id: string;
  name: string;
  external: boolean; // 会不会把数据发到本机之外
  endpoint: string; // 发到哪里（主机名）
  available: boolean;
  unavailableReason: string;
}

export interface AssistEvaluation {
  total: number;
  truthOk: number;
  truthNg: number;
  misses: number; // 漏检
  falseAlarms: number; // 误报
  errors: number;
  meanMs: number;
  maxMs: number;
  meetsCriteria: boolean;
  wrongCaseIds: string[];
}

// 稳健性检查的一项：对图像做了某种扰动之后，调参集上判得怎么样
export interface AssistRobustness {
  kind: string; // brightness / noise
  level: number;
  total: number;
  misses: number;
  falseAlarms: number;
  errors: number;
  meetsCriteria: boolean;
}

export interface AssistRound {
  index: number;
  hardening: boolean; // 属于加固阶段
  seconds: number;
  changes: { name: string; from: number; to: number }[];
  rationale: string; // 顾问的理由。可能是大模型写的：只能当纯文字显示
  outcome: "pending" | "applied" | "rejected" | "finished" | "abandoned";
  rejectReason: string;
  decision: "kept" | "rolled-back" | "none";
  evaluation: AssistEvaluation | null;
  robustnessFailed: number; // 稳健性检查里有几项没过；没做是 -1
}

// 会话列表里的一项
export interface AssistSummary {
  sessionId: string;
  goal: string;
  workflowId: string;
  workflowName: string;
  advisor: string;
  status: "in-progress" | "ended" | "adopted" | "abandoned";
  running: boolean; // 后端有没有线程正在跑它。status 是 in-progress 而它是 false：被中断了（服务重启过）
  endReason: "none" | "criteria-met" | "budget-exhausted" | "advisor-finished" | "cancelled" | "failed";
  rounds: number;
  tuningMeetsCriteria: boolean;
  startedAtMs: number;
}

export interface AssistSession extends AssistSummary {
  cancelRequested: boolean;
  failure: string; // 在后台出错停下时的原因
  candidateRecipeId: string;
  goldenSetId: string;
  dataSharing: string;
  phase: "tuning" | "hardening" | "finishing" | "done";
  maxRounds: number;
  maxSeconds: number;
  maxHardeningRounds: number;
  hardeningRounds: number;
  seconds: number;
  kept: number;
  rolledBack: number;
  rejected: number;
  tunables: AssistTunable[];
  roundList: AssistRound[];
  baseline: AssistEvaluation | null; // 工作流初始参数的评估
  tuning: AssistEvaluation | null; // 最好的候选方案在调参集上的
  blind: AssistEvaluation | null; // 在盲测集上的（循环结束之后才有）
  overfitSuspected: boolean;
  robustness: AssistRobustness[];
  robustnessWhenFirstMet: AssistRobustness[];
  valuesWhenFirstMet: Record<string, number>;
  notes: string[];
}

// 检测任务书：交给助手的输入
export interface NewAssistSession {
  goal: string;
  goldenSetId: string;
  workflowId: string;
  advisorId: string;
  dataSharing: "no-images" | "thumbnails" | "originals";
  maxRounds: number;
  maxSeconds: number;
  hardeningRounds: number;
  blindFraction: number; // 小数：0.3 就是留出 30% 作盲测
}
