"""第 3 课（可选部分）：让真的模型用工具看一个目录。

    python ask.py <目录> <问题>

例如：python ask.py . 这个文件夹里有哪些文件？各是做什么的？

模型只能用两个工具：list_files 和 read_file，而且只能看 <目录> 里面的东西。
注意：它读到的文件内容会被发给模型服务。不要对着放有密钥、隐私的目录运行。
"""

import sys
from pathlib import Path

from model import Message
from openai_protocol import model_from_environment
from step import show, step
from tools import ToolBox, file_tools

MAX_STEPS = 8  # 最多做这么多步。没有这个上限会怎样，是第 4 课的内容


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("用法：python ask.py <目录> <问题>")
        return 2
    model = model_from_environment()
    if model is None:
        print("没有设置 HARNESS_BASE_URL、HARNESS_MODEL、HARNESS_API_KEY。见第 2 课第 7 节。")
        return 2

    toolbox = ToolBox(file_tools(Path(argv[0])))
    messages = [
        Message("system", "你可以用工具查看用户的工作目录。先看，再回答；不要猜文件的内容。用中文回答。"),
        Message("user", " ".join(argv[1:])),
    ]
    for number in range(1, MAX_STEPS + 1):
        before = len(messages)
        print(f"-- 第 {number} 步 --")
        reply = step(model, toolbox, messages)
        show(messages, before)
        if not reply.tool_calls:
            return 0
    print(f"（做了 {MAX_STEPS} 步还没有结束，停下）")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
