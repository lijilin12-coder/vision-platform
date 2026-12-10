# 第 11 课：TypeScript 的类型

> 预计用时：2.5 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

## 这一课要回答的问题

第 9 课有一张表：JavaScript 里很多事失败了不报错。名字写错得到 `undefined`，忘了 `await` 拿到欠条，结束原因写错一个字母没有人发现。**TypeScript 是对付这张表的办法**：在 JavaScript 上加类型，在运行之前把这些情况查出来。

`dsh` 和项目的界面都是用它写的。这一课同样只求读得懂：

1. TypeScript 和 JavaScript 是什么关系？类型在运行的时候还在吗？
2. 代码里那些 `: string`、`interface`、`A | B`、`<T>` 各是什么意思？
3. 类型报错怎么读？
4. 类型查不到的是什么？

## 1. TypeScript 是什么

**TypeScript = JavaScript + 类型标注。** 把一个 `.ts` 文件里的类型标注全部擦掉，剩下的就是一个合法的 JavaScript 文件。

```typescript
function describeRounds(name: string, rounds: number = 1): string {
  return `${name}：${rounds} 轮`;
}
```

擦掉 `: string`、`: number`、`: string`，就是第 9 课的写法。

处理 TypeScript 有两件互不相干的事：

| | 做什么 | 谁来做 |
|---|---|---|
| **检查** | 读一遍代码，看类型对不对。不对就报错。**不运行代码** | TypeScript 的编译器 `tsc` |
| **擦掉** | 把类型去掉，得到能运行的 JavaScript | `tsc` 也能做；打包工具（项目的界面用 Vite）能做；Node.js 22.18 以后自己也能做 |

记住这两件事是分开的，很多现象就好理解了：

- **Node.js 可以直接运行 `.ts` 文件**（`node basics.ts`），但它只擦、不查。类型错了它照样运行。
- 项目界面的 `npm run build` 是 `vue-tsc --noEmit && vite build`：前一半只查不擦（`--noEmit` 就是“不产出文件”），后一半只擦不查。第 9 课练习 5 的答案就是这个。

和 C++ 对比：C++ 的类型决定了程序怎么运行（`int` 和 `double` 的加法是两条不同的指令），所以不编译就运行不了。TypeScript 的类型**完全不影响运行**，它只是一层检查。

## 2. 怎么检查

`tsc` 不是 Node.js 自带的，要装（它是一个叫 `typescript` 的包）。项目的界面已经用到它，所以在仓库的 `web/` 里运行过 `npm install` 之后就有了。在这一课的文件夹里：

```bash
node ../../../../web/node_modules/typescript/bin/tsc -p .
```

什么都不打印，就是通过了。`-p .` 的意思是“按这个文件夹里的 `tsconfig.json` 来查”。[`tsconfig.json`](tsconfig.json) 里是检查的选项，最重要的一项是 `"strict": true`：把严格的检查都打开。不开的话，很多该报的错不会报。

## 3. 读懂类型：六种写法

示例在 [`basics.ts`](basics.ts)，类型的定义在 [`types.ts`](types.ts)。

### 一、标注

类型写在名字**后面**、冒号之后（C++ 是写在前面）：

```typescript
function describeRounds(name: string, rounds: number = 1): string
//                      参数 name 是 string         返回值是 string
```

局部变量一般不写：编译器从右边的值看得出来，和 C++ 的 `auto` 一样。基本的类型有 `string`、`number`、`boolean`，数组写成 `string[]`。

### 二、对象的形状：`interface`

```typescript
interface Budget {
  maxRounds: number;
  maxSeconds?: number;      // 带 ?：可以没有
  readonly name: string;    // readonly：建好之后不能改
}
```

相当于 C++ 的 `struct` 声明。带 `?` 的成员类型其实是 `number | undefined`，所以直接拿来算会报错，要先处理“没有”的情况：`budget.maxSeconds ?? 300`。

`interface` 只看**形状**，不看名字。一个对象只要有 `Budget` 要的全部成员，不用声明“我是 `Budget`”，就能当 `Budget` 用。这就是第 1 课的鸭子类型，只不过现在**由编译器在运行之前检查**。第 1 课的 `Protocol` 是同一个想法在 Python 里的写法。

### 三、几种之一：`A | B`

```typescript
function toText(value: string | number | null): string {
  if (value === null) return "（没有）";                      // 这一行之后，value 不可能是 null 了
  if (typeof value === "number") return value.toFixed(1);   // 这个分支里 value 是 number
  return value.trim();                                      // 剩下的只可能是 string
}
```

`A | B` 读作“A 或者 B”。拿到这样的值要先分清是哪一种才能用，编译器会跟着你的 `if` 一步步缩小范围，这叫**收窄**。

最常见的用法是 `某类型 | undefined` 和 `某类型 | null`，表示“可能没有”。第 9 课那句最常见的报错 `Cannot read properties of undefined`，在 TypeScript 里变成了编译时的错误：可能没有的东西，不查就不让用。

`|` 两边还可以是具体的值。**几个固定的词之一**：

```typescript
type Outcome = "done" | "max_steps" | "model_error" | "cancelled";
```

第 4 课里结束原因是任意的字符串，写成 `"max-steps"` 不会有人发现。现在写错了编译不过。相当于 C++ 的 `enum class`，但值就是普通的字符串，所以和 JSON 来回转换不用翻译。项目里的例子（`web/src/platform/types.ts`）：

```typescript
export interface ParamDef {
  name: string;
  type: "number" | "bool" | "text" | "choice" | "template" | "model";
  default: ParamValue;
  min?: number;
  max?: number;
  choices?: string[];
}
```

### 四、靠一个成员分清是哪一种

把上面两样合起来，就是 TypeScript 里最有用的一种写法。一条消息有四种角色，每种带的东西不一样：

```typescript
export type Message =
  | { role: "system"; text: string }
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[] }
  | { role: "tool"; text: string; toolCallId: string };
```

每种形状都有 `role`，值各不相同。于是看 `role` 就能分清手上是哪一种：

```typescript
function describe(message: Message): string {
  switch (message.role) {
    case "assistant":
      return `助手：${message.text}（${message.toolCalls.length} 份请求）`;   // 这里 toolCalls 一定有
    case "tool":
      return `结果（${message.toolCallId}）：${message.text}`;               // 这里 toolCallId 一定有
    …
    default: {
      const impossible: never = message;     // 四种都处理过了，到这里“不可能有”
      return impossible;
    }
  }
}
```

对比第 5 课的 Python 版：`Entry` 是一个类，`tool_calls` 和 `tool_call_id` 两个成员每条记录都有，注释里写着“只有 assistant 记录会有”“只有 tool 记录会有”。那是靠人记的。这里是编译器记的：在 `"tool"` 的分支里写 `message.toolCalls`，编译不过。

`default` 里的 `never` 是一个保险。`never` 是“不可能有的类型”。以后有人给 `Message` 加了第五种而忘了改这个函数，`message` 到这里就不是 `never` 了，那一行编译不过。**哪里要跟着改，编译器替你记着。**

### 五、泛型：`<T>`

```typescript
export type Result<T> = { ok: true; value: T } | { ok: false; code: string; message: string };

function parsePort(text: string): Result<number>
```

`T` 是一个留着以后填的类型，和 C++ 的 `template<typename T>` 是一回事。这个 `Result<T>` 就是项目里 C++ 的 `Result<T>`：成功带着值，失败带着 `code` 和给人看的 `message`。用的时候必须先看 `ok`，编译器才让你碰 `value`。

读代码时最常遇到的几个泛型：

| 写法 | 意思 |
|---|---|
| `Promise<Reply>` | 一张欠条，兑现之后是 `Reply`（第 10 课） |
| `Map<string, Tool>` | 键是文字、值是 `Tool` 的 Map |
| `Record<string, unknown>` | 一个对象，键是文字，值是什么还不知道 |
| `Tool[]`、`Array<Tool>` | 两种写法，都是 `Tool` 的数组 |

### 六、函数的类型

```typescript
type Listener = (step: number) => void;     // 收一个数、不返回东西的函数
type Dispose = () => void;

function on(listener: Listener): Dispose
```

箭头在类型里的意思是“这是一个函数，参数是左边、返回值是右边”。`void` 是“不返回东西”。

## 4. 类型报错怎么读

[`errors/`](errors/) 里有六个故意写错的文件，每一个对应前两课的一个坑。检查它们：

```bash
node ../../../../web/node_modules/typescript/bin/tsc -p errors
```

```
errors/1-misspelled.ts(5,20): error TS2551: Property 'outcom' does not exist on type 'TurnResult'. Did you mean 'outcome'?
errors/2-maybe-missing.ts(6,10): error TS18048: 'tool' is possibly 'undefined'.
errors/3-forgot-await.ts(6,16): error TS2339: Property 'text' does not exist on type 'Promise<Reply>'.
errors/4-wrong-word.ts(5,12): error TS2820: Type '"max-steps"' is not assignable to type 'Outcome'. Did you mean '"max_steps"'?
errors/5-not-exhaustive.ts(15,13): error TS2322: Type '"timeout"' is not assignable to type 'never'.
errors/6-wrong-event.ts(5,11): error TS2345: Argument of type '"step/dnoe"' is not assignable to parameter of type 'keyof EventMap'.
errors/6-wrong-event.ts(5,25): error TS7006: Parameter 'step' implicitly has an 'any' type.
errors/6-wrong-event.ts(6,24): error TS2345: Argument of type '(result: number) => void' is not assignable to parameter of type '(result: TurnResult) => void'.
  Types of parameters 'result' and 'result' are incompatible.
    Type 'TurnResult' is not assignable to type 'number'.
errors/6-wrong-event.ts(7,8): error TS2554: Expected 2 arguments, but got 1.
```

每一条的格式是：`文件(行,列): error 编号: 说明`。

| 文件 | 写错了什么 | 在 JavaScript 里会怎样 | 报错在说什么 |
|---|---|---|---|
| 1 | `result.outcom` | 得到 `undefined`，不报错 | `TurnResult` 上没有 `outcom`，你是不是想写 `outcome` |
| 2 | `tools.get(name)` 的结果没查就用 | 运行到这里才报错，而且只在找不到时 | `tool` 可能是 `undefined` |
| 3 | 忘了 `await` | 拿到欠条，不报错 | `Promise<Reply>` 上没有 `text`。看到“某某不在 `Promise<…>` 上”，就是忘了 `await` |
| 4 | `"max-steps"`（应该是下划线） | 一个普通的字符串，永远没有人发现 | 这个词不在 `Outcome` 里，你是不是想写 `"max_steps"` |
| 5 | 加了一种结束原因，`switch` 没跟着改 | 走到 `default`，返回奇怪的东西 | `"timeout"` 不能赋给 `never`：有一种情况没处理 |
| 6 | 事件名写错、听众的参数不对、宣布时少给了数据 | 第 7 课说过：登记成功，永远不会被调用 | 逐条指出 |

读类型报错有两个窍门：

- **`is not assignable to`** 是最常见的一句，意思是“左边这个类型，放不进右边那个类型要求的地方”。先看两个类型各是什么。
- **报错有好几行缩进的时候，从最里面一行读起。** 第 6 个文件的第二条：最外面说“这个函数不能当那个函数用”，最里面才是原因：“`TurnResult` 不能当 `number` 用”。

有一个测试会真的运行编译器，检查上面每一条错误的位置和这里写的一致。

## 5. 带类型的事件

第 7 课的练习 4 是“事件的名字写错了要报错”。当时的办法是运行时查一张表。TypeScript 里可以让编译器来查。[`events.ts`](events.ts)：

```typescript
export interface EventMap {
  "turn/start": (text: string) => void;
  "step/done": (step: number, newMessages: number) => void;
  "turn/done": (result: TurnResult) => void;
}

on<Name extends keyof EventMap>(name: Name, listener: EventMap[Name]): () => void
```

先用一个 `interface` 列出“有哪些事、每件事的听众长什么样”。然后 `on` 的类型从这张表里查：

- `keyof EventMap`：这张表的全部名字，也就是 `"turn/start" | "step/done" | "turn/done"`。
- `Name extends keyof EventMap`：`Name` 只能是其中之一。
- `EventMap[Name]`：按名字去表里查出听众的类型。

于是 `events.on("step/done", (step, n) => …)` 里，`step` 和 `n` 的类型不用写，编译器查得出；名字写错、参数不对，都编译不过（上一节的第 6 个文件）。

这几行是这一课最绕的类型，不要求会写。要求的是**看到它时知道它在做什么**：`dsh` 的事件就是这样带上类型的（它的文档里叫 typed events），第 13 课读它的插件时会遇到同样形状的声明。

## 6. 类型查不到的：从外面来的数据

类型只在编译时存在，运行时已经被擦掉了。所以它管不到**运行时才从外面进来的数据**：网络回应、文件内容、模型的输出。

```typescript
const fromModel = JSON.parse('{"id": "c1", "name": "read_file", "arguments": "不是对象"}');
const trusted = fromModel as ToolCall;
```

- `JSON.parse` 的结果类型是 `any`：“什么都可以”。对 `any` 做任何事编译器都不拦。这是类型检查上的一个洞。
- `as ToolCall` 只是对编译器说“相信我，它是 `ToolCall`”。它在运行时**什么都不做，什么都不检查**。上面的 `arguments` 明明是一段文字，`trusted` 的类型却说它是对象。

所以第 3 课的那件事一点都省不掉：**模型的输出是不可信的输入，要在运行时自己检查。** `basics.ts` 里的 `parseToolCall` 把参数的类型写成 `unknown`（“不知道是什么”，不查清楚就不让用），然后一项一项地查，和 Python 版的 `check_arguments` 是同一件事。

`unknown` 和 `any` 的区别值得记住：

| | 意思 | 编译器的态度 |
|---|---|---|
| `any` | 什么都可以 | 不管了。是个洞 |
| `unknown` | 不知道是什么 | 查清楚之前，什么都不让做 |

读代码时看到 `as 某类型` 和 `any`，就是作者让编译器“别管”的地方，也就是类型保证不了的地方。项目的 `HttpPlatformClient.ts` 里有一处 `return data as T;`：后端返回的 JSON 被直接当成了期望的类型。这是一个有意的取舍：后端是自己人，而且接口文档和 `types.ts` 是对着写的。对模型的输出就不能这样。

还有一个测试专门演示“类型在运行时不存在”：`errors/4-wrong-word.ts` 有类型错误，Node.js 照样能加载它、运行它，那个不在表里的词 `"max-steps"` 就这样进了程序。

## 7. 小项目：给循环加上类型

[`agent.ts`](agent.ts) 是第 10 课 `agent.mjs` 加上类型的版本。把两个文件并排打开：**会运行的代码几乎一个字没变。**

```typescript
export async function runTurn({ model, toolbox, messages, maxSteps = 20, signal }: TurnOptions): Promise<TurnResult> {
```

多出来的只是 `: TurnOptions` 和 `: Promise<TurnResult>`。但有三处，加上类型之后编译器逼着改了代码：

| 哪里 | 第 10 课 | 这一课 | 为什么 |
|---|---|---|---|
| 接住的异常 | `error.message` | `error instanceof Error ? error.message : String(error)` | `catch` 到的东西类型是 `unknown`：JavaScript 里什么都能被 `throw`，不一定是 `Error` |
| 台词用完 | 比较下标和长度 | `if (line === undefined) throw …` | 按下标取数组元素，可能取不到 |
| 结果按下标取 | `results[index]` | `results[index] ?? ""` | 同上 |

第一处是真的毛病：第 10 课的版本遇到 `throw "一段文字"` 时，`error.message` 是 `undefined`，交回给模型的是“错误：undefined”。这一课有一个测试专门测它。**类型检查逼着人把“以为不会发生”的情况写出来。**

## 8. 一个 Node.js 的限制

Node.js 直接运行 `.ts` 靠的是“擦掉类型”。所以它只支持**擦掉之后就是合法 JavaScript** 的那些写法。少数几种 TypeScript 的写法不只是类型，还会生成代码，Node.js 不支持。项目里就有一处（`HttpPlatformClient.ts`）：

```typescript
constructor(private readonly base = "") {}
```

这一行的意思是“构造函数收一个参数 `base`，并且自动把它存成同名的私有成员”。用 `node` 直接运行会报：

```
SyntaxError [ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX]: TypeScript parameter property is not supported in strip-only mode
```

项目的界面不受影响，它是用 Vite 打包的。这一课的 `tsconfig.json` 里打开了 `erasableSyntaxOnly`，让编译器替我们拦住这类写法。

## 9. 和项目的关系

`web/src/platform/` 现在应该都读得懂了：

- **`types.ts`**：界面和后端之间交换的数据的形状，开头的注释说它“和 `docs/dev/http-api.md` 一一对应”。全是 `interface`。C++ 一侧的 `ParamDef`（第 3 课见过）在这里有一个对应的 `interface ParamDef`。
- **`PlatformClient.ts`**：一个 `interface`，列出界面能对平台做的全部操作，每个方法返回 `Promise<…>`。注释里说：现在只有一个实现（HTTP），以后在鸿蒙上会再写一个，界面的其余部分不用改。这就是第 2 课的 `Model` 接口那种做法。
- **`HttpPlatformClient.ts`**：`class HttpPlatformClient implements PlatformClient`。`request<T>` 是一个泛型方法：调用的人说期望什么类型，它返回 `Promise<T>`。
- **`FakePlatformClient.ts`**：同一个接口的另一个实现，给界面的单元测试用，不发网络请求。它就是界面这一侧的“脚本模型”。

再往上一层，`CLAUDE.md` 里说“组件只做显示，状态和逻辑在 `editor.ts`、`stations.ts`、`releases.ts` 里（各有单元测试）”。这些文件拿到的是 `PlatformClient` 这个接口，测试时给它 `FakePlatformClient`。和这套教程从第 2 课起一直在用的办法是同一个：**逻辑只认接口，测试时换一个假的实现。**

## 10. 第二部分到这里结束

三课下来，读 `dsh` 的代码需要的东西齐了：

| 会在 `dsh` 的代码里遇到 | 哪一课 |
|---|---|
| `const`、箭头函数、解构、`...`、`?.`、`??` | 9 |
| `import` / `export`、`package.json`、`pnpm` | 9 |
| `async` / `await`、`Promise`、`AbortSignal` | 10 |
| 经手的函数里的 `await next()` | 10 |
| `interface`、`A \| B`、泛型、函数的类型 | 11 |
| 按名字查类型的事件表 | 11 |

## 11. 动手运行

在这个文件夹里：

```bash
node basics.ts
```

```bash
node --test
```

检查类型（要先在仓库的 `web/` 里运行过 `npm install`）：

```bash
node ../../../../web/node_modules/typescript/bin/tsc -p .
```

没有装编译器的话，`node --test` 会跳过需要它的两个测试，并且说明原因。

## 12. 练习

1. **逐个修好。** 把 `errors/` 里的六个文件各复制一份，改到编译通过。第 5 个有两种改法：给 `switch` 加一个分支，或者把 `"timeout"` 从类型里去掉。哪一种是对的，取决于什么？
2. **加一种消息。** 给 `types.ts` 的 `Message` 加第五种：`{ role: "summary"; text: string; upto: number }`（第 5 课的压缩）。然后运行类型检查，看编译器指出了哪些地方要跟着改。
3. **加一种结束原因。** 给 `Outcome` 加上 `"stuck"`。编译器会在 `basics.ts` 的哪一行报错？为什么是那一行？
4. **把“相信我”换成检查。** 写一个函数 `parseReply(value: unknown): Result<Reply>`，检查模型服务返回的 JSON（第 3 课第 9 节的格式）。不许用 `as` 把整个对象直接当成 `Reply`。
5. **（读项目）** 在 `web/src/platform/types.ts` 里找出所有“几个固定的词之一”的类型。它们各自对应 C++ 一侧的哪个 `enum class`？两边的词不一致的话，哪一步会发现？（提示：编译器会发现吗？）

## 13. 自测题

1. 把 `.ts` 文件里的类型全部擦掉，剩下的是什么？
2. “检查”和“擦掉”分别是谁做的？`node basics.ts` 做了哪一样？
3. TypeScript 的类型会影响程序的运行吗？和 C++ 有什么不同？
4. `maxSeconds?: number` 是什么意思？用它的时候要注意什么？
5. `string | number | null` 是什么意思？什么叫收窄？
6. `type Outcome = "done" | "max_steps"` 比“任意字符串”好在哪里？
7. `Message` 的四种形状靠什么分清？`default` 里的 `never` 起什么作用？
8. `Result<number>` 的 `value`，什么时候才能用？
9. 报错里出现 `Property 'text' does not exist on type 'Promise<Reply>'`，多半是什么毛病？
10. 类型报错有好几行缩进时，从哪一行读起？
11. `as ToolCall` 在运行时做了什么？
12. `any` 和 `unknown` 的区别是什么？
13. 模型的输出为什么不能只靠类型来保证？
14. 给循环加上类型之后，编译器逼着改了哪三处？哪一处是真的毛病？

## 下一课

[第 12 课：把 dsh 跑起来](../lesson12/README.md)。
