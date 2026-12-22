from dataclasses import dataclass
from itertools import count


@dataclass(frozen=True)
class Document:
    id: int
    title: str
    owner: str


class MemoryStore:
    def __init__(self):
        self.numbers = count(1)
        self.rows = {}

    def insert(self, owner: str, title: str) -> Document:
        doc = Document(next(self.numbers), title, owner)
        self.rows[(owner, doc.id)] = doc
        return doc

    def get(self, owner: str, number: int) -> Document | None:
        return self.rows.get((owner, number))
