from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.testclient import TestClient

app = FastAPI()
LIMIT = 1024


@app.post("/upload")
async def upload(file: UploadFile):
    if not (file.filename or "").lower().endswith((".md", ".txt")):
        raise HTTPException(415, "请上传文本文件")
    data = await file.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise HTTPException(413, "文件超过 1024 字节")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "需要 UTF-8") from exc
    return {"bytes": len(data), "chars": len(text)}


@app.get("/sample")
def sample():
    return Response("# 接口", media_type="text/markdown",
                    headers={"Content-Disposition": 'attachment; filename="sample.md"'})


with TestClient(app) as client:
    data = client.get("/sample").content
    result = client.post("/upload", files={"file": ("note.md", data)})
    print(result.json())
    assert result.json() == {"bytes": 8, "chars": 4}
