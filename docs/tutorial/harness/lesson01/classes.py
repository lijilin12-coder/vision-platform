"""第 1 课示例：类、数据类、“长得像就行”的接口。

运行：python classes.py
"""

from dataclasses import asdict, dataclass, field
from typing import Protocol


class Budget:
    """一个普通的类：最多允许做多少轮。"""

    def __init__(self, max_rounds: int) -> None:
        # __init__ 相当于构造函数。成员变量不用事先声明，在这里赋值就有了
        self.max_rounds = max_rounds
        self.used = 0

    def spend(self) -> bool:
        """用掉一轮。预算用完了返回 False。"""
        # self 相当于 this，但必须写出来：既要写在参数表里，访问成员时也要写
        if self.used >= self.max_rounds:
            return False
        self.used += 1
        return True


def plain_class() -> None:
    budget = Budget(2)  # 创建对象不写 new
    assert budget.spend() is True
    assert budget.spend() is True
    assert budget.spend() is False
    assert budget.used == 2  # 成员默认都是公开的。名字以下划线开头表示“请不要从外面碰”


@dataclass
class Message:
    """数据类：只用来装数据的类。相当于 C++ 里的 struct。

    @dataclass 根据下面列出的成员，自动生成 __init__、==、打印时的样子。
    """

    role: str  # 谁说的："user"、"assistant"……
    text: str
    tags: list[str] = field(default_factory=list)  # 可变的默认值要这样写（原因见 functions.py）


def data_class() -> None:
    first = Message("user", "测试为什么失败？")
    second = Message(role="user", text="测试为什么失败？")
    assert first == second  # 自动生成的 ==：逐个成员比较
    assert first is not second
    assert repr(first) == "Message(role='user', text='测试为什么失败？', tags=[])"

    # 数据类 ↔ 字典。存成 JSON、从 JSON 读回来时要用
    as_dict = asdict(first)
    assert as_dict == {"role": "user", "text": "测试为什么失败？", "tags": []}
    assert Message(**as_dict) == first


# ---- 接口：长得像就行 ----


class Speaker(Protocol):
    """“会说话的东西”应该长什么样：有一个 say 方法，收一段文字，回一段文字。

    这相当于 C++ 里只有纯虚函数的基类。不同的是：实现它的类**不需要继承它**，
    只要有同名、同参数的方法就算数（这叫“鸭子类型”：走起来像鸭子，就当它是鸭子）。
    Protocol 和类型标注一样，运行时不检查，是写给人和编辑器看的。
    """

    def say(self, heard: str) -> str: ...


class Parrot:
    """鹦鹉：听到什么就说什么。"""

    def say(self, heard: str) -> str:
        return heard


class Scripted:
    """照着台词说：不管听到什么，依次说出事先写好的句子。

    第 2 课的“脚本模型”就是它长大之后的样子。
    """

    def __init__(self, lines: list[str]) -> None:
        self._lines = list(lines)  # 拷贝一份，免得外面改了列表影响到这里
        self._next = 0

    def say(self, heard: str) -> str:
        if self._next >= len(self._lines):
            raise RuntimeError("台词用完了")
        line = self._lines[self._next]
        self._next += 1
        return line


def converse(speaker: Speaker, questions: list[str]) -> list[str]:
    """这个函数只要求 speaker 有 say 方法，不关心它是哪个类。"""
    return [speaker.say(question) for question in questions]


def duck_typing() -> None:
    questions = ["你好", "再见"]
    assert converse(Parrot(), questions) == ["你好", "再见"]
    assert converse(Scripted(["第一句", "第二句"]), questions) == ["第一句", "第二句"]

    # 用完台词会抛异常
    actor = Scripted(["只有一句"])
    actor.say("?")
    try:
        actor.say("?")
        raise AssertionError("应该抛出异常")
    except RuntimeError as error:
        assert str(error) == "台词用完了"


def main() -> None:
    plain_class()
    data_class()
    duck_typing()
    print("classes.py：全部检查通过")


if __name__ == "__main__":
    main()
