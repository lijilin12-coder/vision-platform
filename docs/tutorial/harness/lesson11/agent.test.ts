// 第 11 课的测试。运行（在这个文件夹里）：node --test
//
// 测试文件本身也是 TypeScript。Node.js 运行它时把类型擦掉。

import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { ScriptedModel, ToolBox, askFor, runTurn } from "./agent.ts";
import { Events } from "./events.ts";
import type { Message, Tool, TurnResult } from "./types.ts";

const here = (name: string): string => fileURLToPath(new URL(name, import.meta.url));
const user = (text = "开始"): Message[] => [{ role: "user", text }];
const echo: Tool = { name: "echo", run: (args) => String(args.text) };

test("带类型的循环和第 10 课的行为一样", async () => {
  const model = new ScriptedModel([askFor(["c1", "echo", { text: "a" }], ["c2", "不存在", {}]), "完成"]);
  const messages = user();
  const result = await runTurn({ model, toolbox: new ToolBox([echo]), messages });
  assert.deepEqual(result, { outcome: "done", text: "完成", steps: 2 });
  assert.deepEqual(
    messages.slice(1),
    [
      { role: "assistant", text: "", toolCalls: [{ id: "c1", name: "echo", arguments: { text: "a" } }, { id: "c2", name: "不存在", arguments: {} }] },
      { role: "tool", text: "a", toolCallId: "c1" },
      { role: "tool", text: "错误：没有叫 不存在 的工具", toolCallId: "c2" },
      { role: "assistant", text: "完成", toolCalls: [] },
    ],
  );
});

test("三种被拦下来的结束原因", async () => {
  const many = () => new ScriptedModel(Array.from({ length: 9 }, (_, n) => askFor([`c${n}`, "echo", { text: String(n) }])));
  const toolbox = new ToolBox([echo]);
  assert.equal((await runTurn({ model: many(), toolbox, messages: user(), maxSteps: 3 })).outcome, "max_steps");
  assert.equal((await runTurn({ model: new ScriptedModel([]), toolbox, messages: user() })).outcome, "model_error");
  const controller = new AbortController();
  controller.abort();
  assert.equal((await runTurn({ model: many(), toolbox, messages: user(), signal: controller.signal })).outcome, "cancelled");
});

test("工具抛出的不是 Error，也能变成文字", async () => {
  const odd: Tool = {
    name: "odd",
    run: () => {
      throw "一段文字"; // JavaScript 里什么都可以 throw
    },
  };
  assert.equal(await new ToolBox([odd]).execute({ id: "c1", name: "odd", arguments: {} }), "错误：一段文字");
});

test("带类型的事件：登记、宣布、撤销", () => {
  const events = new Events();
  const seen: string[] = [];
  const dispose = events.on("step/done", (step, newMessages) => seen.push(`第 ${step} 步，新增 ${newMessages} 条`));
  events.on("turn/done", (result: TurnResult) => seen.push(`结束：${result.outcome}`));
  events.emit("step/done", 1, 2);
  dispose();
  events.emit("step/done", 2, 1);
  events.emit("turn/done", { outcome: "done", text: "", steps: 2 });
  events.emit("turn/start", "没有人听也不出错");
  assert.deepEqual(seen, ["第 1 步，新增 2 条", "结束：done"]);
});

test("示例文件能从头跑到尾", () => {
  const output = execFileSync(process.execPath, [here("./basics.ts")], { encoding: "utf8" });
  assert.ok(output.includes("basics.ts：全部检查通过"), output);
});

test("类型在运行时不存在：故意写错的例子，Node.js 照样能加载", async () => {
  // errors/ 里的文件每个都有类型错误。Node.js 只擦掉类型、不检查，所以 import 它们不会报错
  const wrong = await import("./errors/4-wrong-word.ts");
  assert.equal(wrong.gaveUp(3).outcome, "max-steps"); // 一个不在表里的词，就这样进了程序
});

// ---- 下面两个测试需要 TypeScript 的编译器 ----
// 它不是 Node.js 自带的。这里借用项目界面装好的那一个（在 web/ 里运行过 npm install 之后才有）。
const tsc = here("../../../../web/node_modules/typescript/bin/tsc");
const skip = existsSync(tsc) ? false : "没有找到 TypeScript 的编译器：先在仓库的 web/ 里运行 npm install";

function typeCheck(project: string): { status: number | null; errors: string[] } {
  const finished = spawnSync(process.execPath, [tsc, "-p", here(project), "--pretty", "false"], { encoding: "utf8" });
  // 每个错误的第一行形如：errors/1-misspelled.ts(5,20): error TS2551: ……（接着缩进的几行是补充说明）
  const errors = finished.stdout.split(/\r?\n/).filter((line) => /\(\d+,\d+\): error TS\d+/.test(line));
  return { status: finished.status, errors };
}

test("三个正文文件通过类型检查", { skip }, () => {
  const { status, errors } = typeCheck("./tsconfig.json");
  assert.deepEqual(errors, []);
  assert.equal(status, 0);
});

test("故意写错的例子，每一个都被编译器查出来，位置和正文里写的一致", { skip }, () => {
  const { status, errors } = typeCheck("./errors/tsconfig.json");
  assert.notEqual(status, 0);
  const places = errors.map((line) => line.replace(/^.*errors[\\/]/, "").replace(/: error.*$/, ""));
  assert.deepEqual(places, [
    "1-misspelled.ts(5,20)",
    "2-maybe-missing.ts(6,10)",
    "3-forgot-await.ts(6,16)",
    "4-wrong-word.ts(5,12)",
    "5-not-exhaustive.ts(15,13)",
    "6-wrong-event.ts(5,11)",
    "6-wrong-event.ts(5,25)",
    "6-wrong-event.ts(6,24)",
    "6-wrong-event.ts(7,8)",
  ]);
});
