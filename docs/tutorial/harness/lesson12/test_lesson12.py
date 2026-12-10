"""第 12 课的测试：测的是假的模型服务本身。

dsh 太大（装下来一个 G），自动构建里不装它；正文里 dsh 的输出是手工运行得到的，见正文开头的说明。

运行（在这个文件夹里）：python -m unittest -v
"""

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import fake_model
from fake_model import FakeModel, load_script

HERE = Path(__file__).parent


def post(service: FakeModel, body: dict) -> bytes:
    request = urllib.request.Request(service.base_url + "/chat/completions", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json", "Authorization": "Bearer sk-fake"}, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read()


def ask(service: FakeModel, text: str = "你好", stream: bool = False, system: str = "你是助手") -> dict | list[dict]:
    body = {"model": "fake-model", "stream": stream, "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]}
    raw = post(service, body)
    if not stream:
        return json.loads(raw)
    lines = [line[len("data: ") :] for line in raw.decode("utf-8").split("\n\n") if line.startswith("data: ")]
    assert lines[-1] == "[DONE]", lines
    return [json.loads(line) for line in lines[:-1]]


class FakeModelTest(unittest.TestCase):
    def setUp(self) -> None:
        patch = mock.patch.dict("os.environ", {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
        patch.start()
        self.addCleanup(patch.stop)

    def serve(self, script: list[dict], log_path: Path | None = None) -> FakeModel:
        service = FakeModel(script, 0, log_path)
        thread = threading.Thread(target=service.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(service.close)
        return service

    def test_answers_in_script_order_and_repeats_the_last_line(self) -> None:
        service = self.serve([{"text": "第一句"}, {"text": "第二句"}])
        texts = [ask(service)["choices"][0]["message"]["content"] for _ in range(3)]
        self.assertEqual(texts, ["第一句", "第二句", "第二句"])

    def test_tool_call_has_the_shape_the_protocol_requires(self) -> None:
        service = self.serve([{"text": "我看一下。", "tool": "read", "args": {"file_path": "/工作区/notes.txt"}}])
        choice = ask(service)["choices"][0]
        self.assertEqual(choice["finish_reason"], "tool_calls")
        call = choice["message"]["tool_calls"][0]
        self.assertEqual((call["id"], call["type"], call["function"]["name"]), ("call_1", "function", "read"))
        self.assertIsInstance(call["function"]["arguments"], str)  # 是一段 JSON 文字，不是对象
        self.assertEqual(json.loads(call["function"]["arguments"]), {"file_path": "/工作区/notes.txt"})

    def test_tool_call_without_text_has_null_content(self) -> None:
        service = self.serve([{"tool": "bash", "args": {"command": "ls"}}])
        self.assertIsNone(ask(service)["choices"][0]["message"]["content"])

    def test_streaming_reply(self) -> None:
        service = self.serve([{"text": "你好", "tool": "read", "args": {}}, {"text": "完成"}])
        chunks = ask(service, stream=True)
        self.assertEqual(chunks[0]["object"], "chat.completion.chunk")
        self.assertEqual(chunks[0]["choices"][0]["delta"]["content"], "你好")
        self.assertEqual(chunks[0]["choices"][0]["delta"]["tool_calls"][0]["function"]["name"], "read")
        self.assertEqual(chunks[1]["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(chunks[2]["usage"]["total_tokens"], 110)
        self.assertEqual(ask(service, stream=True)[1]["choices"][0]["finish_reason"], "stop")

    def test_title_requests_do_not_use_up_the_script(self) -> None:
        service = self.serve([{"text": "第一句"}, {"text": "第二句"}])
        self.assertEqual(ask(service)["choices"][0]["message"]["content"], "第一句")
        title = ask(service, system="Create a concise title for an AI coding-assistant session …")
        self.assertEqual(title["choices"][0]["message"]["content"], "假模型的会话")
        self.assertEqual(ask(service)["choices"][0]["message"]["content"], "第二句")
        self.assertEqual(service.answered, 2)

    def test_records_every_request_in_memory_and_on_disk(self) -> None:
        with tempfile.TemporaryDirectory(prefix="假 模型 ") as name:
            log_path = Path(name) / "请求.jsonl"
            service = self.serve([{"text": "好"}], log_path)
            ask(service, "第一个问题")
            ask(service, "第二个问题")
            self.assertEqual([entry["body"]["messages"][1]["content"] for entry in service.received], ["第一个问题", "第二个问题"])
            lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0]["path"], "/v1/chat/completions")
            self.assertEqual(lines[0]["authorization"], "Bearer sk-fake")

    def test_lists_its_model(self) -> None:
        service = self.serve([{"text": "好"}])
        with urllib.request.urlopen(service.base_url + "/models", timeout=10) as response:
            self.assertEqual(json.loads(response.read())["data"][0]["id"], "fake-model")

    def test_only_listens_on_this_machine(self) -> None:
        self.assertTrue(self.serve([{"text": "好"}]).base_url.startswith("http://127.0.0.1:"))


class ScriptFilesTest(unittest.TestCase):
    def test_every_shipped_script_loads(self) -> None:
        for path in sorted((HERE / "scripts").glob("*.json")):
            with self.subTest(path.name):
                script = load_script(path, "/home/某人/工作区")
                self.assertTrue(all("text" in line or "tool" in line for line in script))
                self.assertNotIn("{WORKSPACE}", json.dumps(script))

    def test_workspace_placeholder(self) -> None:
        script = load_script(HERE / "scripts" / "read-notes.json", "C:\\工作区")
        self.assertEqual(script[0]["args"]["file_path"], "C:/工作区/notes.txt")  # 反斜杠换成了斜杠

    def test_bad_script(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "空.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_script(path)

    def test_usage(self) -> None:
        with mock.patch("builtins.print"):
            self.assertEqual(fake_model.main([]), 2)


if __name__ == "__main__":
    unittest.main()
