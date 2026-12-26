# region clients
from typing import Protocol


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

    prompt = f"概括：{title}"
    answer = client.complete(prompt, limit=12)
    answer = answer.strip()
    if not answer:
        raise ValueError("空回复")
    return answer


preview = PreviewClient()
fake = FakeClient(" 事务摘要 ")
print(summarize(preview, " 提交事务 "))
print(summarize(fake, " 提交事务 "))
print(fake.calls)

blank = FakeClient("   ")
for sample in ["  ", "索引"]:
    try:
        summarize(blank, sample)
    except ValueError as error:
        print(error, len(blank.calls))

assert blank.calls == [("概括：索引", 12)]
# endregion clients
