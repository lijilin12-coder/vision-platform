"""第 2 课（可选部分）：换成真的模型。

真的大模型是网络上的一个服务。调用它就是发一个 HTTP 请求：把全部消息写成 JSON 发过去，
回来的 JSON 里有它的回答。这里实现的是“OpenAI 兼容”的 chat/completions 接口，
DeepSeek、通义千问、智谱、Kimi 等服务都提供这种接口。

用三个环境变量配置（密钥只放在环境变量里，不要写进代码，更不要提交）：

    HARNESS_BASE_URL   服务的地址，例如 https://api.deepseek.com
    HARNESS_MODEL      模型的名字，以服务商的文档为准
    HARNESS_API_KEY    密钥

这个文件分成两半，和本项目 adapters/llm 里的 ChatProtocol 是同一个分法：
  - build_request / parse_reply：只做“数据 ↔ JSON”的转换，不碰网络，所以可以直接测试；
  - HttpModel：真的把请求发出去。
"""

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from model import Message, ModelError, Reply


@dataclass
class Settings:
    base_url: str
    model: str
    api_key: str
    max_tokens: int = 1024  # 一次回答最多写多少 token
    timeout: float = 60.0


@dataclass
class HttpRequest:
    url: str
    headers: dict[str, str]
    body: bytes


def build_request(settings: Settings, messages: list[Message]) -> HttpRequest:
    """把一次调用写成 HTTP 请求。"""
    body = {
        "model": settings.model,
        "max_tokens": settings.max_tokens,
        # 全部消息，每次都从头发一遍。接口里把消息的文字叫 content
        "messages": [{"role": message.role, "content": message.text} for message in messages],
    }
    return HttpRequest(
        url=settings.base_url.rstrip("/") + "/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.api_key}",
        },
        body=json.dumps(body, ensure_ascii=False).encode("utf-8"),
    )


def parse_reply(body: bytes) -> Reply:
    """从服务返回的 JSON 里取出回答。看不懂就抛 ModelError。"""
    try:
        data = json.loads(body)
        choice = data["choices"][0]
        text = choice["message"]["content"] or ""
        finish = choice.get("finish_reason")
        usage = data.get("usage") or {}
        return Reply(
            text=text,
            stop="length" if finish == "length" else "end",
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ModelError(f"看不懂模型服务的回复：{error!r}") from error


class HttpModel:
    """真的模型。和 ScriptedModel、ToyModel 一样，只有一个 reply 方法。"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def reply(self, messages: list[Message]) -> Reply:
        request = build_request(self.settings, messages)
        http_request = urllib.request.Request(
            request.url, data=request.body, headers=request.headers, method="POST"
        )
        try:
            with urllib.request.urlopen(http_request, timeout=self.settings.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as error:  # 服务回答了，但状态码不是 200
            detail = error.read().decode("utf-8", errors="replace")[:300]
            raise ModelError(f"模型服务返回 {error.code}：{detail}") from error
        except (urllib.error.URLError, TimeoutError) as error:  # 连不上，或者等太久
            raise ModelError(f"连不上模型服务：{error}") from error
        return parse_reply(body)


def model_from_environment() -> HttpModel | None:
    """三个环境变量都设置了，就返回真的模型；否则返回 None。"""
    base_url = os.environ.get("HARNESS_BASE_URL", "")
    model = os.environ.get("HARNESS_MODEL", "")
    api_key = os.environ.get("HARNESS_API_KEY", "")
    if not (base_url and model and api_key):
        return None
    return HttpModel(Settings(base_url, model, api_key))
