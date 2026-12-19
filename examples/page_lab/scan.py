from io import BytesIO

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from rapidocr_onnxruntime import RapidOCR


def sample_pdf() -> bytes:
    """生成一页仅含扫描图的合成 PDF。表格故意不画边框。"""
    sheet = Image.new("RGB", (800, 360), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=42)
    for y, (code, minutes) in enumerate([("CODE", "MINUTES"), ("7101", "15"), ("7102", "30")]):
        for x, text in [(80, code), (440, minutes)]:
            draw.text((x, 40 + y * 110), text, "black", font=font)
    stream = BytesIO()
    sheet.save(stream, format="PDF", quality=97)
    return stream.getvalue()


def read_scan():
    page = PdfReader(BytesIO(sample_pdf())).pages[0]
    if page.extract_text().strip() or len(page.images) != 1:
        raise ValueError("实验只处理整页单图扫描件")
    pixels = page.images[0].image
    result, _ = RapidOCR()(pixels)
    for corners, text, score in result or []:
        xs, ys = zip(*corners)
        yield (min(xs), min(ys), max(xs), max(ys)), text, float(score)
