import type { PlatformClient } from "./PlatformClient";
import { PlatformError } from "./types";
import type { Advisor, AssistRound, AssistSession, NewAssistSession, Workflow, Acceptance, GoldenSet, NewGoldenSet, DebugRun, InspectionRecord, OperatorMeta, ParamValue, Recipe, Release, Roi, Station, QualitySummary, RecordQuery, SavedRecord } from "./types";

// 测试用的假后端：在内存里记着方案，按很少的几条规则回答。
// 有了它，编辑器的状态和操作可以不启动 vision-runtime、不开浏览器就测。
// （它不是后端规则的复制品：真正的规则只在后端。这里只有测试需要的那一点——类型不对的连线被拒绝。）

const port = (name: string, type: string) => ({ name, type, optional: false });

export const fakeOperators: OperatorMeta[] = [
  { id: "vision.image_input", majorVersion: 1, displayName: "图像入口", category: "入口", description: "", inputs: [],
    outputs: [port("image", "image")], params: [], contributesToVerdict: false },
  { id: "vision.threshold", majorVersion: 1, displayName: "阈值", category: "分割", description: "",
    inputs: [port("image", "image")], outputs: [port("region", "region")],
    params: [{ name: "value", type: "number", default: 128, label: "阈值", min: 0, max: 255 }], contributesToVerdict: false },
  { id: "vision.blob", majorVersion: 1, displayName: "Blob 分析", category: "分析", description: "",
    inputs: [port("region", "region")], outputs: [port("blobs", "blobs"), port("count", "number")], params: [], contributesToVerdict: false },
];

export class FakePlatformClient implements PlatformClient {
  recipes = new Map<string, Recipe>();
  runs = 0; // 调试运行被调用了几次
  runDelayMs = 0;
  failNextRun = false;
  private counter = 0;

  private need(recipeId: string): Recipe {
    const recipe = this.recipes.get(recipeId);
    if (!recipe) throw new PlatformError(`找不到方案 ${recipeId}`, "authoring.recipe_not_found", 404);
    return recipe;
  }
  private copy(recipe: Recipe): Recipe {
    return JSON.parse(JSON.stringify(recipe));
  }
  private typeOf(recipe: Recipe, ref: string, side: "inputs" | "outputs") {
    const [nodeId, name] = ref.split(".");
    const node = recipe.nodes.find((n) => n.id === nodeId);
    return fakeOperators.find((o) => o.id === node?.operatorId)?.[side].find((p) => p.name === name)?.type;
  }

  async listOperators() {
    return fakeOperators;
  }
  async listModels() {
    return [];
  }
  async listRecipes() {
    // 没被采纳的候选方案带着 candidateOf
    const candidateOf = (id: string) => this.assistSessions.find((s) => s.candidateRecipeId === id && s.status !== "adopted")?.sessionId ?? null;
    return [...this.recipes.values()].map((r) => ({ id: r.id, name: r.name, candidateOf: candidateOf(r.id) }));
  }
  async createRecipe(name: string) {
    const recipe: Recipe = { id: `r${++this.counter}`, name, nodes: [], edges: [], templates: [] };
    this.recipes.set(recipe.id, recipe);
    return this.copy(recipe);
  }
  async getRecipe(recipeId: string) {
    return this.copy(this.need(recipeId));
  }
  async addNode(recipeId: string, operatorId: string) {
    const recipe = this.need(recipeId);
    const op = fakeOperators.find((o) => o.id === operatorId);
    if (!op) throw new PlatformError(`找不到算子 ${operatorId}`, "authoring.operator_not_found", 404);
    const nodeId = `n${recipe.nodes.length + 1}`;
    recipe.nodes.push({ id: nodeId, operatorId, params: Object.fromEntries(op.params.map((p) => [p.name, p.default])), roi: null });
    return { recipe: this.copy(recipe), nodeId };
  }
  async removeNode(recipeId: string, nodeId: string) {
    const recipe = this.need(recipeId);
    recipe.nodes = recipe.nodes.filter((n) => n.id !== nodeId);
    recipe.edges = recipe.edges.filter((e) => !e.from.startsWith(nodeId + ".") && !e.to.startsWith(nodeId + "."));
    return this.copy(recipe);
  }
  async connect(recipeId: string, from: string, to: string) {
    const recipe = this.need(recipeId);
    const a = this.typeOf(recipe, from, "outputs");
    const b = this.typeOf(recipe, to, "inputs");
    if (!a || !b || a !== b) throw new PlatformError(`端口类型不兼容：${a} → ${b}`, "authoring.type_mismatch", 422);
    recipe.edges.push({ from, to });
    return this.copy(recipe);
  }
  async disconnect(recipeId: string, from: string, to: string) {
    const recipe = this.need(recipeId);
    recipe.edges = recipe.edges.filter((e) => !(e.from === from && e.to === to));
    return this.copy(recipe);
  }
  async setParam(recipeId: string, nodeId: string, name: string, value: ParamValue) {
    const recipe = this.need(recipeId);
    const node = recipe.nodes.find((n) => n.id === nodeId);
    if (!node) throw new PlatformError(`找不到节点 ${nodeId}`, "authoring.node_not_found", 404);
    if (typeof value === "number" && value > 255) throw new PlatformError("参数 value 不能大于 255", "authoring.param_invalid", 422);
    node.params[name] = value;
    return this.copy(recipe);
  }
  async setRoi(recipeId: string, nodeId: string, roi: Roi | null) {
    const recipe = this.need(recipeId);
    const node = recipe.nodes.find((n) => n.id === nodeId);
    if (node) node.roi = roi;
    return this.copy(recipe);
  }
  async publish(recipeId: string) {
    const recipe = this.need(recipeId);
    if (recipe.nodes.length === 0) throw new PlatformError("方案不能发布：没有任何节点提供判定依据", "authoring.publish_rejected", 422);
    return `${recipeId}@v1`;
  }
  async uploadImage() {
    return { imageId: "img-1", width: 640, height: 480, channels: 1 };
  }
  async debugRun(recipeId: string): Promise<DebugRun> {
    const recipe = this.copy(this.need(recipeId));
    const number = ++this.runs;
    if (this.runDelayMs > 0) await new Promise((r) => setTimeout(r, this.runDelayMs));
    if (this.failNextRun) {
      this.failNextRun = false;
      throw new PlatformError("模拟：运行失败", "execution.failed", 422);
    }
    return {
      runId: `run-${number}`,
      verdict: "OK",
      totalMs: 1,
      reasons: [],
      result: { defects: [], measurements: [], poses: [] },
      nodes: recipe.nodes.map((n) => ({ nodeId: n.id, operatorId: n.operatorId, status: "succeeded" as const, durationMs: 0.1, message: "",
        outputs: { threshold: { type: "number", value: n.params.value } } })),
    };
  }
  // ---- 上线包和工位：同样只有测试需要的那一点 ----
  releases: Release[] = [];
  allowUnaccepted = false;
  stations = new Map<string, Station>();
  produced: InspectionRecord[] = []; // 测试往这里放“工位新检测出来的记录”，下一次查询时交出去

  private station(id: string): Station {
    const s = this.stations.get(id);
    if (!s) throw new PlatformError(`找不到工位 ${id}`, "station.not_found", 404);
    return s;
  }
  async listReleases() {
    return this.releases;
  }
  async createRelease(recipeVersionId: string) {
    const id = `rel-${this.releases.length + 1}`;
    this.releases.push({ id, recipeVersionId, recipeName: recipeVersionId, withdrawn: false, acceptanceState: "none", acceptance: null });
    return id;
  }
  goldenSets: GoldenSet[] = [];
  missesFor: Record<string, number> = {}; // 测试用：哪个上线包在验收时会漏检几张
  async listGoldenSets() {
    return this.goldenSets;
  }
  async createGoldenSet(d: NewGoldenSet) {
    if (!d.okDirectory && !d.ngDirectory) throw new PlatformError("两个目录里都没有找到图像", "golden.no_images", 422);
    const set: GoldenSet = { id: `gs-${this.goldenSets.length + 1}`, name: d.name, cases: 4, truthOk: 2, truthNg: 2,
      criteria: { maxMisses: d.maxMisses, maxFalseAlarmRate: d.maxFalseAlarmRate, maxErrors: d.maxErrors } };
    this.goldenSets.push(set);
    return set;
  }
  async checkAcceptance(releaseId: string, goldenSetId: string): Promise<Acceptance> {
    const release = this.releases.find((r) => r.id === releaseId);
    if (!release) throw new PlatformError(`找不到上线包 ${releaseId}`, "release.not_found", 404);
    const set = this.goldenSets.find((g) => g.id === goldenSetId);
    if (!set) throw new PlatformError(`找不到基准图集 ${goldenSetId}`, "golden.not_found", 404);
    const misses = this.missesFor[releaseId] ?? 0;
    const acceptance: Acceptance = { releaseId, goldenSetId, goldenSetName: set.name, checkedAtMs: 1, passed: misses <= set.criteria.maxMisses,
      criteria: set.criteria, total: set.cases, truthOk: set.truthOk, truthNg: set.truthNg, misses, falseAlarms: 0, errors: 0,
      falseAlarmRate: 0, meanMs: 1, maxMs: 1,
      wrongCases: Array.from({ length: misses }, (_, i) => ({ caseId: `ng/${i + 1}.png`, imageRef: `/g/ng/${i + 1}.png`, truth: "NG" as const,
        observed: "OK" as const, kind: "miss" as const })) };
    release.acceptance = acceptance;
    release.acceptanceState = acceptance.passed ? "passed" : "failed";
    return acceptance;
  }
  exported: { releaseId: string; path: string }[] = [];
  async exportRelease(releaseId: string, path: string) {
    const release = this.releases.find((r) => r.id === releaseId);
    if (release?.acceptanceState !== "passed") throw new PlatformError("上线包还没有做过验收检查，不能导出。请先验收", "release.not_accepted", 422);
    this.exported.push({ releaseId, path });
  }
  async listStations() {
    return [...this.stations.values()].map((s) => ({ ...s, recent: [] }));
  }
  async createStation(name: string) {
    const s: Station = { id: `s${this.stations.size + 1}`, name, state: "stopped", activeRelease: "", pendingRelease: "", pendingReady: false,
      releaseHistory: [], consecutiveErrors: 0, sequence: 0, imageSource: { kind: "", location: "" },
      runner: { running: false, idle: false, ok: 0, ng: 0, error: 0, unreadable: 0, stoppedReason: "" }, recent: [] };
    this.stations.set(s.id, s);
    return { ...s };
  }
  async getStation(stationId: string, afterSequence = 0) {
    const s = this.station(stationId);
    for (const r of this.produced.splice(0)) {
      s.sequence = r.sequence;
      s.runner[r.verdict === "OK" ? "ok" : r.verdict === "NG" ? "ng" : "error"]++;
      s.recent.push(r);
    }
    return { ...s, runner: { ...s.runner }, recent: s.recent.filter((r) => r.sequence > afterSequence) };
  }
  async bindImageFolder(stationId: string, directory: string) {
    const s = this.station(stationId);
    if (s.runner.running) throw new PlatformError("工位停止之后才能更换图像源", "station.source_while_running", 422);
    s.imageSource = { kind: "folder", location: directory };
    return { ...s };
  }
  async deploy(stationId: string, releaseId: string) {
    const s = this.station(stationId);
    if (!this.releases.some((r) => r.id === releaseId)) throw new PlatformError(`找不到上线包 ${releaseId}`, "release.not_found", 404);
    // 规则 L4：只有验收通过的才能部署。allowUnaccepted 相当于后端的调试选项 --allow-unaccepted
    const acceptance = this.releases.find((r) => r.id === releaseId)?.acceptanceState;
    if (acceptance === "failed") throw new PlatformError(`上线包 ${releaseId} 的验收检查没有通过，不能部署`, "station.release_not_accepted", 422);
    if (acceptance !== "passed" && !this.allowUnaccepted) {
      throw new PlatformError(`上线包 ${releaseId} 还没有做过验收检查，不能部署`, "station.release_not_accepted", 422);
    }
    if (s.runner.running) Object.assign(s, { pendingRelease: releaseId, pendingReady: true });
    else s.activeRelease = releaseId;
    return { ...s };
  }
  async rollback(stationId: string) {
    return { ...this.station(stationId) };
  }
  async startStation(stationId: string) {
    const s = this.station(stationId);
    if (!s.activeRelease) throw new PlatformError("工位还没有可用的上线包，请先部署", "station.no_active_release", 422);
    s.state = "running";
    s.runner.running = true;
    return { ...s, runner: { ...s.runner } };
  }
  async stopStation(stationId: string) {
    const s = this.station(stationId);
    s.state = "stopped";
    s.runner.running = false;
    return { ...s, runner: { ...s.runner } };
  }
  saved: SavedRecord[] = []; // 测试往这里放“保存下来的检测记录”，从旧到新
  async listRecords(stationId: string, query: RecordQuery = {}) {
    this.station(stationId);
    const misjudged = (r: SavedRecord) => r.review?.kind === "false_alarm" || r.review?.kind === "miss";
    return [...this.saved]
      .reverse()
      .filter((r) => (!query.verdict || r.verdict === query.verdict) && (!query.before || r.id < query.before))
      .filter((r) => (query.review === "unreviewed" ? !r.review : query.review === "misjudged" ? misjudged(r) : true))
      .slice(0, query.limit ?? 50);
  }
  async getSummary(stationId: string): Promise<QualitySummary> {
    this.station(stationId);
    const count = (v: string) => this.saved.filter((r) => r.verdict === v).length;
    const kind = (k: string) => this.saved.filter((r) => r.review?.kind === k).length;
    const [ok, ng] = [count("OK"), count("NG")];
    const defectsByCategory: Record<string, number> = {};
    for (const r of this.saved) for (const d of r.result.defects) defectsByCategory[d.category] = (defectsByCategory[d.category] ?? 0) + 1;
    return { total: this.saved.length, ok, ng, error: count("ERROR"), yield: ok + ng > 0 ? ok / (ok + ng) : null, defectsByCategory,
      reviewed: this.saved.filter((r) => r.review).length, reviewedCorrect: kind("correct"), falseAlarms: kind("false_alarm"),
      misses: kind("miss"), reviewedErrors: kind("was_error") };
  }
  recordImageUrl(stationId: string, recordId: string) {
    return `/api/stations/${stationId}/records/${recordId}/image`;
  }
  async reviewRecord(stationId: string, recordId: string, truth: "OK" | "NG", note = "") {
    this.station(stationId);
    const r = this.saved.find((x) => x.id === recordId);
    if (!r) throw new PlatformError("找不到这条检测记录", "quality.record_not_found", 404);
    const kind = r.verdict === "ERROR" ? "was_error" : r.verdict === truth ? "correct" : r.verdict === "NG" ? "false_alarm" : "miss";
    r.review = { truth, kind, note, reviewer: "", time: "2026-11-25 08:00:00" };
    if (r.imageState === "cached") r.imageState = "kept"; // 复判过的图像转成长期保留
    return { ...r };
  }
  exportedReviews: string[] = [];
  async exportReviewed(stationId: string, directory: string) {
    this.station(stationId);
    this.exportedReviews.push(directory);
    const reviewed = this.saved.filter((r) => r.review);
    const withImage = reviewed.filter((r) => r.imageState === "kept" || r.imageState === "cached");
    return { ok: withImage.filter((r) => r.review!.truth === "OK").length, ng: withImage.filter((r) => r.review!.truth === "NG").length,
      withoutImage: reviewed.length - withImage.length };
  }
  stationFrameUrl(stationId: string, sequence: number) {
    return `/api/stations/${stationId}/frame?s=${sequence}`;
  }

  // ---- 方案助手 ----
  // 假的会话：每问一次（getAssistSession）就往前走一轮，走满 assistRoundsToFinish 轮达标结束。
  // 这样测试可以一步一步地看“进行中 → 结束”，不需要定时器。
  workflows: Workflow[] = [
    { id: "bright-spot", version: 1, name: "亮斑检测", description: "灰度 → 阈值 → 连通域 → 数量判定",
      nodes: [{ key: "input", operatorId: "vision.image_input" }, { key: "bin", operatorId: "vision.threshold" }],
      tunables: [{ name: "bin.value", min: 0, max: 255, initial: 100, best: 100, hint: "比背景亮、比亮斑暗" }], templateSlots: [] },
    { id: "locate-width", version: 1, name: "定位后测量宽度", description: "先定位再测量",
      nodes: [{ key: "match", operatorId: "vision.template_match" }],
      tunables: [{ name: "caliper.smooth", min: 1, max: 21, initial: 3, best: 3, hint: "" }],
      templateSlots: [{ name: "locator", from: "gray.image", hint: "框零件上不对称的特征" }] },
  ];
  advisors: Advisor[] = [
    { id: "search", name: "参数搜索（不用大模型，什么都不外发）", external: false, endpoint: "", available: true, unavailableReason: "" },
    { id: "llm.demo", name: "大模型 demo", external: true, endpoint: "llm.example.com", available: true, unavailableReason: "" },
    { id: "llm.nokey", name: "大模型 nokey", external: true, endpoint: "llm.example.com", available: false, unavailableReason: "环境变量 VISION_LLM_API_KEY 没有设置" },
  ];
  assistSessions: AssistSession[] = [];
  assistBriefs: NewAssistSession[] = []; // 收到过的任务书
  assistRoundsToFinish = 3;
  assistPolls = 0; // getAssistSession 被调用了几次

  private needSession(sessionId: string): AssistSession {
    const session = this.assistSessions.find((s) => s.sessionId === sessionId);
    if (!session) throw new PlatformError(`找不到助手会话 ${sessionId}`, "assistant.session_not_found", 404);
    return session;
  }
  private finish(s: AssistSession, reason: AssistSession["endReason"]) {
    const met = reason === "criteria-met";
    s.running = false;
    s.status = "ended";
    s.endReason = reason;
    s.phase = "done";
    s.tuningMeetsCriteria = met;
    s.tuning = { total: 11, truthOk: 6, truthNg: 5, misses: 0, falseAlarms: met ? 0 : 3, errors: 0, meanMs: 1, maxMs: 2, meetsCriteria: met, wrongCaseIds: [] };
    s.blind = { total: 5, truthOk: 2, truthNg: 3, misses: 0, falseAlarms: 0, errors: 0, meanMs: 1, maxMs: 2, meetsCriteria: true, wrongCaseIds: [] };
  }
  async listWorkflows() {
    return this.workflows;
  }
  async importWorkflow(jsonText: string) {
    let parsed: { id?: string; name?: string };
    try {
      parsed = JSON.parse(jsonText);
    } catch {
      throw new PlatformError("工作流文件格式不对", "workflow.bad_file", 422);
    }
    const workflow: Workflow = { id: parsed.id ?? "", version: 1, name: parsed.name ?? "", description: "", nodes: [], tunables: [], templateSlots: [] };
    this.workflows = [...this.workflows.filter((w) => w.id !== workflow.id), workflow];
    return workflow;
  }
  async listAdvisors() {
    return this.advisors;
  }
  async listAssistSessions() {
    return [...this.assistSessions].reverse().map((s) => this.copySession(s));
  }
  async startAssistSession(brief: NewAssistSession) {
    const workflow = this.workflows.find((w) => w.id === brief.workflowId);
    if (!workflow) throw new PlatformError(`找不到工作流 ${brief.workflowId}`, "assistant.workflow_not_found", 404);
    if (this.assistSessions.some((s) => s.running)) throw new PlatformError("已经有一个助手会话在运行。等它结束，或者先取消它", "assistant.busy", 422);
    if (brief.maxRounds < 1) throw new PlatformError("预算必须大于 0", "assistant.bad_budget", 422);
    this.assistBriefs.push({ ...brief });
    const candidate = await this.createRecipe(`助手候选 - ${workflow.name}`);
    const session: AssistSession = {
      sessionId: `as-${this.assistSessions.length + 1}`, goal: brief.goal, workflowId: workflow.id, workflowName: workflow.name, advisor: brief.advisorId,
      status: "in-progress", running: true, endReason: "none", rounds: 0, tuningMeetsCriteria: false, startedAtMs: 1000 + this.assistSessions.length,
      cancelRequested: false, failure: "", candidateRecipeId: candidate.id, goldenSetId: brief.goldenSetId, dataSharing: brief.dataSharing, phase: "tuning",
      maxRounds: brief.maxRounds, maxSeconds: brief.maxSeconds, maxHardeningRounds: brief.hardeningRounds, hardeningRounds: 0, seconds: 0, kept: 0, rolledBack: 0, rejected: 0,
      tunables: JSON.parse(JSON.stringify(workflow.tunables)), roundList: [],
      baseline: { total: 11, truthOk: 6, truthNg: 5, misses: 0, falseAlarms: 6, errors: 0, meanMs: 1, maxMs: 2, meetsCriteria: false, wrongCaseIds: [] },
      tuning: null, blind: null, overfitSuspected: false, robustness: [], robustnessWhenFirstMet: [], valuesWhenFirstMet: {}, notes: [],
    };
    this.assistSessions.push(session);
    return this.copySession(session);
  }
  private copySession(s: AssistSession): AssistSession {
    return JSON.parse(JSON.stringify(s));
  }
  async getAssistSession(sessionId: string) {
    this.assistPolls++;
    const s = this.needSession(sessionId);
    if (s.running) {
      if (s.cancelRequested) {
        this.finish(s, "cancelled");
      } else {
        const last = s.roundList.length + 1 >= this.assistRoundsToFinish;
        const from = s.tunables[0].best, to = from + 30;
        const round: AssistRound = { index: s.roundList.length + 1, hardening: false, seconds: 0.1, changes: [{ name: s.tunables[0].name, from, to }],
          rationale: "<b>再高一点</b>", outcome: "applied", rejectReason: "", decision: "kept",
          evaluation: { total: 11, truthOk: 6, truthNg: 5, misses: 0, falseAlarms: last ? 0 : 2, errors: 0, meanMs: 1, maxMs: 2, meetsCriteria: last, wrongCaseIds: [] }, robustnessFailed: -1 };
        s.roundList.push(round);
        s.rounds = s.roundList.length;
        s.kept++;
        s.tunables[0].best = to;
        if (last) this.finish(s, "criteria-met");
      }
    }
    return this.copySession(s);
  }
  async cancelAssistSession(sessionId: string) {
    const s = this.needSession(sessionId);
    if (!s.running) throw new PlatformError("这个助手会话没有在运行", "assistant.not_running", 422);
    s.cancelRequested = true;
    return this.copySession(s);
  }
  async adoptAssistSession(sessionId: string) {
    const s = this.needSession(sessionId);
    if (s.status === "in-progress") throw new PlatformError("会话还在进行，不能采纳", "assistant.not_ended", 422);
    if (s.status !== "ended") throw new PlatformError("这次会话已经处理过了", "assistant.already_decided", 422);
    s.status = "adopted";
    return this.copySession(s);
  }
  async abandonAssistSession(sessionId: string) {
    const s = this.needSession(sessionId);
    if (s.running) throw new PlatformError("这个助手会话还在运行。先取消，等它停下来再放弃", "assistant.still_running", 422);
    if (s.status === "adopted" || s.status === "abandoned") throw new PlatformError("这次会话已经处理过了", "assistant.already_decided", 422);
    s.status = "abandoned";
    return this.copySession(s);
  }
  assistReportUrl(sessionId: string) {
    return `/api/assist/sessions/${sessionId}/report`;
  }

  imageUrl(imageId: string) {
    return `/api/images/${imageId}`;
  }
  outputUrl(relativeUrl: string) {
    return relativeUrl;
  }
}
