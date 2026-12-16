print("加载", __name__)


def display_name(filename: str) -> str:
    return filename.removesuffix(".md")


def main() -> None:
    print(display_name("guide.md"))


if __name__ == "__main__":
    main()
