"""第 1 课的小项目：一本只能往后写的记事本。

把这一课学的东西用在一起：数据类、字典、JSON、读写文件、运行别的程序、命令行参数。

    python journal.py note 今天学了字典        记一条笔记
    python journal.py run python --version      运行一条命令，把结果记下来
    python journal.py show                      把记事本从头到尾显示出来

记事本存在当前目录的 journal.jsonl 里：每一行是一条记录，格式是 JSON。
只追加、不修改——第 5 课的“会话日志”就是这个样子。
"""

import json
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Entry:
    """记事本里的一条记录。"""

    kind: str  # "note"（笔记）或 "command"（运行过的命令）
    text: str
    detail: dict = field(default_factory=dict)  # 这种记录特有的内容


class Journal:
    """记事本。只有两个操作：往后追加一条、把全部读出来。"""

    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, entry: Entry) -> None:
        # ensure_ascii=False：中文按原样写，不转成 \uXXXX
        line = json.dumps(asdict(entry), ensure_ascii=False)
        # "a" 是追加方式。encoding 一定要写：不写的话 Windows 上用的不是 UTF-8
        # with 结束时文件自动关闭，即使中间出了异常。作用和 C++ 的 RAII 相同
        with open(self.path, "a", encoding="utf-8") as file:
            file.write(line + "\n")

    def entries(self) -> list[Entry]:
        if not self.path.exists():
            return []
        result = []
        with open(self.path, encoding="utf-8") as file:
            for line in file:  # 文件可以直接一行一行遍历
                if line.strip():
                    result.append(Entry(**json.loads(line)))
        return result


def run_command(args: list[str], timeout: float = 10.0) -> dict:
    """运行一个程序，等它结束，返回它的退出码和输出。

    出了错（程序不存在、超时）不抛异常，而是把错误作为数据返回。
    """
    try:
        finished = subprocess.run(
            args,  # 程序名和参数是一个列表，不是一整条字符串：不经过命令行解释器，空格和引号不会出问题
            capture_output=True,  # 把它的输出收起来，而不是直接显示
            timeout=timeout,  # 最多等这么多秒
        )
    except FileNotFoundError:
        return {"exit_code": None, "error": f"找不到程序：{args[0]}"}
    except subprocess.TimeoutExpired:
        return {"exit_code": None, "error": f"超过 {timeout} 秒没有结束"}
    # 收到的输出是字节。别的程序不一定用 UTF-8 输出，解不出来的字节用 � 代替，不要因此崩溃
    output = (finished.stdout + finished.stderr).decode("utf-8", errors="replace")
    # Windows 上的程序换行时输出的是 \r\n 两个字符。统一成 \n，免得同一条命令在两种系统上记下的内容不一样
    output = output.replace("\r\n", "\n")
    return {"exit_code": finished.returncode, "output": output}


def format_entry(index: int, entry: Entry) -> str:
    if entry.kind == "command":
        if "error" in entry.detail:
            outcome = entry.detail["error"]
        else:
            outcome = f"退出码 {entry.detail['exit_code']}"
        return f"{index}. [命令] {entry.text} → {outcome}"
    return f"{index}. [笔记] {entry.text}"


def main(argv: list[str], journal: Journal) -> int:
    """argv 是去掉程序名之后的命令行参数。返回值是程序的退出码。"""
    if len(argv) >= 2 and argv[0] == "note":
        journal.append(Entry("note", " ".join(argv[1:])))
        return 0
    if len(argv) >= 2 and argv[0] == "run":
        args = argv[1:]
        outcome = run_command(args)
        journal.append(Entry("command", " ".join(args), outcome))
        text = outcome["error"] if "error" in outcome else outcome["output"]
        print(text.rstrip("\n"))
        return 0
    if argv == ["show"]:
        for index, entry in enumerate(journal.entries(), start=1):
            print(format_entry(index, entry))
        return 0
    print("用法：python journal.py note <文字> | run <程序> [参数…] | show")
    return 2


if __name__ == "__main__":
    # sys.argv[0] 是程序名，和 C++ 的 argv[0] 一样
    sys.exit(main(sys.argv[1:], Journal(Path("journal.jsonl"))))
