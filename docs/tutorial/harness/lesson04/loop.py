"""第 4 课：智能体循环——把“一步”重复到一个回合结束，并且保证它一定会停。

    python loop.py

一步（step）：调用一次模型，执行它请求的工具。
一个回合（turn）：从用户说一句话开始，重复若干步，直到模型给出不带请求的回答——或者被拦下来。
"""

import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from model import Message, Model, ModelError, Reply, ScriptedModel, ToolCall, ToolSpec, ask_for
from tools import ToolBox, file_tools


@dataclass
class Limits:
    """一个回合的预算。任何一项用完，这一回合就结束。"""

    max_steps: int = 20  # 最多做多少步
    max_input_chars: int = 200_000  # 这一回合里累计最多交给模型多少个字符（真的 harness 按 token 或者按钱算）
    max_repeats: int = 3  # 一模一样的请求连续出现这么多次，就认为模型卡住了


@dataclass
class TurnResult:
    """一个回合的结果。"""

    outcome: str  # 为什么结束，见下面的 OUTCOMES
    text: str  # 给用户看的文字：模型的回答，或者对“为什么停了”的说明
    steps: int  # 做了多少步
    input_chars: int  # 累计交给模型多少个字符


OUTCOMES = {
    "done": "模型给出了不带请求的回答",
    "max_steps": "步数用完了",
    "over_budget": "交给模型的内容超过了预算",
    "stuck": "模型在重复一模一样的请求",
    "truncated": "模型的回答被截断了",
    "model_error": "调用模型出错",
    "cancelled": "用户取消了",
}

# 每一步做完时调用：第几步、这一步新增了哪些消息。用来显示进度
OnStep = Callable[[int, list[Message]], None]


def run_turn(
    model: Model,
    toolbox: ToolBox,
    messages: list[Message],
    limits: Limits | None = None,
    on_step: OnStep | None = None,
) -> TurnResult:
    """做一个回合。messages 的最后一条应该是用户刚说的话；这一回合新增的消息会追加在后面。

    不管以哪种方式结束，messages 都保持合法（见 check_messages），可以接着做下一个回合。
    """
    limits = limits or Limits()
    steps = 0
    input_chars = 0
    last_signature = ""
    repeats = 0

    def stop(outcome: str, text: str) -> TurnResult:
        return TurnResult(outcome, text, steps, input_chars)

    while True:
        # ---- 做下一步之前，先看预算 ----
        if steps >= limits.max_steps:
            return stop("max_steps", f"（做了 {steps} 步还没有结束，先停在这里。说“继续”可以接着做。）")
        size = count_chars(messages)
        if input_chars + size > limits.max_input_chars:
            return stop("over_budget", f"（这一回合已经交给模型 {input_chars} 个字符，再做一步就超出预算了，先停在这里。）")

        # ---- 一步 ----
        steps += 1
        input_chars += size
        new: list[Message] = []  # 这一步新增的消息先放在这里，整步做完才并进 messages
        try:
            reply = model.reply(messages, toolbox.specs())
            if reply.stop == "length":
                # 话没说完。半截的回答不记，半截的请求更不能执行
                return stop("truncated", "（模型的回答太长，被截断了。这一步没有执行。）")
            new.append(Message("assistant", reply.text, tool_calls=reply.tool_calls))
            for call in reply.tool_calls:
                new.append(Message("tool", toolbox.execute(call), tool_call_id=call.id))
        except ModelError as error:
            return stop("model_error", f"（调用模型出错：{error}）")
        except KeyboardInterrupt:  # 用户按了 Ctrl+C
            return stop("cancelled", "（已取消。做到一半的这一步没有记下来。）")

        messages.extend(new)  # 一步要么整个记下，要么完全不记
        if on_step:
            on_step(steps, new)

        # ---- 这一步之后，该不该停 ----
        if not reply.tool_calls:
            return stop("done", reply.text)

        signature = signature_of(reply.tool_calls)
        repeats = repeats + 1 if signature == last_signature else 1
        last_signature = signature
        if repeats >= limits.max_repeats:
            return stop("stuck", f"（模型连续 {repeats} 次提出一模一样的请求，看起来卡住了，先停在这里。）")


def count_chars(messages: list[Message]) -> int:
    """这些消息一共多少个字符（请求的参数也算）。用字符数代替 token 数，见第 2 课。"""
    total = 0
    for message in messages:
        total += len(message.text)
        for call in message.tool_calls:
            total += len(call.name) + len(json.dumps(call.arguments, ensure_ascii=False))
    return total


def signature_of(calls: list[ToolCall]) -> str:
    """一组请求的“指纹”：工具名和参数都相同，指纹就相同。编号不算在内。"""
    return json.dumps([[call.name, call.arguments] for call in calls], ensure_ascii=False, sort_keys=True)


def check_messages(messages: list[Message]) -> str:
    """消息列表合法吗？合法返回空字符串，否则返回哪里不对。

    规则：每一条带请求的 assistant 消息后面，必须紧跟着每一份请求的结果，一份不多、一份不少。
    真的模型服务会检查这一条，不满足就拒绝整个请求。
    """
    index = 0
    while index < len(messages):
        message = messages[index]
        index += 1
        if message.role == "tool":
            return f"第 {index} 条是工具的结果，但它前面没有对应的请求"
        for call in message.tool_calls:
            if index >= len(messages) or messages[index].role != "tool":
                return f"请求 {call.id} 没有结果"
            if messages[index].tool_call_id != call.id:
                return f"请求 {call.id} 后面跟的是 {messages[index].tool_call_id} 的结果"
            index += 1
    return ""


class Agent:
    """智能体：模型 + 工具 + 循环，再加上跨越多个回合的消息列表。"""

    def __init__(
        self,
        model: Model,
        toolbox: ToolBox,
        system: str = "",
        limits: Limits | None = None,
        on_step: OnStep | None = None,
    ) -> None:
        self.model = model
        self.toolbox = toolbox
        self.limits = limits
        self.on_step = on_step
        self.messages: list[Message] = [Message("system", system)] if system else []

    def send(self, text: str) -> TurnResult:
        """用户说一句话，做一个回合。"""
        self.messages.append(Message("user", text))
        return run_turn(self.model, self.toolbox, self.messages, self.limits, self.on_step)


# ---------- 演示 ----------


class StubbornModel:
    """固执的模型：不管看到什么，永远请求读同一个文件，永远不给结论。"""

    def __init__(self) -> None:
        self.count = 0

    def reply(self, messages: list[Message], tools: list[ToolSpec]) -> Reply:
        self.count += 1
        return ask_for("read_file", {"path": "notes.txt"}, id=f"call-{self.count}")


def print_step(number: int, new: list[Message]) -> None:
    for message in new:
        if message.role == "assistant":
            for call in message.tool_calls:
                print(f"  第 {number} 步 [请求] {call.name}({call.arguments})")
            if message.text and not message.tool_calls:
                print(f"  第 {number} 步 [回答] {message.text}")
        else:
            print(f"  第 {number} 步 [结果] {message.text.splitlines()[0] if message.text else ''}")


def report(result: TurnResult) -> None:
    print(f"  → 结束原因：{result.outcome}（{OUTCOMES[result.outcome]}）；{result.steps} 步；累计交给模型 {result.input_chars} 个字符")
    print(f"  → 给用户看的：{result.text}")
    print()


def make_workspace(directory: Path) -> None:
    (directory / "notes.txt").write_text("周五之前交实验报告。\n", encoding="utf-8")
    (directory / "src").mkdir()
    (directory / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory() as name:
        workspace = Path(name)
        make_workspace(workspace)
        toolbox = ToolBox(file_tools(workspace))

        print("== 一：正常的两个回合 ==")
        model = ScriptedModel(
            [
                ask_for("read_file", {"path": "todo.txt"}, id="call-1"),
                ask_for("list_files", {}, id="call-2"),
                ask_for("read_file", {"path": "notes.txt"}, id="call-3"),
                "你要在周五之前交实验报告。",
                "是的，只有这一项。",
            ]
        )
        agent = Agent(model, toolbox, on_step=print_step)
        print("用户：我这周有什么要交的？")
        report(agent.send("我这周有什么要交的？"))
        print("用户：只有这一项吗？")
        report(agent.send("只有这一项吗？"))

        print("== 二：固执的模型，只靠步数上限拦 ==")
        only_steps = Limits(max_steps=8, max_repeats=10**9)
        report(Agent(StubbornModel(), toolbox, limits=only_steps, on_step=print_step).send("我这周有什么要交的？"))

        print("== 三：固执的模型，发现它在重复 ==")
        report(Agent(StubbornModel(), toolbox, on_step=print_step).send("我这周有什么要交的？"))

        print("== 四：假如只有步数上限，步数放得越宽，花得越多 ==")
        for max_steps in [1, 10, 100, 1000]:
            loose = Limits(max_steps=max_steps, max_repeats=10**9, max_input_chars=10**12)
            messages = [Message("user", "我这周有什么要交的？")]
            result = run_turn(StubbornModel(), toolbox, messages, loose)
            print(f"  做 {result.steps:>4} 步：消息列表长到 {count_chars(messages):>6} 个字符，累计交给模型 {result.input_chars:>9} 个字符")
    return 0


if __name__ == "__main__":
    sys.exit(main())
