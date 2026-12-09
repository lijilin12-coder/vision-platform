"""第 4 课的测试。

运行（在这个文件夹里）：python -m unittest -v
"""

import contextlib
import io
import unittest
import unittest.mock
from pathlib import Path

import chat
import loop
from loop import Agent, Limits, StubbornModel, check_messages, count_chars, run_turn, signature_of
from model import Message, ModelError, Reply, ScriptedModel, ToolCall, ask_for
from tools import Tool, ToolBox

HERE = Path(__file__).parent


def echo_toolbox(log: list[str] | None = None) -> ToolBox:
    """只有一个工具 echo：原样返回收到的文字。log 记下它被真的执行了几次。"""

    def echo(text: str) -> str:
        if log is not None:
            log.append(text)
        if text == "按下 Ctrl+C":
            raise KeyboardInterrupt  # 模拟：工具运行到一半，用户按了 Ctrl+C
        return text

    schema = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
    return ToolBox([Tool("echo", "原样返回", schema, echo)])


def user(text: str = "开始") -> list[Message]:
    return [Message("user", text)]


class StopConditionsTest(unittest.TestCase):
    """每一种结束原因一个测试。每个测试最后都检查：消息列表仍然合法。"""

    def assertLegal(self, messages: list[Message]) -> None:
        self.assertEqual(check_messages(messages), "")

    def test_done_when_the_model_answers_without_requests(self) -> None:
        model = ScriptedModel([ask_for("echo", {"text": "a"}), ask_for("echo", {"text": "b"}, id="call-2"), "完成"])
        messages = user()
        result = run_turn(model, echo_toolbox(), messages)
        self.assertEqual((result.outcome, result.text, result.steps), ("done", "完成", 3))
        self.assertEqual([message.role for message in messages], ["user", "assistant", "tool", "assistant", "tool", "assistant"])
        self.assertLegal(messages)

    def test_done_in_one_step_when_no_tool_is_needed(self) -> None:
        result = run_turn(ScriptedModel(["你好"]), echo_toolbox(), user("在吗"))
        self.assertEqual((result.outcome, result.steps), ("done", 1))

    def test_max_steps(self) -> None:
        executed: list[str] = []
        lines = [ask_for("echo", {"text": str(n)}, id=f"call-{n}") for n in range(10)]
        model = ScriptedModel(lines)
        messages = user()
        result = run_turn(model, echo_toolbox(executed), messages, Limits(max_steps=4))
        self.assertEqual((result.outcome, result.steps), ("max_steps", 4))
        self.assertEqual(len(model.calls), 4)  # 到了上限，不再调用模型
        self.assertEqual(executed, ["0", "1", "2", "3"])
        self.assertIn("做了 4 步", result.text)
        self.assertLegal(messages)

    def test_stuck_when_the_same_request_repeats(self) -> None:
        messages = user()
        result = run_turn(StubbornModel(), echo_toolbox(), messages)
        self.assertEqual((result.outcome, result.steps), ("stuck", 3))
        self.assertLegal(messages)

    def test_not_stuck_when_requests_differ_or_do_not_repeat_in_a_row(self) -> None:
        a = lambda n: ask_for("echo", {"text": "a"}, id=f"call-{n}")
        b = lambda n: ask_for("echo", {"text": "b"}, id=f"call-{n}")
        model = ScriptedModel([a(1), a(2), b(3), a(4), a(5), "完成"])  # 最多连续两次
        result = run_turn(model, echo_toolbox(), user())
        self.assertEqual((result.outcome, result.steps), ("done", 6))

    def test_signature_ignores_ids_and_key_order(self) -> None:
        first = [ToolCall("call-1", "echo", {"a": 1, "b": 2})]
        second = [ToolCall("call-9", "echo", {"b": 2, "a": 1})]
        self.assertEqual(signature_of(first), signature_of(second))
        self.assertNotEqual(signature_of(first), signature_of([ToolCall("call-1", "echo", {"a": 1, "b": 3})]))

    def test_over_budget(self) -> None:
        lines = [ask_for("echo", {"text": "长" * 100}, id=f"call-{n}") for n in range(10)]
        model = ScriptedModel(lines)
        messages = user()
        result = run_turn(model, echo_toolbox(), messages, Limits(max_input_chars=500, max_repeats=99))
        self.assertEqual(result.outcome, "over_budget")
        self.assertLessEqual(result.input_chars, 500)  # 预算是“不超过”，不是“超过了才发现”
        self.assertEqual(len(model.calls), result.steps)
        self.assertLegal(messages)

    def test_truncated_reply_is_neither_recorded_nor_executed(self) -> None:
        executed: list[str] = []
        half = Reply(text="我来", tool_calls=[ToolCall("call-1", "echo", {"text": "半截"})], stop="length")
        messages = user()
        result = run_turn(ScriptedModel([half]), echo_toolbox(executed), messages)
        self.assertEqual(result.outcome, "truncated")
        self.assertEqual(executed, [])
        self.assertEqual(messages, user())  # 一条都没有多

    def test_model_error_ends_the_turn_and_keeps_earlier_steps(self) -> None:
        model = ScriptedModel([ask_for("echo", {"text": "a"})])  # 第二次调用时台词用完，抛 ModelError
        messages = user()
        result = run_turn(model, echo_toolbox(), messages)
        self.assertEqual((result.outcome, result.steps), ("model_error", 2))
        self.assertIn("台词用完了", result.text)
        self.assertEqual(len(messages), 3)  # 第一步完整地记下了
        self.assertLegal(messages)

    def test_cancel_in_the_middle_of_a_step_drops_that_step(self) -> None:
        executed: list[str] = []
        two_calls = Reply(
            tool_calls=[ToolCall("call-1", "echo", {"text": "第一份"}), ToolCall("call-2", "echo", {"text": "按下 Ctrl+C"})],
            stop="tool",
        )
        messages = user()
        result = run_turn(ScriptedModel([two_calls]), echo_toolbox(executed), messages)
        self.assertEqual(result.outcome, "cancelled")
        self.assertEqual(executed, ["第一份", "按下 Ctrl+C"])  # 第一份确实执行了……
        self.assertEqual(messages, user())  # ……但这一步整个没有记：否则会留下一份没有结果的请求
        self.assertLegal(messages)


class StepAccountingTest(unittest.TestCase):
    def test_input_chars_adds_up_what_each_call_was_given(self) -> None:
        model = ScriptedModel([ask_for("echo", {"text": "abc"}), "完成"])
        messages = user("12345")
        result = run_turn(model, echo_toolbox(), messages)
        first = 5
        second = count_chars(model.calls[1])
        self.assertEqual(second, 5 + len("echo") + len('{"text": "abc"}') + 3)
        self.assertEqual(result.input_chars, first + second)

    def test_on_step_gets_each_steps_new_messages(self) -> None:
        seen: list[tuple[int, list[str]]] = []
        model = ScriptedModel([ask_for("echo", {"text": "a"}), "完成"])
        run_turn(model, echo_toolbox(), user(), on_step=lambda n, new: seen.append((n, [m.role for m in new])))
        self.assertEqual(seen, [(1, ["assistant", "tool"]), (2, ["assistant"])])

    def test_default_limits_are_not_shared_state(self) -> None:
        self.assertEqual(Limits(), Limits())
        self.assertEqual(Limits().max_steps, 20)


class CheckMessagesTest(unittest.TestCase):
    def test_legal(self) -> None:
        request = Message("assistant", "", tool_calls=[ToolCall("c1", "echo", {}), ToolCall("c2", "echo", {})])
        messages = [Message("user", "开始"), request, Message("tool", "a", tool_call_id="c1"), Message("tool", "b", tool_call_id="c2"), Message("assistant", "完成")]
        self.assertEqual(check_messages(messages), "")
        self.assertEqual(check_messages([]), "")

    def test_illegal(self) -> None:
        request = Message("assistant", "", tool_calls=[ToolCall("c1", "echo", {}), ToolCall("c2", "echo", {})])
        cases = {
            "请求 c1 没有结果": [request],
            "请求 c2 没有结果": [request, Message("tool", "a", tool_call_id="c1")],
            "请求 c1 后面跟的是 c2 的结果": [request, Message("tool", "b", tool_call_id="c2")],
            "第 1 条是工具的结果，但它前面没有对应的请求": [Message("tool", "a", tool_call_id="c1")],
        }
        for expected, messages in cases.items():
            with self.subTest(expected):
                self.assertEqual(check_messages(messages), expected)


class AgentTest(unittest.TestCase):
    def test_second_turn_sees_the_first(self) -> None:
        model = ScriptedModel([ask_for("echo", {"text": "a"}), "第一个回合的回答", "第二个回合的回答"])
        agent = Agent(model, echo_toolbox(), system="规则")
        self.assertEqual(agent.send("第一个问题").text, "第一个回合的回答")
        self.assertEqual(agent.send("第二个问题").text, "第二个回合的回答")
        roles = [message.role for message in model.calls[2]]
        self.assertEqual(roles, ["system", "user", "assistant", "tool", "assistant", "user"])

    def test_limits_apply_to_each_turn_separately(self) -> None:
        lines = [ask_for("echo", {"text": str(n)}, id=f"call-{n}") for n in range(5)] + ["终于完成"]
        agent = Agent(ScriptedModel(lines), echo_toolbox(), limits=Limits(max_steps=3))
        first = agent.send("开始")
        self.assertEqual((first.outcome, first.steps), ("max_steps", 3))
        second = agent.send("继续")  # 新的一个回合，步数从头算；之前做过的都还在消息列表里
        self.assertEqual((second.outcome, second.text, second.steps), ("done", "终于完成", 3))
        self.assertEqual(check_messages(agent.messages), "")

    def test_can_continue_after_a_cancelled_turn(self) -> None:
        model = ScriptedModel([ask_for("echo", {"text": "按下 Ctrl+C"}), "好的，不做了"])
        agent = Agent(model, echo_toolbox())
        self.assertEqual(agent.send("开始").outcome, "cancelled")
        self.assertEqual(agent.send("算了").text, "好的，不做了")
        self.assertEqual([message.role for message in model.calls[1]], ["user", "user"])


class ScriptsTest(unittest.TestCase):
    def test_demo(self) -> None:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(loop.main(), 0)
        text = printed.getvalue()
        self.assertIn("结束原因：done（模型给出了不带请求的回答）；4 步", text)
        self.assertIn("结束原因：max_steps（步数用完了）；8 步", text)
        self.assertIn("结束原因：stuck（模型在重复一模一样的请求）；3 步", text)
        self.assertIn("做 1000 步", text)

    def test_talk(self) -> None:
        lines = [ask_for("echo", {"text": str(n)}, id=f"call-{n}") for n in range(2)] + ["做完了"]
        agent = Agent(ScriptedModel(lines), echo_toolbox(), limits=Limits(max_steps=2))
        typed = iter(["开始", "继续", ""])
        shown: list[str] = []
        chat.talk(agent, read=lambda prompt: next(typed), write=shown.append)
        self.assertEqual(len(shown), 3)
        self.assertIn("做了 2 步还没有结束", shown[0])
        self.assertEqual(shown[1], "（这一回合的结束原因：步数用完了）")
        self.assertEqual(shown[2], "模型：做完了")

    def test_talk_ends_when_input_ends(self) -> None:
        def no_more(prompt: str) -> str:
            raise EOFError

        chat.talk(Agent(ScriptedModel([]), echo_toolbox()), read=no_more, write=self.fail)

    def test_chat_needs_a_directory_and_a_model(self) -> None:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), unittest.mock.patch.dict("os.environ", {"HARNESS_API_KEY": ""}):
            self.assertEqual(chat.main([]), 2)
            self.assertEqual(chat.main(["."]), 2)


class CarriedOverTest(unittest.TestCase):
    """这三个文件是从第 3 课原样拿来的。如果哪一边改了，这里会提醒把另一边也改掉。"""

    def test_files_are_identical_to_lesson03(self) -> None:
        for name in ["model.py", "tools.py", "openai_protocol.py"]:
            with self.subTest(name):
                mine = (HERE / name).read_bytes()
                theirs = (HERE.parent / "lesson03" / name).read_bytes()
                self.assertEqual(mine, theirs, f"{name} 和第 3 课的不一样了")


if __name__ == "__main__":
    unittest.main()
