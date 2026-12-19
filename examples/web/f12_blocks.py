"""用很小的块故意切开 UTF-8 字符。"""

import codecs
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.testclient import TestClient


def build(folder):
    app = FastAPI()

    # region read
    @app.post("/inspect")
    async def inspect_file(file: UploadFile):
        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        total = chars = 0
        path = folder / f"{uuid4().hex}.part"
        try:
            with path.open("xb") as target:
                while block := await file.read(4):
                    total += len(block)
                    if total > 12:
                        raise HTTPException(413, "超过 12 字节")
                    chars += len(decoder.decode(block, final=False))
                    target.write(block)
                chars += len(decoder.decode(b"", final=True))
            return {"bytes": total, "chars": chars}
        except UnicodeDecodeError as exc:
            raise HTTPException(422, "编码不完整") from exc
        finally:
            path.unlink(missing_ok=True)
            await file.close()

    # endregion read
    return app


def verify():
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with TestClient(build(folder)) as client:
            for data, status in [("接口规范".encode(), 200), (b"a" * 13, 413), (b"abc\xe6", 422)]:
                result = client.post("/inspect", files={"file": ("note.md", data)})
                assert result.status_code == status and not list(folder.iterdir())
                print(result.status_code, result.json())
                if status == 200:
                    assert result.json() == {"bytes": 12, "chars": 4}


if __name__ == "__main__":
    verify()
