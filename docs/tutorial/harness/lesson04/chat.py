"""第 4 课（可选部分）：和一个能看文件的智能体聊。

    python chat.py <目录>

需要第 2 课第 7 节的三个环境变量。输入空行结束。模型正在做的时候按 Ctrl+C，只取消这一回合。
注意：它读到的文件内容会被发给模型服务。不要对着放有密钥或隐私的目录运行。
"""

import sys
from pathlib import Path

from loop import OUTCOMES, Agent, Limits, print_step
from openai_protocol import model_from_environment
from tools import ToolBox, file_tools

SYSTEM = "你可以用工具查看用户的工作目录。先看，再回答；不要猜文件的内容。用中文回答。"


def talk(agent: Agent, read=input, write=print) -> None:
    while True:
        try:
            text = read("你：").strip()
        except (EOFError, KeyboardInterrupt):  # 等输入的时候按 Ctrl+C 或者输入结束：退出
            return
        if not text:
            return
        result = agent.send(text)
        write(f"模型：{result.text}")
        if result.outcome != "done":
            write(f"（这一回合的结束原因：{OUTCOMES[result.outcome]}）")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("用法：python chat.py <目录>")
        return 2
    model = model_from_environment()
    if model is None:
        print("没有设置 HARNESS_BASE_URL、HARNESS_MODEL、HARNESS_API_KEY。见第 2 课第 7 节。")
        return 2
    agent = Agent(model, ToolBox(file_tools(Path(argv[0]))), SYSTEM, Limits(max_steps=12), print_step)
    talk(agent)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
