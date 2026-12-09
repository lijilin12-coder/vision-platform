"""第 1 课示例：函数、类型标注、把函数当成值、异常。

运行：python functions.py
"""


def describe(name: str, rounds: int = 1, unit: str = "轮") -> str:
    """参数后面的 ": str" 和 "-> str" 是类型标注。

    Python 运行时不检查它们：写错了类型也照样运行。
    它们是写给人和编辑器看的（编辑器靠它们补全、提示错误）。这套教程的示例都写标注。
    """
    return f"{name}：{rounds} {unit}"


def calling() -> None:
    assert describe("助手") == "助手：1 轮"  # 有默认值的参数可以不给
    assert describe("助手", 3) == "助手：3 轮"  # 按位置给
    assert describe("助手", unit="次") == "助手：1 次"  # 按名字给，可以跳过中间的
    assert describe(rounds=2, name="助手") == "助手：2 轮"  # 按名字给时次序随意

    # 标注不是检查：下面这一行类型“不对”，但照样运行
    assert describe("助手", "三") == "助手：三 轮"


# ---- 一个有名的坑：可变的默认值 ----


def add_wrong(item: str, items: list = []) -> list:
    """错的写法：默认值 [] 只在定义函数时创建一次，之后每次调用共用同一个列表。"""
    items.append(item)
    return items


def add_right(item: str, items: list | None = None) -> list:
    """对的写法：默认值用 None，在函数里面再创建。"""
    if items is None:
        items = []
    items.append(item)
    return items


def mutable_default() -> None:
    assert add_wrong("a") == ["a"]
    assert add_wrong("b") == ["a", "b"]  # 上一次调用留下的 "a" 还在

    assert add_right("a") == ["a"]
    assert add_right("b") == ["b"]


# ---- 函数是值 ----


def read_file(path: str) -> str:
    return f"（假装读了 {path}）"


def word_count(text: str) -> str:
    return str(len(text.split()))


def functions_are_values() -> None:
    """函数可以赋给变量、放进字典、当参数传。不需要函数指针或 std::function。"""
    # 名字 → 函数。第 3 课的“工具清单”就是这个样子
    tools = {"read_file": read_file, "word_count": word_count}

    # 模型交回来的请求只是一份数据：要用哪个工具、给什么参数
    request = {"tool": "word_count", "arguments": {"text": "a b c"}}

    function = tools[request["tool"]]  # 按名字找到函数
    result = function(**request["arguments"])  # ** 把字典拆成“按名字给”的参数
    assert result == "3"

    # 很短的函数可以用 lambda 当场写（相当于 C++ 的 lambda）
    longest = max(["ctest", "cmake", "ninja-build"], key=lambda word: len(word))
    assert longest == "ninja-build"


# ---- 异常 ----


def parse_port(text: str) -> int:
    port = int(text)  # 文字不是数字时，int() 会抛出 ValueError
    if not 0 < port < 65536:
        raise ValueError(f"端口号超出范围：{port}")  # 自己抛
    return port


def safe_parse_port(text: str) -> dict:
    """把异常变成数据。

    harness 里到处要这样做：工具出了错，程序不能就此停下，
    而是要把“出了什么错”作为一段文字交回给模型，让它换个办法。
    本项目的 C++ 代码用 Result<T> 做同一件事（code + 给人看的 message）。
    """
    try:
        return {"ok": True, "port": parse_port(text)}
    except ValueError as error:  # 只接住 ValueError；别的异常继续往外抛
        return {"ok": False, "message": str(error)}


def exceptions() -> None:
    assert parse_port("8080") == 8080

    assert safe_parse_port("8080") == {"ok": True, "port": 8080}
    assert safe_parse_port("99999") == {"ok": False, "message": "端口号超出范围：99999"}

    result = safe_parse_port("八零八零")
    assert result["ok"] is False
    assert "invalid literal" in result["message"]  # 这是 int() 自己的报错文字


def main() -> None:
    calling()
    mutable_default()
    functions_are_values()
    exceptions()
    print("functions.py：全部检查通过")


if __name__ == "__main__":
    main()
