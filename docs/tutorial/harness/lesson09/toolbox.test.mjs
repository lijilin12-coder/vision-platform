// 第 9 课的测试。运行（在这个文件夹里）：node --test
//
// 用的是 Node.js 自带的测试工具：test("名字", 函数)。和 unittest / GoogleTest 是一回事。
// 这些测试是从 ../lesson03/test_lesson03.py 的 ToolBoxTest 翻译过来的。

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { MAX_RESULT_CHARS, ToolBox, ToolError, checkArguments, truncate } from "./toolbox.mjs";

const repeatTool = {
  name: "repeat",
  description: "把一段文字重复几遍",
  parameters: {
    type: "object",
    properties: { text: { type: "string" }, times: { type: "integer" } },
    required: ["text"],
  },
  run: ({ text, times = 2 }) => {
    if (times > 100) throw new ToolError("times 不能超过 100");
    return text.repeat(times);
  },
};

const brokenTool = {
  name: "broken",
  description: "一定会出错",
  parameters: { type: "object", properties: {} },
  run: () => {
    throw new RangeError("工具的代码写错了");
  },
};

const toolbox = new ToolBox([repeatTool, brokenTool]);
const call = (name, args) => ({ id: "c1", name, arguments: args });

test("按名字找到工具，把参数对象交给它", () => {
  assert.equal(toolbox.execute(call("repeat", { text: "啊", times: 3 })), "啊啊啊");
  assert.equal(toolbox.execute(call("repeat", { text: "啊" })), "啊啊"); // 可选参数
});

test("不存在的工具", () => {
  assert.equal(toolbox.execute(call("delete_everything", {})), "错误：没有叫 delete_everything 的工具。可以用的工具：repeat、broken");
});

test("参数不对的请求到不了工具的函数", () => {
  const cases = {
    "缺少参数 text": {},
    "不认识的参数 path。这个工具的参数：text、times": { text: "a", path: "/etc/passwd" },
    '参数 times 应该是 integer，收到的是 "3"': { text: "a", times: "3" },
    "参数 times 应该是 integer，收到的是 true": { text: "a", times: true },
    "参数 times 应该是 integer，收到的是 1.5": { text: "a", times: 1.5 },
    '参数 text 应该是 string，收到的是 ["a"]': { text: ["a"] },
  };
  for (const [expected, args] of Object.entries(cases)) {
    assert.equal(toolbox.execute(call("repeat", args)), `错误：${expected}`);
  }
});

test("JS 特有的两个漏洞都堵上了", () => {
  // 一、对象上天生带着 toString、constructor 这些名字，不能被当成“认识的参数”
  assert.equal(checkArguments(repeatTool.parameters, { text: "a", toString: "x" }), "不认识的参数 toString。这个工具的参数：text、times");
  assert.equal(checkArguments(repeatTool.parameters, { text: "a", constructor: 1 }), "不认识的参数 constructor。这个工具的参数：text、times");
  // 二、参数根本不是对象
  for (const bad of [null, "text", ["a"], 3]) {
    assert.equal(toolbox.execute(call("repeat", bad)), "错误：参数应该是一个对象");
  }
  // NaN 的类型是 number，但不能当数用
  assert.notEqual(checkArguments({ properties: { x: { type: "number" } } }, { x: NaN }), "");
});

test("工具自己说做不了：变成文字", () => {
  assert.equal(toolbox.execute(call("repeat", { text: "a", times: 1000 })), "错误：times 不能超过 100");
});

test("工具的代码有毛病：也变成文字", () => {
  const result = toolbox.execute(call("broken", {}));
  assert.ok(result.startsWith("错误：工具 broken 运行时出错："), result);
  assert.ok(result.includes("RangeError"), result);
});

test("本身就有毛病的请求不执行", () => {
  assert.equal(toolbox.execute({ id: "c1", name: "repeat", arguments: {}, problem: "参数不是合法的 JSON：{text:" }), "错误：参数不是合法的 JSON：{text:");
});

test("太长的结果截断，并且说明", () => {
  const result = toolbox.execute(call("repeat", { text: "长".repeat(100), times: 50 }));
  assert.ok(result.startsWith("长".repeat(MAX_RESULT_CHARS)));
  assert.ok(result.endsWith("…（后面还有 3000 个字符，没有显示）"));
  assert.equal(truncate("短"), "短");
});

test("给模型看的说明里没有函数", () => {
  assert.deepEqual(toolbox.specs()[0], { name: "repeat", description: "把一段文字重复几遍", parameters: repeatTool.parameters });
});

test("三个示例文件能从头跑到尾", () => {
  for (const name of ["values", "functions", "classes"]) {
    const file = fileURLToPath(new URL(`./${name}.mjs`, import.meta.url)); // 和这个测试文件在同一个文件夹里
    const output = execFileSync(process.execPath, [file], { encoding: "utf8" });
    assert.ok(output.includes(`${name}.mjs：全部检查通过`), output);
  }
});
