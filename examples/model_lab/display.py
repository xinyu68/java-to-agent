"""标准库构造三行七段数字教学样本。识别器只读本模块生成的固定尺寸灰度 PNG。"""
from struct import pack
from zlib import compress, crc32, decompress

WIDTH, HEIGHT = 360, 336
# 上、右上、右下、下、左下、左上、中。每段依次给出左上角和宽高。
BARS = ((10, 0, 36, 8), (48, 8, 8, 32), (48, 48, 8, 32), (10, 80, 36, 8),
        (0, 48, 8, 32), (0, 8, 8, 32), (10, 40, 36, 8))
MASKS = ("1111110", "0110000", "1101101", "1111001", "0110011",
         "1011011", "1011111", "1110000", "1111111", "1111011")
POSITIONS = ((80, 152, 224), (152,), (44, 116, 188, 260))
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(kind, data):
    return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))


def sample(faded=False):
    rows = [bytearray(b"\xff" * WIDTH) for _ in range(HEIGHT)]
    for line, digits in enumerate(("072", "3", "1800")):
        for left, digit in zip(POSITIONS[line], digits, strict=True):
            for i, (x, y, w, h) in enumerate(BARS):
                if MASKS[int(digit)][i] == "0" or (faded and digit == "8" and i == 1):
                    continue
                top = 12 + line * 112 + y
                for row in rows[top:top + h]:
                    row[left + x:left + x + w] = b"\0" * w
    header = pack(">IIBBBBB", WIDTH, HEIGHT, 8, 0, 0, 0, 0)
    pixels = b"".join(b"\0" + row for row in rows)
    return SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", compress(pixels)) + chunk(b"IEND", b"")


def read_sample(png):
    """仅用于内置合成样本，不能接入上传文件或任意网络图片。"""
    if png not in (sample(), sample(faded=True)):
        raise ValueError("仅支持两张内置样本")
    # 固定 PNG 结构。8 字节签名、25 字节 IHDR、8 字节 IDAT 头，最后为校验和与 IEND。
    pixels = decompress(png[41:-16])
    fields = []
    for line, starts in enumerate(POSITIONS):
        digits = ""
        for left in starts:
            bits = ""
            for x, y, w, h in BARS:
                row = 12 + line * 112 + y + h // 2
                col = left + x + w // 2
                bits += "1" if pixels[row * (WIDTH + 1) + 1 + col] < 128 else "0"
            digits += str(MASKS.index(bits))
        fields.append(digits)
    return dict(ticket=fields[0], count=int(fields[1]), cents=int(fields[2]))
