from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

app = FastAPI()
audit_ids = []


def audit(doc_id: int):
    audit_ids.append(doc_id)


@app.post("/documents/{doc_id}/audit", status_code=202)
def submit(doc_id: int, tasks: BackgroundTasks):
    tasks.add_task(audit, doc_id)
    return {"id": doc_id, "state": "accepted"}


with TestClient(app) as client:
    response = client.post("/documents/7/audit")
    print(response.status_code, response.json(), audit_ids)
    assert response.status_code == 202
    assert audit_ids == [7]
