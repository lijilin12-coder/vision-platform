"""第 3 课的测试。

运行（在这个文件夹里）：python -m unittest -v
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import step as step_module
from model import Message, ModelError, Reply, ScriptedModel, ToolCall, ask_for
from openai_protocol import Settings, build_request, parse_reply
from step import step
from tools import MAX_RESULT_CHARS, Tool, ToolBox, ToolError, check_arguments, file_tools, truncate


def call(name: str, arguments: dict, id: str = "c1") -> ToolCall:
    return ToolCall(id, name, arguments)


def repeat_tool() -> Tool:
    """测试用的工具：把一段文字重复几遍。"""

    def repeat(text: str, times: int = 2) -> str:
        if times > 100:
            raise ToolError("times 不能超过 100")
        return text * times

    return Tool(
        name="repeat",
        description="把一段文字重复几遍",
        parameters={
            "type": "object",
            "properties": {"text": {"type": "string"}, "times": {"type": "integer"}},
            "required": ["text"],
        },
        function=repeat,
    )


class ToolBoxTest(unittest.TestCase):
    """execute 无论收到什么都返回一段文字，从不抛异常。"""

    def setUp(self) -> None:
        def broken() -> str:
            raise ZeroDivisionError("工具的代码写错了")

        self.toolbox = ToolBox(
            [repeat_tool(), Tool("broken", "一定会出错", {"type": "object", "properties": {}}, broken)]
        )

    def test_runs_the_function_with_named_arguments(self) -> None:
        self.assertEqual(self.toolbox.execute(call("repeat", {"text": "啊", "times": 3})), "啊啊啊")
        self.assertEqual(self.toolbox.execute(call("repeat", {"text": "啊"})), "啊啊")  # 可选参数

    def test_unknown_tool(self) -> None:
        result = self.toolbox.execute(call("delete_everything", {}))
        self.assertEqual(result, "错误：没有叫 delete_everything 的工具。可以用的工具：repeat、broken")

    def test_bad_arguments_never_reach_the_function(self) -> None:
        cases = {
            "缺少参数 text": {},
            "不认识的参数 path。这个工具的参数：text、times": {"text": "a", "path": "/etc/passwd"},
            "参数 times 应该是 integer，收到的是 '3'": {"text": "a", "times": "3"},
            "参数 times 应该是 integer，收到的是 True": {"text": "a", "times": True},
            "参数 text 应该是 string，收到的是 ['a']": {"text": ["a"]},
        }
        for expected, arguments in cases.items():
            with self.subTest(expected):
                self.assertEqual(self.toolbox.execute(call("repeat", arguments)), f"错误：{expected}")

    def test_tool_error_becomes_text(self) -> None:
        result = self.toolbox.execute(call("repeat", {"text": "a", "times": 1000}))
        self.assertEqual(result, "错误：times 不能超过 100")

    def test_bug_in_tool_becomes_text(self) -> None:
        result = self.toolbox.execute(call("broken", {}))
        self.assertTrue(result.startswith("错误：工具 broken 运行时出错："), result)
        self.assertIn("ZeroDivisionError", result)

    def test_call_with_a_problem_is_not_executed(self) -> None:
        broken_call = ToolCall("c1", "repeat", {}, problem="参数不是合法的 JSON：{text:")
        self.assertEqual(self.toolbox.execute(broken_call), "错误：参数不是合法的 JSON：{text:")

    def test_long_results_are_truncated_and_say_so(self) -> None:
        result = self.toolbox.execute(call("repeat", {"text": "长" * 100, "times": 50}))
        self.assertTrue(result.startswith("长" * MAX_RESULT_CHARS))
        self.assertTrue(result.endswith("…（后面还有 3000 个字符，没有显示）"))
        self.assertEqual(truncate("短"), "短")

    def test_specs_show_the_model_everything_but_the_function(self) -> None:
        spec = self.toolbox.specs()[0]
        self.assertEqual((spec.name, spec.description), ("repeat", "把一段文字重复几遍"))
        self.assertFalse(hasattr(spec, "function"))

    def test_check_arguments_number_accepts_int_and_float(self) -> None:
        schema = {"type": "object", "properties": {"x": {"type": "number"}}}
        self.assertEqual(check_arguments(schema, {"x": 1}), "")
        self.assertEqual(check_arguments(schema, {"x": 1.5}), "")
        self.assertNotEqual(check_arguments(schema, {"x": "1"}), "")


class FileToolsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory(prefix="工作 目录 ")
        self.addCleanup(self._directory.cleanup)
        base = Path(self._directory.name)
        self.root = base / "工作区"
        self.root.mkdir()
        step_module.make_workspace(self.root)
        (base / "秘密.txt").write_text("不该被看到", encoding="utf-8")  # 在工作目录外面
        self.toolbox = ToolBox(file_tools(self.root))

    def test_list_files(self) -> None:
        self.assertEqual(self.toolbox.execute(call("list_files", {})), "notes.txt\nsrc/")
        self.assertEqual(self.toolbox.execute(call("list_files", {"directory": "src"})), "main.py")

    def test_read_file(self) -> None:
        self.assertEqual(self.toolbox.execute(call("read_file", {"path": "notes.txt"})), "周五之前交实验报告。\n")
        self.assertEqual(self.toolbox.execute(call("read_file", {"path": "src/main.py"})), "print('hello')\n")

    def test_missing_file_is_an_error_text(self) -> None:
        self.assertEqual(self.toolbox.execute(call("read_file", {"path": "todo.txt"})), "错误：没有 todo.txt 这个文件")
        self.assertEqual(self.toolbox.execute(call("list_files", {"directory": "notes.txt"})), "错误：notes.txt 不是一个目录")

    def test_cannot_leave_the_root(self) -> None:
        outside = str(self.root.parent / "秘密.txt")
        for path in ["../秘密.txt", "src/../../秘密.txt", outside]:
            with self.subTest(path):
                result = self.toolbox.execute(call("read_file", {"path": path}))
                self.assertTrue(result.startswith("错误：不允许访问"), result)
                self.assertNotIn("不该被看到", result)
        self.assertTrue(self.toolbox.execute(call("list_files", {"directory": ".."})).startswith("错误：不允许访问"))

    def test_dotdot_that_stays_inside_is_fine(self) -> None:
        self.assertEqual(self.toolbox.execute(call("read_file", {"path": "src/../notes.txt"})), "周五之前交实验报告。\n")


class StepTest(unittest.TestCase):
    def setUp(self) -> None:
        self.toolbox = ToolBox([repeat_tool()])

    def test_plain_answer_adds_one_message(self) -> None:
        model = ScriptedModel(["你好"])
        messages = [Message("user", "在吗")]
        reply = step(model, self.toolbox, messages)
        self.assertEqual(reply.tool_calls, [])
        self.assertEqual(messages[1:], [Message("assistant", "你好")])

    def test_tool_call_is_executed_and_result_recorded_with_its_id(self) -> None:
        model = ScriptedModel([ask_for("repeat", {"text": "哈", "times": 3}, id="call-7", text="我来重复")])
        messages = [Message("user", "笑三声")]
        step(model, self.toolbox, messages)
        self.assertEqual(
            messages[1:],
            [
                Message("assistant", "我来重复", tool_calls=[ToolCall("call-7", "repeat", {"text": "哈", "times": 3})]),
                Message("tool", "哈哈哈", tool_call_id="call-7"),
            ],
        )

    def test_model_sees_the_tool_list_every_time(self) -> None:
        model = ScriptedModel([ask_for("repeat", {"text": "a"}), "完成"])
        messages = [Message("user", "开始")]
        step(model, self.toolbox, messages)
        step(model, self.toolbox, messages)
        self.assertEqual(model.tools_seen, [["repeat"], ["repeat"]])

    def test_second_call_sees_its_own_request_and_the_result(self) -> None:
        model = ScriptedModel([ask_for("repeat", {"text": "a"}), "完成"])
        messages = [Message("user", "开始")]
        step(model, self.toolbox, messages)
        step(model, self.toolbox, messages)
        roles = [message.role for message in model.calls[1]]
        self.assertEqual(roles, ["user", "assistant", "tool"])
        self.assertEqual(model.calls[1][2].text, "aa")

    def test_several_calls_in_one_reply(self) -> None:
        reply = Reply(
            tool_calls=[call("repeat", {"text": "a"}, id="c1"), call("nothing", {}, id="c2")],
            stop="tool",
        )
        messages = [Message("user", "开始")]
        step(ScriptedModel([reply]), self.toolbox, messages)
        results = [(message.tool_call_id, message.text) for message in messages if message.role == "tool"]
        self.assertEqual(results[0], ("c1", "aa"))
        self.assertEqual(results[1][0], "c2")
        self.assertTrue(results[1][1].startswith("错误：没有叫 nothing 的工具"))  # 一份失败不影响另一份

    def test_an_error_goes_back_to_the_model_instead_of_stopping_the_program(self) -> None:
        model = ScriptedModel([ask_for("repeat", {"txt": "a"}), ask_for("repeat", {"text": "a"}, id="call-2"), "好了"])
        messages = [Message("user", "开始")]
        for _ in range(3):
            step(model, self.toolbox, messages)
        seen_by_model = [message.text for message in model.calls[1] if message.role == "tool"]
        self.assertEqual(seen_by_model, ["错误：不认识的参数 txt。这个工具的参数：text、times"])
        self.assertEqual(messages[-1], Message("assistant", "好了"))

    def test_demo_runs(self) -> None:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(step_module.main(), 0)
        text = printed.getvalue()
        self.assertIn("[工具 结果] 错误：没有 todo.txt 这个文件", text)
        self.assertIn("[模型] 你要在周五之前交实验报告。", text)
        self.assertIn("模型被调用了 4 次；消息列表里现在有 8 条消息", text)

    def test_scripted_model_runs_out(self) -> None:
        with self.assertRaises(ModelError):
            step(ScriptedModel([]), self.toolbox, [])


SETTINGS = Settings(base_url="https://example.invalid", model="某个模型", api_key="sk-test")


class ProtocolTest(unittest.TestCase):
    def test_request_carries_tools_and_both_new_kinds_of_message(self) -> None:
        messages = [
            Message("user", "笑三声"),
            Message("assistant", "", tool_calls=[ToolCall("call-7", "repeat", {"text": "哈", "times": 3})]),
            Message("tool", "哈哈哈", tool_call_id="call-7"),
        ]
        request = build_request(SETTINGS, messages, ToolBox([repeat_tool()]).specs())
        body = json.loads(request.body.decode("utf-8"))
        self.assertEqual(
            body["tools"],
            [
                {
                    "type": "function",
                    "function": {
                        "name": "repeat",
                        "description": "把一段文字重复几遍",
                        "parameters": {
                            "type": "object",
                            "properties": {"text": {"type": "string"}, "times": {"type": "integer"}},
                            "required": ["text"],
                        },
                    },
                }
            ],
        )
        self.assertEqual(body["messages"][0], {"role": "user", "content": "笑三声"})
        assistant = body["messages"][1]
        self.assertEqual(assistant["tool_calls"][0]["id"], "call-7")
        self.assertEqual(assistant["tool_calls"][0]["function"]["name"], "repeat")
        # arguments 是一段 JSON 文字
        self.assertEqual(json.loads(assistant["tool_calls"][0]["function"]["arguments"]), {"text": "哈", "times": 3})
        self.assertEqual(body["messages"][2], {"role": "tool", "tool_call_id": "call-7", "content": "哈哈哈"})

    def test_no_tools_field_when_there_are_no_tools(self) -> None:
        body = json.loads(build_request(SETTINGS, [Message("user", "你好")], []).body)
        self.assertNotIn("tools", body)

    def reply_with_arguments(self, arguments: str) -> Reply:
        message = {
            "content": None,
            "tool_calls": [{"id": "call-9", "type": "function", "function": {"name": "read_file", "arguments": arguments}}],
        }
        body = {"choices": [{"message": message, "finish_reason": "tool_calls"}]}
        return parse_reply(json.dumps(body).encode("utf-8"))

    def test_parse_tool_call(self) -> None:
        reply = self.reply_with_arguments('{"path": "notes.txt"}')
        self.assertEqual(reply.text, "")
        self.assertEqual(reply.stop, "tool")
        self.assertEqual(reply.tool_calls, [ToolCall("call-9", "read_file", {"path": "notes.txt"})])

    def test_broken_arguments_become_a_problem_not_an_exception(self) -> None:
        reply = self.reply_with_arguments('{"path": "notes.txt')  # 少了结尾的引号和括号
        self.assertEqual(reply.tool_calls[0].arguments, {})
        self.assertIn("参数不是合法的 JSON", reply.tool_calls[0].problem)

        reply = self.reply_with_arguments('["notes.txt"]')  # 合法的 JSON，但不是对象
        self.assertIn("参数应该是一个 JSON 对象", reply.tool_calls[0].problem)

        reply = self.reply_with_arguments("")  # 没有参数的工具，有的服务给空字符串
        self.assertEqual(reply.tool_calls[0], ToolCall("call-9", "read_file", {}))

    def test_plain_reply_still_works(self) -> None:
        body = b'{"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}'
        self.assertEqual(parse_reply(body), Reply("ok"))

    def test_garbage_is_a_model_error(self) -> None:
        for body in [b"{}", b'{"choices": [{"message": {"tool_calls": [{}]}}]}']:
            with self.subTest(body), self.assertRaises(ModelError):
                parse_reply(body)


if __name__ == "__main__":
    unittest.main()
