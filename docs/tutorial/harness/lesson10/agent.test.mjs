// 第 10 课的测试。运行（在这个文件夹里）：node --test
//
// 测试函数本身也是 async 的：node:test 会等它返回的 Promise 兑现。

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { ScriptedModel, ToolBox, Waterfall, askFor, runTurn } from "./agent.mjs";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const user = (text = "开始") => [{ role: "user", text }];

/** 一个慢的工具：记下同一时刻最多有几份请求在做。 */
function slowEcho(state, ms = 15) {
  return {
    name: "echo",
    async run({ text }, signal) {
      state.running += 1;
      state.most = Math.max(state.most, state.running);
      state.started.push(text);
      await sleep(text === "慢" ? ms * 4 : ms);
      state.running -= 1;
      state.finished.push(text);
      if (signal?.aborted) return `${text}（做完才发现已经取消）`;
      return text;
    },
  };
}

const newState = () => ({ running: 0, most: 0, started: [], finished: [] });

test("一个回合：请求工具，再回答", async () => {
  const state = newState();
  const model = new ScriptedModel([askFor(["c1", "echo", { text: "a" }]), "完成"]);
  const messages = user();
  const result = await runTurn({ model, toolbox: new ToolBox([slowEcho(state)]), messages });
  assert.deepEqual(result, { outcome: "done", text: "完成", steps: 2 });
  assert.deepEqual(messages.map((message) => message.role), ["user", "assistant", "tool", "assistant"]);
  assert.equal(messages[2].text, "a");
  assert.equal(model.calls[1].length, 3); // 第二次调用时模型看到了请求和结果
});

test("忘了写 await，拿到的是欠条", async () => {
  const promise = runTurn({ model: new ScriptedModel(["你好"]), toolbox: new ToolBox([]), messages: user() });
  assert.ok(promise instanceof Promise);
  assert.equal(promise.outcome, undefined); // 欠条上没有 outcome：不报错，只是 undefined
  assert.equal((await promise).outcome, "done");
});

test("一步里的几份请求是同时做的，结果的顺序仍然和请求一致", async () => {
  const state = newState();
  const three = askFor(["c1", "echo", { text: "慢" }], ["c2", "echo", { text: "快一" }], ["c3", "echo", { text: "快二" }]);
  const messages = user();
  await runTurn({ model: new ScriptedModel([three, "完成"]), toolbox: new ToolBox([slowEcho(state)]), messages });
  assert.equal(state.most, 3); // 三份同时在做
  assert.deepEqual(state.started, ["慢", "快一", "快二"]);
  assert.equal(state.finished.at(-1), "慢"); // 慢的最后做完……
  const results = messages.filter((message) => message.role === "tool");
  assert.deepEqual(results.map((message) => [message.toolCallId, message.text]), [["c1", "慢"], ["c2", "快一"], ["c3", "快二"]]); // ……但它的结果仍然排在第一
});

test("一个一个 await 的话，同一时刻只有一份在做", async () => {
  const state = newState();
  const toolbox = new ToolBox([slowEcho(state)]);
  for (const text of ["a", "b", "c"]) {
    await toolbox.execute({ id: text, name: "echo", arguments: { text } });
  }
  assert.equal(state.most, 1);
});

test("一份请求失败，不连累别的", async () => {
  const failing = {
    name: "fail",
    async run() {
      await sleep(5);
      throw new Error("做不了");
    },
  };
  const messages = user();
  const two = askFor(["c1", "fail", {}], ["c2", "echo", { text: "好的" }], ["c3", "不存在", {}]);
  await runTurn({ model: new ScriptedModel([two, "完成"]), toolbox: new ToolBox([failing, slowEcho(newState())]), messages });
  assert.deepEqual(messages.filter((message) => message.role === "tool").map((message) => message.text), ["错误：做不了", "好的", "错误：没有叫 不存在 的工具"]);
});

test("步数用完", async () => {
  const lines = Array.from({ length: 9 }, (_, n) => askFor([`c${n}`, "echo", { text: String(n) }]));
  const result = await runTurn({ model: new ScriptedModel(lines), toolbox: new ToolBox([slowEcho(newState(), 1)]), messages: user(), maxSteps: 3 });
  assert.equal(result.outcome, "max_steps");
  assert.equal(result.steps, 3);
});

test("调用模型出错", async () => {
  const result = await runTurn({ model: new ScriptedModel([]), toolbox: new ToolBox([]), messages: user() });
  assert.equal(result.outcome, "model_error");
  assert.match(result.text, /台词用完了/);
});

test("取消：按下开关之后，循环在下一个检查点停下", async () => {
  const state = newState();
  const lines = Array.from({ length: 50 }, (_, n) => askFor([`c${n}`, "echo", { text: String(n) }]));
  const controller = new AbortController();
  const messages = user();
  const turn = runTurn({ model: new ScriptedModel(lines), toolbox: new ToolBox([slowEcho(state, 10)]), messages, signal: controller.signal });

  await sleep(35); // 让它先做几步
  controller.abort();
  const result = await turn;

  assert.equal(result.outcome, "cancelled");
  assert.ok(result.steps >= 1 && result.steps < 50, `做了 ${result.steps} 步`);
  // 消息列表仍然合法：每一份请求都有结果
  const requests = messages.filter((message) => message.role === "assistant").length;
  const results = messages.filter((message) => message.role === "tool").length;
  assert.equal(requests, results);
});

test("两个回合交替着往前走：谁也不用等谁做完", async () => {
  const order = [];
  const noting = (name) => ({
    name: "echo",
    async run({ text }) {
      order.push(`${name} 开始 ${text}`);
      await sleep(10);
      order.push(`${name} 结束 ${text}`);
      return text;
    },
  });
  const script = () => new ScriptedModel([askFor(["c1", "echo", { text: "1" }]), "完成"]);
  const first = runTurn({ model: script(), toolbox: new ToolBox([noting("甲")]), messages: user() });
  const second = runTurn({ model: script(), toolbox: new ToolBox([noting("乙")]), messages: user() });
  await Promise.all([first, second]);
  assert.deepEqual(order, ["甲 开始 1", "乙 开始 1", "甲 结束 1", "乙 结束 1"]); // 不是“甲做完了乙才开始”
});

test("经手：先登记的在外层；await next 之前和之后都可以做事", async () => {
  const waterfall = new Waterfall();
  const trace = [];
  waterfall.wrap(async (value, next) => {
    trace.push("进 外");
    const result = await next(value + "a");
    trace.push("出 外");
    return `A(${result})`;
  });
  waterfall.wrap(async (value, next) => {
    trace.push("进 内");
    await sleep(5);
    const result = await next(value + "b");
    trace.push("出 内");
    return `B(${result})`;
  });
  assert.equal(await waterfall.run("", async (value) => value), "A(B(ab))");
  assert.deepEqual(trace, ["进 外", "进 内", "出 内", "出 外"]);
});

test("经手：不调用 next，里面的就不会发生；撤销之后不再经手", async () => {
  const waterfall = new Waterfall();
  let reached = false;
  const dispose = waterfall.wrap(async () => "不许");
  const final = async (value) => {
    reached = true;
    return value;
  };
  assert.equal(await waterfall.run("x", final), "不许");
  assert.equal(reached, false);
  dispose();
  assert.equal(await waterfall.run("x", final), "x");
});

test("经手：忘了 await next，后处理就跑在了里面那层做完之前", async () => {
  const waterfall = new Waterfall();
  const trace = [];
  waterfall.wrap(async (value, next) => {
    const promise = next(value); // 忘了 await
    trace.push("外层以为里面做完了");
    return promise;
  });
  await waterfall.run("x", async (value) => {
    await sleep(5);
    trace.push("里面真的做完了");
    return value;
  });
  assert.deepEqual(trace, ["外层以为里面做完了", "里面真的做完了"]);
});

test("两个示例文件能从头跑到尾", () => {
  for (const name of ["eventloop", "promises"]) {
    const file = fileURLToPath(new URL(`./${name}.mjs`, import.meta.url));
    const output = execFileSync(process.execPath, [file], { encoding: "utf8" });
    assert.ok(output.includes(`${name}.mjs：全部检查通过`), output);
  }
});
