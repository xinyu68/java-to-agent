from pathlib import Path

from importer.parser import parse


def main() -> None:
    path = Path(__file__).resolve().parents[1] / "basics" / "data" / "guide.md"
    title, body = parse(path.read_text(encoding="utf-8"))
    print(path.name, title, len(body))


if __name__ == "__main__":
    main()
