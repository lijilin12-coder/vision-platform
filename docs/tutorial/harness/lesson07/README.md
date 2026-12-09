# 第 7 课：事件与插件

> 预计用时：3 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

## 这一课要回答的问题

前几课每加一个功能，都临时想了一种接法：

| 功能 | 当时怎么接上去的 | 哪一课 |
|---|---|---|
| 显示进度 | 给循环加一个参数 `on_step` | 4 |
| 写摘要用另一个模型 | 给循环再加一个参数 `summarizer` | 5 |
| 策略和审批 | 写一个类，把工具箱整个包起来 | 6 |
| 工具 | 拼一个列表传给 `ToolBox` | 3、6 |

再往下加（统计用量、抹掉密钥、换一种显示方式……），循环的参数会越来越多，包装的类会一层套一层，每一处都是手写的。这一课回答：

1. 能不能只用一两种固定的接法，把这些功能都接上去？
2. 一个功能接上去之后，怎么干净地拿下来？
3. “用哪些功能”能不能不写在代码里，而写在一份配置里？
4. 这样做的代价是什么？

沿用前面的文件：`model.py`、`openai_protocol.py`（第 3 课）、`context.py`、`loop.py`（第 5 课）、`log.py`、`tools.py`、`work_tools.py`、`guard.py`（第 6 课），全部一字未改。**循环仍然没有改。** 新东西在 [`events.py`](events.py)、[`plugins.py`](plugins.py)、[`builtin.py`](builtin.py)、[`harness.py`](harness.py) 里。

## 1. 两种接法

把上面那些功能分一分类，其实只有两种需要：

| | 通知 | 经手 |
|---|---|---|
| **意思** | “这件事发生了。” | “这件事要做了，你来经手。” |
| **能做什么** | 只能看 | 可以在前面检查、可以不让做、可以在后面改结果 |
| **例子** | 一步做完了、一个回合结束了 | 执行一份工具请求、调用一次模型 |
| **谁用它** | 显示进度、统计 | 审批、抹掉密钥 |
| **代码** | `on` / `emit` | `wrap` / `run` |

[`events.py`](events.py) 里的 `Events` 就提供这两种，一共四个方法。每件“事”有一个名字，这一课用到的有五个：

| 名字 | 哪一种 | 什么时候 |
|---|---|---|
| `turn/start`、`turn/done` | 通知 | 一个回合开始、结束 |
| `step/done` | 通知 | 一步做完 |
| `tools/execute` | 经手 | 要执行一份工具请求 |
| `model/reply` | 经手 | 要调用一次模型 |

## 2. 通知

```python
events.on("step/done", 显示进度的函数)      # 登记
events.emit("step/done", number=3, size=881, entries=[...])   # 宣布
```

`on` 把一个函数登记到一件事上；`emit` 把登记过的函数挨个调用一遍。宣布的那一方（循环）不知道有谁在听，也不需要知道。

有一个设计决定值得注意：**听的人出了错，不影响宣布的人，也不影响别的听众。**

```python
def emit(self, name: str, **data: Any) -> None:
    for listener in list(self._listeners.get(name, [])):
        try:
            listener(**data)
        except Exception as error:
            if name != "plugin/error":
                self.emit("plugin/error", event=name, error=error)
```

显示进度的代码写错了，不应该让智能体停下来。出的错会作为另一件事（`plugin/error`）宣布出去，让关心的人知道。

## 3. 经手：一层套一层

```python
def guard(call, next):
    if 不允许(call):
        return "没有执行：……"     # 不调用 next：里面的都不会发生
    return next(call)              # 往里传

def redact(call, next):
    result = next(call)            # 先让里面做完
    return 把密钥抹掉(result)      # 再改结果

events.wrap("tools/execute", redact)
events.wrap("tools/execute", guard)
events.run("tools/execute", call, 真正执行的函数)
```

经手的函数拿到两样东西：要处理的东西，和一个 `next`。调用 `next` 就是“交给里面那一层”；最里面是真正做事的函数。于是一个经手的函数可以做三种事：

- **在 `next` 之前**：检查，或者改一改要处理的东西。
- **不调用 `next`**：这件事就不做了，它自己给一个结果。
- **在 `next` 之后**：改结果。

几个人经手同一件事时，一层套一层，像洋葱。**先登记的在外层。** 运行 `python demo.py`，第三段在 `guard` 的外面和里面各放了一个只会打印的插件：

```
== 三：一层套一层 ==
装载顺序：['外层', 'redact', 'guard', '内层', 'file_tools', 'work_tools', 'stats']
人批准的时候：
    → 进 外层
    → 进 内层
    ← 出 内层
    ← 出 外层
    结果：已新建 a.txt（1 个字符）
人不批准的时候（guard 没有调用 next，里面的几层根本没有进去）：
    → 进 外层
    ← 出 外层
    结果：没有执行：用户没有批准。用户没有说原因。
```

第 6 课的 `GuardedToolBox` 就是手写的一层洋葱皮。现在“套一层”成了一个通用的操作。

`dsh` 的文档把这种事件叫 **waterfall**，并且说经手的人“必须调用 `next()` 才会往下传”。是同一个东西。

### 经手的人出了错怎么办

和通知相反：**经手的人出了错，错误原样往外抛。** 因为经手的人是这件事的一部分。负责审批的插件一运行就出错，绝不能当成“批准了”。

工具登记处（[`plugins.py`](plugins.py) 的 `ToolRegistry.execute`）接住这个错误，把它变成交回给模型的文字，并且**如实说明请求到底执行了没有**：

| 错出在哪里 | 交回给模型的文字 |
|---|---|
| `next` 之前（请求还没有执行） | `没有执行：处理这份请求的插件出错了（……）。` |
| `next` 之后（请求已经执行） | `错误：这份请求已经执行，但处理结果的插件出错了，结果没能交回来（……）。` |

演示的第四段把两种“插件坏了”放在一起：

```
== 四：插件坏了会怎样 ==
  第 1 步 [请求] read_file notes.txt
         [结果] 周五之前交实验报告。
  （有插件在 step/done 时出错：显示进度的代码写错了）
  第 2 步 [回答] 读到了。
  （有插件在 step/done 时出错：显示进度的代码写错了）
听的人坏了：回合照常结束，结果是 done
经手的人坏了：没有执行：处理这份请求的插件出错了（RuntimeError('检查的代码写错了')）。
```

这是第 6 课“拿不准的时候，结果必须是不做”在这里的样子。

### 顺序是有意义的

`coding` 这份配置里，`redact`（抹密钥）排在 `guard`（审批）前面，也就是在它外面。原因是：`guard` 不批准时自己给出一段文字，里面可能带着人写的原因；`redact` 在外层，这段文字也会经过它。测试 `test_redact_outside_guard_also_covers_refusal_messages` 检查的就是这种情况。如果把两者的顺序反过来，`guard` 拒绝时 `redact` 根本没有被进入，那段文字就原样交出去了。

所以“谁在外、谁在里”是设计的一部分，不能随手排。

## 4. 插件：登记的东西，卸载时全部撤销

**插件是一个函数。** 它拿到一个 `scope`，通过它登记东西：

```python
def shout_plugin(scope: Scope) -> None:
    times = scope.options.get("times", 2)                       # 配置里给它的选项
    scope.add_tool(Tool("shout", "把一句话大声说几遍", schema, lambda text: (text + "！") * times))
    scope.on("turn/done", lambda result: print(f"这个回合用了 {result.steps} 步"))
```

`scope` 一共能登记四样东西：

| 方法 | 登记什么 |
|---|---|
| `scope.add_tool(tool)` | 一个工具 |
| `scope.on(事, 函数)` | 听一件事 |
| `scope.wrap(事, 函数)` | 经手一件事 |
| `scope.provide(名字, 东西)` | 提供一样东西给别的插件用；别的插件用 `scope.need(名字)` 拿 |

关键在**撤销**。`Events.on`、`Events.wrap`、`ToolRegistry.add` 都返回一个函数，调用它就把刚才的登记撤掉。`scope` 把这些函数都收着。卸载插件时，照着收着的倒着调用一遍：

```python
def dispose(self) -> None:
    for dispose in reversed(self._disposers):    # 倒着撤销：后登记的先撤
        dispose()
```

所以**写插件的人不用写“卸载”的代码**。他只管登记，撤销是自动的。`dsh` 的底层框架（Cordis）的文档里说的是同一件事：插件贡献的是“可以撤回的效果”，插件卸载时登记“自己解开”。

演示的第二段：

```
== 二：每个插件登记了什么 ==
  redact      经手 tools/execute
  guard       经手 tools/execute
  file_tools  工具 list_files；工具 read_file
  work_tools  工具 write_file；工具 run_command
  progress    听 step/done
  stats       经手 model/reply；经手 tools/execute；听 turn/done；提供 stats
模型看得到的工具：['list_files', 'read_file', 'write_file', 'run_command']
卸载 work_tools 之后：
模型看得到的工具：['list_files', 'read_file']
```

还有三处细节，都是为了“不留下半截的状态”：

- **装到一半出错**：已经登记的全部撤销，不留下半个插件（测试 `test_a_plugin_that_fails_halfway_leaves_nothing_behind`）。
- **重名是错误，不是悄悄覆盖**：两个插件登记同名的工具、提供同名的东西，后一个装载失败，原来的不动。
- **缺东西要说清楚**：`scope.need("workspace")` 拿不到时，报错里写着是哪个插件缺什么，并且提示检查配置里的顺序。

[`builtin.py`](builtin.py) 里是七个现成的插件。前几课的功能都在里面，每个十几行：

| 插件 | 做什么 | 前几课里它是 |
|---|---|---|
| `file_tools` | 两个只读工具 | 第 3 课 |
| `work_tools` | 写文件、运行命令 | 第 6 课 |
| `guard` | 策略和审批 | 第 6 课的 `GuardedToolBox` |
| `redact` | 抹掉工具结果里的密钥 | 第 6 课的练习 3 |
| `progress` | 显示每一步 | 第 4 课的 `on_step` |
| `stats` | 统计调用了几次模型、交给它多少字符 | — |
| `trace` | 打印每一层的进和出（教学用） | — |

## 5. 配置：用哪些功能，写成数据

“装哪些插件、按什么顺序、各带什么选项”现在可以不写在代码里，写成一份数据：

```python
PROFILES = {
    "readonly": {
        "plugins": [{"name": "file_tools"}, {"name": "progress"}],
    },
    "coding": {
        "plugins": [
            {"name": "redact"},
            {"name": "guard"},
            {"name": "file_tools"},
            {"name": "work_tools"},
            {"name": "progress"},
            {"name": "stats"},
        ],
    },
}
```

[`harness.py`](harness.py) 的 `Harness` 读这份数据，按顺序装载。演示的第一段让同一个脚本模型在两份配置下做同一件事：

```
== 一：同一个任务，两份配置 ==
配置 readonly：
  第 1 步 [请求] write_file 报告.txt
         [结果] 错误：没有叫 write_file 的工具。可以用的工具：list_files、read_file
  第 2 步 [回答] （结束）
配置 coding：
  第 1 步 [请求] write_file 报告.txt
         [结果] 已新建 报告.txt（6 个字符）
  第 2 步 [回答] （结束）
```

注意 `readonly` 下发生的事：不是“写文件被策略拒绝了”，而是**根本没有写文件这个工具**。模型在工具清单里就看不到它。这比任何策略都可靠：第 6 课结尾说过，最彻底的防线是“它根本不在那里”。

`dsh` 把这样一份配置叫 **profile**，它自带的有 `web`、`headless`、`sdk` 等几份。

### 补丁

想在现成的配置上改一点，不用抄一份，而是写一份**补丁**：

```json
{"plugins": [{"name": "shout", "options": {"times": 3}}], "limits": {"max_steps": 5}}
```

`apply_patch(配置, 补丁)` 得到一份新的配置，原来的不动。补丁里的每一项按**名字**对上原配置里的那一项：有就整个换掉它的选项，没有就加进去；写 `"remove": true` 是去掉；写 `"before": "guard"` 是插在 `guard` 的前面。

`dsh` 的做法相同：它的文档说补丁“按 id 指定一行，整个替换它的配置，或者插入新的行”，并且推荐用补丁文件而不是改它的源码。第 14 课会用到。

演示的第五段把上面那个十来行的 `shout` 插件用补丁加进了 `readonly`。

## 6. 循环为什么还是不用改

`loop.py` 的 `run_turn` 要三样东西：一个“模型”（有 `reply` 方法）、一个“工具箱”（有 `specs` 和 `execute`）、一个 `on_step` 函数。`Harness.send` 给它的是：

```python
result = run_turn(
    self,                 # “模型”：Harness 自己。它的 reply 先经过 model/reply 这件事，最里面才调用真的模型
    self.context.tools,   # “工具箱”：工具登记处。它的 execute 先经过 tools/execute 这件事
    self.log,
    self.limits,
    on_step=lambda number, size, entries: events.emit("step/done", ...),
)
```

循环以为它在直接和模型、工具箱打交道，其实每一处都接到了事件上。靠的还是第 1 课的鸭子类型：循环只要求“有这个方法”，不关心对象是谁。

反过来说，第 3～5 课把接口定得很小（模型一个方法、工具箱两个方法），是现在能这样接的前提。

## 7. 代价

插件和事件不是白来的。用之前要知道它换走了什么。

| 代价 | 具体是什么 |
|---|---|
| **不好追** | 以前想知道“结果在哪里被改了”，顺着函数调用看下去就行。现在要先知道装了哪些插件、谁经手了这件事、顺序是什么。`context.describe()` 就是为此准备的 |
| **依赖顺序** | `redact` 和 `guard` 换个位置，程序不报错，只是悄悄地少了一层保护 |
| **插件能做任何事** | 一个插件可以包在 `tools/execute` 的最外层、改掉任何结果，可以读整份日志。**装一个别人写的插件，等于运行别人的代码。** 这和第 6 课的 `run_command` 是同一个信任问题 |
| **错误发现得晚** | 配置里把插件名写错了、顺序排错了，要到程序启动甚至运行时才知道 |

所以这是一个取舍：一个功能固定、不打算给别人扩展的小程序，直接把代码写死更清楚。只有“不同的人要装不同的功能”真的成立时，插件才值得。`dsh` 是通用的 harness，它的口号是“Everything is a Plugin”；它的文档里说它“没有一个要去打补丁的特权核心：想扩展，就在旁边再挂一个插件”。

## 8. 我们的版本和 dsh 的差多少

| | 这一课 | `dsh`（按它的文档） |
|---|---|---|
| 通知、经手 | 有 | 有。事件分成几类：会话事件（要落盘的）、`agent/*`（即时的，例如 `agent/pre-step`、`agent/turn-stopping`）、能力事件（`fs/*`、`tools/*`） |
| 登记可以撤销 | 有 | 有，由 Cordis 框架提供 |
| 插件提供东西给别的插件 | 有，要靠配置里的顺序 | 有（叫 service） |
| 配置和补丁 | 有，最简单的一种 | 有：profile、`cordis.patch.yml`、命令行上的 `--patch` |
| 循环本身是插件 | 不是 | 是。模型适配、工具、会话日志、循环都是插件，都可以换 |
| 事件带类型 | 没有（名字写错了不会报错） | 有 |

最后两行是这一课没有做的。尤其是“名字写错了不会报错”：`scope.on("step/dnoe", …)` 能登记成功，只是永远不会被调用。这是练习 4。

## 9. （可选）用配置装配出来的智能体

设置好第 2 课第 7 节的三个环境变量，然后：

```bash
python chat.py 某个目录 my-session.jsonl readonly
```

把最后一个词换成 `coding` 就是能改文件、能运行命令的版本（注意事项同第 6 课：用一个新建的空目录）。再写一个补丁文件试试，例如让 `git status` 直接放行：

```json
{"plugins": [{"name": "guard", "options": {"allow_commands": [["git", "status"]]}}]}
```

```bash
python chat.py 某个目录 my-session.jsonl coding 补丁.json
```

**说明**：没有用真的服务跑过。

## 10. 和项目的关系

**领域事件就是“通知”。** `core/common` 里的 `DomainEvent`，加上 `adapters/eventbus` 的 `InMemoryEventBus`：

```cpp
void InMemoryEventBus::subscribe(const std::string& name, Handler handler);
void InMemoryEventBus::publish(const EventPtr& event);
```

`subscribe` 就是 `on`，`publish` 就是 `emit`。聚合发出“提议已被拒绝”（`ProposalRejected`）这样的事件，它不知道谁在听。对照两处不同：

| | 这一课 | 项目的事件总线 |
|---|---|---|
| 撤销登记 | 有 | 没有 `unsubscribe`。订阅都在启动时由组装根一次做完，程序运行期间不变，所以不需要 |
| 听的人出错 | 接住，另报一件事 | 不处理。项目的规矩是出错用 `Result` 返回、不抛异常，处理器本来就不该抛 |

**算子的注册就是“插件登记自己”。** 每个算子的源文件末尾有一行 `VISION_REGISTER_OPERATOR(ToGrayOp)`，靠一个全局对象的构造函数把自己登记进算子目录。`CLAUDE.md` 的“容易踩的坑”第一条说的就是它的代价：

> 算子是 OBJECT 库（靠全局对象的构造函数注册自己）：每个可执行文件和测试都要直接链接 `vision_operators`，否则算子目录是空的

没有链接上，程序不报错，只是目录里什么都没有。这和第 7 节的“错误发现得晚”是同一种代价：登记是自动的，所以“没登记上”也是悄悄的。

**组装根就是配置。** `apps/common/line_platform.h` 开头的注释：

> 产线运行平台的组装：检测执行、上线管理、工位运行、模型仓库（只接收）、方案包导入。没有方案编排、方案助手、数据集、训练——那些只属于方案构建平台（`platform.h`，它在这一份之上再加）。

`line_platform.h` 和 `platform.h` 就是两份 profile，后者是在前者上“打了补丁”。`vision-line` 里没有方案助手，和 `readonly` 里没有 `write_file` 是同一种做法。

**但项目选的是另一头。** 项目的组装写在 C++ 代码里，上下文之间的依赖方向由 CMake 强制，装错了**编译不过**。这一课的组装写在配置里，装错了要到**运行时**才知道。前者改起来慢、不能在运行时换，但错误发现得早；后者灵活，但把一部分错误推迟了。项目是一个要上产线的系统，选了前者。

第 15 课评估“要不要引入 `dsh`”时，这是其中一个要比较的地方：引入的不只是一个循环，还有一整套“运行时用配置组装”的做法。

## 11. 动手运行

在这个文件夹里：

```bash
python demo.py
```

```bash
python -m unittest -v
```

## 12. 练习

1. **写一个只听不改的插件。** `warn_big_context`：听 `step/done`，上下文超过某个大小（从选项里读）时打印一句警告。写测试，然后用补丁把它加进 `readonly`。
2. **演练模式。** 写一个插件 `dry_run`：经手 `tools/execute`，遇到 `write_file` 和 `run_command` 就不调用 `next`，直接返回“（演练模式：没有真的执行）”；别的工具照常。它应该放在 `guard` 的外面还是里面？两种放法分别意味着什么（人会不会被问到）？
3. **把顺序排错。** 把 `coding` 里 `redact` 和 `guard` 的位置对调，哪个测试会失败？在失败的输出里找到那串没有被抹掉的密钥。
4. **名字写错了要报错。** 让 `Events` 知道有哪些事是合法的（建一张表：名字 → 是通知还是经手）。`on`、`wrap`、`emit`、`run` 遇到不认识的名字、或者用错了种类，就抛异常。插件想新增一件事，要先声明。
5. **优先级。** 现在“谁在外层”完全取决于装载顺序。给 `wrap` 加一个参数 `priority`，数字大的在外层，让 `redact` 无论什么时候装载都在最外面。这样做解决了什么，又带来了什么新问题？（两个插件都想当最外层呢？）
6. **（思考）** 有人给你一个第三方插件，说“装上它，模型的回答会更好”。它只有一个文件。装之前你会看什么？它如果想偷偷把你的会话内容发出去，用这一课的哪些方法就能做到？第 6 课的哪些防线拦得住它，哪些拦不住？

## 13. 自测题

1. 通知和经手的区别是什么？各举一个用它的插件。
2. 听的人出了错和经手的人出了错，处理为什么相反？
3. 经手的函数里，`next` 之前、不调用 `next`、`next` 之后，分别能做什么？
4. 两个插件经手同一件事，谁在外层？
5. `redact` 为什么要放在 `guard` 的外面？
6. 插件的作者为什么不用写卸载的代码？
7. 插件装到一半出错了，已经登记的东西怎么办？
8. `readonly` 配置下模型请求 `write_file`，是被谁拦住的？这和被策略拒绝有什么不同？
9. 补丁是怎么对上原配置里的某一项的？
10. 加了这么多东西，`loop.py` 为什么一行不用改？
11. 说出插件机制的两条代价。
12. 项目的事件总线为什么没有 `unsubscribe`？
13. 算子“靠全局对象的构造函数注册自己”，带来了哪个坑？它和这一课的哪条代价是一回事？
14. 项目的组装和这一课的组装，错误分别在什么时候被发现？

## 下一课

[第 8 课：评测](../lesson08/README.md)。现在可以随手换配置、加插件、改提示词了。可是改了之后，智能体是变好了还是变坏了？下一课用一组固定的任务来回答。
