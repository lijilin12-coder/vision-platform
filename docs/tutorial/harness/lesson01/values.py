"""第 1 课示例：值、变量、四种常用的容器。

运行：python values.py

每个函数演示一件事，并且用 assert 检查自己的结论。
assert 后面的条件不成立时，程序会停在那一行并报错；全部成立才会打印最后一行。
"""


def names_are_not_boxes() -> None:
    """变量是贴在对象上的名字，不是装着值的盒子。"""
    a = [1, 2, 3]
    b = a  # 没有拷贝：a 和 b 是同一个列表的两个名字
    b.append(4)
    assert a == [1, 2, 3, 4]  # 通过 b 改，a 也“变了”
    assert a is b  # is 判断“是不是同一个对象”，== 判断“内容是否相等”

    c = a.copy()  # 想要一份拷贝，要明说
    c.append(5)
    assert a == [1, 2, 3, 4]
    assert c == [1, 2, 3, 4, 5]
    assert c is not a

    # 整数、字符串这些类型“不可变”：没有任何办法修改对象本身，
    # y += 1 是算出一个新的整数，再把名字 y 贴到新整数上。所以 x 不受影响。
    x = 1
    y = x
    y += 1
    assert x == 1 and y == 2


def strings() -> None:
    """字符串 str：一串字符，不可变。"""
    name = "方案助手"
    rounds = 3
    # f 字符串：引号前面加 f，花括号里可以写任何表达式
    line = f"{name}跑了 {rounds} 轮，平均每轮 {7.5 / rounds:.2f} 秒"
    assert line == "方案助手跑了 3 轮，平均每轮 2.50 秒"

    # 长度按“字符”数，不按字节数。这一点和 std::string 不同
    assert len("你好") == 2
    # 要字节，得先编码。得到的是另一种类型 bytes
    data = "你好".encode("utf-8")
    assert len(data) == 6
    assert data.decode("utf-8") == "你好"

    assert "  ctest -R foo \n".strip() == "ctest -R foo"  # 去掉两头的空白
    assert "ctest -R foo".split() == ["ctest", "-R", "foo"]  # 按空白切开
    assert ", ".join(["a", "b", "c"]) == "a, b, c"  # 用分隔符连起来
    assert "测试" in "全部测试通过"  # 是否包含
    assert "error: x".startswith("error")

    # 单引号和双引号没有区别；三个引号可以写多行
    text = """第一行
第二行"""
    assert text.splitlines() == ["第一行", "第二行"]


def lists() -> None:
    """列表 list：相当于 std::vector，但元素可以是任意类型。"""
    steps = ["提议", "应用", "运行"]
    steps.append("评估")
    assert len(steps) == 4
    assert steps[0] == "提议"
    assert steps[-1] == "评估"  # 负数下标：从后面数
    assert steps[1:3] == ["应用", "运行"]  # 切片：从下标 1 到 3（不含 3）
    assert steps[:2] == ["提议", "应用"]  # 省略开头：从 0 开始

    # 遍历：直接拿到元素，不需要下标
    lengths = []
    for step in steps:
        lengths.append(len(step))
    assert lengths == [2, 2, 2, 2]

    # 既要下标又要元素
    numbered = []
    for index, step in enumerate(steps):
        numbered.append(f"{index}:{step}")
    assert numbered == ["0:提议", "1:应用", "2:运行", "3:评估"]

    # 列表推导式：上面“建一个空列表，循环里 append”的简写
    assert [len(step) for step in steps] == [2, 2, 2, 2]
    assert [n for n in [5, 12, 7, 30] if n > 6] == [12, 7, 30]

    assert sorted([3, 1, 2]) == [1, 2, 3]
    assert sum([3, 1, 2]) == 6


def dicts() -> None:
    """字典 dict：相当于 std::map / std::unordered_map，从键查值。"""
    message = {"role": "user", "text": "测试为什么失败？"}
    assert message["role"] == "user"
    message["round"] = 1  # 键不存在就是添加
    assert "round" in message  # in 查的是键

    # 键不存在时：方括号会报错（KeyError），get 返回 None 或者你给的默认值
    assert message.get("missing") is None
    assert message.get("missing", 0) == 0

    # 遍历键和值。字典记得插入的顺序
    pairs = []
    for key, value in message.items():
        pairs.append(f"{key}={value}")
    assert pairs == ["role=user", "text=测试为什么失败？", "round=1"]

    # 字典和列表可以互相嵌套。这正好是 JSON 的形状，后面每一课都在和它打交道
    request = {
        "tool": "run_command",
        "arguments": {"args": ["ctest", "-R", "foo"], "timeout": 10},
    }
    assert request["arguments"]["args"][0] == "ctest"


def tuples_and_none() -> None:
    """元组 tuple、空值 None、什么算“假”。"""
    # 元组：长度固定、不可变的一小组值。最常见的用处是一次返回几个值
    point = (3, 4)
    x, y = point  # 拆开
    assert x == 3 and y == 4

    def min_max(numbers):
        return min(numbers), max(numbers)  # 返回的是一个元组

    low, high = min_max([5, 2, 9])
    assert (low, high) == (2, 9)

    # None：表示“没有”。相当于 nullptr / std::nullopt。判断时用 is
    result = None
    assert result is None

    # 放在 if 里时，这些都算“假”：None、0、空字符串、空列表、空字典
    for empty in [None, 0, "", [], {}]:
        assert not empty
    # 所以常见这样的写法：列表非空才处理
    errors = []
    if errors:
        raise AssertionError("不会走到这里")


def main() -> None:
    names_are_not_boxes()
    strings()
    lists()
    dicts()
    tuples_and_none()
    print("values.py：全部检查通过")


if __name__ == "__main__":
    main()
