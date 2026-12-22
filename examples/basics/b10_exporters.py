"""观察抽象基类、协作式继承与方法解析顺序。"""

from abc import ABC, abstractmethod


class Exporter(ABC):
    def __init__(self, title: str):
        self.title = title

    @staticmethod
    def clean(raw: str) -> str:
        return raw.strip()

    @classmethod
    def from_line(cls, raw: str):
        return cls(cls.clean(raw))

    @property
    def empty(self) -> bool:
        return not self.title

    @abstractmethod
    def render(self) -> str: ...

    def __str__(self) -> str:
        return self.render()


class Markdown(Exporter):
    def render(self) -> str:
        return "# " + self.title


class DraftMixin:
    prefix = "[草稿] "

    def render(self) -> str:
        return self.prefix + super().render()


class Draft(DraftMixin, Markdown):
    pass


if __name__ == "__main__":
    draft = Draft.from_line(" 索引 ")
    print(type(draft).__name__, draft.empty)
    print(draft)
    print([cls.__name__ for cls in Draft.__mro__])
