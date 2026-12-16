def clean_title(raw: str) -> str:
    return raw.strip().removeprefix("# ").strip()
