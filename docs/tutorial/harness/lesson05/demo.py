"""第 5 课的演示。

    python demo.py

一：会话存在文件里，“重启”之后接着做。
二：程序在一步的中间被关掉，重新打开日志时发生什么。
三：上下文太长时压缩；日志一条都不少。
"""

import sys
import tempfile
from pathlib import Path

from context import build_context, count_chars
from log import Entry, SessionLog
from loop import Agent, Limits
from model import ScriptedModel, ask_for
from tools import Tool, ToolBox, file_tools


def make_workspace(directory: Path) -> None:
    (directory / "notes.txt").write_text("周五之前交实验报告。\n", encoding="utf-8")
    for number in range(1, 7):
        text = f"第 {number} 章的内容。" + f"这是第 {number} 章里的一句话。" * 30 + "\n"
        (directory / f"chapter{number}.txt").write_text(text, encoding="utf-8")


def show_log(log: SessionLog) -> None:
    for number, entry in enumerate(log.entries, start=1):
        if entry.kind == "assistant" and entry.tool_calls:
            what = "请求 " + "、".join(f"{call.name}({call.arguments})" for call in entry.tool_calls)
        elif entry.kind == "turn_end":
            what = f"{entry.extra['outcome']}，{entry.extra['steps']} 步"
        elif entry.kind == "compaction":
            what = f"前 {entry.extra['upto']} 条记录的摘要：{entry.text}"
        else:
            what = entry.text.splitlines()[0][:40] if entry.text else ""
        print(f"  {number:>2}. {entry.kind:<10} {what}")


def demo_resume(workspace: Path, session_file: Path) -> None:
    print("== 一：会话存在文件里，重启之后接着做 ==")
    toolbox = ToolBox(file_tools(workspace))

    first_run = Agent(
        ScriptedModel([ask_for("read_file", {"path": "notes.txt"}), "你要在周五之前交实验报告。"]),
        toolbox,
        SessionLog(session_file),
        system="你可以用工具查看用户的工作目录。",
    )
    print("用户：我这周有什么要交的？")
    print(f"模型：{first_run.send('我这周有什么要交的？').text}")
    del first_run  # 程序“退出”了：内存里的东西全没了，只剩文件

    print(f"（程序退出。{session_file.name} 里有 {len(session_file.read_text(encoding='utf-8').splitlines())} 行）")

    model = ScriptedModel(["是的，只有这一项。"])
    second_run = Agent(model, toolbox, SessionLog(session_file), system="你可以用工具查看用户的工作目录。")
    print("用户：只有这一项吗？")
    print(f"模型：{second_run.send('只有这一项吗？').text}")
    print(f"（重启之后的第一次调用，模型收到了 {len(model.calls[0])} 条消息，其中有上一次读到的文件内容）")
    print("日志：")
    show_log(second_run.log)
    print()


class PowerCut(BaseException):
    """模拟断电：程序在工具执行到一半时突然没了。它不是普通的异常，循环接不住它。"""


def demo_crash(session_file: Path) -> None:
    print("== 二：程序在一步的中间被关掉 ==")

    def save(text: str) -> str:
        if text == "第二份":
            raise PowerCut
        return f"已保存：{text}"

    schema = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
    toolbox = ToolBox([Tool("save", "保存一段文字", schema, save)])
    two_requests = ask_for("save", {"text": "第一份"}, id="call-1")
    two_requests.tool_calls.append(ask_for("save", {"text": "第二份"}, id="call-2").tool_calls[0])

    try:
        Agent(ScriptedModel([two_requests]), toolbox, SessionLog(session_file)).send("把这两份都保存")
    except PowerCut:
        print("（断电。）文件里留下了：")
    show_log_file(session_file)

    log = SessionLog(session_file)  # 重新打开
    print("重新打开日志之后：")
    show_log(log)
    model = ScriptedModel(["第一份保存好了；第二份不确定，我再保存一次。"])
    result = Agent(model, toolbox, log).send("刚才怎么了？")
    print(f"模型看得到那份请求没有结果，所以它可以这样回答：{result.text}")
    print()


def show_log_file(path: Path) -> None:
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        entry = Entry.from_line(line)
        what = "请求 " + "、".join(call.id for call in entry.tool_calls) if entry.tool_calls else entry.text
        print(f"  {number:>2}. {entry.kind:<10} {what}")


def demo_compaction(workspace: Path) -> None:
    print("== 三：上下文太长时压缩 ==")
    toolbox = ToolBox(file_tools(workspace))
    script = [ask_for("read_file", {"path": f"chapter{n}.txt"}, id=f"call-{n}") for n in range(1, 7)]
    script.append("六章都读完了，每一章都是同一句话重复 30 遍。")

    def run(limits: Limits, summaries: list[str]) -> tuple[SessionLog, list[int], int]:
        sizes: list[int] = []
        log = SessionLog()
        agent = Agent(
            ScriptedModel(list(script)),
            toolbox,
            log,
            limits=limits,
            on_step=lambda number, size, new: sizes.append(size),
            summarizer=ScriptedModel(summaries),
        )
        result = agent.send("把六章都读一遍，告诉我写了什么")
        return log, sizes, result.input_chars

    _, plain, plain_total = run(Limits(compact_at=10**9), [])
    summaries = [
        "用户要我读完六章并概括。已读第 1～2 章：都是同一句话重复 30 遍。还没读第 3～6 章。",
        "用户要我读完六章并概括。已读第 1～4 章：都是同一句话重复 30 遍。还没读第 5～6 章。",
    ]
    log, compacted, compacted_total = run(Limits(compact_at=1200, keep_recent=600), summaries)

    print("每一步开始时，上下文有多少个字符：")
    print("  步        不压缩    压缩")
    for number, (a, b) in enumerate(zip(plain, compacted), start=1):
        print(f"  第 {number} 步   {a:>6}  {b:>6}")
    print(f"  合计      {sum(plain):>6}  {sum(compacted):>6}")
    print(f"整个回合交给模型的字符数：不压缩 {plain_total}；压缩 {compacted_total}（其中 {compacted_total - sum(compacted)} 是写摘要花的）")
    print("压缩之后的日志（一条都没有少）：")
    show_log(log)
    context = build_context(log.entries)
    print(f"日志里有 {len(log.entries)} 条记录；最后交给模型的上下文只有 {len(context)} 条消息、{count_chars(context)} 个字符：")
    for message in context:
        print(f"  [{message.role}] {message.text.splitlines()[-1][:50] if message.text else '（请求）'}")
    print()


def main() -> int:
    with tempfile.TemporaryDirectory() as name:
        base = Path(name)
        workspace = base / "工作区"
        workspace.mkdir()
        make_workspace(workspace)
        demo_resume(workspace, base / "session.jsonl")
        demo_crash(base / "crash.jsonl")
        demo_compaction(workspace)
    return 0


if __name__ == "__main__":
    sys.exit(main())
