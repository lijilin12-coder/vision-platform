// 第 11 课示例：类型是怎么写的、怎么读的。
//
// 运行：node basics.ts
// （Node.js 22.18 以后可以直接运行 .ts 文件：它把类型擦掉，剩下的当 JavaScript 运行。它**不检查**类型。）
// 检查类型：见正文第 2 节。

import type { Message, Outcome, Result, ToolCall } from "./types.ts";

function check(condition: boolean, what: string): void {
  if (!condition) throw new Error(`检查没有通过：${what}`);
}

// ---- 一：标注 ----

// 参数和返回值的类型写在名字后面、冒号之后。C++ 是写在前面
function describeRounds(name: string, rounds: number = 1): string {
  return `${name}：${rounds} 轮`;
}

// 局部变量一般不用写类型：编译器从右边的值看得出来（和 C++ 的 auto 一样）
const line = describeRounds("助手", 3); // line 是 string
check(line === "助手：3 轮", "标注");

// ---- 二：对象的形状 ----

interface Budget {
  maxRounds: number;
  maxSeconds?: number; // 带 ? ：可以没有。它的类型其实是 number | undefined
  readonly name: string; // readonly：建好之后不能改
}

const budget: Budget = { maxRounds: 20, name: "默认预算" };
// budget.maxSeconds 可能是 undefined，直接拿来算会编译不过；要先处理“没有”的情况
const seconds = budget.maxSeconds ?? 300;
check(seconds === 300, "可选的成员");

// 结构类型：只看形状，不看名字。这个对象没有声明“我是 Budget”，但它有 Budget 要的全部成员，就能当 Budget 用
const fromElsewhere = { maxRounds: 5, name: "别处来的", extra: true };
const accepted: Budget = fromElsewhere;
check(accepted.maxRounds === 5, "结构类型");

// ---- 三：几种之一 ----

// A | B 读作“A 或者 B”。拿到这样的值，要先分清是哪一种才能用——这叫“收窄”
function toText(value: string | number | null): string {
  if (value === null) return "（没有）"; // 这一行之后，value 不可能是 null 了
  if (typeof value === "number") return value.toFixed(1); // 这个分支里 value 是 number
  return value.trim(); // 剩下的只可能是 string
}
check(toText(null) === "（没有）" && toText(2) === "2.0" && toText(" 好 ") === "好", "收窄");

// 几个固定的词之一。第 4 课里结束原因是任意的字符串，写错一个字母不会有人发现；这里写错了编译不过
const outcome: Outcome = "done";
const explanations: Record<Outcome, string> = {
  done: "模型给出了不带请求的回答",
  max_steps: "步数用完了",
  model_error: "调用模型出错",
  cancelled: "用户取消了",
}; // Record<Outcome, string>：四个词每个都必须有一条。漏一个，编译不过
check(explanations[outcome] === "模型给出了不带请求的回答", "固定的几个词");

// ---- 四：靠一个成员分清是哪一种 ----

function describe(message: Message): string {
  switch (message.role) {
    case "system":
    case "user":
      return `${message.role}：${message.text}`;
    case "assistant":
      // 进了这个分支，编译器知道 message 是带 toolCalls 的那一种
      return `助手：${message.text}（${message.toolCalls.length} 份请求）`;
    case "tool":
      return `结果（${message.toolCallId}）：${message.text}`;
    default: {
      // 四种都处理过了，到这里 message 的类型是 never（“不可能有”）。
      // 以后有人给 Message 加了第五种而忘了改这里，下面这一行就编译不过——编译器替你记着
      const impossible: never = message;
      return impossible;
    }
  }
}
check(describe({ role: "tool", text: "好", toolCallId: "c1" }) === "结果（c1）：好", "分清是哪一种");
check(describe({ role: "assistant", text: "", toolCalls: [] }) === "助手：（0 份请求）", "分清是哪一种");

// ---- 五：泛型 ----

function firstOr<T>(items: T[], fallback: T): T {
  return items[0] ?? fallback; // items[0] 可能是 undefined（空数组）：tsconfig 里打开了这项检查
}
check(firstOr([3, 4], 0) === 3 && firstOr<string>([], "空") === "空", "泛型函数");

function parsePort(text: string): Result<number> {
  const port = Number(text);
  if (!Number.isInteger(port) || port <= 0 || port >= 65536) {
    return { ok: false, code: "port.invalid", message: `端口号不对：${text}` };
  }
  return { ok: true, value: port };
}
const parsed = parsePort("8080");
// parsed.value 现在还不能用：编译器不知道它成功了没有。先看 ok
check(parsed.ok && parsed.value === 8080, "Result 成功");
const failed = parsePort("八零八零");
check(!failed.ok && failed.code === "port.invalid", "Result 失败");

// ---- 六：函数的类型 ----

type Listener = (step: number) => void; // 收一个数、不返回东西的函数
type Dispose = () => void;

const listeners: Listener[] = [];
function on(listener: Listener): Dispose {
  listeners.push(listener);
  return () => void listeners.splice(listeners.indexOf(listener), 1);
}
const seen: number[] = [];
const dispose = on((step) => seen.push(step)); // step 的类型不用写：从 Listener 看得出来
listeners.forEach((listener) => listener(1));
dispose();
listeners.forEach((listener) => listener(2));
check(seen.length === 1 && seen[0] === 1, "函数的类型");

// ---- 七：类型在运行时不存在 ----

// 从外面来的数据（网络、文件、模型的输出），编译器什么都不知道。JSON.parse 的结果是 any：
// “什么都可以”，对它做任何事编译器都不拦。这是类型检查上的一个洞
const fromModel = JSON.parse('{"id": "c1", "name": "read_file", "arguments": "不是对象"}');

// “as ToolCall” 只是对编译器说“相信我”。它在运行时什么都不做，也什么都不检查
const trusted = fromModel as ToolCall;
check(typeof trusted.arguments === "string", "as 没有检查任何东西：arguments 明明是文字");

// 正确的做法：当成 unknown（“不知道是什么”，不查清楚就不让用），自己写检查。和第 3 课的 check_arguments 是同一件事
function parseToolCall(value: unknown): Result<ToolCall> {
  const bad = (message: string): Result<ToolCall> => ({ ok: false, code: "tool_call.invalid", message });
  if (typeof value !== "object" || value === null) return bad("请求不是一个对象");
  const { id, name, arguments: args } = value as Record<string, unknown>;
  if (typeof id !== "string" || typeof name !== "string") return bad("请求缺少 id 或 name");
  if (typeof args !== "object" || args === null || Array.isArray(args)) return bad("参数应该是一个对象");
  return { ok: true, value: { id, name, arguments: args as Record<string, unknown> } };
}
const rejected = parseToolCall(fromModel);
check(!rejected.ok && rejected.message === "参数应该是一个对象", "运行时的检查要自己写");
const good = parseToolCall({ id: "c1", name: "read_file", arguments: { path: "a.txt" } });
check(good.ok && good.value.name === "read_file", "运行时的检查要自己写");

console.log("basics.ts：全部检查通过");
