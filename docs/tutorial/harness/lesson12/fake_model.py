"""第 12 课：一个假的模型服务——让 dsh 在没有密钥、不联网的情况下跑起来。

它是第 2 课测试里那个 FakeService 长大之后的样子：在本机上听一个端口，说 OpenAI 兼容的
chat/completions 接口的话（包括流式的回答），按一份事先写好的脚本回答，并且把收到的每个请求记下来。

    python fake_model.py 18765 scripts/hello.json requests.jsonl

三个参数：端口、脚本文件、把收到的请求记到哪个文件。按 Ctrl+C 结束。

脚本是一个 JSON 数组，每一项是模型的一次回答：
    {"text": "一句话"}                                   只说话
    {"text": "我看一下。", "tool": "read", "args": {…}}    请求一个工具（text 可以不写）
脚本用完之后，一直重复最后一项。

脚本里的文字 {WORKSPACE} 会被换成启动时的环境变量 FAKE_MODEL_WORKSPACE 的值（dsh 的文件工具要绝对路径）。
"""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TITLE_MARK = "Create a concise title"  # dsh 另外发来的“给会话起个标题”的请求，系统提示词以这句话开头


def load_script(path: Path, workspace: str = "") -> list[dict]:
    text = path.read_text(encoding="utf-8").replace("{WORKSPACE}", workspace.replace("\\", "/"))
    script = json.loads(text)
    if not isinstance(script, list) or not script:
        raise ValueError("脚本应该是一个不空的 JSON 数组")
    return script


def make_message(line: dict, number: int) -> tuple[dict, str]:
    """把脚本里的一项变成接口里的 assistant 消息，以及这次回答的结束原因。"""
    message: dict = {"role": "assistant", "content": line.get("text") or None}
    if "tool" in line:
        message["tool_calls"] = [
            {
                "index": 0,
                "id": f"call_{number}",
                "type": "function",
                # 接口规定 arguments 是“一段 JSON 文字”（第 3 课第 9 节）
                "function": {"name": line["tool"], "arguments": json.dumps(line.get("args", {}), ensure_ascii=False)},
            }
        ]
        return message, "tool_calls"
    return message, "stop"


class FakeModel:
    """服务本身。received 里是收到的全部请求，测试可以直接看。"""

    def __init__(self, script: list[dict], port: int = 0, log_path: Path | None = None) -> None:
        self.script = script
        self.received: list[dict] = []
        self.answered = 0  # 脚本用到了第几项（起标题的请求不算）
        self._log_path = log_path
        service = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_GET(self) -> None:  # 有的客户端会先问“你有哪些模型”
                self._send_json({"object": "list", "data": [{"id": "fake-model", "object": "model"}]})

            def do_POST(self) -> None:
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                service._record({"path": self.path, "authorization": self.headers.get("Authorization"), "body": request})
                message, finish = service._next_reply(request)
                usage = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}  # 编的数字
                if request.get("stream"):
                    self._send_stream(message, finish, usage)
                else:
                    choice = {"index": 0, "message": message, "finish_reason": finish}
                    self._send_json({"id": "chatcmpl-fake", "object": "chat.completion", "model": "fake-model", "choices": [choice], "usage": usage})

            def _send_json(self, data: dict) -> None:
                body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_stream(self, message: dict, finish: str, usage: dict) -> None:
                """流式的回答：一行 "data: {…}" 是一小块，块之间空一行，最后是 "data: [DONE]"。

                真的模型会把一句话拆成几十上百块陆续发来；这里图省事，整句话放在一块里。
                """
                base = {"id": "chatcmpl-fake", "object": "chat.completion.chunk", "created": int(time.time()), "model": "fake-model"}
                chunks = [
                    {**base, "choices": [{"index": 0, "delta": message, "finish_reason": None}]},
                    {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": finish}]},
                    {**base, "choices": [], "usage": usage},
                ]
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for chunk in chunks:
                    self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                self.wfile.write(b"data: [DONE]\n\n")

        self._server = HTTPServer(("127.0.0.1", port), Handler)  # 只听本机
        self.port = self._server.server_port
        self.base_url = f"http://127.0.0.1:{self.port}/v1"

    def _record(self, entry: dict) -> None:
        self.received.append(entry)
        if self._log_path is not None:
            with open(self._log_path, "a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _next_reply(self, request: dict) -> tuple[dict, str]:
        system = str(request.get("messages", [{}])[0].get("content", ""))
        if TITLE_MARK in system:
            return make_message({"text": "假模型的会话"}, 0)  # 不占脚本
        line = self.script[min(self.answered, len(self.script) - 1)]
        self.answered += 1
        return make_message(line, self.answered)

    def serve_forever(self) -> None:
        self._server.serve_forever()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("用法：python fake_model.py <端口> <脚本文件> <把请求记到哪个文件>")
        return 2
    script = load_script(Path(argv[1]), os.environ.get("FAKE_MODEL_WORKSPACE", ""))
    service = FakeModel(script, int(argv[0]), Path(argv[2]))
    print(f"假的模型服务在 {service.base_url}（脚本有 {len(script)} 项）。按 Ctrl+C 结束。", flush=True)
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
