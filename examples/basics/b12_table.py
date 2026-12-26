import csv
from pathlib import Path
from tempfile import TemporaryDirectory

data = 'id,title\n007,"用户,指南"\n008,"上篇\n下篇"\n'

with TemporaryDirectory() as folder:
    path = Path(folder) / "docs.csv"
    path.write_text(data, encoding="utf-8-sig", newline="")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        print(reader.fieldnames)
        for row in reader:
            print(reader.line_num, row["id"], repr(row["title"]))
