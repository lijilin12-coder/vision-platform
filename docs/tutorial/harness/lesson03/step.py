"""第 3 课：一步——调用一次模型，执行它请求的工具，把结果记进消息列表。

    python step.py

演示里的“模型”是脚本模型，工作目录是临时建的，所以每次运行结果都相同。
"""

import sys
import tempfile
from pathlib import Path

from model import Message, Model, Reply, ScriptedModel, ask_for
from tools import ToolBox, file_tools


def step(model: Model, toolbox: ToolBox, messages: list[Message]) -> Reply:
    """做一步。messages 会被追加：模型的回答，以及每一份请求的结果。"""
    # 1. 把全部消息和工具清单交给模型。工具清单每次都要交：模型不记事
    reply = model.reply(messages, toolbox.specs())

    # 2. 模型的回答记进消息列表——包括它提出的请求。下一次它得看到自己请求过什么
    messages.append(Message("assistant", reply.text, tool_calls=reply.tool_calls))

    # 3. 逐份执行请求，结果各记成一条 tool 消息，带上请求的编号
    for call in reply.tool_calls:
        result = toolbox.execute(call)
        messages.append(Message("tool", result, tool_call_id=call.id))

    return reply


def show(messages: list[Message], start: int = 0) -> None:
    """把消息列表从 start 开始的部分打印出来。"""
    for message in messages[start:]:
        if message.role == "assistant":
            if message.text:
                print(f"  [模型] {message.text}")
            for call in message.tool_calls:
                print(f"  [模型 请求] {call.name}({call.arguments})")
        elif message.role == "tool":
            lines = message.text.splitlines() or [""]
            print(f"  [工具 结果] {lines[0]}")
            for line in lines[1:]:
                print(f"              {line}")
        else:
            print(f"  [{message.role}] {message.text}")


def make_workspace(directory: Path) -> None:
    (directory / "notes.txt").write_text("周五之前交实验报告。\n", encoding="utf-8")
    (directory / "src").mkdir()
    (directory / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory() as name:
        workspace = Path(name)
        make_workspace(workspace)
        toolbox = ToolBox(file_tools(workspace))

        # 脚本：模型先猜了一个不存在的文件名，看到报错后改成先列目录，再读对的文件，最后回答
        model = ScriptedModel(
            [
                ask_for("read_file", {"path": "todo.txt"}, id="call-1", text="我看一下待办事项。"),
                ask_for("list_files", {}, id="call-2"),
                ask_for("read_file", {"path": "notes.txt"}, id="call-3"),
                "你要在周五之前交实验报告。",
            ]
        )

        messages = [Message("user", "我这周有什么要交的？")]
        show(messages)
        number = 0
        while True:  # 这个循环是第 4 课的主角；这里先用最简单的写法
            number += 1
            before = len(messages)
            print(f"-- 第 {number} 步 --")
            reply = step(model, toolbox, messages)
            show(messages, before)
            if not reply.tool_calls:
                break

        print()
        print(f"模型被调用了 {len(model.calls)} 次；消息列表里现在有 {len(messages)} 条消息")
        print(f"每次交给模型的工具清单：{model.tools_seen[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
