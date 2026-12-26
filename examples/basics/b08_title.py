def title_of(raw):
    title = raw.strip()
    if not title:
        return "未命名"
    return title


print(title_of("  部署手册  "))
print(title_of("   "))
