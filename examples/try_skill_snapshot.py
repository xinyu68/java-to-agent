"""一份课堂技能的发布、换版与停用。所有变更都在临时副本上进行。"""
import hashlib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from multi_labs.u08_loader import ACTIONS, KEYWORDS, handle, read_skill


@dataclass(frozen=True)
class Release:
    version: int
    digest: str


# region pin
def stamp(note):
    return hashlib.sha256(note.encode("utf8")).hexdigest()


def load(file, active, pinned, *, can_read):
    if not can_read or active is None:
        return "denied"
    if active != pinned:
        return "changed"
    text = file.read_text("utf8")
    if stamp(text) != active.digest:
        return "mismatch"
    return text
# endregion pin


# region switch
def payment_request(file, active, pinned, catalog, calls, *, can_read=True):
    def activate(name):
        if name != "payment-check":
            return "denied"
        return load(file, active, pinned, can_read=can_read)

    def query():
        calls.append("payment-check")
        return ACTIONS["payment-check"]()

    return handle("扣款", catalog, activate=activate, actions={"payment-check": query})
# endregion switch


def demo():
    catalog = {name: read_skill(name) for name in KEYWORDS}
    body = read_skill("payment-check", body=True)
    v1 = Release(1, stamp(body))
    updated = body + " 状态未知时停止。"
    v2 = Release(2, stamp(updated))
    with TemporaryDirectory() as folder:
        file = Path(folder) / "payment.md"
        file.write_text(body, "utf8")
        print(load(file, v1, v1, can_read=True))
        file.write_text(updated, "utf8")
        print(load(file, v1, v1, can_read=True))
        print(load(file, v2, v1, can_read=True))
        print(load(file, v2, v2, can_read=True))
        print(load(file, None, v2, can_read=True))
        calls = []
        for pinned in (v1, v2):
            result = payment_request(file, v2, pinned, catalog, calls)
            print("绑定", pinned.version, result, "累计查询", len(calls))


if __name__ == "__main__":
    demo()
