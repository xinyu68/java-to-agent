"""验证进入失败、使用失败、正常退出。"""

from io import StringIO


class HeaderStream:
    def __init__(self, text):
        self.text = text

    def __enter__(self):
        self.buffer = StringIO(self.text)
        try:
            if self.buffer.readline().strip() != "id":
                raise ValueError("表头错误")
            return self.buffer
        except BaseException:
            self.buffer.close()
            raise

    def __exit__(self, exc_type, exc, tb):
        self.buffer.close()
        print("退出", exc_type.__name__ if exc_type else "正常")
        return False


if __name__ == "__main__":
    for data in ["id\n7", "id\nx", "bad\n7"]:
        manager = HeaderStream(data)
        try:
            with manager as stream:
                print(int(stream.readline()))
        except ValueError:
            print("外层收到错误")
        print("已关闭", manager.buffer.closed)
