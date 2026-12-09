"""第 6 课：两个会改变世界的工具——写文件、运行命令。

它们和第 3 课的只读工具有本质的不同：读错了可以重读，写错了、跑错了可能收不回来。
所以这两个工具不能直接交给模型，要包在 guard.py 的 GuardedToolBox 里面用。

run_command 里做了三件限制命令的小事：固定工作目录、超时、只传少数几个环境变量。
**这不是真正的沙箱**：命令照样能读写这台机器上你能读写的任何文件，照样能上网。
真正的沙箱要靠操作系统（容器、虚拟机、系统自带的隔离机制），见正文第 6 节。
"""

import os
import subprocess
from pathlib import Path

from tools import Tool, ToolError, resolve_inside

# 传给命令的环境变量：只有这些名字。别的（包括各种密钥）一律不传
PASSED_VARIABLES = (
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC",
    "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LANG", "LC_ALL",
)  # fmt: skip


def clean_environment() -> dict[str, str]:
    environment = {name: os.environ[name] for name in PASSED_VARIABLES if name in os.environ}
    environment["PYTHONUTF8"] = "1"  # 让命令里的 Python 一律按 UTF-8 输出
    # 不让命令里的 Python 留下编译缓存（__pycache__）。Python 靠“修改时间（精确到秒）和文件大小”判断缓存
    # 是否过期；智能体改完文件马上重跑，同一秒内、大小又碰巧相同，就会用到旧的缓存——文件明明改了，
    # 测试却还是失败。人手工改文件没有这么快，所以平时碰不到
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def work_tools(root: Path, timeout: float = 30.0) -> list[Tool]:
    """造出两个工具：写文件、运行命令。都以 root 为工作目录。"""
    root = root.resolve()

    def write_file(path: str, content: str) -> str:
        target = resolve_inside(root, path)
        if target.is_dir():
            raise ToolError(f"{path} 是一个目录，不能当文件写")
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        with open(target, "w", encoding="utf-8", newline="\n") as file:
            file.write(content)
        return f"{'已覆盖' if existed else '已新建'} {path}（{len(content)} 个字符）"

    def run_command(args: list[str]) -> str:
        if not args:
            raise ToolError("args 不能是空的")
        try:
            finished = subprocess.run(
                args,  # 列表，不经过命令行解释器（第 1 课）
                cwd=root,  # 在工作目录里运行
                env=clean_environment(),  # 不把我们的环境变量（密钥）带给它
                stdin=subprocess.DEVNULL,  # 不让它等键盘输入
                capture_output=True,
                timeout=timeout,
            )
        except FileNotFoundError:
            raise ToolError(f"找不到程序：{args[0]}")
        except subprocess.TimeoutExpired:
            raise ToolError(f"超过 {timeout:g} 秒没有结束，已经强行停止")
        output = (finished.stdout + finished.stderr).decode("utf-8", errors="replace").replace("\r\n", "\n")
        return f"退出码 {finished.returncode}\n{output}"

    return [
        Tool(
            name="write_file",
            description="把内容写进一个文本文件。文件不存在就新建，存在就整个覆盖。",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对于工作目录的路径"},
                    "content": {"type": "string", "description": "文件的全部内容"},
                },
                "required": ["path", "content"],
            },
            function=write_file,
        ),
        Tool(
            name="run_command",
            description="在工作目录里运行一个程序，等它结束，返回退出码和输出。",
            parameters={
                "type": "object",
                "properties": {
                    "args": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": '程序名和参数，一项一个。例如 ["python", "-m", "unittest"]。不经过命令行解释器，不能用管道和重定向',
                    }
                },
                "required": ["args"],
            },
            function=run_command,
        ),
    ]
