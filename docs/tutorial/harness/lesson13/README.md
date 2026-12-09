# 第 13 课：架构对照

> 预计用时：2.5 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

> **这一课的依据**：`dsh` 0.2.3-alpha.4 的源码仓库（它的文档在 `docs/` 下，包在 `packages/` 下），以及上一课在 Linux 上实际运行 `dsh --profile headless --dump-config` 得到的输出。引用的英文原文和代码都出自那里（MIT 许可）。凡是写着“按它的文档”的，是我读到的，没有另外做实验验证。

## 这一课要回答的问题

上一课把 `dsh` 当成一个黑盒子用了一遍。这一课把它打开。

1. `dsh` 是由什么拼成的？
2. 前八课自己写的每个部件，在 `dsh` 里叫什么、在哪里、多了什么？
3. 它做了哪些我们没有做的事？又有哪些事是我们做了、它没有做的？
4. 想读它的代码，从哪里读起？

## 1. 一百零五个插件

上一课第 2 节存了一个 `dump.yml`。它是 `headless` 这份配置最终装载的全部插件，一行 `- id:` 是一个：

```yaml
# == @deepseek-ai/dsh-base
- id: session-persistence-jsonl
  name: '@deepseek-ai/dsh-session-persistence-jsonl'
  config:
    root: !!js dshHomePath('sessions')
# == @deepseek-ai/dsh-base, patched by @deepseek-ai/dsh-headless
- id: sandbox-policy
  name: '@deepseek-ai/dsh-sandbox-policy'
  config:
    mode: !!js process.env.DSH_PERMISSION_MODE ?? 'workspace-write'
    workspaceRoot: !!js process.cwd()
```

每一项有三样：`id`（在这份配置里的名字）、`name`（装的是哪个包）、`config`（给它的选项）。和第 7 课的配置是同一个形状。`# ==` 开头的注释说明这一项是哪一层放进来的；“patched by” 就是被上面一层的补丁改过。

这个文件夹里的 [`plugin_map.py`](plugin_map.py) 把这份清单按“对应这套教程的哪一课”分了类：

```bash
python plugin_map.py
```

```
一共 105 个插件
其中 69 个对应前八课讲过的部件，36 个是这套教程没有讲到的
```

也可以把你自己机器上的 `dump.yml` 交给它（`python plugin_map.py ~/dsh-lesson/dump.yml`）。版本不同，插件会有增减，它会把对不上的列出来。

它的架构文档开头就说了这件事：

> Every part of the product is a plugin, including the model adapter, the tool registry, the session log, and the agent loop itself, so each is replaceable from configuration.

**连循环本身也是一个插件。** 第 7 课第 8 节的表里说过，这是我们的版本没有做的。

## 2. 对照表

左边是前八课写的文件，右边是 `dsh` 里对应的插件（都是 `dump.yml` 里的 `id`）。

| 课 | 我们的 | `dsh` 里的 | 它多了什么，或者做法哪里不同 |
|---|---|---|---|
| 2 | `model.py`、`openai_protocol.py` | `llm`、`llm-pi-ai`、`llm-deepseek` | 支持四种接口协议；回答是流式的（一小块一小块到，第 10 课的 `for await`） |
| 3 | `tools.py` 的 `ToolBox` | `tools`、`tool-registry-native` | 执行要过一条有五六个环节的管线（第 4 节） |
| 3 | `file_tools` | `tool-fs`、`tool-fs-search` | `read`、`write`、`edit`、`apply_patch`、`glob`、`grep` |
| 6 | `run_command` | `tool-bash`（Windows 上是 `tool-pwsh`） | 在真的沙箱里运行 |
| 3 | `truncate`：太长的结果截断 | `spill-policy`（`maxInlineTokens: 12500`）、`spill-local` | **不丢**：模型拿到开头和结尾，外加一个路径，完整的结果存在那个文件里，需要时它可以去读 |
| 4 | `loop.py` | `agent`、`agent-loop` | 见第 5 节 |
| 4 | `max_repeats`：重复三次就停 | `repeat-tool-reminder`（`thresholds: [3, 5, 8]`） | **不停，只提醒**：重复到 3、5、8 次时，给模型加一句话，请它看看上一次的结果、换个办法 |
| 4 | `max_steps` | **没有** | 见第 6 节 |
| 5 | `log.py` | `session`、`session-persistence-jsonl` | 同样是只追加的 JSON Lines，外加压缩和版本号（上一课见过 `session.v4.jsonl.zstd`） |
| 5 | `context.py` 的 `build_context` | 一个叫 `deriveMessages()` 的函数 | 同一个想法：上下文从日志算出来 |
| 5 | `compact` | `compaction-basic`、`command-compact` | 快到上限时自动压缩；模型服务报“上下文超了”时压缩后重试；也可以人用 `/compact` 命令触发 |
| 5 | 练习 3 的 `prune` | `tool-result-pruner`（超过 8192 个字符的旧结果，留开头 4096、结尾 1024） | 是现成的 |
| 6 | `guard.py` 的 `Policy` | `permission`（三种预设）、`sandbox-policy` | 上一课的三种权限模式 |
| 6 | `Approver` | `approval` | 上一课见过的弹窗；没有人可问时按“不”处理 |
| 6 | （没有真的沙箱） | `sandbox`、`bash-sandbox`、`fs-sandbox` | 操作系统级的隔离，上一课试过 |
| 7 | `events.py`、`plugins.py` | Cordis 框架（不在清单里：它是装载这些插件的那个东西） | 第 3 节 |
| 7 | `harness.py` 的配置和补丁 | `dsh` 的启动器 | profile、bundle、补丁文件（第 14 课） |
| 8 | `evals.py` | 仓库里的 `benchmarks/` 目录 | 按它的 `BENCHMARK.md`，是通过它的 Python SDK 来跑的。我没有读它的细节 |

这张表有两个值得停下来看的地方。

**“截断”那一行。** 我们的做法是把太长的结果砍掉、告诉模型砍了多少。`dsh` 的做法是把完整的结果存进一个文件，给模型开头、结尾和文件的路径。模型需要中间的内容时可以自己去读。这是更好的办法，第 3 课的练习 4（让模型能接着往后读）摸到了它的边。

**“重复”那一行。** 我们发现模型重复三次就停下整个回合。`dsh` 不停，只是提醒模型。它的理由写在这个插件的说明里：有的重复是正当的（第 4 课也说过：每隔一会儿查一次编译完了没有）。两种做法各有道理：停下更安全，提醒更不容易误伤。

## 3. Cordis：第 7 课的那套东西，工程版

`dsh` 底下的插件框架叫 Cordis。它的入门文档（`docs/cordis-primer.md`）用五句话概括自己。逐句对照第 7 课：

| Cordis 的说法 | 第 7 课里的 |
|---|---|
| A plugin is a object that implements Service. It can be a function with optional `inject` and `apply(ctx)` fields… | 插件是一个函数，拿到一个 `scope` |
| A context is a repository of services. A service claims a stable `ctx.<key>` such as `ctx.tools`, `ctx.llm`… | `scope.provide("名字", 东西)` |
| Declare service dependency via `inject`. A plugin that names required services waits until those services exist… | `scope.need("名字")`。**这里它比我们强**，见下 |
| Typed Events for communication. Services declare event names through TypeScript declaration merging… | `on` / `emit` 和 `wrap` / `run`；带类型的版本在第 11 课 |
| Registrations are reversible effects… so reload and teardown unwind them predictably. | 登记返回撤销函数，卸载时倒着调用 |

一个插件长这样（出自它的教程 `docs/cordis-tutorial/`）：

```typescript
import type { Context } from '@deepseek-ai/cordis'

export const name = 'consumer'
export const inject = ['greeter']

export function apply(ctx: Context) {
  console.log(ctx.greeter.greet('world'))
}
```

用第 9～11 课的知识读：`export` 出三样东西。`name` 是给人看的名字；`inject` 列出它需要哪些服务；`apply` 就是我们的“插件函数”，参数 `ctx` 就是我们的 `scope`。

三处它和我们不一样。

**一、依赖由框架来等，不靠顺序。** 我们的 `scope.need` 找不到东西就报错，所以配置里插件的顺序很要紧。Cordis 里，声明了 `inject` 的插件会一直**等着**，直到它要的服务出现才装载；服务后来消失了，依赖它的插件也会跟着卸载。所以它的配置里，行的先后不决定装载的先后。

这也带来一个它的教程自己提醒的坑：要的服务一直不出现的话，插件就一直等着，**不报错，也什么都不做**。教程里说，“我的插件为什么什么都没打印”，通常的答案就是这个。第 7 课说过“错误发现得晚”是插件机制的代价，这是又一个例子。

**二、事件的名字和参数由编译器检查。** 第 11 课最后那张“事件表”，在它这里是这样声明的（`packages/core/tools/src/events.ts`）：

```typescript
declare module '@deepseek-ai/cordis' {
  interface Events {
    /** … @mode waterfall */
    'tools/pre-execute'(this: Scoped<ToolsService>, exec: ToolExecution, next: () => Promise<PreToolDecision>): Promise<PreToolDecision>
  }
}
```

`declare module … { interface Events { … } }` 的意思是：“往 Cordis 的那张事件表里再添一行”。每个包添自己的行，合起来就是全部的事件。这种写法叫声明合并。读它的插件代码时会反复见到，知道它是在“往表里添一行”就够了。

**三、派发的方式有五种，不止两种。**

| Cordis | 意思 | 我们的 |
|---|---|---|
| `emit` | 通知；不等听众 | `emit` |
| `waterfall` | 经手；一层套一层，要调用 `next()` | `wrap` / `run` |
| `parallel` | 通知；所有听众同时做，等它们都做完 | — |
| `serial` | 一个一个问，第一个给出答案的说了算 | — |
| `bail` | `serial` 的不等待版本 | — |

它的文档对 waterfall 的叮嘱，和第 7、10 课说的是同一件事：

> a waterfall listener that only observes or annotates must call `next()`; returning without it is a deliberate short-circuit.

## 4. 工具的执行管线

第 6 课的图是四关。`dsh` 的图（`docs/tool-execution-pipeline.md`）画出来有二十几个框，主线是这样的：

```
模型的请求
   │
   ▼  记进日志（tool/call）            ← 先记，再执行（第 5 课）
   │
   ▼  tools/pre-execute（经手）        ← 策略：允许 / 拒绝 / 问
   │        └─ 问 → ctx.approval → 人不批准、没有人可问 → 拒绝
   ▼  guards                           ← 一票否决，后面的谁也翻不了案
   │
   ▼  tools/execute（经手）            ← 包住执行：时限、重试、计时
   │
   ▼  工具自己的代码
   │
   ▼  tools/post-execute（经手）       ← 改结果、拦下结果、附加说明
   │
   ▼  tools/result（通知）             ← 只能看的最终结果
   │
   ▼  记进日志（tool/result）
```

第一个环节的裁决，类型是这样的（`packages/core/tools/src/contracts.ts`）：

```typescript
export type PreToolDecision =
  | { kind: 'allow' }
  | { kind: 'deny'; reason: string; info?: ToolErrorInfo }
  | { kind: 'cancel' }
  | { kind: 'ask'; reason?: string; … }
```

**允许、拒绝、问**，和第 6 课的三种裁决一模一样，写成了第 11 课“靠一个成员分清是哪一种”的形状。

**`guards` 这一环解决了第 7 课留下的一个问题。** 第 7 课说“谁在外层”取决于装载顺序，排错了会悄悄少一层保护。`dsh` 的办法是分两种：`tools/pre-execute` 是可以调整顺序、可以互相覆盖的策略；`guards` 是另一种登记方式，它的文档说：

> a returned reason denies the call, and no later listener can turn that denial back into permission.

不管别的插件怎么排，`guard` 说了“不”就是“不”。真正不能被绕过的规则放在这里。这是比“小心排顺序”更可靠的设计。

## 5. 一个回合是怎么走的

它的架构文档里对两个词的定义，和第 4 课一样：

> A **step** is one model request plus the tools it calls. A **turn** is zero or more steps.

然后是一张流程（这里只留主线，事件的名字都是它的）：

```
turn/start
  agent/pre-step        ← 经手：插件可以改这一步要给模型的东西，或者不让做这一步
  step/start
  agent/request         ← 经手
  从日志算出要发给模型的历史
  调用模型（流式）
  tool/call* → 工具的执行管线 → tool/result*
  step/end
  工具还欠一次请求、或者来了新的输入 → 下一步
agent/turn-stopping     ← 一个一个问：有没有插件要它别停、再做一步
turn/end
```

和第 4 课的 `run_turn` 对一对，骨架是同一个：做一步，记下来，看要不要再做一步。它在每个关口都放了一个事件，让插件可以插手。

关于日志，它的架构文档里有一句加粗的话，第 5 课引用过：

> **Model-visible means logged.** Every model request must be reconstructable from the log. New model-visible inputs require session events.

上一课解开的那份会话日志里，`system/message`、`user/message`（包括 `dsh` 自己加的那条提醒）、`request/header`（当时有哪些工具）都在。这就是这句话的落实。

## 6. 它没有做的：步数的上限

第 4 课花了一半的篇幅讲“循环必须保证自己会停”，`run_turn` 的第一道保险是 `max_steps`。

`dsh` 的循环没有这道保险。这不是我猜的，是它自己写的（`packages/core/agent-loop/README.md`，“已知的局限”一节）：

> **No built-in turn budget** — tool calls or steering continue the current turn; a policy that bounds runaway turns must cancel from an existing lifecycle extension point such as `agent/turn-stopping`.

意思是：一个回合可以一直做下去。想给它设上限，要自己写一个插件，在它留出的关口上去取消。

那它靠什么不失控？从清单和上一课的实验看，是这几样：重复提醒（只提醒，不停）；上下文快满时压缩；网页界面上有人看着、可以随时按停；模型服务按 token 收费，账户里的钱是最后的上限。对一个有人坐在前面看的编程工具，这也许够了。

但这对第 15 课很要紧。方案助手的预算是写在领域层里的（`Budget.maxRounds = 20`，规则 A6：超出预算立即结束）。**如果让 `dsh` 的循环去驱动一件没有人盯着的事，“一定会停”这条保证得我们自己补上。**

## 7. 它做了、我们没讲的

`plugin_map.py` 列出了 36 个这套教程没有讲到的插件。从名字和它的文档目录看，大致是这几类：

| 类 | 插件（举例） | 是什么 |
|---|---|---|
| 子智能体和团队 | `subagent`、`agent-team` | 一个智能体把一部分活交给另一个智能体去做 |
| 技能和项目说明 | `skill`、`agent-instructions` | 把“怎么做某类事”写成文件，需要时才交给模型；读项目里写给智能体的说明文件 |
| 目标和计划 | `goal`、`plan-mode` | 让模型先定计划、人看过再动手；跨越多个回合记着一个目标 |
| 给人用的命令 | `commands` | `/compact` 这样的命令：人直接下命令，不经过模型 |
| 让模型写代码来调用工具 | `ptc-runtime` | 模型不是一份一份地提请求，而是写一段程序，程序里调用工具 |
| 远程接口和账号 | `typert-gateway`、`deepseek-auth` | 网页界面和后端之间的接口；登录 |
| 遥测 | `otel` | 上一课第 5 节说过 |

这些不影响理解它的骨架。知道有这些东西、它们也都是插件，就够了。

## 8. 从哪里读它的代码

按这个顺序，前四样都不用密钥：

| 读什么 | 在哪里 | 为什么 |
|---|---|---|
| Cordis 入门 | `docs/cordis-primer.md` | 四十几行，五个想法 |
| Cordis 教程，七章 | `docs/cordis-tutorial/` | 手把手写插件；它说自己是 keyless 的，不调用模型。第 7 章用真的工具管线执行了一个工具 |
| 架构总览 | `docs/architecture.md` | 这一课引用的大部分话出自这里。最后有一张“想加某种行为，该挂在哪里”的表 |
| 基础那一层装了什么 | `packages/bundle/base/cordis.patch.yml` | `dump.yml` 的大部分内容的出处 |
| 循环 | `packages/core/agent-loop/` | 先读它的 README |
| 工具的管线 | `packages/core/tools/src/events.ts`、`contracts.ts` | 事件的声明和裁决的类型，第 3、4 节引用过 |

读的时候把这一课的对照表放在手边。看到一个不认识的包，先问：它对应第几课的哪个部件？多半答得上来。

## 9. 和项目的关系

这一课看到的 `dsh`，和项目本身放在一起比：

| | `dsh` | 本项目 |
|---|---|---|
| 由什么拼成 | 一百来个插件 | 十个限界上下文，加上适配器 |
| 什么时候拼 | 启动时，按配置文件 | 编译时，写在 `apps/common` 的组装根里 |
| 拼错了什么时候知道 | 运行时；有的错只是“插件一直等着” | 编译时（CMake 强制依赖方向） |
| 一处能力怎么换实现 | 换一个提供同名服务的插件 | 端口和适配器：换一个实现了同一个端口的适配器 |
| 发生过的事 | 只追加的会话日志；上下文从日志算出来 | 只追加的检测记录、复判；领域事件 |
| 一件事什么时候算完 | 模型不再提请求；没有步数上限 | 预算是领域规则（A6）；达标是算出来的（`CriteriaMet`） |
| 规则写在哪里 | 策略插件、`guard`、沙箱 | 领域层里带编号的规则 |

它的文档里有一个词叫 **seam**（缝）：一项可以换掉的能力，由“服务的定义、服务的提供者、使用者”三样组成。这就是项目里的**端口和适配器**：`RecipeAdvisor` 是定义，脚本顾问、大模型顾问是提供者，方案助手的循环是使用者。两边想的是同一件事，只是一个在运行时用配置来换，一个在编译时用组装根来换。

两套东西的气质很不一样：`dsh` 为“什么都可能要换、谁都可能来扩展”而设计；项目为“要上产线、错了要在编译时知道”而设计。下一课先动手给 `dsh` 写一个扩展，第 15 课再回答要不要把这两样东西接在一起。

## 10. 动手运行

在这个文件夹里：

```bash
python plugin_map.py
```

```bash
python -m unittest -v
```

## 11. 练习

1. **查三个插件的选项。** 在你的 `dump.yml` 里找到 `spill-policy`、`tool-result-pruner`、`repeat-tool-reminder`，把它们的 `config` 抄下来，对照第 2 节的表。再找一个带 `disabled:` 的插件，它是在什么条件下停用的？
2. **做 Cordis 教程的前四章。** 需要它的源码仓库（`git clone`），按 `docs/cordis-tutorial/index.md` 的说明准备。每做完一章，在第 3 节的对照表里找到它对应的那一行。
3. **读一个真的插件。** 打开 `packages/guard/repeat-tool-reminder/` 的源码。它听了哪些事件？“重复”是怎么判断的（对照第 4 课的 `signature_of`）？它在哪里把提醒交给模型？
4. **给它补上步数上限（只设计，不实现）。** 按第 6 节引用的那句话，要写一个什么样的插件？听哪个事件？数什么？到了上限做什么？它算“通知”还是“经手”？
5. **（思考）** 第 2 节说 `dsh` 对重复的请求“只提醒、不停”，我们的版本“重复三次就停”。分别举一个场景，说明各自的做法在那个场景下更好。如果是方案助手里的一轮调参，你会选哪一种？

## 12. 自测题

1. `dump.yml` 里的一项有哪三样内容？
2. “Every part of the product is a plugin” 具体包括了哪四样？其中哪一样是我们的版本没有做成插件的？
3. 太长的工具结果，我们的做法和 `dsh` 的做法各是什么？
4. 模型重复同一份请求时，两边的做法有什么不同？
5. Cordis 的 `inject` 和我们的 `scope.need` 有什么不同？它带来了什么好处和什么坑？
6. `declare module '@deepseek-ai/cordis' { interface Events { … } }` 是在做什么？
7. `PreToolDecision` 有哪几种？对应第 6 课的什么？
8. `guard` 和 `tools/pre-execute` 的区别是什么？它解决了第 7 课的哪个问题？
9. “Model-visible means logged” 在上一课解开的会话日志里，体现在哪些记录上？
10. `dsh` 的循环有没有步数上限？依据是什么？这对把它用在没有人盯着的任务上意味着什么？
11. seam 这个词对应项目里的什么？

## 下一课

[第 14 课：配置和扩展](../lesson14/README.md)。自己写一个插件，用补丁把它装进 `dsh`。
