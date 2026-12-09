"""第 7 课：插件——往一个共用的“上下文”里登记东西，卸载时登记过的全部撤销。

    def my_plugin(scope: Scope) -> None:
        scope.add_tool(...)                     # 贡献一个工具
        scope.on("step/done", ...)              # 听一件事
        scope.wrap("tools/execute", ...)        # 经手一件事
        scope.provide("workspace", ...)         # 提供一样东西给别的插件用

插件是一个函数。它拿到的 scope 记着它登记过的每一样东西；Context.unload 照着这份记录倒着撤销。
所以写插件的人不用自己写“卸载”的代码。
"""

from dataclasses import dataclass, field
from typing import Any, Callable

from events import Dispose, Events, Listener, Middleware
from log import SessionLog
from model import ToolCall, ToolSpec
from tools import Tool, ToolBox, truncate

Plugin = Callable[["Scope"], None]


class PluginError(Exception):
    """装载或卸载插件时出的错。"""


class ToolRegistry:
    """工具登记处。它有 specs 和 execute，所以循环可以把它当成工具箱来用。

    和 ToolBox 的两点不同：工具是插件一个个登记进来的，可以撤销；
    执行要经过 tools/execute 这件事——登记过的人一层层经手，最里面才是真的执行。
    """

    def __init__(self, events: Events) -> None:
        self._events = events
        self._tools: dict[str, Tool] = {}

    def add(self, tool: Tool) -> Dispose:
        if tool.name in self._tools:
            raise PluginError(f"已经有一个叫 {tool.name} 的工具了")
        self._tools[tool.name] = tool

        def remove() -> None:
            if self._tools.get(tool.name) is tool:
                del self._tools[tool.name]

        return remove

    def _toolbox(self) -> ToolBox:
        return ToolBox(list(self._tools.values()))

    def specs(self) -> list[ToolSpec]:
        return self._toolbox().specs()

    def problem_with(self, call: ToolCall) -> str:
        return self._toolbox().problem_with(call)

    def execute(self, call: ToolCall) -> str:
        executed = False

        def really_execute(request: ToolCall) -> str:
            nonlocal executed
            executed = True
            return self._toolbox().execute(request)

        try:
            result = self._events.run("tools/execute", call, really_execute)
            return truncate(str(result))
        except Exception as error:
            # 经手的插件出了错。请求不能当成做成了；但要如实说它到底执行了没有
            if executed:
                return f"错误：这份请求已经执行，但处理结果的插件出错了，结果没能交回来（{error!r}）。"
            return f"没有执行：处理这份请求的插件出错了（{error!r}）。"


@dataclass
class Context:
    """所有插件共用的东西：事件、工具登记处、日志、互相提供的服务。"""

    log: SessionLog
    events: Events = field(default_factory=Events)
    services: dict[str, Any] = field(default_factory=dict)
    scopes: dict[str, "Scope"] = field(default_factory=dict)  # 装载了哪些插件，按装载的顺序

    def __post_init__(self) -> None:
        self.tools = ToolRegistry(self.events)

    def load(self, name: str, plugin: Plugin, options: dict | None = None) -> None:
        if name in self.scopes:
            raise PluginError(f"插件 {name} 已经装载了")
        scope = Scope(self, name, options or {})
        try:
            plugin(scope)
        except Exception:
            scope.dispose()  # 装到一半出错：已经登记的要撤销，不能留下半个插件
            raise
        self.scopes[name] = scope

    def unload(self, name: str) -> None:
        if name not in self.scopes:
            raise PluginError(f"没有装载叫 {name} 的插件")
        self.scopes.pop(name).dispose()

    def describe(self) -> dict[str, list[str]]:
        """每个插件登记了什么。给人看的。"""
        return {name: list(scope.registered) for name, scope in self.scopes.items()}


class Scope:
    """一个插件看到的上下文。通过它登记的每一样东西都被记下来，卸载时倒着撤销。"""

    def __init__(self, context: Context, name: str, options: dict) -> None:
        self.context = context
        self.name = name
        self.options = options
        self.log = context.log
        self.registered: list[str] = []  # 登记了什么（给人看）
        self._disposers: list[Dispose] = []

    def _remember(self, what: str, dispose: Dispose) -> None:
        self.registered.append(what)
        self._disposers.append(dispose)

    def add_tool(self, tool: Tool) -> None:
        self._remember(f"工具 {tool.name}", self.context.tools.add(tool))

    def on(self, event: str, listener: Listener) -> None:
        self._remember(f"听 {event}", self.context.events.on(event, listener))

    def wrap(self, event: str, middleware: Middleware) -> None:
        self._remember(f"经手 {event}", self.context.events.wrap(event, middleware))

    def provide(self, service: str, value: Any) -> None:
        if service in self.context.services:
            raise PluginError(f"已经有插件提供了 {service}")
        self.context.services[service] = value
        self._remember(f"提供 {service}", lambda: self.context.services.pop(service, None))

    def need(self, service: str) -> Any:
        """要一样别的插件提供的东西。没有就报错，并且说清楚缺的是什么。"""
        if service not in self.context.services:
            raise PluginError(f"插件 {self.name} 需要 {service}，但还没有插件提供它。检查配置里插件的顺序")
        return self.context.services[service]

    def emit(self, event: str, **data: Any) -> None:
        self.context.events.emit(event, **data)

    def dispose(self) -> None:
        for dispose in reversed(self._disposers):  # 倒着撤销：后登记的先撤
            dispose()
        self._disposers.clear()
