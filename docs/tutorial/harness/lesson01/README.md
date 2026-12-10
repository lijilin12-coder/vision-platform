# 第 1 课：给会 C++ 的人的 Python

> 预计用时：3 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

## 这一课要回答的问题

后面七课都用 Python 写。这一课不打算把 Python 讲全，只回答：

1. 一个 Python 程序怎么运行？它和 C++ 程序最不一样的地方是什么？
2. 这套教程会用到哪些东西？每一样在 C++ 里对应什么？
3. 会 C++ 的人写 Python，最容易在哪里踩坑？

学完之后，你能读懂并改动后面每一课的示例。讲不到的东西，后面用到时再讲。

## 1. 安装和运行

| 系统 | 安装 | 运行时敲 |
|---|---|---|
| Windows | 从 [python.org](https://www.python.org/downloads/) 下载安装程序，安装时**勾选 “Add python.exe to PATH”** | `python` |
| Linux | 一般已经装好；没有的话 `sudo apt-get install python3` | `python3` |

需要 3.10 或更新的版本。检查：

```bash
python --version
```

下面的命令都写 `python`；在 Linux 上换成 `python3`。

Python 程序是一个文本文件，扩展名 `.py`。**没有编译这一步**，直接交给 `python` 运行：

```bash
python values.py
```

还可以不带文件名运行 `python`，进入一个可以一行一行试的环境（提示符是 `>>>`）。想知道某个写法的结果是什么，在这里试最快。输入 `exit()` 退出。

## 2. 第一个程序：和 C++ 的五处不同

把下面这段存成 `first.py` 再运行：

```python
def add_one(x):
    return x + 1


print("开始")
print(add_one(3))
print(add_one("3"))
```

| | C++ | Python |
|---|---|---|
| **代码块** | 用 `{ }` 括起来，缩进只是为了好看 | **用缩进表示**。`def`、`if`、`for` 那一行以冒号结尾，下面缩进的几行就是它的内容。缩进错了，程序的意思就变了，或者直接报错。统一用 4 个空格 |
| **类型** | 变量、参数都要写类型 | 不用写。`x` 是什么类型，取决于运行时传进来的是什么 |
| **入口** | 从 `main` 开始 | 从文件的第一行开始，一行一行往下执行。`def` 也是一条语句：执行到它，函数才“存在” |
| **分号** | 每条语句以 `;` 结尾 | 一行一条语句，不写分号 |
| **什么时候发现错误** | 大部分在编译时 | **运行到那一行时** |

最后一条影响最大。运行上面的程序，输出是：

```
开始
4
Traceback (most recent call last):
  File "first.py", line 7, in <module>
    print(add_one("3"))
          ~~~~~~~^^^^^
  File "first.py", line 2, in add_one
    return x + 1
           ~~^~~
TypeError: can only concatenate str (not "int") to str
```

前两行正常打印了，第三次调用才出错：`"3"` 是字符串，不能和整数相加。在 C++ 里这个程序根本编译不过；在 Python 里，**没有运行到的代码，连类型错误都不会被发现。**

这就是为什么 Python 程序特别需要测试：测试是让每一行代码都真的运行一遍的办法。这套教程每一课的示例都带测试，原因在此。

顺便学会读报错（叫 traceback）：**从最后一行读起。** 最后一行是错误的种类和说明；往上是调用的经过，离最后一行最近的那一处就是出错的地方（`first.py` 第 2 行）。带 `~` 和 `^` 的那几行是在指给你看：这一行里具体是哪一段出的错（较旧的 Python 版本不显示它们）。

## 3. 变量是名字，不是盒子

这是会 C++ 的人最容易踩的坑，所以先讲。示例在 [`values.py`](values.py)。

```python
a = [1, 2, 3]
b = a            # 没有拷贝
b.append(4)
assert a == [1, 2, 3, 4]    # 通过 b 改，a 也“变了”
```

在 C++ 里，`std::vector<int> b = a;` 会拷贝一份，之后两者无关。在 Python 里，`b = a` 的意思是“给 `a` 指着的那个对象再起一个名字叫 `b`”。列表只有一个。

**可以这样记：Python 里所有的变量都像 `std::shared_ptr`。** 赋值、传参数、放进容器，传的都是“指针”，不拷贝；没有名字再指着的对象会被自动回收，所以不用 `delete`。

想要拷贝，要明说：

```python
c = a.copy()
```

那整数呢？

```python
x = 1
y = x
y += 1
assert x == 1    # x 没有变
```

规则没有变，`y = x` 仍然是两个名字指着同一个对象。不同的是：整数是**不可变**的，没有任何办法修改一个整数对象本身。`y += 1` 是算出一个新的整数 `2`，再把名字 `y` 改贴到它上面。`x` 还贴在 `1` 上。

| | 类型 | 后果 |
|---|---|---|
| **不可变** | 整数、小数、字符串、元组、`None`、`True` / `False` | 共用没有危险，不用想拷贝的事 |
| **可变** | 列表、字典、自己写的类的对象 | 两个名字指着同一个对象时，从哪一个改，另一个都看得到 |

两个判断相等的写法：`==` 比较**内容**是否相等，`is` 判断是不是**同一个对象**（相当于比较指针）。平时用 `==`；`is` 几乎只用在 `x is None` 上。

## 4. 四种常用的容器

都在 [`values.py`](values.py) 里，每一种对应一个函数。这里只列对照，细节看代码里的注释。

| Python | 相当于 C++ 的 | 写法 | 要注意的 |
|---|---|---|---|
| 字符串 `str` | `std::string` | `"你好"` 或 `'你好'` | 不可变；长度按**字符**数（`len("你好")` 是 2）。字节是另一种类型 `bytes`，用 `.encode("utf-8")` / `.decode("utf-8")` 互相转换 |
| 列表 `list` | `std::vector` | `[1, 2, 3]` | 元素可以是任意类型，可以混着放；`a[-1]` 是最后一个；`a[1:3]` 是切片 |
| 字典 `dict` | `std::map` | `{"role": "user"}` | `d["k"]` 在键不存在时报错（`KeyError`）；`d.get("k")` 返回 `None`。记得插入的顺序 |
| 元组 `tuple` | `std::tuple` / `std::pair` | `(3, 4)` | 不可变。最常见的用处是让函数一次返回几个值：`low, high = min_max(numbers)` |

几个天天要用的写法：

```python
line = f"{name}跑了 {rounds} 轮"       # f 字符串：花括号里写表达式，相当于 std::format

for step in steps:                      # 遍历：直接拿到元素
    print(step)

for index, step in enumerate(steps):    # 既要下标又要元素
    print(index, step)

for key, value in message.items():      # 遍历字典
    print(key, value)

lengths = [len(step) for step in steps] # 列表推导式：“建空列表，循环里 append”的简写

if "role" in message:                   # in：字符串是否包含、列表里有没有、字典有没有这个键
    ...
```

**字典套列表、列表套字典，就是 JSON 的形状：**

```python
request = {
    "tool": "run_command",
    "arguments": {"args": ["ctest", "-R", "foo"], "timeout": 10},
}
```

大模型的接口收的、发的都是这种东西。在 C++ 里处理它要先选一个 JSON 库，在 Python 里它就是语言自带的两种容器。这是第一部分选 Python 的主要原因。

最后是“空”：`None` 表示“没有”，相当于 `nullptr` 或 `std::nullopt`。放在 `if` 里时，`None`、`0`、空字符串、空列表、空字典都算假，所以常见 `if errors:` 这样的写法，意思是“列表不空”。

## 5. 函数

示例在 [`functions.py`](functions.py)。

```python
def describe(name: str, rounds: int = 1, unit: str = "轮") -> str:
    return f"{name}：{rounds} {unit}"

describe("助手")                  # 有默认值的参数可以不给
describe("助手", unit="次")       # 按名字给参数，可以跳过中间的
```

### 类型标注不是类型检查

`name: str` 和 `-> str` 叫**类型标注**。**Python 运行时不看它们**：`describe("助手", "三")` 照样运行。它们是写给人和编辑器看的，编辑器靠它们补全和提示错误。这套教程的示例都写标注，因为读代码的人需要知道一个参数应该是什么。

### 一个有名的坑：可变的默认值

```python
def add_wrong(item, items=[]):     # 错
    items.append(item)
    return items

add_wrong("a")   # ["a"]
add_wrong("b")   # ["a", "b"]  ← 上一次的 "a" 还在
```

原因就是第 2、3 节讲的两件事合在一起：`def` 是一条语句，默认值 `[]` 在**执行 `def` 的时候**创建一次；之后每次调用，`items` 这个名字都指着那同一个列表。正确的写法是默认值用 `None`，在函数里面再创建（见 `add_right`）。

### 函数是值

函数可以赋给变量、放进字典、当参数传，不需要函数指针或 `std::function`：

```python
tools = {"read_file": read_file, "word_count": word_count}   # 名字 → 函数

request = {"tool": "word_count", "arguments": {"text": "a b c"}}

function = tools[request["tool"]]          # 按名字找到函数
result = function(**request["arguments"])  # ** 把字典拆成“按名字给”的参数
```

这四行就是第 3 课“工具调用”的核心：模型交回来一份数据（用哪个工具、什么参数），程序按名字找到函数去调用。

## 6. 出错：异常，以及把异常变成数据

Python 里出错的习惯做法是抛异常。这和本项目的 C++ 代码不同（项目用 `Result<T>` 返回，不抛异常）。

```python
def parse_port(text: str) -> int:
    port = int(text)                                 # 不是数字时，int() 自己会抛 ValueError
    if not 0 < port < 65536:
        raise ValueError(f"端口号超出范围：{port}")   # raise 相当于 throw
    return port
```

接住异常：

```python
def safe_parse_port(text: str) -> dict:
    try:
        return {"ok": True, "port": parse_port(text)}
    except ValueError as error:                      # 只接住 ValueError，别的继续往外抛
        return {"ok": False, "message": str(error)}
```

`safe_parse_port` 做的事叫**把异常变成数据**。harness 里到处要这样做：模型请求运行一条命令，命令失败了，程序不能就此停下，而是要把“出了什么错”作为一段文字交回给模型，让它换个办法再试。这和 `Result<T>` 的想法是同一个：错误是一个可以传来传去的值。

## 7. 类

示例在 [`classes.py`](classes.py)。

```python
class Budget:
    def __init__(self, max_rounds: int) -> None:
        self.max_rounds = max_rounds
        self.used = 0

    def spend(self) -> bool:
        if self.used >= self.max_rounds:
            return False
        self.used += 1
        return True

budget = Budget(2)
```

| | C++ | Python |
|---|---|---|
| 构造函数 | 和类同名 | `__init__` |
| `this` | 可以省略 | 叫 `self`，**必须写**：写在每个方法的第一个参数，访问成员时也要写 `self.used` |
| 成员变量 | 在类里声明 | 不声明，在 `__init__` 里赋值就有了 |
| 创建对象 | `Budget b(2);` 或 `new` | `Budget(2)`，没有 `new` |
| 私有成员 | `private:` | 没有。约定：名字以下划线开头（`self._lines`）表示“请不要从外面碰” |
| 析构函数 | 有，时机确定 | 不依赖它。要“用完一定清理”，用第 8 节的 `with` |

### 数据类

只用来装数据的类（C++ 里会写成 `struct`），用 `@dataclass`：

```python
@dataclass
class Message:
    role: str
    text: str
    tags: list[str] = field(default_factory=list)
```

它根据列出的成员自动生成 `__init__`、`==` 和打印时的样子。`asdict(message)` 把它变成字典，`Message(**字典)` 再变回来，存成 JSON 时要用。可变的默认值不能直接写 `= []`（原因同上一节的坑），要写 `field(default_factory=list)`。

### 接口：长得像就行

C++ 里，想让一个函数能接受“多种不同的类”，要先写一个带虚函数的基类，让它们都继承它。Python 里不需要：

```python
class Parrot:
    def say(self, heard: str) -> str:
        return heard

class Scripted:
    def say(self, heard: str) -> str:
        ...依次说出事先写好的句子...

def converse(speaker, questions):
    return [speaker.say(question) for question in questions]
```

`Parrot` 和 `Scripted` 没有共同的基类。`converse` 只要求传进来的东西有一个 `say` 方法，有就能用。这叫**鸭子类型**（走起来像鸭子，就当它是鸭子）。

想把“应该长什么样”写下来，用 `Protocol`：

```python
class Speaker(Protocol):
    def say(self, heard: str) -> str: ...
```

它相当于只有纯虚函数的基类，但实现它的类不需要继承它；和类型标注一样，运行时不检查。

第 2 课里，“模型”就是这样一个接口：脚本模型和真的模型是两个互不相干的类，都有同一个方法，harness 不关心它拿到的是哪一个。本项目的 `RecipeAdvisor` 是同一个想法在 C++ 里的写法。

## 8. 模块、文件、JSON、运行别的程序

这一节的内容都用在小项目 [`journal.py`](journal.py) 里。

### 模块

一个 `.py` 文件就是一个模块。用别的文件里的东西：

```python
import json                                    # 标准库的模块；用的时候写 json.dumps(...)
from pathlib import Path                       # 只拿其中一个名字；用的时候直接写 Path(...)
from journal import Entry, Journal             # 同一个文件夹里的 journal.py
```

没有头文件，没有声明和定义分开这回事。

每个示例的最后都有这两行：

```python
if __name__ == "__main__":
    main()
```

意思是：“这个文件是被直接运行的（`python journal.py`），而不是被别的文件 `import` 的，才执行 `main()`。” 没有这个判断的话，测试文件 `import journal` 的时候，程序就会自己跑起来。

### 读写文件

```python
with open(path, "a", encoding="utf-8") as file:
    file.write(line + "\n")
```

- `"a"` 是追加；`"w"` 是清空重写；不写是只读。
- **`encoding="utf-8"` 一定要写。** 不写的话，Windows 上用的是系统的编码（中文系统上是 GBK），在一台机器上写的文件到另一台上读出来就是乱码。这和项目里“路径一律 UTF-8”是同一类问题。
- `with` 保证离开这一块时文件被关上，即使中间抛了异常。作用和 C++ 的 RAII（对象离开作用域时析构）相同。项目的“容易踩的坑”里有一条“Windows 上文件开着就删不掉”，在 Python 里用 `with` 就不会踩到。

### JSON

```python
text = json.dumps({"kind": "note", "text": "你好"}, ensure_ascii=False)   # 字典 → 字符串
data = json.loads(text)                                                   # 字符串 → 字典
```

`ensure_ascii=False` 让中文按原样输出；不写的话会变成 `你好`（也是合法的 JSON，只是人读不了）。

### 运行别的程序

```python
finished = subprocess.run(["ctest", "-R", "foo"], capture_output=True, timeout=10)
finished.returncode    # 退出码
finished.stdout        # 它输出的内容，类型是 bytes
```

- **程序名和参数写成一个列表**，不要拼成一整条字符串。列表里的每一项原样交给那个程序，不经过命令行解释器，所以文件名里有空格、引号都不会出问题，也没有人能借着参数夹带另一条命令。第 6 课会回到这一点。
- 收到的输出是**字节**。别的程序不一定按 UTF-8 输出，所以解码时写 `decode("utf-8", errors="replace")`：解不出来的字节换成 `�`，而不是让程序崩溃。
- Windows 上的程序换行时输出的是 `\r\n` 两个字符，Linux 上是 `\n` 一个。`run_command` 把前者统一成后者，这样同一条命令在两种系统上记下的内容相同。（这一条是自动构建在 Windows 上跑测试时才发现的。）
- 程序不存在会抛 `FileNotFoundError`，超时会抛 `subprocess.TimeoutExpired`。`journal.py` 里的 `run_command` 把这两种情况都变成了数据。

## 9. 小项目：一本只能往后写的记事本

[`journal.py`](journal.py) 把这一课的东西用在了一起，一共一百来行。先运行它：

```bash
python journal.py note 今天学了字典
```

```bash
python journal.py run python --version
```

```bash
python journal.py run 没有这个程序
```

```bash
python journal.py show
```

最后一条的输出：

```
1. [笔记] 今天学了字典
2. [命令] python --version → 退出码 0
3. [命令] 没有这个程序 → 找不到程序：没有这个程序
```

再用文本编辑器打开它生成的 `journal.jsonl`：

```
{"kind": "note", "text": "今天学了字典", "detail": {}}
{"kind": "command", "text": "python --version", "detail": {"exit_code": 0, "output": "Python 3.13.18\n"}}
{"kind": "command", "text": "没有这个程序", "detail": {"exit_code": null, "error": "找不到程序：没有这个程序"}}
```

每一行是一条记录，格式是 JSON。这种“一行一个 JSON”的文件叫 JSON Lines，日志常用它：追加一条记录只要在文件末尾写一行，不用把整个文件读出来再写回去。

然后读代码，对照着找：

| 代码 | 用到的 |
|---|---|
| `Entry` | 数据类（第 7 节） |
| `Journal.append` / `entries` | `with open`、JSON、`asdict` 和 `Entry(**…)`（第 7、8 节） |
| `run_command` | `subprocess.run`、把异常变成数据（第 6、8 节） |
| `main` | 列表的切片和比较（第 4 节）；返回退出码，和 C++ 的 `main` 一样 |

注意 `Journal` 只有两个操作：追加、全部读出。**没有修改，没有删除。** 这是有意的。

## 10. 测试

[`test_lesson01.py`](test_lesson01.py) 用的是标准库自带的 `unittest`，和 GoogleTest 的对应关系：

| GoogleTest | unittest |
|---|---|
| `TEST_F(JournalTest, Name)` | `class JournalTest(unittest.TestCase)` 里一个名字以 `test_` 开头的方法 |
| `SetUp()` | `setUp()` |
| `EXPECT_EQ(a, b)` | `self.assertEqual(a, b)` |
| `EXPECT_TRUE(x)` | `self.assertTrue(x)` |

在这个文件夹里运行：

```bash
python -m unittest -v
```

只运行一个测试：

```bash
python -m unittest -v test_lesson01.JournalTest.test_entries_come_back_in_order
```

读一遍测试文件，注意两处：

- `JournalTest.setUp` 给每个测试建一个新的临时目录，名字故意带中文和空格。和项目的 C++ 测试是同一个用意：路径处理得不对，在这里先暴露出来。
- `test_append_never_changes_earlier_lines` 检查的是一条规则：追加之后，文件原来的内容一个字节都没有变。

## 11. 和项目的关系

- **训练服务**（`services/training/`）是 Python 写的。学完这一课，打开 `server.py` 应该能读懂大半：它用的就是类、字典、JSON、`with`。读不懂的部分是 PyTorch，那是另一回事。
- **只追加**：项目里方案版本、检测记录、复判都是只追加、不修改的。记事本是同一个想法的最小版本，第 5 课的会话日志会在它上面长出来。
- **把错误当成值**：项目的 `Result<T>` / `Status`，和这一课的“把异常变成数据”。
- **UTF-8**：项目的 `pathFromUtf8` / `pathToUtf8`，和这一课的 `encoding="utf-8"`。两边防的是同一件事：程序在自己机器上好好的，到了一台中文 Windows 上就乱码。

## 12. 练习

改完之后都先跑一遍 `python -m unittest -v`。

1. **验证“名字不是盒子”。** 在 `>>>` 里写一个函数 `def clear(items): items = []`，再写一个 `def clear2(items): items.clear()`。分别对一个列表调用，看哪一个真的清空了它。用第 3 节的话解释原因。
2. **给记录加上时间。** 给 `Entry` 加一个成员 `time: str = ""`，在 `main` 里追加记录时填上当前时间（`from datetime import datetime`，`datetime.now().isoformat(timespec="seconds")`）。`show` 的时候显示出来。想一想：旧的 `journal.jsonl` 里没有 `time`，还读得出来吗？为什么？
3. **加一个 `count` 命令。** `python journal.py count` 打印笔记有几条、命令有几条。用字典来数。给它写一个测试。
4. **截断过长的输出。** 一条命令可能输出几万行。改 `run_command`：输出超过 2000 个字符时只保留开头 1000 和结尾 1000，中间换成 `…（省略了 N 个字符）…`。写测试。（第 5 课会讲为什么 harness 一定要做这件事。）
5. **（思考）** `Journal` 没有“删除一条记录”的操作。假如记错了一条，在“只追加”的前提下怎么更正？项目里的复判是怎么处理“改判定”这件事的（[ddd/17](../../../ddd/17-review.md)）？

## 13. 自测题

1. `b = a` 之后 `b.append(1)`，`a` 变不变？`y = x` 之后 `y += 1`（`x` 是整数），`x` 变不变？两者的区别在哪里？
2. `==` 和 `is` 的区别是什么？
3. 类型标注写错了，程序还能运行吗？那写它有什么用？
4. `def f(items=[])` 为什么是个坑？
5. 一个函数的类型错误，Python 什么时候才会发现？这对测试意味着什么？
6. `Parrot` 和 `Scripted` 没有共同的基类，`converse` 为什么两个都能接受？
7. `open(...)` 为什么一定要写 `encoding="utf-8"`？`with` 起什么作用？
8. `subprocess.run` 的参数为什么写成列表，而不是一整条字符串？
9. `if __name__ == "__main__":` 是做什么的？去掉它，测试会出什么事？

## 下一课

[第 2 课：大模型只是一个函数](../lesson02/README.md)。
