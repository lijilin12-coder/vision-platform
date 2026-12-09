"""第 2 课的测试。

运行（在这个文件夹里）：python -m unittest -v
"""

import contextlib
import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import chat
from chat import Conversation, talk
from model import Message, ModelError, Reply, ScriptedModel, ToyModel, count_chars
from openai_protocol import (
    HttpModel,
    Settings,
    build_request,
    model_from_environment,
    parse_reply,
)


class ScriptedModelTest(unittest.TestCase):
    def test_says_lines_in_order_whatever_it_hears(self) -> None:
        model = ScriptedModel(["第一句", "第二句"])
        self.assertEqual(model.reply([Message("user", "随便")]).text, "第一句")
        self.assertEqual(model.reply([]).text, "第二句")

    def test_records_what_it_was_given(self) -> None:
        model = ScriptedModel(["好", "好"])
        messages = [Message("user", "一")]
        model.reply(messages)
        messages.append(Message("user", "二"))  # 调用之后再改列表
        model.reply(messages)
        self.assertEqual(model.calls[0], [Message("user", "一")])  # 不影响已经记下的
        self.assertEqual(len(model.calls[1]), 2)

    def test_running_out_of_lines_is_an_error(self) -> None:
        model = ScriptedModel(["只有一句"])
        model.reply([])
        with self.assertRaises(ModelError) as caught:
            model.reply([])
        self.assertIn("台词用完了", str(caught.exception))


class ToyModelTest(unittest.TestCase):
    def test_answer_depends_only_on_the_messages(self) -> None:
        """同一个对象，给的消息不同，回答就不同；给的消息相同，回答就相同。它自己什么都不记。"""
        model = ToyModel()
        with_name = [Message("user", "我叫小林"), Message("user", "我叫什么？")]
        without_name = [Message("user", "我叫什么？")]
        self.assertEqual(model.reply(with_name).text, "你叫小林。")
        self.assertEqual(model.reply(without_name).text, "我不知道你叫什么。")
        self.assertEqual(model.reply(with_name).text, "你叫小林。")
        self.assertEqual(vars(model), {})  # 对象里没有任何成员变量

    def test_latest_name_wins(self) -> None:
        said = ["我叫小林", "不对，我叫小周", "我叫什么？"]
        messages = [Message("user", text) for text in said]
        self.assertEqual(ToyModel().reply(messages).text, "你叫小周。")

    def test_system_message_changes_the_answer(self) -> None:
        messages = [Message("system", "每句话的结尾加上“喵”。"), Message("user", "我叫小林")]
        self.assertEqual(ToyModel().reply(messages).text, "你好，小林。喵")

    def test_other_talk(self) -> None:
        self.assertEqual(ToyModel().reply([Message("user", "今天天气不错")]).text, "我只会聊名字。")
        self.assertEqual(ToyModel().reply([]).text, "（还没有人说话）")


class ConversationTest(unittest.TestCase):
    def test_every_call_gets_the_whole_history(self) -> None:
        """这一课最重要的一个测试：harness 每次都把全部消息从头交给模型。"""
        model = ScriptedModel(["甲", "乙", "丙"])
        conversation = Conversation(model, system="规则")
        conversation.ask("一")
        conversation.ask("二")
        conversation.ask("三")

        self.assertEqual(
            model.calls[2],
            [
                Message("system", "规则"),
                Message("user", "一"),
                Message("assistant", "甲"),  # 模型自己说过的话，也是由 harness 交回给它的
                Message("user", "二"),
                Message("assistant", "乙"),
                Message("user", "三"),
            ],
        )
        self.assertEqual([len(call) for call in model.calls], [2, 4, 6])

    def test_memory_lives_in_the_conversation_not_in_the_model(self) -> None:
        remembering = Conversation(ToyModel())
        remembering.ask("我叫小林")
        self.assertEqual(remembering.ask("我叫什么？"), "你叫小林。")

        forgetful = Conversation(ToyModel(), remember=False)
        forgetful.ask("我叫小林")
        self.assertEqual(forgetful.ask("我叫什么？"), "我不知道你叫什么。")

    def test_a_new_conversation_starts_from_nothing(self) -> None:
        model = ToyModel()  # 同一个模型对象
        Conversation(model).ask("我叫小林")
        self.assertEqual(Conversation(model).ask("我叫什么？"), "我不知道你叫什么。")

    def test_input_grows_every_round(self) -> None:
        conversation = Conversation(ScriptedModel(["答" * 200] * 3))
        for _ in range(3):
            conversation.ask("问" * 50)
        self.assertEqual(conversation.sent_chars, [50, 300, 550])

    def test_count_chars(self) -> None:
        self.assertEqual(count_chars([Message("user", "你好"), Message("assistant", "abc")]), 5)

    def test_talk_stops_at_empty_line(self) -> None:
        typed = iter(["我叫小林", "我叫什么？", "", "这一句不会被读到"])
        shown: list[str] = []
        talk(ToyModel(), read=lambda prompt: next(typed), write=shown.append)
        self.assertEqual(shown, ["模型：你好，小林。", "模型：你叫小林。"])

    def test_demos_run(self) -> None:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(chat.main([]), 0)
            self.assertEqual(chat.main(["别的"]), 2)
        text = printed.getvalue()
        self.assertIn("模型：你叫小林。", text)
        self.assertIn("模型：我不知道你叫什么。", text)
        self.assertIn("模型：你叫小林。喵", text)
        self.assertIn("第 8 次：交给模型  1800 个字符，累计  7400", text)


SETTINGS = Settings(base_url="https://example.invalid/v1/", model="某个模型", api_key="sk-test-123")


class ProtocolTest(unittest.TestCase):
    """build_request 和 parse_reply 不碰网络，直接测。"""

    def test_build_request(self) -> None:
        request = build_request(SETTINGS, [Message("system", "规则"), Message("user", "你好")])
        self.assertEqual(request.url, "https://example.invalid/v1/chat/completions")
        self.assertEqual(request.headers["Authorization"], "Bearer sk-test-123")
        self.assertEqual(
            json.loads(request.body.decode("utf-8")),
            {
                "model": "某个模型",
                "max_tokens": 1024,
                "messages": [
                    {"role": "system", "content": "规则"},
                    {"role": "user", "content": "你好"},
                ],
            },
        )

    def test_parse_reply(self) -> None:
        body = json.dumps(
            {
                "choices": [{"message": {"role": "assistant", "content": "你好！"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            }
        ).encode("utf-8")
        self.assertEqual(parse_reply(body), Reply("你好！", "end", 12, 3))

    def test_parse_truncated_reply(self) -> None:
        body = b'{"choices": [{"message": {"content": "\xe8\xaf\x9d\xe8\xaf\xb4\xe5\x88\xb0"}, "finish_reason": "length"}]}'
        reply = parse_reply(body)
        self.assertEqual(reply.text, "话说到")
        self.assertEqual(reply.stop, "length")
        self.assertEqual(reply.input_tokens, 0)  # 没有 usage 也不出错

    def test_parse_garbage_is_a_model_error(self) -> None:
        for body in [b"<html>502</html>", b"{}", b'{"choices": []}', b'{"choices": [{}]}', b"[1]"]:
            with self.subTest(body):
                with self.assertRaises(ModelError):
                    parse_reply(body)


class FakeService:
    """本机上的一个假的模型服务：记下收到的请求，回一段事先准备好的内容。

    这样可以让 HttpModel 真的发一次 HTTP 请求，而不需要联网、不需要密钥。
    """

    def __init__(self, status: int, body: bytes) -> None:
        self.received: list[dict] = []
        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                service.received.append(
                    {
                        "path": self.path,
                        "authorization": self.headers["Authorization"],
                        "body": json.loads(self.rfile.read(length)),
                    }
                )
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:  # 不往屏幕上打印访问记录
                pass

        self._server = HTTPServer(("127.0.0.1", 0), Handler)  # 端口 0：让系统挑一个空闲的
        self.base_url = f"http://127.0.0.1:{self._server.server_port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


class HttpModelTest(unittest.TestCase):
    def setUp(self) -> None:
        # 如果这台机器设置了代理，访问本机的假服务不要走代理
        patch = mock.patch.dict("os.environ", {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
        patch.start()
        self.addCleanup(patch.stop)

    def serve(self, status: int, body: bytes) -> FakeService:
        service = FakeService(status, body)
        self.addCleanup(service.close)
        return service

    def test_real_http_round_trip(self) -> None:
        answer = {"choices": [{"message": {"content": "你叫小林。"}, "finish_reason": "stop"}]}
        service = self.serve(200, json.dumps(answer).encode("utf-8"))
        model = HttpModel(Settings(service.base_url, "某个模型", "sk-test-123"))

        conversation = Conversation(model)
        self.assertEqual(conversation.ask("我叫小林"), "你叫小林。")
        conversation.ask("我叫什么？")

        self.assertEqual(service.received[0]["path"], "/chat/completions")
        self.assertEqual(service.received[0]["authorization"], "Bearer sk-test-123")
        # 第二次请求里带着第一次的问和答：换成真的模型，“记性”仍然在 harness 这一边
        self.assertEqual(
            service.received[1]["body"]["messages"],
            [
                {"role": "user", "content": "我叫小林"},
                {"role": "assistant", "content": "你叫小林。"},
                {"role": "user", "content": "我叫什么？"},
            ],
        )

    def test_error_status_becomes_model_error(self) -> None:
        service = self.serve(401, '{"error": "密钥不对"}'.encode("utf-8"))
        model = HttpModel(Settings(service.base_url, "某个模型", "sk-wrong"))
        with self.assertRaises(ModelError) as caught:
            model.reply([Message("user", "你好")])
        self.assertIn("401", str(caught.exception))
        self.assertIn("密钥不对", str(caught.exception))
        self.assertNotIn("sk-wrong", str(caught.exception))  # 报错里不能带出密钥

    def test_cannot_connect_becomes_model_error(self) -> None:
        service = FakeService(200, b"{}")
        base_url = service.base_url
        service.close()  # 关掉之后，这个端口上没有人在听
        model = HttpModel(Settings(base_url, "某个模型", "sk-test", timeout=5))
        with self.assertRaises(ModelError) as caught:
            model.reply([Message("user", "你好")])
        self.assertIn("连不上模型服务", str(caught.exception))


class EnvironmentTest(unittest.TestCase):
    def test_none_unless_all_three_are_set(self) -> None:
        complete = {"HARNESS_BASE_URL": "https://example.invalid", "HARNESS_MODEL": "m", "HARNESS_API_KEY": "k"}
        with mock.patch.dict("os.environ", complete):
            model = model_from_environment()
            self.assertIsNotNone(model)
            self.assertEqual(model.settings.model, "m")
        for missing in complete:
            partial = {key: ("" if key == missing else value) for key, value in complete.items()}
            with mock.patch.dict("os.environ", partial):
                self.assertIsNone(model_from_environment(), missing)


if __name__ == "__main__":
    unittest.main()
