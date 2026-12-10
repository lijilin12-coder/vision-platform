"""第 3 课：模型的接口，加上“工具调用”。

和第 2 课相比多了三样东西：
  - ToolCall：模型交回来的一份请求——“我想用这个工具，参数是这些”；
  - Reply.tool_calls：一次回答里可以带若干份请求；
  - Model.reply 多了一个参数 tools：这一次有哪些工具可以请求。

注意什么没有变：模型仍然只是“读进去、写出来”。它写出来的东西里多了一种
格式固定的内容（请求），仅此而已。执行不执行、怎么执行，都是程序的事。
"""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ToolCall:
    """模型的一份请求。它只是数据。"""

    id: str  # 这份请求的编号。结果交回去的时候要带上它，模型靠它知道哪个结果对应哪份请求
    name: str  # 想用哪个工具
    arguments: dict  # 参数
    problem: str = ""  # 请求本身就有毛病时（例如参数不是合法的 JSON），这里写着是什么毛病


@dataclass
class Message:
    role: str  # "system"、"user"、"assistant"，以及这一课新增的 "tool"（工具的结果）
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)  # 只有 assistant 消息会有
    tool_call_id: str = ""  # 只有 tool 消息会有：这是哪份请求的结果


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop: str = "end"  # "end" 说完了；"length" 被截断；"tool" 停下来等工具的结果
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class ToolSpec:
    """交给模型看的工具说明：叫什么、做什么、要什么参数。不包含函数本身。"""

    name: str
    description: str
    parameters: dict  # 参数的格式，用 JSON Schema 写（见 tools.py）


class Model(Protocol):
    def reply(self, messages: list[Message], tools: list[ToolSpec]) -> Reply: ...


class ModelError(Exception):
    """模型这一边出了错。"""


class ScriptedModel:
    """脚本模型。台词可以是一句话（字符串），也可以是一个完整的 Reply（这样能写出带工具请求的台词）。"""

    def __init__(self, lines: list[str | Reply]) -> None:
        self._lines = list(lines)
        self.calls: list[list[Message]] = []  # 每次收到的消息
        self.tools_seen: list[list[str]] = []  # 每次收到的工具清单（只记名字）

    def reply(self, messages: list[Message], tools: list[ToolSpec]) -> Reply:
        self.calls.append(list(messages))
        self.tools_seen.append([tool.name for tool in tools])
        index = len(self.calls) - 1
        if index >= len(self._lines):
            raise ModelError(f"台词用完了：只准备了 {len(self._lines)} 句，这是第 {index + 1} 次调用")
        line = self._lines[index]
        return Reply(text=line) if isinstance(line, str) else line


def ask_for(name: str, arguments: dict, id: str = "call-1", text: str = "") -> Reply:
    """写台词用的简便函数：造一个“请求使用某个工具”的回答。"""
    return Reply(text=text, tool_calls=[ToolCall(id, name, arguments)], stop="tool")
