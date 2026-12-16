from dataclasses import dataclass, field


@dataclass
class Document:
    title: str
    tags: list[str] = field(default_factory=list)

    @classmethod
    def from_line(cls, line: str) -> "Document":
        return cls(line.removeprefix("# ").strip())

    @property
    def tagged(self) -> bool:
        return bool(self.tags)

    def preview(self, size: int = 4) -> str:
        return self.title[:size]


doc = Document.from_line("# 检索系统设计")
other = Document("接口")
doc.tags.append("AI")
print(doc.preview(), doc.tagged, other.tagged)
