# region create
class Note:
    pass


first = Note()
second = Note()
first.title = "接口"
second.title = "部署"
print(first.title)
print(second.title)
print(first is second)
# endregion create


# region init
class Note:
    def __init__(self, title):
        self.title = title.strip()


raw = "  接口  "
first = Note(raw)
second = Note("部署")
print(repr(raw))
print(repr(first.title))
print(second.title)
# endregion init


# region preview
class Note:
    def __init__(self, title):
        self.title = title.strip()

    def preview(self, size=2):
        return self.title[:size]


note = Note("  检索系统设计  ")
print(note.preview())
print(note.preview(4))
print(Note.preview(note, 4))
print(note.title)
# endregion preview


# region shared
class Document:
    tags = []


first = Document()
second = Document()
first.tags.append("A")
print(first is second)
print(first.tags is second.tags)
print(second.tags)
# endregion shared


# region tags
class Document:
    def __init__(self, title):
        self.title = title
        self.tags = []

    def add_tag(self, value):
        tag = value.strip()
        if tag and tag not in self.tags:
            self.tags.append(tag)


first = Document("接口")
second = Document("部署")
first.add_tag(" A ")
first.add_tag("A")
first.add_tag("  ")
print(first.tags)
print(second.tags)
print(first.tags is second.tags)
# endregion tags


# region property
class Document:
    def __init__(self):
        self.tags = []

    @property
    def tagged(self):
        return bool(self.tags)


doc = Document()
print(doc.tagged)
doc.tags.append("A")
print(doc.tagged)
# endregion property


# region factory
class Note:
    def __init__(self, title):
        self.title = title

    @classmethod
    def from_line(cls, line):
        text = line.removeprefix("# ")
        return cls(text.strip())


note = Note.from_line("# 接口")
print(note.title)
# endregion factory


# region inherit
class Markdown:
    def __init__(self, title):
        self.title = title

    def render(self):
        return "# " + self.title


class Draft(Markdown):
    def render(self):
        return "[草稿] " + super().render()


print(Markdown("索引").render())
print(Draft("索引").render())
# endregion inherit


# region order
class Markdown:
    def __init__(self, title):
        self.title = title

    def render(self):
        return "# " + self.title


class DraftMixin:
    prefix = "[草稿] "

    def render(self):
        return self.prefix + super().render()


class Draft(DraftMixin, Markdown):
    prefix = "[待审] "


class Reversed(Markdown, DraftMixin):
    pass


print(Draft("索引").render())
print(Markdown("索引").render())
print(Reversed("索引").render())
for base in Draft.__mro__:
    print(base.__name__)
# endregion order
