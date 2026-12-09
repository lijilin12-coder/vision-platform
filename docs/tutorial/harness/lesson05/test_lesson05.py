"""第 5 课的测试。

运行（在这个文件夹里）：python -m unittest -v
"""

import contextlib
import io
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import chat
import demo
from context import SUMMARY_HEADER, build_context, check_messages, choose_cut, compact, count_chars, render
from log import INTERRUPTED, Entry, LogError, SessionLog, missing_results
from loop import CANCELLED, Agent, Limits, run_turn
from model import Message, ModelError, Reply, ScriptedModel, ToolCall, ask_for
from tools import Tool, ToolBox

HERE = Path(__file__).parent


class PowerCut(BaseException):
    """模拟断电。循环接不住它。"""


def echo_toolbox() -> ToolBox:
    def echo(text: str) -> str:
        if text == "按下 Ctrl+C":
            raise KeyboardInterrupt
        if text == "断电":
            raise PowerCut
        return text

    schema = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
    return ToolBox([Tool("echo", "原样返回", schema, echo)])


def echo(text: str, id: str = "call-1") -> Reply:
    return ask_for("echo", {"text": text}, id=id)


def two(first: str, second: str) -> Reply:
    return Reply(tool_calls=[ToolCall("call-1", "echo", {"text": first}), ToolCall("call-2", "echo", {"text": second})], stop="tool")


def kinds(log: SessionLog) -> list[str]:
    return [entry.kind for entry in log.entries]


class WithDirectory(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory(prefix="会话 目录 ")
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "会话.jsonl"


class LogFileTest(WithDirectory):
    def test_round_trip_keeps_every_field(self) -> None:
        entries = [
            Entry("system", "规则"),
            Entry("user", "中文\n第二行"),
            Entry("assistant", "我看看", [ToolCall("call-1", "echo", {"text": "啊"}), ToolCall("call-2", "x", {}, problem="参数坏了")]),
            Entry("tool", "啊", tool_call_id="call-1"),
            Entry("tool", "错误：参数坏了", tool_call_id="call-2"),
            Entry("compaction", "摘要", extra={"upto": 3}),
            Entry("turn_end", extra={"outcome": "done", "steps": 1, "input_chars": 9}),
        ]
        log = SessionLog(self.path)
        for entry in entries:
            log.append(entry)
        self.assertEqual(SessionLog(self.path).entries, entries)
        self.assertEqual(len(self.path.read_bytes().splitlines()), 7)  # 一条记录一行
        self.assertNotIn(b"\r", self.path.read_bytes())  # Windows 上也只用 \n 换行

    def test_append_never_changes_what_is_already_there(self) -> None:
        log = SessionLog(self.path)
        log.append(Entry("user", "一"))
        before = self.path.read_bytes()
        log.append(Entry("user", "二"))
        self.assertTrue(self.path.read_bytes().startswith(before))

    def test_every_append_is_on_disk_immediately(self) -> None:
        log = SessionLog(self.path)
        log.append(Entry("user", "一"))
        self.assertEqual(SessionLog(self.path).entries, [Entry("user", "一")])  # 不用等 log 被关掉

    def test_half_written_last_line_is_dropped(self) -> None:
        log = SessionLog(self.path)
        log.append(Entry("user", "一"))
        good = self.path.read_bytes()
        with open(self.path, "ab") as file:
            file.write('{"kind": "user", "text": "写到一半'.encode("utf-8"))  # 没有结尾，也没有换行

        reopened = SessionLog(self.path)
        self.assertEqual(reopened.entries, [Entry("user", "一")])
        self.assertEqual(self.path.read_bytes(), good)  # 半行被去掉了
        reopened.append(Entry("user", "二"))  # 新记录不会接在半行后面
        self.assertEqual(SessionLog(self.path).entries, [Entry("user", "一"), Entry("user", "二")])

    def test_broken_line_in_the_middle_is_an_error(self) -> None:
        self.path.write_text('{"kind": "user", "text": "一"}\n这一行坏了\n{"kind": "user", "text": "三"}\n', encoding="utf-8")
        with self.assertRaises(LogError) as caught:
            SessionLog(self.path)
        self.assertIn("第 2 行读不出来", str(caught.exception))

    def test_memory_only_log_writes_nothing(self) -> None:
        log = SessionLog()
        log.append(Entry("user", "一"))
        self.assertEqual(len(log.entries), 1)
        self.assertFalse(self.path.exists())


class MissingResultsTest(unittest.TestCase):
    def test_finds_requests_without_results_at_the_tail(self) -> None:
        request = Entry("assistant", "", [ToolCall("c1", "echo", {}), ToolCall("c2", "echo", {})])
        self.assertEqual(missing_results([Entry("user", "开始"), request], "？"), [Entry("tool", "？", tool_call_id="c1"), Entry("tool", "？", tool_call_id="c2")])
        partly = [Entry("user", "开始"), request, Entry("tool", "好", tool_call_id="c1")]
        self.assertEqual(missing_results(partly, "？"), [Entry("tool", "？", tool_call_id="c2")])

    def test_nothing_missing(self) -> None:
        request = Entry("assistant", "", [ToolCall("c1", "echo", {})])
        complete = [Entry("user", "开始"), request, Entry("tool", "好", tool_call_id="c1")]
        for entries in [[], [Entry("user", "开始")], complete, complete + [Entry("assistant", "完成"), Entry("turn_end")], complete + [Entry("user", "继续")]]:
            self.assertEqual(missing_results(entries, "？"), [])

    def test_only_looks_at_the_tail(self) -> None:
        # 很久以前的一份没有结果的请求（真的日志里不会有），后面已经有别的记录：不去动它
        old = Entry("assistant", "", [ToolCall("c1", "echo", {})])
        self.assertEqual(missing_results([old, Entry("turn_end"), Entry("user", "继续")], "？"), [])
        self.assertEqual(missing_results([old, Entry("turn_end")], "？"), [])


class BuildContextTest(unittest.TestCase):
    def test_visible_kinds_become_messages_and_the_rest_do_not(self) -> None:
        call = ToolCall("c1", "echo", {"text": "a"})
        entries = [
            Entry("system", "规则"),
            Entry("user", "开始"),
            Entry("assistant", "", [call]),
            Entry("tool", "a", tool_call_id="c1"),
            Entry("assistant", "完成"),
            Entry("turn_end", extra={"outcome": "done"}),
            Entry("user", "再来"),
        ]
        self.assertEqual(
            build_context(entries),
            [
                Message("system", "规则"),
                Message("user", "开始"),
                Message("assistant", "", [call]),
                Message("tool", "a", tool_call_id="c1"),
                Message("assistant", "完成"),
                Message("user", "再来"),
            ],
        )

    def test_is_a_pure_function(self) -> None:
        entries = [Entry("user", "开始"), Entry("assistant", "", [ToolCall("c1", "echo", {})]), Entry("tool", "a", tool_call_id="c1")]
        first = build_context(entries)
        first[1].tool_calls.clear()  # 改算出来的东西……
        self.assertEqual(len(entries[1].tool_calls), 1)  # ……不会改到日志
        self.assertEqual(len(build_context(entries)[1].tool_calls), 1)

    def test_compaction_replaces_everything_before_upto_with_the_summary(self) -> None:
        entries = [
            Entry("system", "规则"),
            Entry("user", "很久以前的问题"),
            Entry("assistant", "很久以前的回答"),
            Entry("user", "最近的问题"),
            Entry("compaction", "摘要一", extra={"upto": 3}),
            Entry("assistant", "最近的回答"),
        ]
        self.assertEqual(
            build_context(entries),
            [
                Message("system", "规则"),  # 系统提示词永远在
                Message("user", SUMMARY_HEADER + "摘要一"),
                Message("user", "最近的问题"),
                Message("assistant", "最近的回答"),
            ],
        )

    def test_the_last_compaction_wins(self) -> None:
        entries = [Entry("user", "一"), Entry("user", "二"), Entry("compaction", "摘要一", extra={"upto": 1}), Entry("user", "三"), Entry("compaction", "摘要二", extra={"upto": 4})]
        self.assertEqual(build_context(entries), [Message("user", SUMMARY_HEADER + "摘要二")])


def step_entries(number: int, size: int) -> list[Entry]:
    """造一步：一份请求和一个 size 个字符的结果。"""
    return [Entry("assistant", "", [ToolCall(f"c{number}", "t", {})]), Entry("tool", "字" * size, tool_call_id=f"c{number}")]


class ChooseCutTest(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = [Entry("user", "问" * 10)] + step_entries(1, 100) + step_entries(2, 100) + step_entries(3, 100)
        # 下标： 0 user | 1 assistant 2 tool | 3 assistant 4 tool | 5 assistant 6 tool

    def test_keeps_as_much_as_fits(self) -> None:
        self.assertEqual(choose_cut(self.entries, 10_000), 0)  # 全都放得下：没有东西要压缩
        self.assertEqual(choose_cut(self.entries, 250), 3)  # 放得下最后两步
        self.assertEqual(choose_cut(self.entries, 150), 5)  # 只放得下最后一步

    def test_always_keeps_the_last_step(self) -> None:
        self.assertEqual(choose_cut(self.entries, 0), 5)

    def test_never_cuts_between_a_request_and_its_result(self) -> None:
        for keep in range(0, 400, 7):
            cut = choose_cut(self.entries, keep)
            self.assertIn(self.entries[cut].kind, ("user", "assistant"), keep)
            self.assertEqual(check_messages(build_context(self.entries[cut:])), "", keep)

    def test_nothing_to_cut(self) -> None:
        self.assertEqual(choose_cut([], 100), 0)


class CompactTest(unittest.TestCase):
    def test_appends_a_compaction_entry_and_deletes_nothing(self) -> None:
        log = SessionLog()
        for entry in [Entry("system", "规则"), Entry("user", "读三个文件")] + step_entries(1, 100) + step_entries(2, 100) + step_entries(3, 100):
            log.append(entry)
        before = list(log.entries)
        summarizer = ScriptedModel(["读了两个，还差一个"])

        spent = compact(log, summarizer, keep_recent=150)

        self.assertEqual(log.entries[: len(before)], before)  # 原来的记录原封不动
        self.assertEqual(log.entries[-1], Entry("compaction", "读了两个，还差一个", extra={"upto": 6}))
        self.assertGreater(spent, 200)
        # 摘要模型看到的是被代替的那一段，而且没有拿到工具
        self.assertEqual(summarizer.tools_seen, [[]])
        material = summarizer.calls[0][1].text
        self.assertIn("用户：读三个文件", material)
        self.assertEqual(material.count("工具结果："), 2)
        self.assertNotIn("规则", material)
        # 压缩之后的上下文是合法的，而且变短了
        context = build_context(log.entries)
        self.assertEqual(check_messages(context), "")
        self.assertLess(count_chars(context), count_chars(build_context(before)))

    def test_second_compaction_builds_on_the_first_summary(self) -> None:
        log = SessionLog()
        for entry in [Entry("user", "读很多文件")] + step_entries(1, 100) + step_entries(2, 100):
            log.append(entry)
        summarizer = ScriptedModel(["摘要一", "摘要二"])
        compact(log, summarizer, keep_recent=150)
        for entry in step_entries(3, 100) + step_entries(4, 100):
            log.append(entry)
        compact(log, summarizer, keep_recent=150)

        material = summarizer.calls[1][1].text
        self.assertIn("【更早的摘要】\n摘要一", material)
        self.assertNotIn("读很多文件", material)  # 第一次已经压缩掉的，不再原样出现
        self.assertEqual(build_context(log.entries)[0], Message("user", SUMMARY_HEADER + "摘要二"))

    def test_nothing_left_to_compact(self) -> None:
        log = SessionLog()
        for entry in [Entry("user", "开始")] + step_entries(1, 100):
            log.append(entry)
        summarizer = ScriptedModel(["摘要一"])
        self.assertGreater(compact(log, summarizer, keep_recent=0), 0)
        self.assertEqual(compact(log, summarizer, keep_recent=0), 0)  # 能压缩的已经压缩过了
        self.assertEqual(len(summarizer.calls), 1)

    def test_render(self) -> None:
        entries = [Entry("user", "问"), Entry("assistant", "我看看", [ToolCall("c1", "echo", {"text": "啊"})]), Entry("tool", "啊", tool_call_id="c1"), Entry("turn_end")]
        self.assertEqual(render(entries), '用户：问\n助手：我看看\n助手请求工具 echo：{"text": "啊"}\n工具结果：啊')


class LoopTest(WithDirectory):
    def test_everything_the_model_saw_is_in_the_log(self) -> None:
        """“模型看到的，一定记在日志里”：只凭文件，就能算出最后一次调用时模型收到了什么。"""
        model = ScriptedModel([echo("a"), echo("b", id="call-2"), "完成"])
        Agent(model, echo_toolbox(), SessionLog(self.path), system="规则").send("开始")

        from_file = SessionLog(self.path).entries
        self.assertEqual(kinds(SessionLog(self.path)), ["system", "user", "assistant", "tool", "assistant", "tool", "assistant", "turn_end"])
        without_last_answer = from_file[:-2]
        self.assertEqual(build_context(without_last_answer), model.calls[2])

    def test_turn_end_records_how_the_turn_ended(self) -> None:
        log = SessionLog()
        Agent(ScriptedModel([echo("a"), "完成"]), echo_toolbox(), log).send("开始")
        self.assertEqual(log.entries[-1].kind, "turn_end")
        self.assertEqual(log.entries[-1].extra["outcome"], "done")
        self.assertEqual(log.entries[-1].extra["steps"], 2)

    def test_resume_after_restart(self) -> None:
        Agent(ScriptedModel([echo("秘密是 42"), "记住了"]), echo_toolbox(), SessionLog(self.path), system="规则").send("看一下秘密")

        model = ScriptedModel(["是 42"])
        agent = Agent(model, echo_toolbox(), SessionLog(self.path), system="规则")  # 新的对象，同一个文件
        self.assertEqual(agent.send("秘密是多少？").text, "是 42")
        seen = model.calls[0]
        self.assertEqual([message.role for message in seen], ["system", "user", "assistant", "tool", "assistant", "user"])
        self.assertEqual(seen[3].text, "秘密是 42")
        self.assertEqual(kinds(agent.log).count("system"), 1)  # 系统提示词没有被写第二遍

    def test_request_is_logged_before_it_is_executed(self) -> None:
        with self.assertRaises(PowerCut):
            Agent(ScriptedModel([two("第一份", "断电")]), echo_toolbox(), SessionLog(self.path)).send("开始")
        # 断电之后文件里有：请求、第一份的结果。第二份没有结果，但“请求过”这件事留下了
        on_disk = [Entry.from_line(line).kind for line in self.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(on_disk, ["user", "assistant", "tool"])

    def test_reopening_after_a_crash_fills_in_the_missing_result(self) -> None:
        with self.assertRaises(PowerCut):
            Agent(ScriptedModel([two("第一份", "断电")]), echo_toolbox(), SessionLog(self.path)).send("开始")

        log = SessionLog(self.path)
        self.assertEqual(log.entries[-1], Entry("tool", INTERRUPTED, tool_call_id="call-2"))
        self.assertEqual(check_messages(build_context(log.entries)), "")
        self.assertEqual(len(SessionLog(self.path).entries), 4)  # 补的那一条写进了文件；再打开不会补第二遍

        model = ScriptedModel(["第二份不确定"])
        self.assertEqual(Agent(model, echo_toolbox(), log).send("怎么了？").outcome, "done")
        self.assertIn(INTERRUPTED, [message.text for message in model.calls[0]])  # 模型看得到

    def test_cancel_keeps_what_was_done_and_marks_what_was_not(self) -> None:
        log = SessionLog()
        result = Agent(ScriptedModel([two("第一份", "按下 Ctrl+C")]), echo_toolbox(), log).send("开始")
        self.assertEqual(result.outcome, "cancelled")
        self.assertEqual(kinds(log), ["user", "assistant", "tool", "tool", "turn_end"])
        self.assertEqual((log.entries[2].text, log.entries[3].text), ("第一份", CANCELLED))
        self.assertEqual(check_messages(build_context(log.entries)), "")

    def test_truncated_reply_is_not_logged_as_a_message(self) -> None:
        log = SessionLog()
        half = Reply(text="我来", tool_calls=[ToolCall("call-1", "echo", {"text": "半截"})], stop="length")
        result = Agent(ScriptedModel([half]), echo_toolbox(), log).send("开始")
        self.assertEqual(result.outcome, "truncated")
        self.assertEqual(kinds(log), ["user", "turn_end"])

    def test_other_outcomes_still_work(self) -> None:
        many = [echo(str(n), id=f"call-{n}") for n in range(9)]
        cases = {
            "max_steps": (ScriptedModel(list(many)), Limits(max_steps=3)),
            "stuck": (ScriptedModel([echo("a", id=f"call-{n}") for n in range(9)]), Limits()),
            "model_error": (ScriptedModel([echo("a")]), Limits()),
            "over_budget": (ScriptedModel([echo("长" * 50, id=f"call-{n}") for n in range(9)]), Limits(max_input_chars=300, max_repeats=99)),
        }
        for outcome, (model, limits) in cases.items():
            with self.subTest(outcome):
                log = SessionLog()
                result = Agent(model, echo_toolbox(), log, limits=limits).send("开始")
                self.assertEqual(result.outcome, outcome)
                self.assertEqual(log.entries[-1].extra["outcome"], outcome)
                self.assertEqual(check_messages(build_context(log.entries)), "")


class LoopCompactionTest(unittest.TestCase):
    def run_long(self, limits: Limits, summaries: list[str]):
        # 每份请求的参数略有不同：一模一样的话会被当成卡住
        script = [echo("长" * 400 + str(n), id=f"call-{n}") for n in range(6)] + ["完成"]
        sizes: list[int] = []
        log = SessionLog()
        model = ScriptedModel(script)
        summarizer = ScriptedModel(summaries)
        agent = Agent(model, echo_toolbox(), log, limits=limits, on_step=lambda n, size, new: sizes.append(size), summarizer=summarizer)
        return agent.send("开始"), log, sizes, model, summarizer

    def test_context_stays_bounded_and_log_keeps_everything(self) -> None:
        limits = Limits(compact_at=2000, keep_recent=900)
        result, log, sizes, model, summarizer = self.run_long(limits, ["摘要"] * 9)
        self.assertEqual(result.outcome, "done")
        self.assertGreater(len(summarizer.calls), 0)
        self.assertLessEqual(max(sizes), 2000)  # 每一步的上下文都没有超过压缩的门槛
        self.assertEqual(kinds(log).count("tool"), 6)  # 六份结果都还在日志里
        self.assertEqual(kinds(log).count("compaction"), len(summarizer.calls))
        for call in model.calls:
            self.assertEqual(check_messages(call), "")  # 每一次交给模型的上下文都合法

    def test_without_compaction_the_context_only_grows(self) -> None:
        result, log, sizes, model, summarizer = self.run_long(Limits(compact_at=10**9), [])
        self.assertEqual(sizes, sorted(sizes))
        self.assertGreater(max(sizes), 4000)
        self.assertEqual(summarizer.calls, [])

    def test_summary_cost_counts_toward_the_budget(self) -> None:
        plain, *_ = self.run_long(Limits(compact_at=10**9), [])
        result, log, sizes, *_ = self.run_long(Limits(compact_at=2000, keep_recent=900), ["摘要"] * 9)
        self.assertGreater(result.input_chars, sum(sizes))  # 比各步之和多出来的，是写摘要花的
        self.assertLess(result.input_chars, plain.input_chars)

    def test_uses_the_main_model_when_no_summarizer_is_given(self) -> None:
        # 两步之后上下文超过了门槛，所以第三次调用模型是在写摘要
        script = [echo("长" * 400 + "1"), echo("长" * 400 + "2", id="call-2"), "这是摘要", "完成"]
        log = SessionLog()
        model = ScriptedModel(script)
        result = Agent(model, echo_toolbox(), log, limits=Limits(compact_at=1200, keep_recent=900)).send("开始")
        self.assertEqual(result.outcome, "done")
        self.assertEqual(model.tools_seen, [["echo"], ["echo"], [], ["echo"]])  # 写摘要的那一次没有给工具
        self.assertEqual([entry.text for entry in log.entries if entry.kind == "compaction"], ["这是摘要"])

    def test_summarizer_failure_ends_the_turn(self) -> None:
        result, log, *_ = self.run_long(Limits(compact_at=2000, keep_recent=900), [])  # 摘要模型没有台词
        self.assertEqual(result.outcome, "model_error")
        self.assertIn("压缩上下文时", result.text)
        self.assertEqual(check_messages(build_context(log.entries)), "")

    def test_context_full_when_even_the_last_step_does_not_fit(self) -> None:
        limits = Limits(compact_at=500, keep_recent=100, max_context_chars=300)
        result, log, *_ = self.run_long(limits, ["摘要"] * 9)
        self.assertEqual(result.outcome, "context_full")


class ScriptsTest(unittest.TestCase):
    def test_demo(self) -> None:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(demo.main(), 0)
        text = printed.getvalue()
        self.assertIn("重启之后的第一次调用，模型收到了 6 条消息", text)
        self.assertIn(INTERRUPTED, text)
        self.assertIn("日志里有 17 条记录；最后交给模型的上下文只有 6 条消息", text)

    def test_talk_and_usage(self) -> None:
        shown: list[str] = []
        typed = iter(["开始", ""])
        chat.talk(Agent(ScriptedModel(["你好"]), echo_toolbox(), SessionLog()), read=lambda prompt: next(typed), write=shown.append)
        self.assertEqual(shown, ["模型：你好"])
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), unittest.mock.patch.dict("os.environ", {"HARNESS_API_KEY": ""}):
            self.assertEqual(chat.main([]), 2)
            self.assertEqual(chat.main([".", "x.jsonl"]), 2)
            chat.print_step(1, 10, [Entry("assistant", "", [ToolCall("c1", "echo", {})])])
        self.assertIn("[请求] echo({})", printed.getvalue())


class CarriedOverTest(unittest.TestCase):
    def test_files_are_identical_to_lesson03(self) -> None:
        for name in ["model.py", "tools.py", "openai_protocol.py"]:
            with self.subTest(name):
                self.assertEqual((HERE / name).read_bytes(), (HERE.parent / "lesson03" / name).read_bytes(), f"{name} 和第 3 课的不一样了")


if __name__ == "__main__":
    unittest.main()
