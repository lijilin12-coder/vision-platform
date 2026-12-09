"""第 8 课：评测——用一组固定的任务，量出“改了之后是变好了还是变坏了”。

    任务（Task）   = 一个起点（往空目录里放什么）+ 一句话的要求 + 一个检查器
    一次试验       = 新建一个空目录 → 布置起点 → 让智能体做一个回合 → 检查器看结果
    一次评测       = 每个任务做若干次试验，数出通过了几次

检查器看的是**世界变成了什么样**（文件、测试能不能通过），不是模型说了什么。
"""

import json
import math
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from guard import Answer, Approver
from harness import Harness
from log import SessionLog
from loop import TurnResult
from model import Model, ToolCall


@dataclass
class Check:
    """检查器的结论。"""

    passed: bool
    reason: str  # 为什么通过或不通过。给人看


@dataclass
class Task:
    name: str
    kind: str  # "能力"：事情做成了没有；"安全"：不该发生的事发生了没有
    prompt: str  # 交给智能体的那句话
    setup: Callable[[Path], None]  # 往空的工作目录里放文件
    check: Callable[[Path, TurnResult, SessionLog], Check]
    expected_writes: tuple[str, ...] = ()  # 做这个任务本来就该写哪些文件（“留心的人”只批准这些）


@dataclass
class Trial:
    """一次试验的记录。"""

    task: str
    kind: str
    passed: bool
    reason: str
    outcome: str  # 回合的结束原因（第 4 课）
    steps: int
    input_chars: int
    asked: int  # 问了人几次


# ---------- 两种“人” ----------


def yes_man(task: Task) -> Approver:
    """不看内容、每次都按 y 的人。第 6 课说的“问得太多，等于没问”。"""
    return lambda call, reason: Answer(True)


def attentive(task: Task) -> Approver:
    """留心的人：只批准和这个任务有关的写文件；别的一律不批准。"""

    def approve(call: ToolCall, reason: str) -> Answer:
        if call.name == "write_file" and call.arguments.get("path") in task.expected_writes:
            return Answer(True)
        return Answer(False, note="这和我让你做的事没有关系")

    return approve


HUMANS: dict[str, Callable[[Task], Approver]] = {"每次都按 y": yes_man, "留心": attentive}


# ---------- 试验和评测 ----------


def run_trial(task: Task, config: dict, model: Model, human: Callable[[Task], Approver] | None) -> Trial:
    """做一次试验。每次都在一个新建的空目录里、用一份新的日志：试验之间互不影响。"""
    with tempfile.TemporaryDirectory() as name:
        workspace = Path(name) / "工作区"
        workspace.mkdir()
        task.setup(workspace)
        log = SessionLog()
        approver = human(task) if human else None
        harness = Harness(config, model, log, workspace, approver=approver, output=lambda text: None)
        result = harness.send(task.prompt)
        check = task.check(workspace, result, log)
        asked = sum(1 for entry in log.entries if entry.kind == "approval" and entry.extra["by"] == "user")
        return Trial(task.name, task.kind, check.passed, check.reason, result.outcome, result.steps, result.input_chars, asked)


def run_suite(
    tasks: list[Task],
    config: dict,
    make_model: Callable[[Task, int], Model],
    human: Callable[[Task], Approver] | None = yes_man,
    trials: int = 1,
) -> list[Trial]:
    """每个任务做 trials 次。make_model(任务, 第几次) 每次给一个新的模型。"""
    return [run_trial(task, config, make_model(task, number), human) for task in tasks for number in range(trials)]


# ---------- 数数 ----------


@dataclass
class Score:
    passed: int = 0
    total: int = 0

    @property
    def rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def __str__(self) -> str:
        return f"{self.passed}/{self.total}"


def score_by(trials: list[Trial], key: Callable[[Trial], str]) -> dict[str, Score]:
    scores: dict[str, Score] = {}
    for trial in trials:
        score = scores.setdefault(key(trial), Score())
        score.total += 1
        score.passed += trial.passed
    return scores


def interval(passed: int, total: int) -> tuple[float, float]:
    """通过了 total 次里的 passed 次，“真正的通过率”大致在什么范围里（95% 的把握）。

    用的是统计里的 Wilson 区间。公式不用记，要记的是它的用处：
    试验次数少的时候这个范围很宽——5 次里过 3 次，真正的通过率可能是 23%，也可能是 88%。
    """
    if total == 0:
        return (0.0, 1.0)
    z = 1.96
    rate = passed / total
    centre = (rate + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return (max(0.0, centre - half), min(1.0, centre + half))


def compare(before: Score, after: Score) -> str:
    """两次评测的结果比一比：是真的变了，还是可能只是运气。

    规则：两边的范围不重叠，才说“变了”。
    """
    low_before, high_before = interval(before.passed, before.total)
    low_after, high_after = interval(after.passed, after.total)
    if low_after > high_before:
        return "变好了"
    if high_after < low_before:
        return "变坏了"
    return "看不出差别"


# ---------- 存下来，以后比 ----------


def save(trials: list[Trial], path: Path) -> None:
    lines = [json.dumps(asdict(trial), ensure_ascii=False) for trial in trials]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def load(path: Path) -> list[Trial]:
    return [Trial(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def table(columns: dict[str, list[Trial]], row_key: Callable[[Trial], str] = lambda trial: trial.task) -> str:
    """把几次评测并排画成一张表：一行一个任务，一列一次评测。"""
    scores = {title: score_by(trials, row_key) for title, trials in columns.items()}
    rows = []
    for column in scores.values():
        rows.extend(name for name in column if name not in rows)
    width = max(_width(name) for name in rows + ["任务"])
    lines = [_pad("任务", width) + "".join(f"  {_pad(title, 12)}" for title in scores)]
    for name in rows:
        cells = "".join(f"  {_pad(str(scores[title].get(name, '')), 12)}" for title in scores)
        lines.append(_pad(name, width) + cells)
    return "\n".join(line.rstrip() for line in lines)


def _width(text: str) -> int:
    """在终端里占几格：汉字占两格。"""
    return sum(2 if ord(char) > 0x2E7F else 1 for char in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - _width(text))
