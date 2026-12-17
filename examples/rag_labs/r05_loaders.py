from html.parser import HTMLParser
from io import BytesIO

from docx import Document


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
