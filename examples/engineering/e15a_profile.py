import cProfile
import pstats
from pathlib import Path
from tempfile import TemporaryDirectory

from e15_quality import ingest


def profile_import(root: Path) -> None:
    profiler = cProfile.Profile()
    docs, errors = profiler.runcall(ingest, root)
    print("处理结果", len(docs), len(errors))
    stats = pstats.Stats(profiler).strip_dirs().sort_stats("cumulative")
    stats.print_stats(8)
    stats.print_stats("parser.py:")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for i in range(60):
            sample = "缺标题" if i % 10 == 0 else "# 指南\n内容"
            (folder / f"{i}.md").write_text(sample, encoding="utf-8")
        profile_import(folder)
