"""第 5 课（可选部分）：会话存在文件里的智能体。

    python chat.py <目录> <会话文件>

会话文件不存在就新建；存在就接着上次的做。需要第 2 课第 7 节的三个环境变量。
输入空行结束。可以聊几句、退出、再用同一个会话文件运行，看它还记不记得。
注意：它读到的文件内容会被发给模型服务，也会留在会话文件里。
"""

import sys
from pathlib import Path

from log import Entry, SessionLog
from loop import OUTCOMES, Agent, Limits
from openai_protocol import model_from_environment
from tools import ToolBox, file_tools

SYSTEM = "你可以用工具查看用户的工作目录。先看，再回答；不要猜文件的内容。用中文回答。"


def print_step(number: int, size: int, new: list[Entry]) -> None:
    for entry in new:
        for call in entry.tool_calls:
            print(f"  第 {number} 步（上下文 {size} 个字符）[请求] {call.name}({call.arguments})")


def talk(agent: Agent, read=input, write=print) -> None:
    while True:
        try:
            text = read("你：").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if not text:
            return
        result = agent.send(text)
        write(f"模型：{result.text}")
        if result.outcome != "done":
            write(f"（这个回合的结束原因：{OUTCOMES[result.outcome]}）")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("用法：python chat.py <目录> <会话文件>")
        return 2
    model = model_from_environment()
    if model is None:
        print("没有设置 HARNESS_BASE_URL、HARNESS_MODEL、HARNESS_API_KEY。见第 2 课第 7 节。")
        return 2
    log = SessionLog(Path(argv[1]))
    if log.entries:
        print(f"（接着上次的会话：日志里已经有 {len(log.entries)} 条记录）")
    agent = Agent(model, ToolBox(file_tools(Path(argv[0]))), log, SYSTEM, Limits(max_steps=12), print_step)
    talk(agent)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
