def parse_rule(text):
    first, _, body = text.partition("\n")
    if not first.startswith("# "):
        return None
    title = first[2:].strip()
    body = body.strip()
    if not title or not body:
        return None
    return title, body


if __name__ == "__main__":
    print(parse_rule("# R03\n 正文 "))
    print(parse_rule("R03\n 正文 "))
    print(parse_rule("#   \r\n正文"))
    print(parse_rule("# R03\n   "))
