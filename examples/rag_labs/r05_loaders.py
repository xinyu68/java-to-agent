# region basic
from html.parser import HTMLParser
from io import BytesIO

from docx import Document
from docx.table import Table


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.inside = True

    def handle_endtag(self, tag):
        if tag == "p":
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.parts.append(data)


if __name__ == "__main__":
    body = "审核通过后三个工作日内退回。"
    print(("# 退款\n" + body).splitlines()[1])
    p = Paragraphs()
    p.feed(f"<nav>首页</nav><p>{body}</p>")
    print("".join(p.parts))
    buf = BytesIO()
    doc = Document()
    doc.add_table(1, 1).cell(0, 0).text = body
    doc.save(buf)
    print(Document(buf).tables[0].cell(0, 0).text)
# endregion basic


# region order
def positions(doc):
    paragraph = table = 0
    for part in doc.iter_inner_content():
        if isinstance(part, Table):
            table += 1
            for row, cells in enumerate(part.rows, 1):
                for col, cell in enumerate(cells.cells, 1):
                    yield f"表{table}行{row}列{col}", cell.text
        else:
            paragraph += 1
            yield f"段{paragraph}", part.text


def sample():
    document = Document()
    document.add_heading("到账时限（分钟）", level=1)
    table = document.add_table(2, 1)
    table.cell(0, 0).text = "15"
    table.cell(1, 0).text = "30"
    document.add_paragraph("预售除外")
    stream = BytesIO()
    document.save(stream)
    return list(positions(Document(stream)))


if __name__ == "__main__":
    print(sample())
# endregion order


def route(text, has_image, expected):
    text = (text or "").strip()
    if text and all(word in text for word in expected):
        return "抽查行列"
    return "检查图像区域" if has_image else "人工确认空白或异常"
