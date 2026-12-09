# 第 9 课：JavaScript 对照 C++ 和 Python

> 预计用时：3 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

## 这一课要回答的问题

`dsh` 是用 TypeScript 写的，TypeScript 是“加了类型的 JavaScript”。所以读 `dsh` 之前要先能读 JavaScript。项目自己的界面（`web/`）也是这门语言。

这三课（第 9～11 课）的目标是**读得懂**，不是会写一个应用：

1. JavaScript 和你已经会的两门语言，像在哪里，不像在哪里？
2. 从 C++ 和 Python 过来，最容易在哪里看走眼？
3. `package.json`、`npm`、`node_modules` 各是什么？

办法还是老办法：把自己写过的东西（第 3 课的工具箱）用新语言再写一遍，对照着看。

## 1. 安装和运行

JavaScript 是语言。运行它的环境主要有两个：**浏览器**（项目的界面跑在这里）和 **Node.js**（`dsh` 跑在这里）。这三课都用 Node.js。

| 系统 | 安装 |
|---|---|
| Windows | 从 [nodejs.org](https://nodejs.org/) 下载安装程序，选 LTS 版本 |
| Linux | 按 nodejs.org 上的说明装。系统自带的包往往太旧 |

需要 22.18 或更新的版本（第 11 课要用到它直接运行 TypeScript 的功能）。检查：

```bash
node --version
```

和 Python 一样没有编译这一步，直接运行：

```bash
node values.mjs
```

不带文件名运行 `node` 会进入一个可以一行一行试的环境，输入 `.exit` 退出。

扩展名 `.mjs` 表示“这个文件是一个模块”（第 9 节）。平时更常见的是 `.js`。

## 2. 第一眼：长得像 C++，脾气像 Python

```javascript
function countLong(words, limit = 5) {
  let count = 0;
  for (const word of words) {
    if (word.length > limit) {
      count += 1;
    }
  }
  return count;
}
```

花括号、分号、`if` / `for` / `while` 的写法、`//` 和 `/* */` 注释、`&&` `||` `!`，都和 C++ 一样。但没有类型、没有编译、变量是名字不是盒子、对象只要“长得像”就能用，这些都和 Python 一样。

| | C++ | Python | JavaScript |
|---|---|---|---|
| 代码块 | `{ }` | 缩进 | `{ }` |
| 声明变量 | `int x = 1;` | `x = 1` | `const x = 1;` 或 `let x = 1;` |
| 类型 | 写，编译时检查 | 不写（标注不检查） | 不写 |
| 什么时候发现错误 | 编译时 | 运行到那一行 | **运行到那一行，而且常常不报错**（第 3 节） |
| 赋值、传参 | 拷贝 | 共用同一个对象 | 共用同一个对象 |
| 函数 | `int f(int a) { }` | `def f(a):` | `function f(a) { }` 或 `(a) => …` |
| 字符串里嵌表达式 | `std::format("{}", x)` | `f"{x}"` | `` `${x}` ``（反引号） |
| “没有” | `nullptr` | `None` | `null` 和 `undefined` 两个 |
| 相等 | `==` | `==` | **`===`** |
| 字典 / 结构体 | `std::map` / `struct` | `dict` / 类 | 对象 `{ }`，一样东西身兼两职 |
| 列表 | `std::vector` | `list` | 数组 `[ ]` |
| 抛出 / 接住 | `throw` / `catch` | `raise` / `except` | `throw` / `catch` |
| `this` | 可省略 | `self`，要写 | `this`，要写；而且有坑（第 7 节） |

## 3. 最要紧的一条：很多事失败了不报错

第 1 课说 Python 的类型错误要“运行到那一行才发现”。JavaScript 更进一步：**运行到那一行，也常常不报错**，而是悄悄给你一个特殊的值，程序接着往下跑，过了很久才在别处出事。

| 做了什么 | Python | JavaScript |
|---|---|---|
| 读一个不存在的属性 `message.txet` | `AttributeError` | `undefined` |
| 读字典里没有的键 | `KeyError` | `undefined` |
| 数组越界 `steps[99]` | `IndexError` | `undefined` |
| 调用函数少给了参数 | `TypeError` | 少的那个参数是 `undefined` |
| 调用函数多给了参数 | `TypeError` | 多的被丢掉 |
| 把 `"四十二"` 变成数 | `ValueError` | `NaN`（“不是数”） |
| `1 + "1"` | `TypeError` | `"11"` |

报错要等到拿着 `undefined` 去做它做不了的事的时候：

```
TypeError: Cannot read properties of undefined (reading 'length')
```

这是 JavaScript 里最常见的一句报错。它说的是“你在一个 `undefined` 上读属性”，而 `undefined` 是在更早的某个地方悄悄冒出来的：多半是名字写错了，或者以为有的东西其实没有。

记住这张表，就理解了两件事：为什么第 3 课那种“先检查、再使用”在 JavaScript 里更加要紧；以及为什么会有 TypeScript（第 11 课）：它的主要用处就是在运行之前把上面这些情况查出来。

## 4. 值

示例在 [`values.mjs`](values.mjs)，每个函数对应下面一小段。这里只说和 Python 不同的地方。

**声明变量：`const` 和 `let`。** `const` 的名字不能再指向别的东西，`let` 的可以。默认用 `const`。要注意 `const` 管的是名字，不是对象：

```javascript
const a = [1, 2, 3];
a.push(4);        // 可以：a 还是指着同一个数组，只是数组的内容变了
a = [];           // 不行：TypeError: Assignment to constant variable.
```

（还有一个老的 `var`，读旧代码会遇到，自己不要写。）

**数只有一种**：64 位浮点数，就是 C++ 的 `double`。没有单独的整数类型，所以 `7 / 2` 是 `3.5`，整数只在 ±2⁵³ 之内是准的。

**相等：永远用 `===` 和 `!==`。** 两个等号的 `==` 会先偷偷转换类型再比（`1 == "1"` 是真的），规则很难记。另外，对象和数组用 `===` 比的是“是不是同一个对象”（相当于 Python 的 `is`），**没有内置的“比内容”**：`[1, 2] === [1, 2]` 是假的。

**“没有”有两个。**

| | 含义 | 什么时候会遇到 |
|---|---|---|
| `undefined` | 没给过值 | 读不存在的属性、没有 `return` 的函数的返回值、没传的参数 |
| `null` | 有人明确放了一个“空” | JSON 里的 `null`；代码里特意写的 |

对付“可能没有”有两个专门的写法，`dsh` 和项目的代码里都到处是：

```javascript
message.usage?.tokens     // ?.  前面是 undefined 或 null 就到此为止，结果是 undefined，不报错
message.round ?? 1        // ??  左边是 undefined 或 null 才用右边
```

项目里的例子（`web/src/platform/HttpPlatformClient.ts`）：

```typescript
throw new PlatformError(data?.message ?? `后端返回了状态码 ${response.status}`, …);
```

意思是：后端给了原因就用它给的；没给（`data` 是空的，或者里面没有 `message`）就自己拼一句。

**什么算“假”。** `false`、`0`、`""`、`null`、`undefined`、`NaN`。和 Python 不同的是：**空数组 `[]` 和空对象 `{}` 算真**。所以判断数组空不空要写 `if (errors.length > 0)`。

## 5. 对象和数组

**对象**是花括号里一组“名字: 值”。它既是 Python 的字典，又是 C++ 的 `struct`：

```javascript
const message = { role: "user", text: "测试为什么失败？" };
message.role          // 用点
message["role"]       // 用方括号：名字是算出来的时候用这个
message.round = 1;    // 属性不存在就是添加
```

三个天天见的写法：

```javascript
// 简写：变量名和属性名相同
const entry = { role, text };                    // 就是 { role: role, text: text }

// 解构：把对象里的几样东西一次取出来
const { role, round = 0 } = message;             // round 没有的话用 0

// 摊开：在原来的基础上改几项，得到一个新对象；原来的不动
const changed = { ...message, text: "换了一句" };
```

函数的参数表里也可以解构，这是 JavaScript 里“按名字给参数”的惯用办法：

```javascript
function run({ args, timeout = 10, cwd = "." }) { … }
run({ args: ["ctest"], cwd: "build" });
```

对象和数组互相嵌套就是 JSON。JSON 这个词本来就是 “JavaScript Object Notation”：`JSON.stringify(对象)` 得到文字，`JSON.parse(文字)` 得到对象。

**数组**没有列表推导式，用自带的方法，参数是一个函数：

| 想做的事 | Python | JavaScript |
|---|---|---|
| 逐个变换 | `[len(s) for s in steps]` | `steps.map((s) => s.length)` |
| 留下满足条件的 | `[n for n in ns if n > 6]` | `ns.filter((n) => n > 6)` |
| 找第一个满足的 | `next(n for n in ns if n > 6)` | `ns.find((n) => n > 6)` |
| 有没有 / 是不是全都 | `any(…)` / `all(…)` | `ns.some(…)` / `ns.every(…)` |
| 遍历 | `for s in steps:` | `for (const s of steps) { }` |
| 追加 | `steps.append(x)` | `steps.push(x)` |
| 长度 | `len(steps)` | `steps.length` |

两个坑：遍历要用 `for...of`，不是 `for...in`（后者遍历的是下标，而且是文字）；`sort()` 默认把元素当成文字来比，`[10, 9, 1].sort()` 得到 `[1, 10, 9]`，排数要给比较函数：`.sort((a, b) => a - b)`。

## 6. 函数

示例在 [`functions.mjs`](functions.mjs)。

函数有三种写法，是同一种东西：

```javascript
function describe(name) { return `${name}：1 轮`; }       // 函数声明
const describe = (name) => `${name}：1 轮`;                 // 箭头函数：只有一个表达式，省掉 return
const describe = (name) => { const t = …; return t; };     // 箭头函数：多条语句，要花括号和 return
```

箭头函数最常出现在“把一个小函数当参数传”的地方：`steps.map((step) => step.length)`。

**闭包**：函数记得它被创建时周围的变量。第 7 课的“登记之后返回一个撤销函数”，在 JavaScript 里是这样写的，`dsh` 的插件代码里到处都是：

```javascript
function on(listener) {
  listeners.push(listener);
  return () => listeners.splice(listeners.indexOf(listener), 1);   // 撤销：它记得 listener 是哪一个
}
```

## 7. 类，以及 `this` 的坑

示例在 [`classes.mjs`](classes.mjs)。

```javascript
class Budget {
  #used = 0;                       // # 开头的成员是私有的：外面真的访问不到

  constructor(maxRounds) {         // 构造函数
    this.maxRounds = maxRounds;
  }

  spend() {
    if (this.#used >= this.maxRounds) return false;
    this.#used += 1;
    return true;
  }
}

const budget = new Budget(2);      // 要写 new
```

和 Python 一样是鸭子类型：`converse(speaker, …)` 只要求 `speaker` 有 `say` 方法。甚至不需要类，随手写一个 `{ say: (heard) => heard + "！" }` 也行。

**`this` 的坑。** `this` 是谁，不由函数写在哪里决定，由**怎么调用**决定：

```javascript
budget.spend();                // this 是 budget
const spend = budget.spend;    // 把方法单独拿出来
spend();                       // this 是 undefined → TypeError
```

把方法当回调传给别人时就会踩到（`button.onclick = budget.spend`）。两个办法：包一层箭头函数 `() => budget.spend()`，或者 `budget.spend.bind(budget)`。**箭头函数没有自己的 `this`**，它用的是外面那一层的，所以在方法里写回调时用箭头函数就不会出事。

读代码时知道有这回事就够了：看到 `.bind(this)` 或者一层看似多余的箭头函数，就是在对付它。

## 8. 出错

```javascript
function parsePort(text) {
  const port = Number(text);
  if (!Number.isInteger(port) || port <= 0 || port >= 65536) {
    throw new Error(`端口号不对：${text}`);
  }
  return port;
}

try {
  parsePort("99999");
} catch (error) {
  console.log(error.message);
}
```

两点不同：

- `Number("八零八零")` **不抛异常**，得到 `NaN`，所以要自己查（又是第 3 节）。
- `catch` 接住**所有**异常，不能像 Python 的 `except ValueError` 那样只接一种。要分种类得在里面用 `instanceof` 查，查不是自己要的就再 `throw` 出去。

## 9. 模块和包

**模块**：一个文件就是一个模块。想让别的文件用的东西，前面写 `export`；用的那一方写 `import`：

```javascript
// toolbox.mjs
export class ToolBox { … }
export function truncate(text) { … }

// toolbox.test.mjs
import { ToolBox, truncate } from "./toolbox.mjs";     // 自己的文件：路径以 ./ 开头
import assert from "node:assert/strict";               // Node.js 自带的：以 node: 开头
import { ref } from "vue";                              // 装来的包：只写名字
```

**包**：别人写好、发布出来的模块。一个项目用了哪些包，记在 `package.json` 里。看项目的 `web/package.json`：

```json
{
  "name": "vision-platform-web",
  "type": "module",
  "scripts": {
    "build": "vue-tsc --noEmit && vite build",
    "test": "vitest run",
    "e2e": "node e2e/editor.e2e.mjs && node e2e/assistant.e2e.mjs"
  },
  "dependencies": { "vue": "^3.5.0", … },
  "devDependencies": { "typescript": "^5.6.0", "vitest": "^2.1.0", … }
}
```

| 东西 | 是什么 | 相当于 |
|---|---|---|
| `package.json` | 这个项目叫什么、用了哪些包、有哪些可以运行的脚本 | `vcpkg.json` 加上一部分 `CMakePresets.json` |
| `dependencies` | 程序运行时要用的包 | |
| `devDependencies` | 只有开发时才用的包（编译器、测试工具） | |
| `"vue": "^3.5.0"` | 要 3.5.0 或更新、但不到 4 的版本 | |
| `scripts` | 给命令起的名字。`npm run build` 就是运行 `build` 后面那一串 | |
| `npm install` | 把 `package.json` 里列的包下载到 `node_modules/` 里 | `vcpkg install` |
| `node_modules/` | 下载来的包。很大，不提交 | `vcpkg_installed/` |
| `package-lock.json` | 这一次到底装了每个包的哪个版本。要提交，别人照着它装就和你完全一样 | |
| `npx 某个命令` | 运行某个包带的命令，没装就临时下载 | |
| `"type": "module"` | 这个项目里的 `.js` 文件都按模块处理 | |

`npm` 是 Node.js 自带的包管理工具。`dsh` 用的是另一个，叫 **`pnpm`**：做的是同一件事，命令也差不多（`pnpm install`、`pnpm run build`），只是装得更快、更省磁盘。第 12 课会用到。

提醒一句，和第 6、7 课是同一个道理：**装一个包，就是把别人的代码拿来在自己的机器上运行**，而且一个包会带进来它依赖的几十上百个包。

## 10. 小项目：把第 3 课的工具箱再写一遍

[`toolbox.mjs`](toolbox.mjs) 是 `../lesson03/tools.py` 里 `ToolBox` 的翻译，不到一百行。把两个文件并排打开，对照 `execute`：

```python
# Python
def execute(self, call: ToolCall) -> str:
    if call.problem:
        return f"错误：{call.problem}"
    tool = self._tools.get(call.name)
    if tool is None:
        known = "、".join(self._tools)
        return f"错误：没有叫 {call.name} 的工具。可以用的工具：{known}"
    problem = check_arguments(tool.parameters, call.arguments)
    if problem:
        return f"错误：{problem}"
    try:
        result = tool.function(**call.arguments)
    except ToolError as error:
        return f"错误：{error}"
    except Exception as error:
        return f"错误：工具 {call.name} 运行时出错：{error!r}"
    return truncate(str(result))
```

```javascript
// JavaScript
execute(call) {
  if (call.problem) return `错误：${call.problem}`;
  const tool = this.#tools.get(call.name);
  if (tool === undefined) {
    return `错误：没有叫 ${call.name} 的工具。可以用的工具：${[...this.#tools.keys()].join("、")}`;
  }
  const problem = checkArguments(tool.parameters, call.arguments);
  if (problem) return `错误：${problem}`;
  try {
    return truncate(String(tool.run(call.arguments)));
  } catch (error) {
    if (error instanceof ToolError) return `错误：${error.message}`;
    return `错误：工具 ${call.name} 运行时出错：${error}`;
  }
}
```

几乎是逐行对应的。结构一样，只是换了一套写法。

但是翻译的时候，`checkArguments` 里多出了两处 Python 版没有的检查。它们都来自第 3 节那张表：

**一、参数可能根本不是对象。** Python 版里 `arguments` 的类型由 `ToolCall` 和解析的代码保证是 `dict`。JavaScript 没有人保证，`JSON.parse` 出来的可能是 `null`、一个数组、一个数。所以要先查。

**二、判断“有没有这个参数”不能看是不是 `undefined`。**

```javascript
if (properties[name] === undefined)     // 错：模型给一个叫 toString 的参数，就蒙混过去了
if (!Object.hasOwn(properties, name))   // 对
```

JavaScript 的每个对象天生带着一些名字（`toString`、`constructor`……），`properties["toString"]` 读出来不是 `undefined`，是一个函数。模型的输出是不可信的，它完全可能起这样的参数名。`Object.hasOwn` 问的是“这个名字是不是这个对象**自己的**”。测试 `JS 特有的两个漏洞都堵上了` 检查这两处。

这是一个有普遍意义的教训：**把一段逻辑从一门语言搬到另一门，逻辑没变，漏洞却可能多出来**，因为每门语言“悄悄帮你保证的事”不一样。

## 11. 测试

[`toolbox.test.mjs`](toolbox.test.mjs) 用的是 Node.js 自带的测试工具：

```javascript
import assert from "node:assert/strict";
import { test } from "node:test";

test("不存在的工具", () => {
  assert.equal(toolbox.execute(call("delete_everything", {})), "错误：没有叫 delete_everything 的工具。……");
});
```

| | unittest | `node:test` |
|---|---|---|
| 一个测试 | `def test_x(self):` | `test("名字", () => { … })` |
| 相等 | `self.assertEqual(a, b)` | `assert.equal(a, b)` |
| 内容相等（对象、数组） | `self.assertEqual(a, b)` | **`assert.deepEqual(a, b)`** |
| 应该抛异常 | `with self.assertRaises(E):` | `assert.throws(() => …, E)` |

在这个文件夹里运行：

```bash
node --test
```

这些测试是从第 3 课的 `ToolBoxTest` 翻译过来的，外加上面那两处。项目的界面用的是另一个测试工具 `vitest`（`web/src/*.test.ts`），写法几乎一样。

## 12. 和项目的关系

- **`web/package.json`**：第 9 节读过了。`CLAUDE.md` 里“界面”那三条命令 `npm install && npm run build`、`npm test`、`npm run e2e`，现在应该知道每一条在做什么。
- **`web/e2e/*.mjs`**：界面的端到端测试，就是用 Node.js 运行的 `.mjs` 文件，和这一课的示例是同一种东西。
- **`web/src/`**：是 TypeScript 和 Vue。读它们还差两样：异步（下一课）和类型（第 11 课）。
- **只有一个文件可以调用 `fetch`**：`CLAUDE.md` 里的这条规则，说的是 `web/src/platform/HttpPlatformClient.ts`。下一课读它。

## 13. 动手运行

在这个文件夹里：

```bash
node values.mjs
```

```bash
node --test
```

## 14. 练习

1. **先猜再运行。** 下面每一行的结果是什么？写下你的猜测，再到 `node` 里试。猜错的，在第 3、4 节里找到原因。

   ```javascript
   [1, 2, 3].length = 0
   const m = { a: 1 }; m.b.c
   const m = { a: 1 }; m.b?.c
   "5" * "2"
   "5" + 2
   [] + []
   [3, 20, 100].sort()
   null ?? "默认"
   0 || "默认"
   0 ?? "默认"
   ```

2. **翻译玩具模型。** 把第 2 课 `model.py` 里的 `ToyModel` 翻成 JavaScript（一个有 `reply(messages)` 方法的类），再把 `test_lesson02.py` 里 `ToyModelTest` 的四个测试翻成 `node:test`。
3. **数组参数。** 第 6 课给 Python 版的 `check_arguments` 加了“由字符串组成的数组”。给 `checkArguments` 加上同样的支持和测试。注意：JavaScript 里怎么判断一个值是不是数组？`typeof [] ` 是什么？
4. **修一个 `this` 的坑。** 写一个类 `Counter`，有 `count` 成员和 `increase()` 方法。然后写 `[1, 2, 3].forEach(counter.increase)`，看报什么错。用两种办法修好它。
5. **（读项目）** 打开 `web/package.json`。`npm run build` 做了哪两件事？`vue-tsc --noEmit` 可能是在做什么（第 11 课会回答）？为什么 `typescript` 在 `devDependencies` 里而 `vue` 在 `dependencies` 里？

## 15. 自测题

1. JavaScript 和 Node.js 是什么关系？项目的界面和 `dsh` 分别跑在哪里？
2. `const a = []; a.push(1);` 为什么可以？
3. 读一个不存在的属性，Python 和 JavaScript 各会怎样？这对找错有什么影响？
4. `TypeError: Cannot read properties of undefined` 这句报错一般说明了什么？
5. `==` 和 `===` 的区别是什么？`[1, 2] === [1, 2]` 为什么是假的？
6. `undefined` 和 `null` 各在什么时候出现？`?.` 和 `??` 是做什么的？
7. 空数组放在 `if` 里算真还是假？和 Python 一样吗？
8. `{ ...message, text: "x" }` 做了什么？原来的 `message` 变了吗？
9. JavaScript 里怎么做到“按名字给参数”？
10. `const spend = budget.spend; spend();` 为什么出错？
11. `catch (error)` 接住哪些异常？
12. `package.json`、`node_modules`、`package-lock.json` 各是什么？哪个要提交？
13. `checkArguments` 里为什么要用 `Object.hasOwn`？

## 下一课

[第 10 课：异步](../lesson10/README.md)。读文件、发网络请求、等用户批准，在 JavaScript 里都是“异步”的。
