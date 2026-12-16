def title_of(raw: str) -> str:
    title = raw.strip()
    return title if title else "未命名"


print(title_of("  部署手册  "))
print(title_of("   "))
