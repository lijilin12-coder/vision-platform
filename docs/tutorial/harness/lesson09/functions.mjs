// 第 9 课示例：函数、闭包、出错。
//
// 运行：node functions.mjs

import assert from "node:assert/strict";

// ---- 三种写法，是同一种东西 ----

function describe(name, rounds = 1, unit = "轮") {
  return `${name}：${rounds} ${unit}`;
}

const describeArrow = (name, rounds = 1) => `${name}：${rounds} 轮`; // 箭头函数：只有一个表达式时可以省掉 return

const describeLong = (name) => {
  const text = `${name}：1 轮`; // 箭头函数的函数体多于一个表达式时，要写花括号和 return
  return text;
};

function calling() {
  assert.equal(describe("助手"), "助手：1 轮");
  assert.equal(describe("助手", 3), "助手：3 轮");
  assert.equal(describeArrow("助手", 2), "助手：2 轮");
  assert.equal(describeLong("助手"), "助手：1 轮");

  // 没有“按名字给参数”。想要那个效果，惯用的办法是传一个对象，在参数表里解构
  function run({ args, timeout = 10, cwd = "." }) {
    return `${args.join(" ")}（最多 ${timeout} 秒，在 ${cwd}）`;
  }
  assert.equal(run({ args: ["ctest"], cwd: "build" }), "ctest（最多 10 秒，在 build）");

  // 参数给少了、给多了都**不报错**：少的是 undefined，多的被丢掉
  assert.equal(describe(), "undefined：1 轮");
  assert.equal(describe("助手", 3, "次", "多余的"), "助手：3 次");
}

// ---- 函数是值；闭包 ----

function functionsAreValues() {
  // 和 Python 一样：函数可以放进对象、当参数传
  const tools = {
    read_file: ({ path }) => `（假装读了 ${path}）`,
    word_count: ({ text }) => String(text.split(" ").length),
  };
  const request = { tool: "word_count", arguments: { text: "a b c" } };
  const result = tools[request.tool](request.arguments);
  assert.equal(result, "3");

  // 闭包：函数记得它被创建时周围的变量。第 7 课的“登记之后返回一个撤销函数”在 JS 里到处都是
  function makeCounter() {
    let count = 0; // 外面的人碰不到 count，只能通过返回的函数
    return () => {
      count += 1;
      return count;
    };
  }
  const next = makeCounter();
  const other = makeCounter();
  assert.equal(next(), 1);
  assert.equal(next(), 2);
  assert.equal(other(), 1); // 每次调用 makeCounter 都有一个新的 count

  // 登记，返回撤销函数
  const listeners = [];
  function on(listener) {
    listeners.push(listener);
    return () => listeners.splice(listeners.indexOf(listener), 1); // 撤销
  }
  const dispose = on(() => "听到了");
  assert.equal(listeners.length, 1);
  dispose();
  assert.equal(listeners.length, 0);
}

// ---- 出错 ----

function parsePort(text) {
  const port = Number(text);
  // Number("八零八零") 不抛异常，得到 NaN。所以要自己查：JS 的很多操作失败时不报错，只给一个奇怪的值
  if (!Number.isInteger(port) || port <= 0 || port >= 65536) {
    throw new Error(`端口号不对：${text}`); // throw 相当于 raise
  }
  return port;
}

function safeParsePort(text) {
  try {
    return { ok: true, port: parsePort(text) };
  } catch (error) {
    // catch 接住**所有**异常，不能像 Python 那样只接某一种。要分种类得自己用 instanceof 查
    return { ok: false, message: error.message };
  }
}

function errors() {
  assert.equal(parsePort("8080"), 8080);
  assert.deepEqual(safeParsePort("8080"), { ok: true, port: 8080 });
  assert.deepEqual(safeParsePort("99999"), { ok: false, message: "端口号不对：99999" });
  assert.deepEqual(safeParsePort("八零八零"), { ok: false, message: "端口号不对：八零八零" });

  // 自己的错误种类：继承 Error
  class ToolError extends Error {}
  try {
    throw new ToolError("没有这个文件");
  } catch (error) {
    assert.ok(error instanceof ToolError);
    assert.ok(error instanceof Error);
    assert.equal(error.message, "没有这个文件");
  }
}

calling();
functionsAreValues();
errors();
console.log("functions.mjs：全部检查通过");
