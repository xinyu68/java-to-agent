"""只用技能元数据完成发现，不读取技能正文。"""
import re


def describe(folder: str, metadata: dict) -> tuple[str, str]:
    name = metadata.get("name")
    description = metadata.get("description")
    if not isinstance(name, str) or not 1 <= len(name) <= 64:
        raise ValueError("invalid_name")
    if name != folder or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError("invalid_name")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        raise ValueError("invalid_description")
    return name, description.strip()


if __name__ == "__main__":
    samples = [
        ("payment-check", "核对支付状态，扣款记录与用户描述不符时使用。"),
        ("payment--check", "核对支付状态。"),
        ("other", "核对支付状态。"),
        ("payment-check", " "),
    ]
    for name, text in samples:
        try:
            print(describe("payment-check", {"name": name, "description": text}))
        except ValueError as error:
            print(error)
