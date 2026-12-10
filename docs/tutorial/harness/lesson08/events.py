"""第 7 课：事件——让别的代码在“某件事发生时”插进来，而核心不需要认识它们。

有两种插法：

  通知（on / emit）      “这件事发生了。” 听的人只能看，改变不了什么。
                         例：一步做完了、一个回合结束了。显示进度、统计用量用它。

  包裹（wrap / run）     “这件事要做了，你来经手。” 经手的人可以在前面检查、可以不让做、
                         可以在后面改结果。几个人经手时，一层套一层，像洋葱。
                         例：执行一份工具请求、调用一次模型。审批、抹掉密钥用它。

dsh 里这两种都有；它把第二种叫 waterfall，经手的人要调用 next() 才会往里传。
"""

from typing import Any, Callable

Listener = Callable[..., None]  # 通知的听众：参数是这件事附带的数据
Middleware = Callable[[Any, Callable[[Any], Any]], Any]  # 经手的人：(要处理的东西, next) -> 结果
Dispose = Callable[[], None]  # 调用它，就把刚才的登记撤销


class Events:
    def __init__(self) -> None:
        self._listeners: dict[str, list[Listener]] = {}
        self._middlewares: dict[str, list[Middleware]] = {}

    # ---------- 通知 ----------

    def on(self, name: str, listener: Listener) -> Dispose:
        """登记：name 这件事发生时，调用 listener。返回一个函数，调用它就撤销登记。"""
        listeners = self._listeners.setdefault(name, [])
        listeners.append(listener)
        return lambda: listeners.remove(listener) if listener in listeners else None

    def emit(self, name: str, **data: Any) -> None:
        """宣布 name 这件事发生了。

        听众出了错，不影响宣布的人，也不影响别的听众：一个显示进度的插件坏了，不该让智能体停下。
        出的错会作为另一件事（plugin/error）宣布出去，让关心的人知道。
        """
        for listener in list(self._listeners.get(name, [])):
            try:
                listener(**data)
            except Exception as error:
                if name != "plugin/error":  # 报错的听众自己又出错：到此为止，不再往下报
                    self.emit("plugin/error", event=name, error=error)

    # ---------- 包裹 ----------

    def wrap(self, name: str, middleware: Middleware) -> Dispose:
        """登记：name 这件事要做时，由 middleware 经手。先登记的在外层。"""
        middlewares = self._middlewares.setdefault(name, [])
        middlewares.append(middleware)
        return lambda: middlewares.remove(middleware) if middleware in middlewares else None

    def run(self, name: str, value: Any, final: Callable[[Any], Any]) -> Any:
        """做 name 这件事：让登记过的人一层层经手，最里面是 final（真正做事的函数）。

        经手的人出了错，错误原样往外抛。和通知不同：经手的人是这件事的一部分，
        它坏了，这件事就不能算做成了——负责审批的插件出错时，绝不能当成“批准了”。
        """
        chain = final
        for middleware in reversed(self._middlewares.get(name, [])):
            chain = _link(middleware, chain)
        return chain(value)

    def names(self) -> dict[str, tuple[int, int]]:
        """每件事有几个听众、几个经手的人。给人看的。"""
        result = {}
        for name in sorted(set(self._listeners) | set(self._middlewares)):
            counts = (len(self._listeners.get(name, [])), len(self._middlewares.get(name, [])))
            if counts != (0, 0):
                result[name] = counts
        return result


def _link(middleware: Middleware, inner: Callable[[Any], Any]) -> Callable[[Any], Any]:
    return lambda value: middleware(value, inner)
