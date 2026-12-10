# 第 2 课：大模型只是一个函数

> 预计用时：2 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

## 这一课要回答的问题

第 0 课说“大模型只是一个文字进、文字出的函数”。这一课把这句话写成代码，然后回答：

1. 这个函数的输入和输出具体是什么样子？
2. “模型不记事”是什么意思？那它为什么看起来记得上一句话？
3. 不记事带来什么代价？
4. 测试 harness 的时候不想用真的模型，怎么办？

## 1. 把“函数”写出来

[`model.py`](model.py) 的开头：

```python
@dataclass
class Message:
    role: str   # 谁说的，只有三种："system"、"user"、"assistant"
    text: str

@dataclass
class Reply:
    text: str
    stop: str = "end"        # 为什么停下："end" 说完了；"length" 到了长度上限，话没说完
    input_tokens: int = 0    # 这一次读了多少 token
    output_tokens: int = 0   # 这一次写了多少 token

class Model(Protocol):
    def reply(self, messages: list[Message]) -> Reply: ...
```

**模型的接口只有一个方法：交给它一串消息，它还回一次回答。** 没有“开始对话”“结束对话”，没有“记住这个”。后面每一课的 harness 都只通过这个接口和模型打交道。

## 2. 消息和三种角色

| 角色 | 是谁说的 | 例子 |
|---|---|---|
| `user` | 用户 | “测试为什么失败？” |
| `assistant` | 模型自己（之前的回答） | “我来看一下测试的输出。” |
| `system` | harness 替用户加的说明，叫**系统提示词**。放在最前面，用户一般看不到 | “你是一个编程助手。用中文回答。” |

系统提示词是 harness 影响模型的主要手段。第 0 课说过，Claude Code 每次开始会话都把 `CLAUDE.md` 交给模型；它走的就是这条路。

运行 `python chat.py`，第三段演示给玩具模型加了一条系统提示词：

```
== 加一条系统提示词 ==
你：我叫小林
模型：你好，小林。喵
你：我叫什么？
模型：你叫小林。喵
```

用户没有说过“喵”。是 `Conversation` 在消息列表的最前面放了一条 `Message("system", "每句话的结尾加上“喵”。")`。

## 3. 模型不记事

`model.py` 里有一个**玩具模型**（`ToyModel`）。它只会聊名字，用几条写死的规则回答。它和真的大模型有一个重要的共同点：**回答完全由收到的消息算出来，对象里什么都不存**（它连 `__init__` 都没有）。

`python chat.py` 的前两段演示，问的是同样的三句话：

```
== 每次把全部对话交给模型 ==
你：我叫小林
模型：你好，小林。
你：今天天气不错
模型：我只会聊名字。
你：我叫什么？
模型：你叫小林。

== 每次只把最新的一句交给模型 ==
你：我叫小林
模型：你好，小林。
你：今天天气不错
模型：我只会聊名字。
你：我叫什么？
模型：我不知道你叫什么。
```

模型是同一个。区别在调用它的那一方，[`chat.py`](chat.py) 的 `Conversation`：

```python
def ask(self, text: str) -> str:
    self.messages.append(Message("user", text))

    to_send = self.messages if self.remember else self.messages[-1:]
    reply = self.model.reply(to_send)

    self.messages.append(Message("assistant", reply.text))   # 模型的回答也要记下来
    return reply.text
```

- 第一段：每次把 `self.messages`（从头到现在的全部消息）交给模型。模型在收到的消息里往回找，找到了“我叫小林”。
- 第二段：每次只交最新的一句。第三次调用时，模型收到的只有“我叫什么？”，它无从知道。

所以：

> **“记性”不在模型里，在调用它的程序里。** 模型看起来记得上一句话，是因为程序每次都把之前的全部对话从头再交给它一遍。

注意连**模型自己说过的话**也是程序交回给它的（`assistant` 那些消息）。模型说完一句话，对它来说这件事就结束了；下一次调用，它要靠读消息才知道自己刚才说了什么。

这解释了几件平时会遇到的事：

- **开一个新会话，模型就什么都不知道了。** 新会话是一个新的、空的消息列表。Claude Code 之所以每次都要重新读 `CLAUDE.md`，原因在此。
- **可以“篡改历史”。** 消息列表在程序手里，程序交什么，模型就信什么。删掉几条、改写几条、把十条压缩成一条，模型都不会知道。第 5 课讲的“上下文压缩”靠的就是这一点。
- **记什么、怎么记，是 harness 的设计。** 这是 harness 要做的第一件事，第 5 课展开。

## 4. 代价：越聊越贵

每次都从头交一遍，那对话越长，每次交的就越多。`python chat.py` 的第四段演示：每个问题 50 个字符、每个回答 200 个字符，聊 8 轮。

```
== 对话越长，每次交给模型的越多 ==
第 1 次：交给模型    50 个字符，累计    50
第 2 次：交给模型   300 个字符，累计   350
第 3 次：交给模型   550 个字符，累计   900
第 4 次：交给模型   800 个字符，累计  1700
第 5 次：交给模型  1050 个字符，累计  2750
第 6 次：交给模型  1300 个字符，累计  4050
第 7 次：交给模型  1550 个字符，累计  5600
第 8 次：交给模型  1800 个字符，累计  7400
对话里真正新写的内容只有 2000 个字符；模型一共读了 7400 个字符，是它的 3.7 倍
```

每一轮比上一轮多读 250 个字符，所以累计读的量不是按轮数成正比增长，而是按**轮数的平方**增长：聊 80 轮的话，这个倍数会从 3.7 变成将近 40。

（真的模型按 **token** 计量，不按字符。一个 token 大约是一个词或半个词，每家模型的切法不同。这里没有分词器，用字符数代替：数值不一样，趋势一样。）

这带来两个硬约束：

| 约束 | 是什么 | harness 要做什么 |
|---|---|---|
| **钱和时间** | 模型服务按读了多少、写了多少 token 收费；读得越多也越慢 | 不要把用不着的东西交给模型 |
| **上下文窗口** | 每个模型一次能读的 token 有上限。超过了，服务会直接拒绝这次请求 | 快到上限时，必须丢掉或压缩一部分历史 |

智能体的对话比聊天长得多：读一个文件、运行一次测试，输出动辄几千行，全都要进消息列表。所以“每次交给模型什么”是 harness 里最花心思的地方之一。这是第 5 课的内容；这一课先记住问题是从哪里来的。

## 5. 模型是怎么写出回答的

把模型当黑盒子用之前，需要知道它的三个脾气。它们都来自同一个事实：**模型是一个 token 一个 token 地“接着往下写”的。** 它读完全部消息，算出下一个 token 最可能是什么，写下来；再把刚写的也算上，算下一个；如此反复，直到它写出一个表示“说完了”的特殊 token。（内部怎么算，见[推理教程第 8 课](../../inference/lesson08/README.md)。）

| 脾气 | 原因 | 对 harness 的影响 |
|---|---|---|
| **回答可能被截断** | 调用时要给一个“最多写多少 token”的上限。到了上限，话没说完也得停 | `Reply.stop` 就是为此准备的：`"length"` 表示话没说完，这时不能把半截回答当成完整的来用 |
| **同样的输入，回答不一定相同** | “下一个 token”不是固定取最可能的那个，而是按概率抽一个（[推理教程第 10 课](../../inference/lesson10/README.md)） | 不能指望“上次这样问是对的，这次也对”。也因此很难直接拿真的模型写测试 |
| **会一本正经地写出错的东西** | 它写的是“读起来最顺的下文”，不是“查证过的事实” | **模型的输出一律当成不可信的输入。** 这是第 3 课和第 6 课的出发点 |

## 6. 脚本模型：让测试可以重复

想测试 `Conversation`（以及后面几课的循环、工具、日志），用真的模型有四个麻烦：回答不确定、要花钱、要联网、慢。

办法是做一个假的模型。`model.py` 里的**脚本模型**（`ScriptedModel`）不管收到什么，依次说出事先写好的台词：

```python
model = ScriptedModel(["甲", "乙", "丙"])
```

它还做了一件对测试很有用的事：**把每次收到的消息都记在 `calls` 里。** 于是测试不仅能检查“harness 最后得到了什么”，还能检查“harness 到底交给了模型什么”。这一课最重要的测试就是这样写的（[`test_lesson02.py`](test_lesson02.py)）：

```python
def test_every_call_gets_the_whole_history(self) -> None:
    model = ScriptedModel(["甲", "乙", "丙"])
    conversation = Conversation(model, system="规则")
    conversation.ask("一")
    conversation.ask("二")
    conversation.ask("三")

    self.assertEqual(
        model.calls[2],            # 第三次调用时，模型收到的是：
        [
            Message("system", "规则"),
            Message("user", "一"),
            Message("assistant", "甲"),
            Message("user", "二"),
            Message("assistant", "乙"),
            Message("user", "三"),
        ],
    )
```

现在有了三个“模型”，它们没有共同的基类，都只是有一个 `reply` 方法（第 1 课讲的鸭子类型）：

| 模型 | 回答从哪里来 | 用来做什么 |
|---|---|---|
| `ScriptedModel` | 事先写好的台词 | 测试 |
| `ToyModel` | 几条写死的规则 | 演示“不记事” |
| `HttpModel`（下一节） | 网络上的一个真的大模型 | 真的用 |

`Conversation` 分不出、也不需要分出它拿到的是哪一个。

## 7. （可选）换成真的模型

这一节需要一个大模型服务的密钥。没有的话读一遍就可以，不影响后面的课。

真的大模型是网络上的一个服务，调用它就是发一个 HTTP 请求。[`openai_protocol.py`](openai_protocol.py) 实现的是“OpenAI 兼容”的 `chat/completions` 接口，DeepSeek、通义千问、智谱、Kimi 等服务都提供这种接口。

请求的内容是一段 JSON：

```json
{
  "model": "模型的名字",
  "max_tokens": 1024,
  "messages": [
    {"role": "system", "content": "规则"},
    {"role": "user", "content": "我叫小林"},
    {"role": "assistant", "content": "你好，小林。"},
    {"role": "user", "content": "我叫什么？"}
  ]
}
```

这就是第 1 节的 `list[Message]`，原样写成了 JSON。**接口本身就是“每次把全部消息发一遍”的形状**：这不是我们的示例偷懒，真的服务就是这样设计的。

回来的 JSON 里，要用的是这几处：

```json
{
  "choices": [{"message": {"content": "你叫小林。"}, "finish_reason": "stop"}],
  "usage": {"prompt_tokens": 31, "completion_tokens": 6}
}
```

`finish_reason` 是 `"length"` 时表示被截断了；`usage` 是这一次读了、写了多少 token。

代码分成两半：

| | 做什么 | 怎么测试 |
|---|---|---|
| `build_request`、`parse_reply` | 只做“数据 ↔ JSON”的转换，不碰网络 | 直接调用，比较结果 |
| `HttpModel` | 真的把请求发出去 | 测试里在本机起一个假的服务（`FakeService`），让它真的发一次 HTTP 请求 |

### 动手试

设置三个环境变量。地址和模型的名字以服务商的文档为准（例如 DeepSeek 的地址是 `https://api.deepseek.com`）。

Linux：

```bash
export HARNESS_BASE_URL="服务的地址"
export HARNESS_MODEL="模型的名字"
export HARNESS_API_KEY="你的密钥"
```

Windows PowerShell：

```powershell
$env:HARNESS_BASE_URL = "服务的地址"
$env:HARNESS_MODEL = "模型的名字"
$env:HARNESS_API_KEY = "你的密钥"
```

然后：

```bash
python chat.py talk
```

告诉它你的名字，聊几句别的，再问它你叫什么。然后退出，重新运行，直接问它你叫什么。

**关于密钥**：密钥就是钱。只放在环境变量里；不要写进代码，不要提交，不要贴到聊天里。`HttpModel` 报错时只带出服务返回的内容，不带出密钥（有一个测试专门检查这一点）。

**说明**：这部分代码是按接口的公开格式写的，用本机的假服务测试过；写这一课时没有用真的服务跑过。如果某一家服务的格式有出入，报错会是“看不懂模型服务的回复”，请告诉我。

## 8. 和项目的关系

打开 [`adapters/llm/include/vision/llm/chat_protocol.h`](../../../../adapters/llm/include/vision/llm/chat_protocol.h)：

```cpp
class ChatProtocol {
    virtual HttpRequest buildRequest(const ChatRequest& chat, int timeoutSeconds) const = 0;
    virtual Result<ChatReply> parseReply(const std::string& body) const = 0;
};

std::unique_ptr<ChatProtocol> makeAnthropicProtocol(ProtocolSettings settings);
std::unique_ptr<ChatProtocol> makeOpenAiCompatibleProtocol(ProtocolSettings settings);
```

- **同一个分法。** `buildRequest` / `parseReply` 就是这一课的 `build_request` / `parse_reply`：只做转换，不碰网络，所以项目的测试也是直接调用它们。
- **这就是第 0 课说的“模型适配”。** 不同厂家的接口格式不同，差别被关在这一层里；上面的代码不知道用的是哪一家。
- **脚本顾问。** 项目测试方案助手时用的 [`scripted_advisor.cpp`](../../../../adapters/assistant/src/scripted_advisor.cpp)，和这一课的 `ScriptedModel` 是同一个办法。

还有一处值得注意。项目的 `ChatRequest` 里只有两段文字，外加可以附带的图像：

```cpp
struct ChatRequest {
    std::string system;  // 系统提示词：角色和规则
    std::string user;    // 这一轮的内容
    std::vector<ChatImage> images;
};
```

**没有消息列表，没有历史。** 方案助手每一轮都是一次全新的调用：我们的代码把“现在的方案、上一轮的评估结果”整理成一段文字交给模型，问它下一步怎么改。上一轮问过什么、它答过什么，不会原样再发一遍。

这是第 0 课“循环是我们的”的一个具体后果：该让模型看什么，由我们的代码每一轮重新决定。所以第 4 节的“越聊越贵”在方案助手里不存在。通用的 harness 没有这个条件：它不知道任务是什么，只能把全部历史留着，再想办法压缩。

## 9. 动手运行

在这个文件夹里：

```bash
python chat.py
```

```bash
python chat.py talk
```

```bash
python -m unittest -v
```

## 10. 练习

1. **给玩具模型加一条规则。** 让它认识“我今年 N 岁”，并且能回答“我几岁？”。先写测试，再改 `ToyModel`。注意：不许给 `ToyModel` 加成员变量。
2. **只发最近的几条。** 给 `Conversation` 加一个参数 `keep: int | None = None`：不是 `None` 时，每次只把**系统提示词和最近 `keep` 条消息**交给模型。用玩具模型试：`keep` 是几的时候，它开始忘记名字？这是最粗糙的一种“上下文压缩”，它的毛病是什么？
3. **统计用量。** 写一个类 `CountingModel`：构造时收一个别的模型，自己的 `reply` 把调用转给它，同时累加 `input_tokens` 和 `output_tokens`（对没有用量数字的模型，用 `count_chars` 代替）。不许改 `Conversation`。想一想：为什么不用改 `Conversation` 就能加上这个功能？
4. **处理截断。** 让 `ScriptedModel` 的台词既可以是字符串，也可以是 `Reply` 对象（这样测试能造出 `stop="length"` 的回答）。然后改 `Conversation.ask`：回答被截断时，在返回的文字后面加上“（话没说完）”。写测试。
5. **（有密钥才做）** 用 `python chat.py talk` 和真的模型聊。把同一个问题在两次运行里各问一遍，回答一字不差吗？对应第 5 节的哪一条？

## 11. 自测题

1. 模型的接口有几个方法？输入是什么，输出是什么？
2. 三种角色各是谁说的？系统提示词是谁加的？
3. 玩具模型的两段演示里，模型是同一个，为什么一次答得出名字、一次答不出？
4. `assistant` 消息为什么也要放进消息列表？
5. 聊了 8 轮，模型一共读的字符数为什么是新内容的 3.7 倍？轮数再多，这个倍数怎么变？
6. “上下文窗口”是什么？超过了会怎样？
7. `Reply.stop == "length"` 是什么意思？
8. 为什么不直接用真的模型写测试？`ScriptedModel.calls` 有什么用？
9. 项目的 `ChatRequest` 里为什么没有消息列表？

## 下一课

[第 3 课：工具调用](../lesson03/README.md)。
