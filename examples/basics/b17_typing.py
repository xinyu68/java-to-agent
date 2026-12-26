from collections.abc import Callable, Iterable
from typing import NotRequired, TypedDict


class Document(TypedDict):
    id: int
    title: str
    source: NotRequired[str]


def first_match(
    docs: Iterable[Document],
    accepts: Callable[[Document], bool],
) -> Document | None:
    matches = (doc for doc in docs if accepts(doc))
    return next(matches, None)


rows: list[Document] = [{"id": 7, "title": "排错"}]
item = first_match(rows, lambda doc: doc["id"] == 7)
if item is not None:
    print(item["title"], item.get("source", "手工录入"))
