import { describe, expect, it } from "vitest";
import { changeText, conclusionLine, createAssistant, interrupted, overfitWarning, probeText, progressLine, roundResultText, sessionLabel, sharingNote } from "./assistant";
import { createEditor } from "./editor";
import { FakePlatformClient } from "./platform/FakePlatformClient";
import type { AssistRound, AssistSession } from "./platform/types";

async function setup(withGoldenSet = true) {
  const client = new FakePlatformClient();
  if (withGoldenSet) await client.createGoldenSet({ name: "亮斑基准", okDirectory: "/g/ok", ngDirectory: "/g/ng", maxMisses: 0, maxFalseAlarmRate: 0, maxErrors: 0 });
  const assistant = createAssistant(client);
  await assistant.refresh();
  return { client, assistant };
}

// 一直问到会话不在运行
async function pollUntilStopped(assistant: Awaited<ReturnType<typeof setup>>["assistant"]) {
  for (let i = 0; i < 20 && assistant.state.current?.running; i++) await assistant.poll();
}

describe("方案助手页面", () => {
  it("打开时：任务书里默认选好第一个能用的基准图集、工作流、顾问", async () => {
    const { assistant } = await setup();
    const f = assistant.state.form;
    expect(f.goldenSetId).toBe("gs-1");
    expect(f.workflowId).toBe("bright-spot");
    expect(f.advisorId).toBe("search");
    expect(f.dataSharing).toBe("no-images");
    expect(assistant.cannotStart()).toBeNull();
  });

  it("需要匹配模板的工作流不会被选中", async () => {
    const { client, assistant } = await setup();
    client.workflows = client.workflows.filter((w) => w.id === "locate-width");
    await assistant.refresh();
    expect(assistant.state.form.workflowId).toBe("");
    expect(assistant.cannotStart()).toBe("选一个工作流");
  });

  it("没有基准图集时不能开始，并且说明原因", async () => {
    const { assistant } = await setup(false);
    expect(assistant.cannotStart()).toContain("还没有基准图集");
    expect(await assistant.start()).toBe(false);
    expect(assistant.state.current).toBeNull();
  });

  it("开始 → 一轮一轮地看到进度 → 结束后不再问", async () => {
    const { client, assistant } = await setup();
    assistant.state.form.goal = "  检出亮斑  ";
    expect(await assistant.start()).toBe(true);
    const session = () => assistant.state.current!;
    expect(session().running).toBe(true);
    expect(client.assistBriefs[0].goal).toBe("检出亮斑");
    expect(assistant.state.sessions.map(sessionLabel)).toEqual(["进行中"]);
    expect(assistant.cannotStart()).toContain("已经有一个会话在运行");

    await assistant.poll();
    expect(session().roundList.length).toBe(1);
    expect(progressLine(session())).toBe("调参阶段，第 1 轮 / 最多 30 轮");
    await assistant.poll();
    await assistant.poll();
    expect(session().running).toBe(false);
    expect(session().endReason).toBe("criteria-met");
    expect(assistant.state.sessions.map(sessionLabel)).toEqual(["达标"]);
    expect(conclusionLine(session())).toContain("调参集上达标");

    // 结束之后：定时器还在响，但不再去问后端
    const asked = client.assistPolls;
    await assistant.poll();
    await assistant.poll();
    expect(client.assistPolls).toBe(asked);
    expect(assistant.cannotStart()).toBeNull();
  });

  it("后端拒绝任务书时显示它给的原因，页面停在表单上", async () => {
    const { assistant } = await setup();
    assistant.state.form.maxRounds = 0;
    expect(await assistant.start()).toBe(false);
    expect(assistant.state.error).toBe("预算必须大于 0");
    expect(assistant.state.current).toBeNull();
    expect(assistant.state.starting).toBe(false);
  });

  it("数据外发：只有会外发的顾问才带着选的策略；别的一律是“不发图像”", async () => {
    const { client, assistant } = await setup();
    assistant.state.form.dataSharing = "thumbnails";
    await assistant.start(); // 顾问是 search：不外发
    expect(client.assistBriefs[0].dataSharing).toBe("no-images");
    await pollUntilStopped(assistant);

    assistant.newBrief();
    assistant.state.form.advisorId = "llm.demo";
    assistant.state.form.dataSharing = "thumbnails";
    await assistant.start();
    expect(client.assistBriefs[1].dataSharing).toBe("thumbnails");
  });

  it("不能用的顾问不会被默认选中", async () => {
    const { client, assistant } = await setup();
    client.advisors = client.advisors.filter((a) => a.id === "llm.nokey");
    await assistant.refresh();
    expect(assistant.state.form.advisorId).toBe("");
    expect(assistant.cannotStart()).toBe("没有能用的顾问");
  });

  it("取消：先显示“已经请它停下”，下一次问的时候已经结束，仍然有评估", async () => {
    const { assistant } = await setup();
    await assistant.start();
    await assistant.poll();
    expect(await assistant.cancel()).toBe(true);
    expect(assistant.state.current!.cancelRequested).toBe(true);
    expect(progressLine(assistant.state.current!)).toContain("已经请它停下");
    await assistant.poll();
    expect(assistant.state.current!.running).toBe(false);
    expect(assistant.state.current!.endReason).toBe("cancelled");
    expect(assistant.state.current!.tuning).not.toBeNull();
    expect(sessionLabel(assistant.state.current!)).toBe("没达标");
    expect(await assistant.cancel()).toBe(false); // 已经停了
    expect(assistant.state.error).toBe("这个助手会话没有在运行");
  });

  it("采纳之前候选方案不在编辑器的方案列表里；采纳之后才在", async () => {
    const { client, assistant } = await setup();
    const editor = createEditor(client, { autoRunDelayMs: 0 });
    await assistant.start();
    await pollUntilStopped(assistant);
    await editor.init();
    expect(editor.state.recipes).toEqual([]);

    // 从助手页面打开候选方案来看：能打开，并且知道它是没采纳的候选方案
    await editor.openRecipe(assistant.state.current!.candidateRecipeId);
    expect(editor.state.recipe?.name).toBe("助手候选 - 亮斑检测");
    expect(editor.state.candidateOf).toBe(assistant.state.current!.sessionId);

    expect(await assistant.adopt()).toBe(true);
    expect(assistant.state.notice).toContain("已采纳");
    expect(sessionLabel(assistant.state.current!)).toBe("已采纳");
    await editor.refreshRecipes();
    expect(editor.state.recipes.map((r) => r.name)).toEqual(["助手候选 - 亮斑检测"]);
    expect(editor.state.candidateOf).toBeNull();

    expect(await assistant.adopt()).toBe(false); // 已经处理过了
    expect(assistant.state.error).toBe("这次会话已经处理过了");
  });

  it("还在运行时放弃被后端拒绝；停下来之后可以放弃", async () => {
    const { assistant } = await setup();
    await assistant.start();
    expect(await assistant.abandon()).toBe(false);
    expect(assistant.state.error).toContain("还在运行");
    await pollUntilStopped(assistant);
    expect(await assistant.abandon()).toBe(true);
    expect(sessionLabel(assistant.state.current!)).toBe("已放弃");
  });

  it("从列表里点开以前的会话；点“新的任务书”回到表单", async () => {
    const { assistant } = await setup();
    await assistant.start();
    await pollUntilStopped(assistant);
    assistant.newBrief();
    expect(assistant.state.current).toBeNull();
    expect(await assistant.select("as-1")).toBe(true);
    expect(assistant.state.current!.roundList.length).toBe(3);
    expect(await assistant.select("没有这个")).toBe(false);
    expect(assistant.state.error).toContain("找不到助手会话");
  });

  it("导入工作流：导入后选中它；格式不对时显示后端给的原因", async () => {
    const { assistant } = await setup();
    expect(await assistant.importWorkflow("这不是 JSON")).toBe(false);
    expect(assistant.state.error).toBe("工作流文件格式不对");
    expect(await assistant.importWorkflow(JSON.stringify({ id: "width", name: "宽度测量" }))).toBe(true);
    expect(assistant.state.form.workflowId).toBe("width");
    expect(assistant.state.notice).toContain("宽度测量");
  });
});

describe("给人看的文字", () => {
  const round = (over: Partial<AssistRound>): AssistRound => ({ index: 1, hardening: false, seconds: 1, changes: [], rationale: "", outcome: "applied", rejectReason: "",
    decision: "none", evaluation: null, robustnessFailed: -1, ...over });
  const evaluation = (meetsCriteria: boolean) => ({ total: 10, truthOk: 5, truthNg: 5, misses: 0, falseAlarms: meetsCriteria ? 0 : 2, errors: 0, meanMs: 1, maxMs: 1, meetsCriteria, wrongCaseIds: [] });

  it("一轮的结果", () => {
    expect(roundResultText(round({ decision: "kept", evaluation: evaluation(true) }))).toBe("保留（达标）");
    expect(roundResultText(round({ decision: "kept", evaluation: evaluation(false) }))).toBe("保留（变好了）");
    expect(roundResultText(round({ decision: "rolled-back", evaluation: evaluation(false) }))).toBe("回退（没有变好）");
    expect(roundResultText(round({ outcome: "rejected", rejectReason: "超出范围 1～2000" }))).toBe("被拒绝：超出范围 1～2000");
    expect(roundResultText(round({ outcome: "finished" }))).toBe("顾问建议结束");
    expect(roundResultText(round({ outcome: "pending" }))).toBe("正在进行");
  });

  it("改了什么、做了什么扰动", () => {
    expect(changeText({ name: "bin.value", from: 180, to: 200 })).toBe("bin.value：180 → 200");
    expect(changeText({ name: "k", from: 0.333333, to: 12.5 })).toBe("k：0.33 → 12.5");
    expect(probeText({ kind: "brightness", level: 0.8, total: 8, misses: 0, falseAlarms: 0, errors: 0, meetsCriteria: true })).toBe("变暗（亮度 × 0.8）");
    expect(probeText({ kind: "brightness", level: 1.2, total: 8, misses: 0, falseAlarms: 0, errors: 0, meetsCriteria: true })).toBe("变亮（亮度 × 1.2）");
    expect(probeText({ kind: "noise", level: 8, total: 8, misses: 0, falseAlarms: 0, errors: 0, meetsCriteria: true })).toBe("加噪声（标准差 8）");
  });

  it("调参集达标而盲测集没达标时提醒", async () => {
    const { assistant } = await setup();
    await assistant.start();
    await pollUntilStopped(assistant);
    const s: AssistSession = { ...assistant.state.current! };
    expect(overfitWarning(s)).toBeNull();
    expect(overfitWarning({ ...s, blind: { ...s.blind!, misses: 2, meetsCriteria: false } })).toContain("适应了调参用的那些图像");
    expect(overfitWarning({ ...s, blind: null })).toBeNull();
  });

  it("中断的会话：记录里是进行中，但没有在运行", async () => {
    const { assistant } = await setup();
    await assistant.start();
    const s: AssistSession = { ...assistant.state.current!, running: false };
    expect(interrupted(s)).toBe(true);
    expect(sessionLabel(s)).toBe("已中断");
    expect(progressLine(s)).toContain("只能放弃");
  });

  it("数据外发的说明：发什么、发到哪", () => {
    const search = { id: "search", name: "", external: false, endpoint: "", available: true, unavailableReason: "" };
    const llm = { id: "llm", name: "", external: true, endpoint: "llm.example.com", available: true, unavailableReason: "" };
    expect(sharingNote(search, "originals")).toBeNull();
    expect(sharingNote(llm, "no-images")).toContain("不含图像");
    expect(sharingNote(llm, "no-images")).toContain("llm.example.com");
    expect(sharingNote(llm, "thumbnails")).toContain("缩略图");
    expect(sharingNote(llm, "originals")).toContain("原图");
  });
});
