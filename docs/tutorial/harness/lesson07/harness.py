"""第 7 课：把一份配置变成一个能用的智能体。

配置只是数据（可以写在 JSON 文件里）：装哪些插件、按什么顺序、各带什么选项。

    {
      "limits": {"max_steps": 12},
      "plugins": [
        {"name": "file_tools"},
        {"name": "guard", "options": {"allow_commands": [["git", "status"]]}}
      ]
    }

同一套代码，换一份配置，就是另一个智能体。dsh 把这样一份配置叫 profile。
"""

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from builtin import find_plugin
from guard import Approver
from log import Entry, SessionLog
from loop import Limits, TurnResult, run_turn
from model import Message, Model, Reply, ToolSpec
from plugins import Context, PluginError

# 两份现成的配置
PROFILES: dict[str, dict] = {
    # 只能看：给不放心的场合用
    "readonly": {
        "plugins": [{"name": "file_tools"}, {"name": "progress"}],
    },
    # 能改文件、能运行命令，每一次都先过策略和审批
    "coding": {
        "plugins": [
            {"name": "redact"},  # 最外层：不管里面发生什么，交出去的结果都抹掉密钥
            {"name": "guard"},
            {"name": "file_tools"},
            {"name": "work_tools"},
            {"name": "progress"},
            {"name": "stats"},
        ],
    },
}


def apply_patch(config: dict, patch: dict) -> dict:
    """在一份配置上打补丁，得到一份新的配置。原来的不动。

    补丁里的 plugins 按名字对上原来的那一项：
      - {"name": "guard", "options": {...}}   整个换掉这一项的选项；原来没有这一项，就加在最后
      - {"name": "stats", "remove": true}     去掉这一项
      - {"name": "trace", "before": "guard"}  新加的一项，放在 guard 前面（也就是它的外层）
    补丁里的 limits 逐项覆盖。
    """
    result = copy.deepcopy(config)
    plugins: list[dict] = result.setdefault("plugins", [])
    for item in patch.get("plugins", []):
        names = [entry["name"] for entry in plugins]
        if item.get("remove"):
            if item["name"] not in names:
                raise PluginError(f"补丁要去掉 {item['name']}，但配置里没有它")
            del plugins[names.index(item["name"])]
            continue
        entry = {key: value for key, value in item.items() if key in ("name", "kind", "options")}
        if item["name"] in names:
            plugins[names.index(item["name"])] = entry
        elif "before" in item:
            if item["before"] not in names:
                raise PluginError(f"补丁要把 {item['name']} 放在 {item['before']} 前面，但配置里没有 {item['before']}")
            plugins.insert(names.index(item["before"]), entry)
        else:
            plugins.append(entry)
    result.setdefault("limits", {}).update(patch.get("limits", {}))
    return result


@dataclass
class ModelRequest:
    """一次模型调用的输入。经手 model/reply 的人拿到的就是它。"""

    messages: list[Message]
    tools: list[ToolSpec]


class Harness:
    """一个装配好的智能体。"""

    def __init__(
        self,
        config: dict,
        model: Model,
        log: SessionLog,
        workspace: Path,
        approver: Approver | None = None,
        output: Callable[[str], None] = print,
        system: str = "",
    ) -> None:
        self.model = model
        self.log = log
        self.limits = Limits(**config.get("limits", {}))
        self.context = Context(log)
        # 几样最基本的东西不由插件提供，直接放进去
        self.context.services.update({"workspace": workspace, "output": output})
        if approver is not None:
            self.context.services["approver"] = approver
        for item in config.get("plugins", []):
            kind = item.get("kind", item["name"])  # 同一种插件装两份时，用 kind 说明是哪一种
            self.context.load(item["name"], find_plugin(kind), item.get("options"))
        if system and not log.entries:
            log.append(Entry("system", system))

    def reply(self, messages: list[Message], tools: list[ToolSpec]) -> Reply:
        """循环以为它在直接调用模型；其实每一次调用都先经过 model/reply 这件事。"""
        request = ModelRequest(messages, tools)
        return self.context.events.run("model/reply", request, lambda r: self.model.reply(r.messages, r.tools))

    def send(self, text: str) -> TurnResult:
        events = self.context.events
        self.log.append(Entry("user", text))
        events.emit("turn/start", text=text)
        result = run_turn(
            self,  # “模型”是我们自己：见上面的 reply
            self.context.tools,  # “工具箱”是工具登记处：执行要经过 tools/execute
            self.log,
            self.limits,
            on_step=lambda number, size, entries: events.emit("step/done", number=number, size=size, entries=entries),
        )
        events.emit("turn/done", result=result)
        return result

    def service(self, name: str) -> Any:
        return self.context.services[name]
