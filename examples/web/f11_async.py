import asyncio
from time import sleep

from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


def legacy_title():
    sleep(0.02)
    return "接口规范"


async def get_tags():
    await asyncio.sleep(0.02)
    return ["HTTP"]


@app.get("/summary")
async def summary():
    title, tags = await asyncio.gather(asyncio.to_thread(legacy_title), get_tags())
    return {"title": title, "tags": tags}


with TestClient(app) as client:
    result = client.get("/summary")
    print(result.json())
    assert result.json()["tags"] == ["HTTP"]
