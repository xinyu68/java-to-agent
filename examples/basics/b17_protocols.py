"""用两个离线客户端演示结构化类型与类型参数。"""

# region client
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@runtime_checkable
class ModelClient(Protocol):
    def complete(self, prompt: str, *, limit: int) -> str: ...


class PreviewClient:
    def complete(self, prompt: str, *, limit: int) -> str:
        return prompt.strip()[:limit]


class FakeClient:
    def __init__(self, answer: str):
        self.answer = answer
        self.calls: list[tuple[str, int]] = []

    def complete(self, prompt: str, *, limit: int) -> str:
        self.calls.append((prompt, limit))
        return self.answer


def summarize(client: ModelClient, title: str) -> str:
    title = title.strip()
    if not title:
        raise ValueError("缺少标题")
    answer = client.complete(f"概括：{title}", limit=12)
    if not answer.strip():
        raise ValueError("空回复")
    return answer.strip()


# endregion client


# region generic
@dataclass
class Batch[T]:
    items: list[T]

    def first(self) -> T | None:
        return self.items[0] if self.items else None


def singleton[T](value: T) -> Batch[T]:
    return Batch([value])


# endregion generic


# region wrong
class WrongClient:
    def complete(self) -> int:
        return 42


# endregion wrong


if __name__ == "__main__":
    fake = FakeClient(" 事务摘要 ")
    print(summarize(PreviewClient(), " 提交事务 "))
    print(summarize(fake, " 提交事务 "))
    print(fake.calls)
    print(singleton("草稿").first(), singleton(12).first(), Batch[str]([]).first())
    wrong = WrongClient()
    print(isinstance(wrong, ModelClient))
    try:
        wrong.complete("测试", limit=12)  # type: ignore[call-arg]  # 故意传错参数
    except TypeError:
        print("调用签名不匹配")
