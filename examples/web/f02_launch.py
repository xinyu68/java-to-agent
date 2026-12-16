import uvicorn
from fastapi import FastAPI

app = FastAPI(title="文档柜实验室")


@app.get("/documents/{doc_id}")
def read_document(doc_id: int):
    return {"id": doc_id, "title": "接口规范"}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
