"""第 2 课：一段对话，以及“模型不记事”的演示。

    python chat.py            运行三个演示
    python chat.py talk       自己和模型聊（输入空行结束）

talk 默认用玩具模型。设置了环境变量（见 openai_protocol.py）就用真的模型。
"""

import sys

from model import Message, Model, ScriptedModel, ToyModel, count_chars
from openai_protocol import model_from_environment


class Conversation:
    """一段对话。“记性”在这里，不在模型里。

    remember=False 时每次只把最新的一句交给模型。那是故意做错的，用来对比。
    """

    def __init__(self, model: Model, system: str = "", remember: bool = True) -> None:
        self.model = model
        self.remember = remember
        self.messages: list[Message] = []
        if system:
            # 系统提示词：放在最前面的一条消息。用户看不到它，是 harness 加的
            self.messages.append(Message("system", system))
        self.sent_chars: list[int] = []  # 每一次交给模型多少个字符

    def ask(self, text: str) -> str:
        self.messages.append(Message("user", text))

        to_send = self.messages if self.remember else self.messages[-1:]
        self.sent_chars.append(count_chars(to_send))
        reply = self.model.reply(to_send)

        # 模型的回答也要记下来：下一次它得看到自己说过什么
        self.messages.append(Message("assistant", reply.text))
        return reply.text


def demo_memory() -> None:
    questions = ["我叫小林", "今天天气不错", "我叫什么？"]
    for title, remember in [("每次把全部对话交给模型", True), ("每次只把最新的一句交给模型", False)]:
        print(f"== {title} ==")
        conversation = Conversation(ToyModel(), remember=remember)
        for question in questions:
            print(f"你：{question}")
            print(f"模型：{conversation.ask(question)}")
        print()


def demo_system_prompt() -> None:
    print("== 加一条系统提示词 ==")
    conversation = Conversation(ToyModel(), system="每句话的结尾加上“喵”。")
    for question in ["我叫小林", "我叫什么？"]:
        print(f"你：{question}")
        print(f"模型：{conversation.ask(question)}")
    print()


def demo_growth() -> None:
    print("== 对话越长，每次交给模型的越多 ==")
    rounds = 8
    question = "问" * 50  # 每个问题 50 个字符
    answer = "答" * 200  # 每个回答 200 个字符
    conversation = Conversation(ScriptedModel([answer] * rounds))
    for _ in range(rounds):
        conversation.ask(question)

    total = 0
    for index, sent in enumerate(conversation.sent_chars, start=1):
        total += sent
        print(f"第 {index} 次：交给模型 {sent:>5} 个字符，累计 {total:>5}")
    new_text = rounds * (len(question) + len(answer))
    print(f"对话里真正新写的内容只有 {new_text} 个字符；模型一共读了 {total} 个字符，是它的 {total / new_text:.1f} 倍")
    print()


def talk(model: Model, read=input, write=print) -> None:
    """自己和模型聊。read 和 write 做成参数，是为了测试时能换掉键盘和屏幕。"""
    conversation = Conversation(model)
    while True:
        text = read("你：").strip()
        if not text:
            return
        write(f"模型：{conversation.ask(text)}")


def main(argv: list[str]) -> int:
    if argv == ["talk"]:
        model = model_from_environment()
        if model is None:
            print("（没有设置环境变量，用玩具模型。它只会聊名字。输入空行结束）")
            model = ToyModel()
        else:
            print(f"（用真的模型：{model.settings.model}。输入空行结束）")
        talk(model)
        return 0
    if argv:
        print("用法：python chat.py [talk]")
        return 2
    demo_memory()
    demo_system_prompt()
    demo_growth()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
