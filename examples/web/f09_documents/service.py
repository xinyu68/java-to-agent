from .repository import Document, MemoryStore


class MissingDocument(Exception):
    pass


class EmptyTitle(ValueError):
    pass


def create(store: MemoryStore, reader: str, title: str) -> Document:
    title = title.strip()
    if not title:
        raise EmptyTitle("标题不能为空")
    return store.insert(reader, title)


def find(store: MemoryStore, reader: str, number: int) -> Document:
    doc = store.get(reader, number)
    if doc is None:
        raise MissingDocument(number)
    return doc
