"""第 5 课：上下文——每次交给模型的消息，是从日志**算**出来的。

    上下文 = build_context(日志)

build_context 是一个纯函数：同一份日志，算出来的上下文永远相同。
日志只增不减；上下文可以变短——靠的是“压缩”：用一段摘要代替前面的记录。
压缩本身也是日志里的一条记录，原来的记录一条都不删。
"""

import json

from log import VISIBLE, Entry, SessionLog
from model import Message, Model

SUMMARY_HEADER = "【之前的对话太长，下面是它的摘要】\n"

SUMMARY_PROMPT = (
    "下面是一段用户和助手的对话记录，其中有助手使用工具的过程。请把它整理成一份摘要，"
    "让助手只看摘要就能接着工作。摘要里要有：用户想要什么；已经做了什么、查到了什么（保留具体的文件名和数字）；"
    "还有什么没做。不要编造记录里没有的内容。"
)


def build_context(entries: list[Entry]) -> list[Message]:
    """从日志算出交给模型的消息列表。"""
    messages = [Message("system", entry.text) for entry in entries if entry.kind == "system"]

    start, summary = 0, ""
    for entry in entries:
        if entry.kind == "compaction":  # 以最后一次压缩为准
            start = entry.extra["upto"]
            summary = entry.text
    if start:
        messages.append(Message("user", SUMMARY_HEADER + summary))

    for entry in entries[start:]:
        if entry.kind in VISIBLE:
            messages.append(Message(entry.kind, entry.text, list(entry.tool_calls), entry.tool_call_id))
    return messages


def entry_chars(entry: Entry) -> int:
    if entry.kind not in VISIBLE:
        return 0
    size = len(entry.text)
    for call in entry.tool_calls:
        size += len(call.name) + len(json.dumps(call.arguments, ensure_ascii=False))
    return size


def count_chars(messages: list[Message]) -> int:
    """这些消息一共多少个字符（请求的参数也算）。用字符数代替 token 数，见第 2 课。"""
    total = 0
    for message in messages:
        total += len(message.text)
        for call in message.tool_calls:
            total += len(call.name) + len(json.dumps(call.arguments, ensure_ascii=False))
    return total


def choose_cut(entries: list[Entry], keep_recent: int) -> int:
    """从哪里切？返回一个下标：它之前的记录交给摘要，从它开始的记录原样保留。

    两条要求：
      1. 保留的部分不超过 keep_recent 个字符（但至少保留最后一步）；
      2. 只能切在 user 或 assistant 记录的前面——不能把一份请求和它的结果切开。
    """
    candidates = [index for index, entry in enumerate(entries) if entry.kind in ("user", "assistant")]
    if not candidates:
        return 0
    kept = 0
    sizes_from = {}
    for index in range(len(entries) - 1, -1, -1):
        kept += entry_chars(entries[index])
        sizes_from[index] = kept
    for index in candidates:  # 从前往后找：第一个“保留部分够小”的位置，保留得最多
        if sizes_from[index] <= keep_recent:
            return index
    return candidates[-1]


def render(entries: list[Entry]) -> str:
    """把一段记录写成给摘要模型看的文字。"""
    lines = []
    for entry in entries:
        if entry.kind == "user":
            lines.append(f"用户：{entry.text}")
        elif entry.kind == "assistant":
            if entry.text:
                lines.append(f"助手：{entry.text}")
            for call in entry.tool_calls:
                lines.append(f"助手请求工具 {call.name}：{json.dumps(call.arguments, ensure_ascii=False)}")
        elif entry.kind == "tool":
            lines.append(f"工具结果：{entry.text}")
    return "\n".join(lines)


def compact(log: SessionLog, summarizer: Model, keep_recent: int) -> int:
    """压缩一次：让模型给前面的记录写摘要，把摘要作为一条 compaction 记录追加到日志里。

    返回这次压缩交给模型多少个字符；没有东西可压缩时返回 0。
    """
    entries = log.entries
    start, previous = 0, ""
    for entry in entries:
        if entry.kind == "compaction":
            start, previous = entry.extra["upto"], entry.text
    cut = choose_cut(entries, keep_recent)
    if cut <= start:
        return 0  # 能压缩的上一次都压缩过了

    material = ""
    if previous:
        material += f"【更早的摘要】\n{previous}\n\n"
    material += f"【要整理的对话记录】\n{render(entries[start:cut])}"
    request = [Message("system", SUMMARY_PROMPT), Message("user", material)]

    reply = summarizer.reply(request, [])  # 不给工具：只要它写一段文字
    log.append(Entry("compaction", reply.text, extra={"upto": cut}))
    return count_chars(request)


def check_messages(messages: list[Message]) -> str:
    """消息列表合法吗？（第 4 课的规则：每一份请求后面必须紧跟着它的结果。）"""
    index = 0
    while index < len(messages):
        message = messages[index]
        index += 1
        if message.role == "tool":
            return f"第 {index} 条是工具的结果，但它前面没有对应的请求"
        for call in message.tool_calls:
            if index >= len(messages) or messages[index].role != "tool":
                return f"请求 {call.id} 没有结果"
            if messages[index].tool_call_id != call.id:
                return f"请求 {call.id} 后面跟的是 {messages[index].tool_call_id} 的结果"
            index += 1
    return ""
