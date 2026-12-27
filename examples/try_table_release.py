"""两页合成表的识别结果。用可手算的特征构造索引，比较单项改动。"""
from dataclasses import dataclass
from math import sumprod

from rag.core import Chunk, bm25, fuse, ordered, terms
from try_index_revision import align

# region pages
HEADER = ("编号", "金额（分）", "等待分钟", "脚注")
PAGES = (
    ("表3", HEADER, [("7101", "1990", "15", "")], {}),
    ("表3续", HEADER, [("7102", "1999", "30", "a")], {"a": "预售按约定发货日核对"}),
)
QUESTION = "7102 预售要等几分钟"
# endregion pages


# region parse
def parse(pages):
    records = []
    seen = set()
    for page, (title, header, rows, notes) in enumerate(pages, 1):
        if header != HEADER or title != ("表3" if page == 1 else "表3续"):
            raise ValueError("表格边界不明")
        for n, (code, cents, minutes, marker) in enumerate(rows, 1):
            if code in seen or (marker and not notes.get(marker)):
                raise ValueError("编号重复或脚注缺失")
            seen.add(code)
            ref = f"p{page}-t3-r{n}-v1"
            body = f"普通等待 {minutes} 分钟，金额 {cents} 分。{notes.get(marker, '')}"
            records.append(Chunk(ref, code, body))
    return records
# endregion parse


@dataclass(frozen=True)
class Encoder:
    version: str
    features: tuple[str, ...]

    def vector(self, text):
        return [float(term in text) for term in self.features]


OLD = Encoder("e1", ("分钟", "预售"))
NEW = Encoder("e2", ("分钟", "预售", "7102"))


# region index
def publish(records, encoder):
    keys = [r.key for r in records]
    batch = [(i, encoder.vector(r.text)) for i, r in enumerate(records)]
    vectors = align(keys, batch, len(encoder.features))
    return encoder, vectors


def search(question, encoder, index):
    installed, vectors = index
    if installed != encoder:
        raise ValueError("编码器与索引不配套")
    raw = encoder.vector(question)
    q = align(["q"], [(0, raw)], len(encoder.features))["q"]
    return ordered({key: sumprod(q, v) for key, v in vectors.items()}, len(vectors))
# endregion index


# region rank
def compare():
    records = parse(PAGES)
    records.append(Chunk("p3-summary-v1", "预售要等几分钟", "普通等待 15 分钟"))
    lexical = ordered(bm25(QUESTION, records), 3)
    dense = search(QUESTION, OLD, publish(records, OLD))
    mixed = ordered(fuse(lexical, dense), 3)
    ids = {word for word in terms(QUESTION) if word.isdigit()}
    codes = {r.key: r.title for r in records}
    reranked = sorted(mixed, key=lambda key: codes[key] not in ids)
    return lexical, dense, mixed, reranked
# endregion rank


def demo():
    records = parse(PAGES)
    for label, ranking in zip(["BM25", "向量", "融合", "编号优先"], compare(), strict=True):
        print(label, *ranking)
    old, new = publish(records, OLD), publish(records, NEW)
    for encoder, index in [(OLD, old), (NEW, old), (NEW, new), (OLD, old)]:
        try:
            print(encoder.version, search(QUESTION, encoder, index)[0])
        except ValueError as exc:
            print(exc)


if __name__ == "__main__":
    demo()
