import json
from pathlib import Path
from tempfile import TemporaryDirectory

source = Path(__file__).resolve().parent / "data" / "guide.md"
text = source.read_text(encoding="utf-8")
heading, _, body = text.partition("\n")
record = {"title": heading.removeprefix("# ").strip(),
          "body": body.strip(), "source": source.name}

with TemporaryDirectory() as directory:
    output = Path(directory) / "index.json"
    with output.open("w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved == record
    print(saved)
