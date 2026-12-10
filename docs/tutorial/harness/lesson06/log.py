"""会话日志——把发生过的每一件事按顺序记在文件里，只追加，不修改。（第 5 课写的；第 6 课加了一种记录）

文件格式是 JSON Lines（第 1 课的记事本用的就是它）：一行一条记录。

日志里有七种记录（kind）：
    system      系统提示词
    user        用户说的话
    assistant   模型的回答（可能带着工具请求）
    tool        一份工具请求的结果
    compaction  一次压缩：text 是摘要，extra["upto"] 表示“这之前的记录已经被这份摘要代替”
    turn_end    一个回合结束：extra 里是结束原因、步数、花费
    approval    （第 6 课新增）对一份工具请求的裁决：允许、拒绝，还是问了人、人怎么说的

前四种会交给模型看；后三种是写给程序和人看的。
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from model import ToolCall

VISIBLE = ("user", "assistant", "tool")  # 会原样变成消息的三种记录


@dataclass
class Entry:
    kind: str
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)  # 只有 assistant 记录会有
    tool_call_id: str = ""  # 只有 tool 记录会有
    extra: dict = field(default_factory=dict)  # compaction 和 turn_end 的附加内容

    def to_line(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @staticmethod
    def from_line(line: str) -> "Entry":
        data = json.loads(line)
        data["tool_calls"] = [ToolCall(**call) for call in data.get("tool_calls", [])]
        return Entry(**data)


class LogError(Exception):
    """日志文件坏了，而且不是“最后一行没写完”那种可以放心处理的坏法。"""


INTERRUPTED = "（程序在这份请求执行期间中断了。它可能已经执行，也可能没有；结果没有记下来。）"


class SessionLog:
    """会话日志。只有一个修改操作：append。

    path 为 None 时只放在内存里（测试用）。
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.entries: list[Entry] = []
        if path is not None and path.exists():
            self.entries = _load(path)
        # 上一次如果是在一步的中间停下的，日志的末尾会有没有结果的请求。补上，日志才能接着用
        for entry in missing_results(self.entries, INTERRUPTED):
            self.append(entry)

    def append(self, entry: Entry) -> None:
        self.entries.append(entry)
        if self.path is None:
            return
        # 每条记录都立刻写进文件，不攒着：程序随时可能被关掉，已经发生的事要已经在文件里
        with open(self.path, "a", encoding="utf-8", newline="\n") as file:
            file.write(entry.to_line() + "\n")


def _load(path: Path) -> list[Entry]:
    raw = path.read_bytes()
    body, newline, tail = raw.rpartition(b"\n")
    lines = (body + newline).decode("utf-8").splitlines()

    entries: list[Entry] = []
    for number, line in enumerate(lines, start=1):
        try:
            entries.append(Entry.from_line(line))
        except (ValueError, TypeError) as error:
            # 中间的某一行坏了：不知道丢了什么，不能装作没事接着用
            raise LogError(f"{path.name} 第 {number} 行读不出来：{error}") from error

    if tail:
        # 最后一行没有以换行结束：程序是在写这一行的时候被关掉的。
        # 没写完的半行从来不是一条记录，去掉它，免得下一条记录接在它后面
        with open(path, "r+b") as file:
            file.truncate(len(body) + len(newline))
    return entries


def missing_results(entries: list[Entry], text: str) -> list[Entry]:
    """日志的末尾如果是一步的中间，哪些请求还没有结果？给它们各造一条写着 text 的结果。

    只看末尾：一条带请求的 assistant 记录，后面跟着零条或几条 tool 记录（中间可能夹着 approval 记录），
    然后就没有了。别的情况（末尾是用户的话、是回合结束……）说明前面的步骤都是完整的。
    """
    index = len(entries) - 1
    answered = set()
    while index >= 0 and entries[index].kind in ("tool", "approval"):
        if entries[index].kind == "tool":
            answered.add(entries[index].tool_call_id)
        index -= 1
    if index < 0 or entries[index].kind != "assistant":
        return []
    return [Entry("tool", text, tool_call_id=call.id) for call in entries[index].tool_calls if call.id not in answered]
