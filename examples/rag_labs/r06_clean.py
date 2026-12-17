import unicodedata

raw = "帮助中心\r\nＲ０４   审核通过\n\n帮助中心\nR04 审核通过\n备注：帮助中心"
positions = {}
for line_no, line in enumerate(raw.splitlines(), start=1):
    normalized = unicodedata.normalize("NFKC", line)
    text = " ".join(normalized.split())
    if not text or text == "帮助中心":
        continue
    positions.setdefault(text, []).append(line_no)

for text, rows in positions.items():
    print(rows, text)
