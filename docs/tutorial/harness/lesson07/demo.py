"""第 7 课的演示。

    python demo.py

一：同一个任务，两份配置，两种结果——代码一行没改。
二：每个插件登记了什么；卸载一个插件，它登记的东西全部消失。
三：几个插件经手同一件事时，一层套一层。
四：插件坏了会怎样。听的人坏了不要紧；经手的人坏了，这件事就不做。
五：自己写一个插件，用补丁把它加进配置。
"""

import json
import sys
import tempfile
from pathlib import Path

from guard import Answer
from harness import PROFILES, Harness, apply_patch
from log import SessionLog
from model import ScriptedModel, ToolCall, ask_for
from plugins import Scope


def make(config: dict, script: list, workspace: Path, answers: list[Answer] | None = None) -> Harness:
    remaining = list(answers or [])
    approver = (lambda call, reason: remaining.pop(0)) if answers is not None else None
    return Harness(config, ScriptedModel(script), SessionLog(), workspace, approver=approver)


def write_script() -> list:
    return [ask_for("write_file", {"path": "报告.txt", "content": "本周无事。\n"}), "（结束）"]


def demo_profiles(workspace: Path) -> None:
    print("== 一：同一个任务，两份配置 ==")
    for name in ["readonly", "coding"]:
        print(f"配置 {name}：")
        make(PROFILES[name], write_script(), workspace, [Answer(True)]).send("写一份报告")
    print()


def demo_describe(workspace: Path) -> None:
    print("== 二：每个插件登记了什么 ==")
    harness = make(PROFILES["coding"], [], workspace)
    for name, registered in harness.context.describe().items():
        print(f"  {name:<11} {'；'.join(registered)}")
    print(f"模型看得到的工具：{[spec.name for spec in harness.context.tools.specs()]}")
    harness.context.unload("work_tools")
    print("卸载 work_tools 之后：")
    print(f"模型看得到的工具：{[spec.name for spec in harness.context.tools.specs()]}")
    print()


def demo_onion(workspace: Path) -> None:
    print("== 三：一层套一层 ==")
    patch = {
        "plugins": [
            {"name": "外层", "kind": "trace", "before": "redact"},
            {"name": "内层", "kind": "trace", "before": "file_tools"},
            {"name": "progress", "remove": True},
        ]
    }
    config = apply_patch(PROFILES["coding"], patch)
    print(f"装载顺序：{[item['name'] for item in config['plugins']]}")
    harness = make(config, [], workspace, [Answer(True), Answer(False)])
    write = ToolCall("call-1", "write_file", {"path": "a.txt", "content": "一"})
    print("人批准的时候：")
    print(f"    结果：{harness.context.tools.execute(write)}")
    print("人不批准的时候（guard 没有调用 next，里面的几层根本没有进去）：")
    print(f"    结果：{harness.context.tools.execute(write)}")
    print()


def noisy_plugin(scope: Scope) -> None:
    """一个坏掉的“听众”。"""

    def step_done(**data) -> None:
        raise RuntimeError("显示进度的代码写错了")

    scope.on("step/done", step_done)


def broken_guard_plugin(scope: Scope) -> None:
    """一个坏掉的“经手的人”：它本来该做检查，但是一运行就出错。"""

    def check(call, next):
        raise RuntimeError("检查的代码写错了")

    scope.wrap("tools/execute", check)


def demo_broken(workspace: Path) -> None:
    print("== 四：插件坏了会怎样 ==")
    harness = make(PROFILES["readonly"], [ask_for("read_file", {"path": "notes.txt"}), "读到了。"], workspace)
    harness.context.load("noisy", noisy_plugin)
    harness.context.events.on("plugin/error", lambda event, error: print(f"  （有插件在 {event} 时出错：{error}）"))
    result = harness.send("读一下 notes.txt")
    print(f"听的人坏了：回合照常结束，结果是 {result.outcome}")

    harness = make(PROFILES["readonly"], [], workspace)
    harness.context.load("broken_guard", broken_guard_plugin)
    answer = harness.context.tools.execute(ToolCall("call-1", "read_file", {"path": "notes.txt"}))
    print(f"经手的人坏了：{answer}")
    print()


def shout_plugin(scope: Scope) -> None:
    """自己写的插件：加一个工具，再听一件事。一共十来行。"""
    from tools import Tool

    times = scope.options.get("times", 2)
    schema = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
    scope.add_tool(Tool("shout", "把一句话大声说几遍", schema, lambda text: (text + "！") * times))
    scope.on("turn/done", lambda result: print(f"  （shout 插件：这个回合用了 {result.steps} 步）"))


def demo_own_plugin(workspace: Path) -> None:
    print("== 五：自己写一个插件，用补丁加进配置 ==")
    import builtin

    builtin.PLUGINS["shout"] = shout_plugin  # 登记到插件表里，配置里就能用名字提到它
    patch = json.loads('{"plugins": [{"name": "shout", "options": {"times": 3}}], "limits": {"max_steps": 5}}')
    config = apply_patch(PROFILES["readonly"], patch)
    print(f"打了补丁的配置：{json.dumps(config, ensure_ascii=False)}")
    make(config, [ask_for("shout", {"text": "下课"}), "喊完了。"], workspace).send("喊一声下课")
    del builtin.PLUGINS["shout"]
    print()


def main() -> int:
    with tempfile.TemporaryDirectory() as name:
        workspace = Path(name) / "工作区"
        workspace.mkdir()
        (workspace / "notes.txt").write_text("周五之前交实验报告。\n", encoding="utf-8")
        for demo in [demo_profiles, demo_describe, demo_onion, demo_broken, demo_own_plugin]:
            demo(workspace)
    return 0


if __name__ == "__main__":
    sys.exit(main())
