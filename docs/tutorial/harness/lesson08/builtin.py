"""第 7 课：自带的插件。前几课的功能，在这里都变成了插件。

    名字          做什么                                  前几课里它是
    file_tools    两个只读工具                            第 3 课的 file_tools
    work_tools    写文件、运行命令                        第 6 课的 work_tools
    guard         策略和审批                              第 6 课的 GuardedToolBox
    redact        把工具结果里的密钥抹掉                  第 6 课的练习 3
    progress      显示每一步在做什么                      第 4 课的 on_step
    stats         统计调用了几次模型、交给它多少字符      第 4 课 TurnResult 里的数字
    trace         显示每一层“经手”的进和出（教学用）      ——
"""

import re
import sys
from pathlib import Path

from context import count_chars
from guard import Policy, Rule, default_policy
from log import Entry
from model import Reply, ToolCall
from plugins import Plugin, PluginError, Scope
from tools import file_tools
from work_tools import work_tools


def file_tools_plugin(scope: Scope) -> None:
    for tool in file_tools(Path(scope.need("workspace"))):
        scope.add_tool(tool)


def work_tools_plugin(scope: Scope) -> None:
    timeout = scope.options.get("timeout", 30.0)
    for tool in work_tools(Path(scope.need("workspace")), timeout=timeout):
        scope.add_tool(tool)


def guard_plugin(scope: Scope) -> None:
    """策略和审批。逻辑和第 6 课的 GuardedToolBox.execute 一样，只是换成了“经手 tools/execute”。

    选项 allow_commands：一组命令的开头，以它们开头的命令直接允许。例如 [["git", "status"]]。
    """
    policy = default_policy(scope.options.get("python", sys.executable))
    for prefix in scope.options.get("allow_commands", []):
        rule = Rule("run_command", "allow", "配置里允许的命令", when=lambda a, p=list(prefix): a["args"][: len(p)] == p)
        policy = Policy([rule] + policy.rules)
    approver = scope.context.services.get("approver")  # 没有人可以问也行：那就都按“不”处理
    remembered: set[str] = set()

    def record(call: ToolCall, action: str, reason: str, approved: bool, by: str, note: str = "") -> None:
        extra = {"tool": call.name, "action": action, "approved": approved, "by": by}
        if note:
            extra["note"] = note
        scope.log.append(Entry("approval", reason, tool_call_id=call.id, extra=extra))

    def guard(call: ToolCall, next):
        if scope.context.tools.problem_with(call):
            return next(call)  # 读不懂的请求不用裁决：里面那层会把毛病交回去，不会执行
        decision = policy.decide(call)
        if decision.action == "deny":
            record(call, "deny", decision.reason, False, "policy")
            return f"没有执行：策略不允许。{decision.reason}。"
        if decision.action == "ask" and decision.key not in remembered:
            if approver is None:
                record(call, "ask", decision.reason, False, "nobody")
                return "没有执行：这个操作需要人批准，但现在没有人可以问。"
            answer = approver(call, decision.reason)
            record(call, "ask", decision.reason, answer.approved, "user", answer.note)
            if not answer.approved:
                said = f"用户说：{answer.note}" if answer.note else "用户没有说原因。"
                return f"没有执行：用户没有批准。{said}"
            if answer.always:
                remembered.add(decision.key)
        else:
            record(call, decision.action, decision.reason, True, "policy" if decision.action == "allow" else "remembered")
        return next(call)

    scope.wrap("tools/execute", guard)


SECRET = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}")


def redact_plugin(scope: Scope) -> None:
    """工具的结果里如果有形如 sk-…… 的密钥，抹掉再往外交。它改的是“出来的东西”，所以写在 next 之后。"""

    def redact(call: ToolCall, next):
        result = next(call)
        return SECRET.sub("sk-…（已隐去）", result)

    scope.wrap("tools/execute", redact)


def progress_plugin(scope: Scope) -> None:
    write = scope.context.services.get("output", print)

    def step_done(number: int, size: int, entries: list[Entry]) -> None:
        for entry in entries:
            if entry.kind == "assistant":
                for call in entry.tool_calls:
                    write(f"  第 {number} 步 [请求] {call.name} {_short(call)}".rstrip())
                if entry.text and not entry.tool_calls:
                    write(f"  第 {number} 步 [回答] {entry.text}")
            elif entry.kind == "approval" and not entry.extra["approved"]:
                write(f"         [不放行] {entry.extra.get('note') or entry.text}")
            elif entry.kind == "tool":
                lines = entry.text.strip().splitlines()
                write(f"         [结果] {lines[-1] if lines else ''}")

    scope.on("step/done", step_done)


def _short(call: ToolCall) -> str:
    if call.name == "run_command":
        return " ".join("python" if arg == sys.executable else arg for arg in call.arguments.get("args", []))
    return str(call.arguments.get("path", ""))


class Stats:
    def __init__(self) -> None:
        self.model_calls = 0
        self.input_chars = 0
        self.tool_calls = 0
        self.turns = 0


def stats_plugin(scope: Scope) -> None:
    """统计。它把结果作为一样“服务”提供出来，别的代码用 need("stats") 拿到。"""
    stats = Stats()

    def count_model(request, next) -> Reply:
        stats.model_calls += 1
        stats.input_chars += count_chars(request.messages)
        return next(request)

    def count_tool(call: ToolCall, next):
        stats.tool_calls += 1
        return next(call)

    def turn_done(result) -> None:
        stats.turns += 1

    scope.wrap("model/reply", count_model)
    scope.wrap("tools/execute", count_tool)
    scope.on("turn/done", turn_done)
    scope.provide("stats", stats)


def trace_plugin(scope: Scope) -> None:
    """教学用：在自己这一层的进和出各打印一行，用来看清“一层套一层”。选项 label 是这一层的名字。"""
    write = scope.context.services.get("output", print)
    label = scope.options.get("label", scope.name)

    def trace(call: ToolCall, next):
        write(f"    → 进 {label}")
        result = next(call)
        write(f"    ← 出 {label}")
        return result

    scope.wrap("tools/execute", trace)


PLUGINS: dict[str, Plugin] = {
    "file_tools": file_tools_plugin,
    "work_tools": work_tools_plugin,
    "guard": guard_plugin,
    "redact": redact_plugin,
    "progress": progress_plugin,
    "stats": stats_plugin,
    "trace": trace_plugin,
}


def find_plugin(kind: str) -> Plugin:
    if kind not in PLUGINS:
        raise PluginError(f"没有叫 {kind} 的插件。有这些：{'、'.join(PLUGINS)}")
    return PLUGINS[kind]
