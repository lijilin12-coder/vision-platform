"""第 2 课：模型是什么样子的，以及三个不需要联网的“模型”。

这一课的核心只有一句话：

    回答 = 模型(到目前为止的全部消息)

下面的 Model 就是把这句话写成代码。后面每一课的 harness 都只认识这个接口，
不关心背后是台词、是规则，还是一个真的大模型。
"""

import re
from dataclasses import dataclass
from typing import Protocol


@dataclass
class Message:
    """对话里的一条消息。"""

    role: str  # 谁说的，只有三种："system"、"user"、"assistant"
    text: str


@dataclass
class Reply:
    """模型的一次回答。"""

    text: str
    stop: str = "end"  # 为什么停下："end" 说完了；"length" 到了长度上限，话没说完
    input_tokens: int = 0  # 这一次读了多少 token（不知道就是 0）
    output_tokens: int = 0  # 这一次写了多少 token


class Model(Protocol):
    """模型的接口：交给它全部消息，它还回一次回答。只有这一个方法。"""

    def reply(self, messages: list[Message]) -> Reply: ...


class ModelError(Exception):
    """模型这一边出了错：台词用完了、连不上服务、服务拒绝了请求……"""


class ScriptedModel:
    """脚本模型：不管收到什么，依次说出事先写好的台词。

    它有两个用处：
    1. 结果完全确定，所以可以写进测试；
    2. 它把每次收到的消息都记在 calls 里，测试可以检查“harness 到底交给了模型什么”。
    """

    def __init__(self, lines: list[str]) -> None:
        self._lines = list(lines)
        self.calls: list[list[Message]] = []  # 第 i 次调用时收到的全部消息

    def reply(self, messages: list[Message]) -> Reply:
        # 存一份拷贝：调用的人之后还会往它的列表里追加，不能让那些追加改掉我们记下的东西
        self.calls.append(list(messages))
        index = len(self.calls) - 1
        if index >= len(self._lines):
            raise ModelError(f"台词用完了：只准备了 {len(self._lines)} 句，这是第 {index + 1} 次调用")
        return Reply(self._lines[index])


class ToyModel:
    """玩具模型：只会聊名字，用几条写死的规则回答。

    它和真的大模型有一个重要的共同点：**回答完全由收到的消息算出来，对象里什么都不存。**
    用它可以看清“模型不记事”是什么意思。
    """

    def reply(self, messages: list[Message]) -> Reply:
        said = [message.text for message in messages if message.role == "user"]
        rules = [message.text for message in messages if message.role == "system"]

        text = self._answer(said)
        if any("喵" in rule for rule in rules):  # 系统提示词要求每句话带上“喵”
            text += "喵"
        return Reply(text)

    def _answer(self, said: list[str]) -> str:
        if not said:
            return "（还没有人说话）"
        latest = said[-1]
        if "我叫什么" in latest:
            # 在**收到的消息里**往回找，看有没有人说过名字
            for earlier in reversed(said[:-1]):
                name = _name_in(earlier)
                if name:
                    return f"你叫{name}。"
            return "我不知道你叫什么。"
        name = _name_in(latest)
        if name:
            return f"你好，{name}。"
        return "我只会聊名字。"


def _name_in(text: str) -> str | None:
    """从“我叫小林”这样的话里取出“小林”。没有就返回 None。"""
    found = re.search(r"我叫([^\s，。！？?]+)", text)
    if found and found.group(1) != "什么":
        return found.group(1)
    return None


def count_chars(messages: list[Message]) -> int:
    """这些消息一共多少个字符。

    真的模型按 token 计量（一个 token 大约是一个词或半个词，每家模型的切法不同）。
    这里没有分词器，用字符数代替：数值不一样，但“越来越多”的趋势是一样的。
    """
    return sum(len(message.text) for message in messages)
