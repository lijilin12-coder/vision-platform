# 19 界面上的方案助手

> 状态：**草案，还没有实现**（2026-11-30）。对应需求 AST-02、04、06、07、08 里“人怎么用”的那一半。
> 方案助手本身的设计在 [07](07-recipe-assistant.md)，这一篇只讲：怎么让它能在界面上用。
> §9 是**请确认的决定**，动手写代码之前要先定下来。

## 1. 要解决什么

方案助手（[07](07-recipe-assistant.md)）已经能用了，但只能从命令行用：

```bash
vision-cli assist run 任务书.json --advisor search
```

命令行的用法是“写一个任务书文件 → 等它跑完 → 读一大段报告 → 再敲一条命令采纳”。这对演示和日常使用都不方便：

- 任务书要手写 JSON，基准图集和工作流的 ID 要自己查
- 跑的过程中什么都看不到，只能等
- 报告是一大段文字，“调参集全对、盲测集错了一半”这种最要紧的信息不显眼

目标：界面上多一个**方案助手**页面，在上面填任务书、看着它一轮一轮地调、读报告、决定采纳还是放弃。

助手的定位不变（07 §1）：**副驾驶，不是自动驾驶**。界面上助手仍然不能发布；采纳是人点的按钮（A8）。

## 2. 用起来是什么样

顶上的导航多一项：方案编辑 | **方案助手** | 上线包 | 工位。

```
┌──────────────┬──────────────────────────────────────────────────────┐
│ 会话          │  （右边是下面两种画面之一）                             │
│ ──────────── │                                                      │
│ [新的任务书]   │  A. 任务书表单        还没开始时                       │
│              │  B. 会话的详情        进行中：逐轮的表格，隔一秒更新一次   │
│ ● 亮斑 进行中  │                      结束后：报告 + 采纳 / 放弃         │
│ ✓ 亮斑 已采纳  │                                                      │
│ ✗ 宽度 没达标  │                                                      │
└──────────────┴──────────────────────────────────────────────────────┘
```

### A. 任务书表单

| 填什么 | 怎么填 | 对应任务书的 |
|---|---|---|
| 要检测什么 | 一段文字 | `goal` |
| 基准图集 | 下拉框。旁边显示“16 个用例：合格 8、不合格 8；标准：漏检 ≤ 0……” | `goldenSetId` |
| 工作流 | 下拉框。选中后下面显示它的说明、节点的顺序、有哪些可调项和范围 | `workflowId` |
| 顾问 | 下拉框：参数搜索（不用大模型）；启动服务时配置的大模型（见 §4.2） | 新增，见 §4.2 |
| 数据外发 | **只有选了大模型顾问才出现**：不发图像（默认）/ 发缩略图 / 发原图。选后两种时，下面用一句话写明图像会发到哪个地址 | `dataSharing` |
| 预算 | 最多几轮、最长多少秒、加固几轮。都有默认值，折叠起来 | `maxRounds`、`maxSeconds`、`hardeningRounds` |
| 盲测集 | 留出百分之多少，默认 30% | `blindFraction` |

点**开始**。任务书有问题（比如基准图集里只有合格的）时，后端拒绝，页面显示后端给的原因——和编辑器一样，**规则在后端**。

### B. 会话的详情

**进行中**：上面一行是状态（“调参阶段，第 5 轮 / 最多 30 轮，已用 12 秒”）和一个**取消**按钮；下面是逐轮的表格，新的一轮出现在最上面：

| 轮 | 阶段 | 改了什么 | 顾问的理由 | 结果 | 漏检 / 误报 / 出错 |
|---|---|---|---|---|---|
| 5 | 调参 | `bin.value` 180 → 200 | 灰尘的亮度在 190 左右，阈值提到它上面 | 保留 | 0 / 0 / 0 ✅ 达标 |
| 4 | 调参 | `blob.minArea` 1 → 5000 | …… | 被拒绝：超出范围 1～2000 | — |
| 3 | 调参 | `bin.value` 150 → 180 | …… | 回退（没有变好） | 0 / 3 / 0 |

**结束后**：表格上面多出报告。报告按“给人做决定”来排（07 §8.3），最要紧的放最前面：

1. **一句话结论**：达标了没有；为什么结束（达标 / 预算用完 / 顾问建议结束 / 被取消 / 出错）
2. **调参集和盲测集并排**：各自的漏检、误报、出错。两边差得多时，用醒目的颜色提示“可能只是适应了调参集”
3. **稳健性检查**：一张小表，每种扰动（变亮、变暗、加噪声）过没过；有加固时和“刚达标时”并排
4. **最终的参数**：每个可调项从多少调到了多少
5. **提示和已知的局限**（`notes`）
6. 一个链接：**下载完整报告**（Markdown，和命令行里看到的一样）

下面三个按钮：

| 按钮 | 做什么 |
|---|---|
| **在编辑器里查看** | 切到“方案编辑”，打开候选方案。可以选一幅图像运行，逐个节点看中间结果 |
| **采纳** | 候选方案变成一份普通的草稿。提示里写明：要用于生产，还得自己发布、做成上线包、通过验收 |
| **放弃** | 会话记为已放弃 |

## 3. 现在的后端差在哪里

界面只能通过 HTTP 和平台说话，而 `vision-runtime` 还没有助手的接口。不只是“加几个接口”这么简单，因为应用服务 `AssistService` 是按命令行的用法写的：

| # | 现在 | 界面需要 | 为什么现在的不行 |
|---|---|---|---|
| ① | `run()` 一次调用跑到底才返回（默认最长 300 秒，用大模型会更久） | 马上返回，之后能问“到第几轮了” | 一个 HTTP 请求不能挂几分钟；人也要看到进度 |
| ② | 跑起来就停不下来 | 取消 | 需求 AST-04 写了“可以随时取消”，聚合里也有“被取消”这个结束原因，但 `run()` 没有地方接收“请停下” |
| ③ | 顾问在构造 `AssistService` 时就定死了 | 每次会话选一个 | 服务是一直开着的，不能为了换顾问重启 |
| ④ | `SessionView` 里只有总数和一整段 Markdown 报告 | 每一轮的内容、报告里的各个数字 | 表格和并排对比要的是数据，不是一段文字 |
| ⑤ | 工作流只能列出 ID | 名字、说明、可调项 | 下拉框里不能只显示 `bright-spot` |
| ⑥ | 工作流只能用命令行从文件导入 | 界面上也能导入 | 新的数据目录里一个工作流都没有，下拉框是空的，走不下去 |

第 ③ 条在现在的代码里已经露出来了：命令行的 `assist list / show / adopt / abandon` 根本用不到顾问，却不得不造一个叫 `nobody` 的假顾问才能构造服务（`apps/cli/assist_commands.cpp`）。

## 4. 设计

### 4.1 在后台运行：`AssistRunner`

和工位的“持续运行”是同一个办法（`apps/common/station_runner.h`）：**应用服务不管线程，由组装根那一层开一个后台线程去调用它。**

```
浏览器          HTTP 接口层              AssistRunner（新，apps/common）        AssistService（应用层）
  │  POST 会话      │                         │                                    │
  │───────────────>│  start(任务书, 顾问)      │                                    │
  │                │────────────────────────>│  开一个线程 ───── run(任务书, 顾问, 监视器) ─>│
  │                │                         │                                    │ 检查任务书、搭候选方案
  │                │                         │<──── 监视器.sessionStarted(会话 ID) ──│
  │  201 会话 ID    │<────────────────────────│                                    │ 一轮、一轮……每轮存一次
  │<───────────────│                         │                                    │
  │  GET 会话（隔一秒问一次）                   │                                    │
  │───────────────>│  getSession(ID) ────────────────────────────────────────────>│ 从仓储里读
  │  POST 取消      │                         │                                    │
  │───────────────>│  cancel(ID)────────────>│  把“请停下”记下来                     │
  │                │                         │<──── 监视器.cancelRequested()？ ─────│ 每一轮开始前问一次
```

**应用层的改动**（`core/contexts/assistant/application`）：

```cpp
// 一次会话运行期间，外面的人和它打交道的两个口子。两个函数都有默认实现，命令行不用管它。
class RunMonitor {
public:
    virtual ~RunMonitor() = default;
    // 任务书检查通过、候选方案搭好、会话第一次存进仓储之后调用一次。
    // 在这之后，别的线程就可以用 getSession(sessionId) 看进度了
    virtual void sessionStarted(const std::string& sessionId) {}
    // 每一轮开始之前问一次。返回 true：会话以“被取消”结束，然后照常做盲测、出报告
    virtual bool cancelRequested() { return false; }
};

class AssistService {
public:
    // 构造函数里不再有顾问
    AssistService(WorkflowRepository&, AssistSessionRepository&, CandidateEditor&, TrialRunner&, GoldenCases&, EventPublisher&);

    // 顾问改成每次运行时给；monitor 可以不给
    Result<SessionView> run(const AssistRequest& request, RecipeAdvisor& advisor, RunMonitor* monitor = nullptr);
    // adopt、abandon、getSession、listSessions 不变
    // 新增：工作流的清单（见 4.3）
};
```

为什么是“监视器”，而不是把 `run()` 拆成“开始”和“走一轮”两个函数让外面来循环：循环是助手最核心的逻辑（07 §3“循环是我们的”），它现在完整地待在应用服务的一个函数里，从头读到尾就能看懂。拆开的话，循环中间的状态（候选方案里节点的 ID 对应工作流里的哪个名字、目前最好的那次的观察结果）都得另外存起来再读回来，改动大得多，也更容易出错。

**`AssistRunner`**（新，`apps/common/assist_runner.h`）做四件事：

1. `start(任务书, 顾问 ID)`：开线程调 `run()`，等到 `sessionStarted` 或者 `run()` 失败再返回。所以任务书的错误（找不到工作流、调参集是空的……）**当场**就能告诉界面，不用等轮询
2. `cancel(会话 ID)`：记下“请停下”
3. `isRunning(会话 ID)`：这个会话是不是正由本进程的线程在跑
4. 析构时：请求取消，等线程结束。它是 `ApiServer::Impl` 的成员，和 `StationRunner` 放在一起，比平台先销毁

**同一时间只跑一个会话。** 已经有一个在跑时，`start` 返回 `assistant.busy`“已经有一个助手会话在运行，等它结束或者取消它”。理由：一次会话要把调参集反复跑几十上百遍，两个同时跑只会互相拖慢；用大模型时还要花钱；界面也简单——进行中的最多一个。

**取消在两轮之间生效。** 一轮进行到一半（比如正在等大模型回答）不会被打断，要等这一轮结束。取消之后照常做盲测集评估、稳健性检查、出报告（07 §5 的规则：“会话结束，无论什么原因”都要出报告），所以取消得到的是“到目前为止最好的候选方案 + 它的报告”，仍然可以采纳。

**这些不是新的领域规则。** “同时只跑一个”“服务重启后怎么办”说的是这个进程怎么安排线程，不是检测方案的业务规则，所以写在 `AssistRunner` 里，没有编号。会话本身的规则（A1～A12）一条都没有变，仍然在聚合里。

### 4.2 顾问怎么选

| 顾问 ID | 是什么 | 什么时候有 |
|---|---|---|
| `search` | 参数搜索顾问：不用大模型，什么都不外发 | 总是有 |
| 配置文件的名字，例如 `llm.claude` | 大模型顾问 | 启动服务时用 `--llm <配置文件>` 给了（可以给多个） |

```bash
VISION_LLM_API_KEY=…  ./build/apps/vision-runtime --data ./vision-data --llm samples/assistant/llm.claude.json
```

- 配置文件的格式和命令行 `assist run --llm` 用的是同一个（地址、模型名、密钥在哪个环境变量里）
- **密钥只从环境变量读**，和命令行一样：不进配置文件、不进日志、不进会话记录、不进 HTTP 的回复
- **界面上不能填地址和密钥，只能从启动时配置好的里面选。** 这个服务没有登录（[13](13-two-programs.md) §5）。如果允许通过 HTTP 提交“把数据发到这个地址”，那么任何能访问这个端口的程序都能让服务把基准图集的图像发到它指定的地方。地址由启动服务的人决定，界面只能选
- 环境变量没设的大模型顾问也列出来，但标成“不可用”并写明原因（“环境变量 VISION_LLM_API_KEY 没有设置”），这样人知道差在哪
- 和大模型的全部往来照旧另存一个文件（`<会话>.llm.json`），事后可以核对到底发出去了什么
- 脚本顾问不在 HTTP 上提供：它是给单元测试用的。HTTP 接口的测试和界面的端到端测试都用 `search`——它不联网，每次结果一样

数据外发策略（A9）仍然由聚合在把内容交给顾问之前检查，界面只是把选项和后果摆清楚。

### 4.3 应用层要多交出哪些数据

`api.h` 不能包含领域层的头文件，所以这些都是应用层自己的 DTO，由应用服务从聚合翻译过来。

**`SessionView` 增加**（原有的字段都留着）：

| 字段 | 内容 |
|---|---|
| `goal`、`goldenSetId`、`workflowId`、`workflowName`、`dataSharing` | 任务书的内容，给列表和详情的标题用 |
| `maxRounds`、`maxSeconds`、`maxHardeningRounds` | 预算，用来显示“第 5 轮 / 最多 30 轮” |
| `startedAtMs` | 开始的时间。会话聚合要新记这一项；以前的会话记录里没有，显示为空 |
| `phase` | `tuning` 调参 / `hardening` 加固 / `finishing` 循环结束了、正在做盲测和报告 / `done` |
| `tunables` | 每个可调项：名字、范围、初始值、现在最好的值、给人看的说明 |
| `rounds` | 每一轮（见下表） |
| `baseline`、`tuning`、`blind` | 三次评估：初始参数的、最好的候选方案在调参集上的、在盲测集上的（没做时为空） |
| `robustness`、`robustnessWhenFirstMet` | 稳健性检查的结果：最终的、刚达标时的 |
| `valuesWhenFirstMet` | 刚达标时的参数 |

每一轮（`RoundView`）：

| 字段 | 内容 |
|---|---|
| `index`、`hardening`、`seconds` | 第几轮、是不是加固阶段、用了多久 |
| `changes` | 提议改什么：可调项的名字、改之前的值、想改成的值 |
| `rationale` | 顾问给的理由 |
| `outcome` | `applied` 已应用 / `rejected` 被拒绝 / `finished` 顾问建议结束 / `abandoned` 这一轮没做完会话就结束了 / `pending` 正在进行 |
| `rejectReason` | 被拒绝的原因 |
| `decision` | `kept` 保留 / `rolled-back` 回退 / `none` |
| `evaluation` | 这一轮的评估（被拒绝的没有） |
| `robustnessFailed` | 稳健性检查里有几项没过；没做是 -1 |

盲测集的结果可以给**人**看——A3 说的是**顾问**看不到。并且盲测只在循环结束之后才做（A7），进行中 `blind` 一直是空的。

**工作流**：`AssistService` 新增 `listWorkflows()`，返回每个工作流的 ID、版本、名字、说明、节点（名字和用的算子）、可调项、稳健性检查、模板槽。再加 `importWorkflow(JSON 文字)`：检查（工作流聚合自己的不变量）通过之后存进数据目录。

### 4.4 HTTP 接口

都在 `/api/assist/` 下面。出错时照旧是 `{"code", "message"}`，状态码的规矩不变（[http-api](../dev/http-api.md) §1）。

| 请求 | 请求体 | 说明 |
|---|---|---|
| `GET /api/assist/workflows` | | 全部工作流（4.3 里的内容） |
| `POST /api/assist/workflows` | 工作流的 JSON（格式见 `samples/workflows/`） | 导入一个工作流。同一个 ID 再导入就是替换 |
| `GET /api/assist/advisors` | | 能选的顾问：`id`、`name`、`external`（是不是会把数据发到本机之外）、`endpoint`（发到哪个地址，只有主机名）、`available`、`unavailableReason` |
| `GET /api/assist/sessions` | | 会话的列表，新的在前。每个只有摘要：`sessionId`、`goal`、`workflowName`、`advisor`、`status`、`running`、`endReason`、`rounds`、`tuningMeetsCriteria`、`startedAtMs` |
| `POST /api/assist/sessions` | `{"goal", "goldenSetId", "workflowId", "advisorId", "dataSharing", "maxRounds", "maxSeconds", "hardeningRounds", "blindFraction", "seed"}`，前四个之外都可以不给 | 开始一次会话。回复 201 和会话（这时 `running` 是 `true`）。任务书有问题：422 和原因。已经有一个在跑：422 `assistant.busy` |
| `GET /api/assist/sessions/{id}` | | 会话的全部内容（4.3），外加 `running`、`cancelRequested`、`candidateRecipeId`。界面在会话进行中隔一秒问一次 |
| `POST /api/assist/sessions/{id}/cancel` | | 请求取消。回复会话（`cancelRequested` 变成 `true`；真正停下要等这一轮结束）。不在运行：422 `assistant.not_running` |
| `POST /api/assist/sessions/{id}/adopt` | | 采纳（A8）。会话还没结束、已经处理过：422，原因是聚合给的 |
| `POST /api/assist/sessions/{id}/abandon` | | 放弃。**还在运行时拒绝**（422 `assistant.still_running`“先取消，等它停下来”） |
| `GET /api/assist/sessions/{id}/report` | | 完整的报告，Markdown 文字（`text/markdown`） |

两点说明：

- **“还在运行时不能放弃”** 是 `AssistRunner` 拦的，不是领域规则。聚合本来允许放弃一个进行中的会话（等于取消 + 放弃）。但现在会话在后台线程的内存里，HTTP 这边从文件里读出一份来改了再存，会被后台线程下一轮的保存盖掉。所以分成两步：先取消，停下来之后再放弃
- **`running` 和 `status` 是两回事。** `status` 是会话记录里写的（进行中 / 已结束 / 已采纳 / 已放弃）；`running` 是“这个进程里有没有线程正在跑它”。服务在会话进行中被关掉再启动，就会出现 `status` 是进行中、`running` 是 `false`——界面显示成 **“已中断”**，只能放弃（聚合的 `abandon()` 本来就处理这种情况）。不做“接着跑”：循环中间的状态没有存

**方案列表也要改一处。** 助手一开始就会建一个叫“助手候选 - 亮斑检测”的方案，它是一个真的方案，会出现在 `GET /api/recipes` 里。跑几次助手，编辑器的“打开方案”下拉框里就全是候选方案了；而且人在助手运行的时候打开它改两下，助手的评估就对不上了。做法：

- `GET /api/recipes` 的每一项多一个字段 `candidateOf`：如果它是某个**还没被采纳**的会话的候选方案，这里是那个会话的 ID；否则是 `null`
- 编辑器的下拉框**不列出** `candidateOf` 不为空的方案。要看候选方案，从助手页面点“在编辑器里查看”
- 采纳之后 `candidateOf` 变成 `null`，它就出现在下拉框里了——这正是“采纳”在界面上的含义

“哪些方案是候选方案”要同时问方案编排和方案助手两个上下文，所以这段拼接写在组装根（`apps/common`），两个上下文互相不认识。

### 4.5 界面

按现有的分工（[web/README](../../web/README.md)）：

| 文件 | 内容 |
|---|---|
| `src/platform/types.ts` | 加 `Workflow`、`Advisor`、`AssistSession`、`AssistRound`、`AssistSummary`、`NewAssistSession` |
| `src/platform/PlatformClient.ts` | 加 `listWorkflows`、`importWorkflow`、`listAdvisors`、`listAssistSessions`、`startAssistSession`、`getAssistSession`、`cancelAssistSession`、`adoptAssistSession`、`abandonAssistSession`、`assistReportUrl` |
| `src/platform/HttpPlatformClient.ts` | 上面这些的 HTTP 实现（仍然是唯一调用 `fetch` 的文件） |
| `src/platform/FakePlatformClient.ts` | 假的实现：一个“每问一次就往前走一轮”的假会话，给单元测试用 |
| `src/assistant.ts`（新） | 页面的状态和操作，带单元测试 `assistant.test.ts` |
| `src/components/AssistantPage.vue`（新） | 只做显示 |
| `src/App.vue` | 导航加一项；“在编辑器里查看”时切到编辑页并打开那个方案 |
| `src/editor.ts` | 方案列表里去掉 `candidateOf` 不为空的；打开一个没采纳的候选方案时显示一条提示（见 §8） |

`assistant.ts` 里的状态：

```ts
interface AssistantState {
  workflows: Workflow[];
  advisors: Advisor[];
  goldenSets: GoldenSet[];
  sessions: AssistSummary[];      // 左边的列表
  form: NewAssistSession;         // 正在填的任务书
  current: AssistSession | null;  // 右边显示的会话
  starting: boolean;
  error: string | null;
}
```

- **轮询**：`current.running` 为真时隔一秒取一次 `getAssistSession`，变成假就停。做法和 `stations.ts` 一样（那边是隔半秒）；离开页面时停掉定时器
- **给人看的文字写成纯函数**（和 `releases.ts` 里的 `verdictLine` 一样），可以单独测试：`roundResultText(round)`（“保留” / “回退（没有变好）” / “被拒绝：……”）、`endReasonText(session)`、`overfitWarning(session)`、`changeText(change)`（“`bin.value` 180 → 200”）
- **顾问的理由只当纯文字显示。** 理由是大模型写的，是从外面来的内容，不能当成 HTML 放进页面。同样的原因，页面上的报告是用 4.3 的数据画出来的，**不把 Markdown 报告渲染成 HTML**；完整的 Markdown 作为文件下载
- 有模板槽的工作流在下拉框里是灰的，旁边写“需要匹配模板，现在只能用命令行”（见 §9 第 6 条）

### 4.6 命令行

行为不变。跟着接口改两处：`assist run` 把顾问传给 `run()` 而不是构造函数；`assist list / show / adopt / abandon` 去掉那个 `nobody` 假顾问。`Platform` 里可以直接放一个 `AssistService assist`，命令行和 HTTP 共用。

## 5. 对已有东西的影响

| 改的地方 | 影响 |
|---|---|
| `AssistService` 的构造函数和 `run()` 的参数 | 用到它的地方都要跟着改：`apps/cli/assist_commands.cpp`、`tests/assistant_integration_test.cpp`、`tests/llm_advisor_test.cpp`（如果它构造了服务） |
| `SessionView` 加字段 | 只加不改，已有的代码不受影响 |
| 会话聚合多记一个开始时间 | 会话记录的 JSON 多一个字段。以前的记录读得进来，时间是空的 |
| `run()` 在搭好候选方案之后**立刻**存一次（现在是做完初始评估才存） | 为了能尽早把会话 ID 交给界面。多存一次，别的不变 |
| `GET /api/recipes` 多一个 `candidateOf` 字段；界面的下拉框不列候选方案 | 以前跑过助手留下的、没采纳的候选方案，会从编辑器的下拉框里消失（从助手页面仍然能打开）。命令行的 `recipe list` 不变 |
| `vision-runtime` 多一个 `--llm` 选项 | 不给就只有参数搜索顾问 |
| `vision-line` | 不受影响：产线运行平台里没有助手（07 §1、ADR-28），这次也不会有 |

## 6. 测试

| 层 | 测什么 |
|---|---|
| 应用层（`assistant_integration_test.cpp`） | `sessionStarted` 正好被调用一次，这时 `getSession` 已经能取到；`cancelRequested` 返回 true 之后会话以“被取消”结束，**并且有报告、盲测集正好评估了一次**（A7）；`SessionView.rounds` 和聚合里的轮次一一对应；被拒绝的轮次带着原因 |
| `AssistRunner`（新的测试） | 任务书有错时 `start` 当场返回错误；一个在跑时第二个被拒绝；取消之后线程结束；还在跑时销毁 `AssistRunner` 不会卡死、不会崩。用一个“每一轮先等信号”的假顾问来控制节奏，不靠 `sleep` |
| HTTP（`http_api_test.cpp`） | 导入工作流 → 列出来；开始会话 → 轮询到结束 → 报告里有数字 → 采纳 → 方案出现在 `GET /api/recipes` 里且 `candidateOf` 是 `null`；采纳之前 `candidateOf` 是会话 ID；还在跑时放弃被拒绝；找不到的会话是 404。用 `search` 顾问 |
| 界面单元测试（`assistant.test.ts`） | 对着假的后端：开始之后开始轮询、结束后停止；后端拒绝时显示原因；几个纯函数的文字；选大模型顾问时才出现数据外发；有模板槽的工作流不能选 |
| 端到端（`web/e2e`） | 真的浏览器 + 真的 `vision-runtime`：用 `vision-cli golden sample` 造一个基准图集 → 界面上导入工作流、填任务书、开始 → **等到**出现报告 → 采纳 → 切到编辑器，下拉框里有这个方案 |

这次改了并发的代码（新的后台线程），所以 Linux 上要另外用 ASan 和 TSan 各跑一遍。

## 7. 分几步做

一步一个 PR，每一步做完都是能用、能测的：

| 步 | 内容 | 做完之后 |
|---|---|---|
| ① | 应用层的改动（4.1、4.3）+ 命令行跟着改（4.6）| 命令行和以前一样用；测试能看到逐轮的数据、能取消 |
| ② | `AssistRunner` + HTTP 接口（4.2、4.4）+ `--llm` 选项 + 更新 [http-api](../dev/http-api.md) | 用 `curl` 能走完一次会话 |
| ③ | 界面（4.5）+ 端到端测试 + 更新 [web-demo](../dev/web-demo.md)、[web/README](../../web/README.md)、[07-backend-mvp](../07-backend-mvp.md) | 浏览器里能用 |

## 8. 这次不做的

- **带匹配模板的工作流**（07 §8.5）。它需要在界面上“从某个节点输出的图像上框一块”，而这时候候选方案还没搭出来，后端要先有“按工作流预览到某个端口”的能力。编辑器里用鼠标框模板本来也还没有，两件事一起做更合适
- **手工指定盲测集**：现在只能按比例留出。要做的话先要有“列出基准图集的用例和缩略图”的接口
- **每轮确认**（D7-5 里的可选项）：现在是一路做到出报告
- **让顾问选工作流**（D7-10 还没定）：现在必须由人选
- **中断的会话接着跑**
- **采纳时改名、记录来源。** 采纳之后方案还叫“助手候选 - ……”，界面上还不能改方案的名称。AST-07 说的“采纳后的方案记录来源”现在后端也没有做（方案编排那边没有这个字段），这次不补
- **放弃之后删掉候选方案。** 方案编排还没有“删除方案”；放弃的候选方案留在数据目录里，只是不出现在下拉框里
- **不拦着人改没采纳的候选方案。** 从助手页面打开候选方案之后，人是可以改它的；改了之后报告就和方案对不上了。这次只在编辑器里显示一条提示（“这是助手会话的候选方案，还没有采纳。改动之后，助手的报告就不再对得上它”），不上锁
- **命令行和服务同时用一个数据目录跑助手**：命令行正在跑的会话，在界面上看起来是“已中断”。不处理
- 训练、模型仓库、方案包的页面

## 9. 请确认的决定

| # | 决定 | 我的建议和理由 | 另一种做法 |
|---|---|---|---|
| 1 | 后台运行放在哪 | 放在组装根的 `AssistRunner`，应用服务只多一个“监视器”参数（4.1）。和工位的持续运行是同一个思路；循环仍然完整地待在一个函数里 | 把 `run()` 拆成“开始 / 走一轮”，线程在外面循环。更灵活（能做每轮确认、中断后接着跑），但要把循环中间的状态都存下来，改动大 |
| 2 | 顾问从构造函数挪到 `run()` 的参数 | 挪。这要改已有的接口，但现在的写法已经逼着命令行造假顾问了 | 不动服务，HTTP 层每次会话临时构造一个 `AssistService` |
| 3 | 同时能跑几个会话 | 一个。第二个被拒绝并说明原因 | 排队；或者不限 |
| 4 | 取消什么时候生效、之后怎样 | 两轮之间生效；取消后照常做盲测、出报告，仍然可以采纳。代价：正在等大模型回答时，取消（以及关服务）最长要等一次调用的超时时间（配置里的 `timeoutSeconds`） | 取消就直接丢弃，不出报告 |
| 5 | 大模型在哪里配置 | 只能在启动服务时用 `--llm` 给，密钥只从环境变量读；界面只能选，不能填地址和密钥。因为服务没有登录，不能让 HTTP 请求决定“把图像发到哪” | 界面上填地址和密钥，存在数据目录里。方便，但要先有登录 |
| 6 | 第一版不支持带模板槽的工作流、不能手工指定盲测集 | 先不做（§8）。五个示例工作流里有四个不受影响 | 这次一起做：要多一个预览接口和一个框选的组件，大约多一个 PR |
| 7 | 没采纳的候选方案不出现在编辑器的下拉框里 | 藏起来，只能从助手页面打开（4.4）。“采纳”在界面上就有了看得见的含义 | 照常列出，名字前面标“候选”。简单，但跑几次之后下拉框很乱，也容易误改 |
| 8 | 服务重启时进行到一半的会话 | 显示“已中断”，只能放弃 | 启动时自动把它们记成“出错结束”并补一份报告 |
| 9 | 页面上的报告怎么显示 | 用结构化的数据画表格；Markdown 只提供下载。大模型写的理由只当纯文字显示 | 引入一个 Markdown 渲染库。那就必须同时做好过滤，防止外面来的文字变成页面上的脚本 |

顺带一个需要知道、但不用现在决定的：07 里的 D7-14（加固默认 8 轮、“更稳”的比较顺序）还标着“待你确认的细节”。界面上“加固几轮”的默认值会直接用它的 8。
