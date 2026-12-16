from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient


class MissingDocument(Exception):
    pass


def find(doc_id: int):
    if doc_id != 7:
        raise MissingDocument(doc_id)
    return {"title": "指南"}


app = FastAPI()


@app.exception_handler(MissingDocument)
async def missing(request: Request, exc: MissingDocument):
    return JSONResponse(status_code=404, content={"code": "DOC_MISSING", "id": exc.args[0]})


@app.get("/documents/{doc_id}")
def get_document(doc_id: int):
    return find(doc_id)


with TestClient(app) as client:
    assert client.get("/documents/7").status_code == 200
    response = client.get("/documents/8")
    print(response.status_code, response.json())
    assert response.status_code == 404
