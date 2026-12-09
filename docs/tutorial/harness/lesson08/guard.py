"""第 6 课：守卫——在“模型提出请求”和“真的执行”之间，决定该不该做。

三样东西：
  - 策略（Policy）：一组规则，对每一份请求给出裁决——允许（allow）、拒绝（deny），还是问人（ask）；
  - 审批（Approver）：裁决是“问人”时，把这份请求原原本本拿给人看，由人决定；
  - GuardedToolBox：把上面两样套在 ToolBox 外面。它和 ToolBox 长得一样（有 specs 和 execute），
    所以循环（loop.py）一行都不用改。

每一次裁决都记进日志。
"""

import json
import os
import sys
from dataclasses import dataclass
from typing import Callable

from log import Entry, SessionLog
from model import ToolCall, ToolSpec
from tools import ToolBox


def always(arguments: dict) -> bool:
    return True


def call_key(name: str) -> Callable[[dict], str]:
    """“同一件事”的默认定义：工具相同，参数也完全相同。"""
    return lambda arguments: name + ":" + json.dumps(arguments, ensure_ascii=False, sort_keys=True)


@dataclass
class Rule:
    tool: str  # 管哪个工具
    action: str  # "allow"、"ask" 或 "deny"
    reason: str  # 理由。给人看，拒绝时也给模型看
    when: Callable[[dict], bool] = always  # 参数满足什么条件时适用
    key: Callable[[dict], str] | None = None  # 人说“以后都允许”时，什么算“同一件事”


@dataclass
class Decision:
    action: str
    reason: str
    key: str = ""


class Policy:
    """策略：规则从上往下看，第一条适用的说了算。一条都不适用时——问人。"""

    def __init__(self, rules: list[Rule]) -> None:
        self.rules = list(rules)

    def decide(self, call: ToolCall) -> Decision:
        for rule in self.rules:
            if rule.tool == call.name and rule.when(call.arguments):
                key = (rule.key or call_key(call.name))(call.arguments)
                return Decision(rule.action, rule.reason, key)
        return Decision("ask", "没有规则提到这个工具", call_key(call.name)(call.arguments))


def path_parts(path: str) -> list[str]:
    """把路径算成一节一节的，供规则判断用。

    必须先把 .. 算掉、把两种斜杠统一、把大小写统一（Windows 不分大小写）。
    否则 "src/../.git/config"、".git\\\\config"、".GIT/config" 都能绕过“不许碰 .git”的规则。
    """
    normalized = os.path.normpath(path.replace("\\", "/")).replace("\\", "/")
    return [part.lower() for part in normalized.split("/") if part not in ("", ".")]


def default_policy(python: str = sys.executable) -> Policy:
    """这一课用的策略。读：允许。写：问。运行测试：允许。别的命令：问。碰 .git：拒绝。"""

    def in_git(arguments: dict) -> bool:
        return ".git" in path_parts(arguments["path"])

    def is_unittest(arguments: dict) -> bool:
        return arguments["args"][:3] == [python, "-m", "unittest"]

    return Policy(
        [
            Rule("list_files", "allow", "只是看"),
            Rule("read_file", "allow", "只是看"),
            Rule("write_file", "deny", "不允许改 .git 目录里的东西", when=in_git),
            Rule("write_file", "ask", "要写文件", key=lambda a: "write_file:" + "/".join(path_parts(a["path"]))),
            Rule("run_command", "allow", "运行测试", when=is_unittest),
            Rule("run_command", "ask", "要运行命令"),
        ]
    )


@dataclass
class Answer:
    """人对一次询问的回答。"""

    approved: bool
    always: bool = False  # 这个会话里，以后同一件事不用再问
    note: str = ""  # 人想对模型说的话（多半是拒绝的原因）


# 审批：拿到请求和“为什么要问”，返回人的回答
Approver = Callable[[ToolCall, str], Answer]


class GuardedToolBox:
    """带守卫的工具箱。"""

    def __init__(self, inner: ToolBox, policy: Policy, approver: Approver | None, log: SessionLog) -> None:
        self.inner = inner
        self.policy = policy
        self.approver = approver  # None 表示没有人可以问
        self.log = log
        self.remembered: set[str] = set()  # 人说过“以后都允许”的那些事

    def specs(self) -> list[ToolSpec]:
        return self.inner.specs()

    def execute(self, call: ToolCall) -> str:
        # 1. 请求本身读得懂吗？读不懂的不用裁决，直接把毛病交回去（它不会被执行）
        if self.inner.problem_with(call):
            return self.inner.execute(call)

        # 2. 策略怎么说
        decision = self.policy.decide(call)
        if decision.action == "deny":
            self._record(call, decision, approved=False, by="policy")
            return f"没有执行：策略不允许。{decision.reason}。"
        if decision.action == "ask" and decision.key not in self.remembered:
            # 3. 问人
            if self.approver is None:
                self._record(call, decision, approved=False, by="nobody")
                return "没有执行：这个操作需要人批准，但现在没有人可以问。"
            answer = self.approver(call, decision.reason)
            self._record(call, decision, approved=answer.approved, by="user", note=answer.note, always=answer.always)
            if not answer.approved:
                said = f"用户说：{answer.note}" if answer.note else "用户没有说原因。"
                return f"没有执行：用户没有批准。{said}"
            if answer.always:
                self.remembered.add(decision.key)
        else:
            by = "policy" if decision.action == "allow" else "remembered"
            self._record(call, decision, approved=True, by=by)

        # 4. 执行
        return self.inner.execute(call)

    def _record(self, call: ToolCall, decision: Decision, approved: bool, by: str, note: str = "", always: bool = False) -> None:
        extra = {"tool": call.name, "action": decision.action, "approved": approved, "by": by}
        if note:
            extra["note"] = note
        if always:
            extra["always"] = True
        self.log.append(Entry("approval", decision.reason, tool_call_id=call.id, extra=extra))


def describe(call: ToolCall, limit: int = 400) -> str:
    """把一份请求原原本本写出来给人看：工具名，以及每一个参数的真实内容。"""
    lines = [f"工具：{call.name}"]
    for name, value in call.arguments.items():
        if isinstance(value, list):
            text = json.dumps(value, ensure_ascii=False)
        else:
            text = str(value)
        if len(text) > limit:
            text = text[:limit] + f"…（共 {len(text)} 个字符，只显示了开头）"
        if "\n" in text:
            lines.append(f"{name}：")
            lines.extend("    " + line for line in text.splitlines())
        else:
            lines.append(f"{name}：{text}")
    return "\n".join(lines)


def console_approver(call: ToolCall, reason: str, read=input, write=print) -> Answer:
    """在终端里问人。"""
    write("")
    write(f"—— 需要你批准：{reason} ——")
    write(describe(call))
    while True:
        typed = read("允许吗？ y = 允许这一次，a = 这个会话里同样的事都允许，n = 不允许：").strip().lower()
        if typed == "y":
            return Answer(True)
        if typed == "a":
            return Answer(True, always=True)
        if typed == "n":
            return Answer(False, note=read("想告诉模型为什么吗？（可以直接回车）").strip())
