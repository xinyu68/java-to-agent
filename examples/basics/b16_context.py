from contextlib import contextmanager
from io import StringIO


@contextmanager
def open_notes(text):
    stream = StringIO(text)
    try:
        yield stream
    finally:
        stream.close()
        print("资源已关闭")


try:
    with open_notes("第一行\n第二行") as notes:
        print(notes.readline().strip())
        raise ValueError("模拟解析失败")
except ValueError as exc:
    print(exc, notes.closed)
