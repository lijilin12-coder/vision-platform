"""工具，以及执行工具请求的地方。（第 3 课写的；第 6 课改了三处，见下面标着“第 6 课”的地方）

一个工具由两半组成：
  - 给模型看的说明（名字、用途、参数格式）——模型只看得到这一半；
  - 一个 Python 函数——真正做事的这一半，模型看不到，也碰不到。

ToolBox.execute 是模型的请求变成真实动作的唯一入口。它的原则只有一条：
**模型的请求是不可信的输入。** 所以先检查，再执行；任何一步出了问题，
都不抛异常，而是把“出了什么问题”写成一段文字返回，由调用的人交回给模型。
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from model import ToolCall, ToolSpec

MAX_RESULT_CHARS = 2000  # 一次工具结果最多交回这么多字符（原因见第 2 课“越聊越贵”）


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON Schema：{"type": "object", "properties": {...}, "required": [...]}
    function: Callable[..., str]  # 参数按名字传进来，返回一段文字

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.parameters)


class ToolError(Exception):
    """工具自己发现做不了（文件不存在、路径不允许……）。说明文字是写给模型看的。"""


class ToolBox:
    def __init__(self, tools: list[Tool]) -> None:
        self._tools = {tool.name: tool for tool in tools}

    def specs(self) -> list[ToolSpec]:
        return [tool.spec() for tool in self._tools.values()]

    def problem_with(self, call: ToolCall) -> str:
        """第 6 课：只检查、不执行。请求有毛病就返回说明，没毛病返回空字符串。

        单独拿出来，是因为“该不该允许”要在“请求本身读得懂”之后、“真的执行”之前判断。
        """
        if call.problem:
            return call.problem
        tool = self._tools.get(call.name)
        if tool is None:
            known = "、".join(self._tools)
            return f"没有叫 {call.name} 的工具。可以用的工具：{known}"
        return check_arguments(tool.parameters, call.arguments)

    def execute(self, call: ToolCall) -> str:
        """执行一份请求，返回要交回给模型的文字。无论发生什么都不抛异常。"""
        problem = self.problem_with(call)
        if problem:
            return f"错误：{problem}"
        tool = self._tools[call.name]

        try:
            result = tool.function(**call.arguments)
        except ToolError as error:
            return f"错误：{error}"
        except Exception as error:  # 工具的代码有毛病，也不能让整个程序停下
            return f"错误：工具 {call.name} 运行时出错：{error!r}"
        return truncate(str(result))


_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list}


def check_arguments(schema: dict, arguments: dict) -> str:
    """按 JSON Schema 检查参数。没问题返回空字符串，有问题返回说明。

    这里只实现了 JSON Schema 里很小的一部分：一层的对象，成员是字符串、整数、小数、布尔值，
    或者（第 6 课）由字符串组成的数组。
    """
    properties = schema.get("properties", {})
    # 先查“不认识的参数”：模型把参数名写错时（text 写成 txt），这条报错最能帮它改对
    for name in arguments:
        if name not in properties:
            return f"不认识的参数 {name}。这个工具的参数：{'、'.join(properties) or '（没有）'}"
    for name in schema.get("required", []):
        if name not in arguments:
            return f"缺少参数 {name}"
    for name, value in arguments.items():
        expected = properties[name].get("type")
        python_type = _TYPES.get(expected)
        # Python 里 True 也算整数（isinstance(True, int) 是真的），要单独排除
        is_bool_as_number = isinstance(value, bool) and expected in ("integer", "number")
        if python_type and (not isinstance(value, python_type) or is_bool_as_number):
            return f"参数 {name} 应该是 {expected}，收到的是 {value!r}"
        if expected == "array" and properties[name].get("items", {}).get("type") == "string":
            if not all(isinstance(item, str) for item in value):
                return f"参数 {name} 应该是由字符串组成的数组，收到的是 {value!r}"
    return ""


def truncate(text: str, limit: int = MAX_RESULT_CHARS) -> str:
    """太长的结果只留开头，并且明说省略了多少——不能让模型以为它看到了全部。"""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n…（后面还有 {len(text) - limit} 个字符，没有显示）"


# ---------- 两个真的工具：只读，而且只能碰一个指定的目录 ----------


def resolve_inside(root: Path, relative: str) -> Path:
    """把模型给的路径变成真正的路径，并确认它没有跑到 root 外面去。（第 6 课：提出来给别的工具共用）"""
    root = root.resolve()
    path = (root / relative).resolve()  # resolve 会把 .. 和符号链接都算掉
    if path != root and root not in path.parents:
        raise ToolError(f"不允许访问 {relative}：只能访问工作目录里面的文件")
    return path


def file_tools(root: Path) -> list[Tool]:
    """造出两个工具：列出文件、读文件。它们只能看 root 目录里面的东西。"""

    def inside(relative: str) -> Path:
        return resolve_inside(root, relative)

    def list_files(directory: str = ".") -> str:
        path = inside(directory)
        if not path.is_dir():
            raise ToolError(f"{directory} 不是一个目录")
        names = sorted(child.name + ("/" if child.is_dir() else "") for child in path.iterdir())
        return "\n".join(names) or "（空目录）"

    def read_file(path: str) -> str:
        target = inside(path)
        if not target.is_file():
            raise ToolError(f"没有 {path} 这个文件")
        return target.read_text(encoding="utf-8", errors="replace")

    return [
        Tool(
            name="list_files",
            description="列出一个目录里的文件和子目录。子目录的名字以 / 结尾。",
            parameters={
                "type": "object",
                "properties": {
                    "directory": {"type": "string", "description": "相对于工作目录的路径。不给就是工作目录本身"}
                },
                "required": [],
            },
            function=list_files,
        ),
        Tool(
            name="read_file",
            description="读出一个文本文件的全部内容。",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string", "description": "相对于工作目录的路径"}},
                "required": ["path"],
            },
            function=read_file,
        ),
    ]
