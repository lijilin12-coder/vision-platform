// 第 9 课示例：值、变量、对象和数组。
//
// 运行：node values.mjs
//
// 和第 1 课的 values.py 是同一个路数：每个函数演示一件事，用 assert 检查自己的结论。

import assert from "node:assert/strict";

function variables() {
  // 声明变量用 const 或 let。const：这个名字不能再指向别的东西；let：可以。
  // 默认用 const，需要改的时候才用 let。（还有一个老的 var，读旧代码会遇到，自己不要写）
  const name = "方案助手";
  let rounds = 3;
  rounds += 1;
  assert.equal(rounds, 4);
  assert.throws(() => {
    name = "别的"; // 运行到这一行才报错：TypeError: Assignment to constant variable.
  }, TypeError);

  // 和 Python 一样：变量是名字，不是盒子。const 管的是“名字”，不是“对象”
  const a = [1, 2, 3];
  const b = a; // 没有拷贝
  b.push(4); // 可以改：a 这个名字没有换对象，只是对象的内容变了
  assert.deepEqual(a, [1, 2, 3, 4]);
  const c = [...a]; // 想要拷贝，要明说。... 把数组“摊开”
  c.push(5);
  assert.equal(a.length, 4);
}

function numbers() {
  // 数只有一种：64 位浮点数（就是 C++ 的 double）。没有单独的整数类型
  assert.equal(typeof 1, "number");
  assert.equal(typeof 1.5, "number");
  assert.equal(7 / 2, 3.5); // 除法不会像 C++ 的 int 那样丢掉小数
  assert.equal(Math.floor(7 / 2), 3); // 要整数商得自己取整
  assert.notEqual(0.1 + 0.2, 0.3); // 浮点数的老毛病，和 C++ 的 double 一样
  // 整数只在 ±2^53 之内是准的。更大的要用另一种类型 BigInt（数字后面加 n）
  assert.equal(2 ** 53, 2 ** 53 + 1);
  assert.equal(2n ** 53n + 1n, 9007199254740993n);
  // 文字变数：Number()。变不了的时候不报错，得到一个特殊的值 NaN（“不是数”）
  assert.equal(Number("42"), 42);
  assert.ok(Number.isNaN(Number("四十二")));
}

function strings() {
  const name = "方案助手";
  const rounds = 3;
  // 模板字符串：用反引号 ` 括起来，${} 里写表达式。相当于 Python 的 f 字符串
  const line = `${name}跑了 ${rounds} 轮，平均每轮 ${(7.5 / rounds).toFixed(2)} 秒`;
  assert.equal(line, "方案助手跑了 3 轮，平均每轮 2.50 秒");

  assert.equal("你好".length, 2);
  assert.equal("  ctest -R foo \n".trim(), "ctest -R foo");
  assert.deepEqual("ctest -R foo".split(" "), ["ctest", "-R", "foo"]);
  assert.equal(["a", "b", "c"].join(", "), "a, b, c");
  assert.ok("全部测试通过".includes("测试"));
  assert.ok("error: x".startsWith("error"));
}

function equality() {
  // 永远用 === 和 !==。两个等号的 == 会先偷偷转换类型再比，结果很难记
  assert.ok(1 == "1"); // 两个等号：数和文字比，居然相等
  assert.ok(!(1 === "1")); // 三个等号：类型不同就不相等
  // 对象和数组用 === 比的是“是不是同一个对象”（相当于 Python 的 is）
  assert.ok(!([1, 2] === [1, 2]));
  // 没有内置的“比内容”。测试里用 assert.deepEqual；程序里要自己写或者转成 JSON 再比
  assert.equal(JSON.stringify([1, 2]), JSON.stringify([1, 2]));
}

function twoKindsOfNothing() {
  // “没有”有两个：undefined 和 null。
  //   undefined：没给过值。读一个不存在的属性、没有 return 的函数的返回值，都是它
  //   null：有人明确地放了一个“空”在这里
  const message = { role: "user", text: "你好" };
  assert.equal(message.round, undefined); // 属性不存在：**不报错**，得到 undefined
  let nothing;
  assert.equal(nothing, undefined);
  assert.equal(JSON.parse('{"content": null}').content, null);

  // 这是从 Python 过来最容易踩的坑：名字写错了不会报错，要到后面用的时候才出事
  assert.equal(message.txet, undefined);
  assert.throws(() => message.txet.length, TypeError); // Cannot read properties of undefined

  // 两个专门对付“可能没有”的写法
  assert.equal(message.usage?.tokens, undefined); // ?. ：前面是 undefined 或 null 就到此为止，不报错
  assert.equal(message.round ?? 1, 1); // ?? ：左边是 undefined 或 null 才用右边
  assert.equal(0 ?? 1, 0); // 0 不算“没有”

  // 放在 if 里算“假”的：false、0、""、null、undefined、NaN。
  // 注意和 Python 不同：空数组 [] 和空对象 {} 算“真”
  assert.ok(![] === false);
  assert.ok(!"" === true);
}

function objects() {
  // 对象：花括号里一组“名字: 值”。它既是 Python 的字典，又是 C++ 的 struct
  const message = { role: "user", text: "测试为什么失败？" };
  assert.equal(message.role, "user"); // 用点
  assert.equal(message["role"], "user"); // 也可以用方括号（名字是算出来的时候用这个）
  message.round = 1; // 属性不存在就是添加
  assert.ok("round" in message);
  assert.deepEqual(Object.keys(message), ["role", "text", "round"]);

  // 变量名和属性名相同时可以简写
  const role = "tool";
  const text = "周五之前交实验报告。";
  assert.deepEqual({ role, text }, { role: "tool", text: "周五之前交实验报告。" });

  // 解构：把对象里的几样东西一次取出来（相当于 Python 的 x, y = point，但按名字取）
  const { role: who, round = 0 } = message;
  assert.equal(who, "user");
  assert.equal(round, 1);

  // ... 也能摊开对象：在原来的基础上改几项，得到一个新对象。原来的不动
  const changed = { ...message, text: "换了一句", extra: true };
  assert.equal(message.text, "测试为什么失败？");
  assert.deepEqual(changed, { role: "user", text: "换了一句", round: 1, extra: true });

  // 对象和数组互相嵌套就是 JSON。JSON 这个词本来就是 “JavaScript Object Notation”
  const request = { tool: "run_command", arguments: { args: ["ctest", "-R", "foo"], timeout: 10 } };
  const copy = JSON.parse(JSON.stringify(request));
  assert.deepEqual(copy, request);
  assert.equal(copy.arguments.args[0], "ctest");
}

function arrays() {
  const steps = ["提议", "应用", "运行"];
  steps.push("评估"); // 相当于 Python 的 append
  assert.equal(steps.length, 4);
  assert.equal(steps[0], "提议");
  assert.equal(steps.at(-1), "评估"); // 负数下标要用 at
  assert.equal(steps[99], undefined); // 越界**不报错**，得到 undefined
  assert.deepEqual(steps.slice(1, 3), ["应用", "运行"]); // 切片

  // 遍历用 for...of（不是 for...in：那个遍历的是下标，而且是文字）
  const lengths = [];
  for (const step of steps) {
    lengths.push(step.length);
  }
  assert.deepEqual(lengths, [2, 2, 2, 2]);
  for (const [index, step] of steps.entries()) {
    assert.equal(steps[index], step);
  }

  // 没有列表推导式。用数组自带的方法，参数是一个函数
  assert.deepEqual(steps.map((step) => step.length), [2, 2, 2, 2]); // 逐个变换
  assert.deepEqual([5, 12, 7, 30].filter((n) => n > 6), [12, 7, 30]); // 留下满足条件的
  assert.equal([5, 12, 7].find((n) => n > 6), 12); // 第一个满足条件的；没有就是 undefined
  assert.ok([5, 12, 7].some((n) => n > 10)); // 有没有满足的
  assert.ok(![5, 12, 7].every((n) => n > 10)); // 是不是全都满足
  assert.equal([3, 1, 2].reduce((sum, n) => sum + n, 0), 6); // 累起来

  // 一个有名的坑：sort 默认把元素当成文字来比
  assert.deepEqual([10, 9, 1].sort(), [1, 10, 9]);
  assert.deepEqual([10, 9, 1].sort((a, b) => a - b), [1, 9, 10]); // 数要自己给比较函数
}

function mapsAndSets() {
  // 键不是文字、或者要频繁增删的时候，用 Map（相当于 Python 的 dict）和 Set
  const tools = new Map();
  tools.set("read_file", "读文件");
  assert.equal(tools.get("read_file"), "读文件");
  assert.equal(tools.get("没有"), undefined);
  assert.ok(tools.has("read_file"));
  assert.equal(tools.size, 1);
  const seen = new Set(["a", "b", "a"]);
  assert.equal(seen.size, 2);
}

variables();
numbers();
strings();
equality();
twoKindsOfNothing();
objects();
arrays();
mapsAndSets();
console.log("values.mjs：全部检查通过");
