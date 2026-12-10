"""第 5 课：循环，改成在日志上工作。

和第 4 课相比：
  - 没有 messages 列表了。循环只做两件事：往日志里追加记录；每一步开始时从日志算出上下文；
  - 模型的请求**先记下来，再执行**；每份结果一出来就记；
  - 上下文太长时，先压缩再继续；
  - 每个回合怎么结束的，也记进日志。
"""

import json
from dataclasses import dataclass
from typing import Callable

from context import build_context, compact, count_chars
from log import Entry, SessionLog, missing_results
from model import Model, ModelError, ToolCall
from tools import ToolBox


@dataclass
class Limits:
    max_steps: int = 20
    max_input_chars: int = 200_000  # 一个回合里累计最多交给模型多少个字符
    max_repeats: int = 3
    compact_at: int = 40_000  # 上下文超过这么多个字符，就在下一步之前压缩
    keep_recent: int = 10_000  # 压缩时，最近的这么多个字符原样保留
    max_context_chars: int = 100_000  # 模型一次最多能读这么多（上下文窗口）。压缩之后还超，就只能停


@dataclass
class TurnResult:
    outcome: str
    text: str
    steps: int
    input_chars: int


OUTCOMES = {
    "done": "模型给出了不带请求的回答",
    "max_steps": "步数用完了",
    "over_budget": "交给模型的内容超过了预算",
    "context_full": "上下文放不下了",
    "stuck": "模型在重复一模一样的请求",
    "truncated": "模型的回答被截断了",
    "model_error": "调用模型出错",
    "cancelled": "用户取消了",
}

CANCELLED = "（用户在这份请求执行期间取消了。它可能已经执行，也可能没有；结果没有记下来。）"

# 每一步做完时调用：第几步、这一步开始时上下文有多少个字符、这一步新增的记录
OnStep = Callable[[int, int, list[Entry]], None]


def run_turn(
    model: Model,
    toolbox: ToolBox,
    log: SessionLog,
    limits: Limits | None = None,
    on_step: OnStep | None = None,
    summarizer: Model | None = None,
) -> TurnResult:
    """做一个回合。日志的最后一条应该是用户刚说的话。"""
    limits = limits or Limits()
    steps = 0
    input_chars = 0
    last_signature = ""
    repeats = 0

    def stop(outcome: str, text: str) -> TurnResult:
        log.append(Entry("turn_end", extra={"outcome": outcome, "steps": steps, "input_chars": input_chars}))
        return TurnResult(outcome, text, steps, input_chars)

    while True:
        if steps >= limits.max_steps:
            return stop("max_steps", f"（做了 {steps} 步还没有结束，先停在这里。说“继续”可以接着做。）")

        # ---- 从日志算出这一步的上下文；太长就先压缩 ----
        try:
            messages = build_context(log.entries)
            if count_chars(messages) > limits.compact_at:
                input_chars += compact(log, summarizer or model, limits.keep_recent)
                messages = build_context(log.entries)
        except ModelError as error:
            return stop("model_error", f"（压缩上下文时调用模型出错：{error}）")
        size = count_chars(messages)
        if size > limits.max_context_chars:
            return stop("context_full", f"（上下文有 {size} 个字符，压缩之后模型仍然读不下，只能停在这里。）")
        if input_chars + size > limits.max_input_chars:
            return stop("over_budget", f"（这个回合已经交给模型 {input_chars} 个字符，再做一步就超出预算了，先停在这里。）")

        # ---- 一步 ----
        steps += 1
        input_chars += size
        first_new = len(log.entries)
        try:
            reply = model.reply(messages, toolbox.specs())
            if reply.stop == "length":
                return stop("truncated", "（模型的回答太长，被截断了。这一步没有执行。）")
            log.append(Entry("assistant", reply.text, list(reply.tool_calls)))  # 先记下请求
            for call in reply.tool_calls:
                log.append(Entry("tool", toolbox.execute(call), tool_call_id=call.id))  # 再执行，出一份结果记一份
        except ModelError as error:
            return stop("model_error", f"（调用模型出错：{error}）")
        except KeyboardInterrupt:
            for entry in missing_results(log.entries, CANCELLED):
                log.append(entry)
            return stop("cancelled", "（已取消。）")

        if on_step:
            on_step(steps, size, log.entries[first_new:])

        if not reply.tool_calls:
            return stop("done", reply.text)

        signature = signature_of(reply.tool_calls)
        repeats = repeats + 1 if signature == last_signature else 1
        last_signature = signature
        if repeats >= limits.max_repeats:
            return stop("stuck", f"（模型连续 {repeats} 次提出一模一样的请求，看起来卡住了，先停在这里。）")


def signature_of(calls: list[ToolCall]) -> str:
    return json.dumps([[call.name, call.arguments] for call in calls], ensure_ascii=False, sort_keys=True)


class Agent:
    """智能体：模型 + 工具 + 循环 + 一份日志。日志在文件里，所以程序重启之后可以接着做。"""

    def __init__(
        self,
        model: Model,
        toolbox: ToolBox,
        log: SessionLog,
        system: str = "",
        limits: Limits | None = None,
        on_step: OnStep | None = None,
        summarizer: Model | None = None,
    ) -> None:
        self.model = model
        self.toolbox = toolbox
        self.log = log
        self.limits = limits
        self.on_step = on_step
        self.summarizer = summarizer
        if system and not log.entries:  # 只有全新的会话才写系统提示词；接着做的会话，它已经在日志里了
            log.append(Entry("system", system))

    def send(self, text: str) -> TurnResult:
        self.log.append(Entry("user", text))
        return run_turn(self.model, self.toolbox, self.log, self.limits, self.on_step, self.summarizer)
