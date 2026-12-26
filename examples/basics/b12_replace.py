# region save
import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory


def save_index(target: Path, record: dict) -> None:
    pending = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            suffix=".tmp",
            delete=False,
        ) as stream:
            pending = Path(stream.name)
            json.dump(record, stream, ensure_ascii=False, indent=2)
        pending.replace(target)
        pending = None
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


# endregion save


# region replay
if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        path = Path(folder) / "index.json"
        save_index(path, {"title": "A"})
        try:
            save_index(path, {"title": "B", "tags": {"DB"}})
        except TypeError:
            print("标签无法写入 JSON")
        print(json.loads(path.read_text(encoding="utf-8")))
        print(list(path.parent.glob("*.tmp")))
        save_index(path, {"title": "B", "tags": ["DB"]})
        print(json.loads(path.read_text(encoding="utf-8")))
# endregion replay
