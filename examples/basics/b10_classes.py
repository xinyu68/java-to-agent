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

    def add_tag(self, value: str) -> None:
        tag = value.strip()
        if tag and tag not in self.tags:
            self.tags.append(tag)


if __name__ == "__main__":
    doc = Document.from_line("# 检索系统设计")
    other = Document("接口")
    doc.add_tag(" A ")
    doc.add_tag("A")
    doc.add_tag("  ")
    print(doc.preview(), doc.tagged, other.tagged)
    print(doc.tags, other.tags, doc.tags is other.tags)
