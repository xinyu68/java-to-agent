"""PyCharm 右键运行。默认回放识别框，可选本机 OCR。"""

from io import BytesIO
from os import getenv

from docx import Document
from docx.table import Table

from page_lab.table import REPLAY, Cell, restore


def make_docx():
    doc = Document()
    doc.add_heading("扣款后等待时间", level=1)
    table = doc.add_table(rows=4, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "仅限普通订单"
    for i, (code, minutes) in enumerate([("编号", "分钟"), ("7101", "15"), ("7102", "30")], 1):
        table.cell(i, 0).text = code
        table.cell(i, 1).text = minutes
    doc.add_paragraph("预售按发货日核对。")
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


# region parse
def parse_docx(data: bytes):
    title, table, note = Document(BytesIO(data)).iter_inner_content()
    if not isinstance(table, Table):
        raise ValueError("版式改变，请复核")
    scope = table.cell(0, 0).text
    keys = [c.text for c in table.rows[1].cells]
    if keys != ["编号", "分钟"]:
        raise ValueError("表头改变，请复核")
    rules = {}
    for i, row in enumerate(table.rows[2:], 3):
        code, minutes = [c.text for c in row.cells]
        if code in rules:
            raise ValueError("重复规则")
        rules[code] = (minutes, i)
    return title.text, scope, rules, note.text
# endregion parse


def check(data: bytes, raw):
    title, scope, rules, note = parse_docx(data)
    values = restore([Cell(*item) for item in raw])
    if values.keys() != rules.keys():
        raise ValueError("规则集合不一致，请核对两份原件")
    for code, cell in values.items():
        if rules[code][0] != cell.text:
            raise ValueError(f"{code} 两份原件的分钟数不一致，请核对 {cell.bbox}")
    return [
        f"{title} / {scope} / {code} = {cell.text} 分钟 / {note} "
        f"[表1行{rules[code][1]} · 扫描页1 {cell.bbox}]"
        for code, cell in values.items()
    ]


if __name__ == "__main__":
    if getenv("LAB_OCR") == "live":
        from page_lab.scan import read_scan

        print("本机识别")
        raw = read_scan()
    else:
        print("识别框回放")
        raw = REPLAY
    for item in check(make_docx(), raw):
        print(item)
