"""第 3 课（可选部分）：真的模型服务里，工具调用长什么样。

在第 2 课的基础上多了三处，都只是 JSON 格式的事：
  - 请求里多一个 "tools"：工具的说明；
  - 回复的 message 里可能有 "tool_calls"：模型的请求；
  - 消息里多了两种写法：带请求的 assistant 消息、role 是 "tool" 的结果消息。

环境变量和第 2 课相同：HARNESS_BASE_URL、HARNESS_MODEL、HARNESS_API_KEY。
"""

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from model import Message, ModelError, Reply, ToolCall, ToolSpec


@dataclass
class Settings:
    base_url: str
    model: str
    api_key: str
    max_tokens: int = 1024
    timeout: float = 60.0


@dataclass
class HttpRequest:
    url: str
    headers: dict[str, str]
    body: bytes


def message_to_json(message: Message) -> dict:
    if message.role == "tool":
        return {"role": "tool", "tool_call_id": message.tool_call_id, "content": message.text}
    data: dict = {"role": message.role, "content": message.text}
    if message.tool_calls:
        data["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                # 注意：接口规定 arguments 是“一段 JSON 文字”，不是 JSON 对象
                "function": {"name": call.name, "arguments": json.dumps(call.arguments, ensure_ascii=False)},
            }
            for call in message.tool_calls
        ]
    return data


def build_request(settings: Settings, messages: list[Message], tools: list[ToolSpec]) -> HttpRequest:
    body: dict = {
        "model": settings.model,
        "max_tokens": settings.max_tokens,
        "messages": [message_to_json(message) for message in messages],
    }
    if tools:
        body["tools"] = [
            {
                "type": "function",
                "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters},
            }
            for tool in tools
        ]
    return HttpRequest(
        url=settings.base_url.rstrip("/") + "/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.api_key}"},
        body=json.dumps(body, ensure_ascii=False).encode("utf-8"),
    )


def parse_tool_call(data: dict) -> ToolCall:
    """模型写的请求。参数是模型一个字一个字写出来的 JSON 文字，完全可能写坏。"""
    function = data["function"]
    name = function["name"]
    raw = function.get("arguments") or "{}"
    try:
        arguments = json.loads(raw)
    except ValueError:
        # 不在这里报错：把毛病记在请求上，让它像别的错误一样被交回给模型
        return ToolCall(data["id"], name, {}, problem=f"参数不是合法的 JSON：{raw[:200]}")
    if not isinstance(arguments, dict):
        return ToolCall(data["id"], name, {}, problem=f"参数应该是一个 JSON 对象，收到的是：{raw[:200]}")
    return ToolCall(data["id"], name, arguments)


def parse_reply(body: bytes) -> Reply:
    try:
        data = json.loads(body)
        choice = data["choices"][0]
        message = choice["message"]
        tool_calls = [parse_tool_call(call) for call in message.get("tool_calls") or []]
        finish = choice.get("finish_reason")
        usage = data.get("usage") or {}
        if finish == "length":
            stop = "length"
        elif tool_calls:
            stop = "tool"
        else:
            stop = "end"
        return Reply(
            text=message.get("content") or "",
            tool_calls=tool_calls,
            stop=stop,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ModelError(f"看不懂模型服务的回复：{error!r}") from error


class HttpModel:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def reply(self, messages: list[Message], tools: list[ToolSpec]) -> Reply:
        request = build_request(self.settings, messages, tools)
        http_request = urllib.request.Request(
            request.url, data=request.body, headers=request.headers, method="POST"
        )
        try:
            with urllib.request.urlopen(http_request, timeout=self.settings.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:300]
            raise ModelError(f"模型服务返回 {error.code}：{detail}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise ModelError(f"连不上模型服务：{error}") from error
        return parse_reply(body)


def model_from_environment() -> HttpModel | None:
    base_url = os.environ.get("HARNESS_BASE_URL", "")
    model = os.environ.get("HARNESS_MODEL", "")
    api_key = os.environ.get("HARNESS_API_KEY", "")
    if not (base_url and model and api_key):
        return None
    return HttpModel(Settings(base_url, model, api_key))
