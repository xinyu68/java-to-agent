from datetime import date

import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from rag.bench import report
from rag.cases import CUT, DAY, DOCS
from rag.core import Chunk, bm25, fuse, ordered, retrieve, split, terms, visible
from rag.service import build
from try_rag import Cited, check
from verify_chain import lookup

ALICE = {"Authorization": "Bearer demo-a"}
BOB = {"Authorization": "Bearer demo-b"}
Q = {"question": "接口如何分页"}


def test_lexical():
    assert terms("订单 E10086 和 R02-v1") == ["订单", "e10086", "和", "r02-v1"]
    assert bm25("  ", []) == {}
    assert list(bm25("E10086", DOCS)) == ["A6"]
    assert ordered(fuse(["a", "b"], ["b", "c"]), 1) == ["b"]
    assert fuse(["a", "a"]) == fuse(["a"])


def test_overlap():
    assert list(split("ABCDEFG", 4, 1)) == [(0, "ABCD"), (3, "DEFG")]
    with pytest.raises(ValueError):
        list(split("abc", 5, 5))


def test_visibility():
    assert {c.key for c in visible(DOCS, "bob", DAY)} == {"B1"}
    keys = {c.key for c in visible(DOCS, "alice", CUT)}
    assert "B1" not in keys and "V2" in keys and "A1" not in keys


def test_benchmark_gold():
    result = report()
    assert result["metrics"]["bm25"] == {"top1": 5, "hit3": 5, "all3": 5, "n": 7}
    assert not result["rows"][-1]["gold"]
    assert not result["rows"][5]["trace"]["bm25"]
    assert lookup("E10086") == ["A6"]


class Toy:
    def encode(self, texts, query=False):
        return np.array([[1, 0] if "分页" in t else [0, 1] for t in texts], dtype="float32")

    def rank(self, query, texts):
        return [int("分页" in t) for t in texts]


def test_order():
    records = [Chunk("1", "接口", "导出"), Chunk("2", "列表", "分页")]
    result = retrieve("分页", records, Toy())
    assert list(result["rerank"]) == ["2", "1"]
    assert list(result["vector"].values()) == [1.0, 0.0]


@pytest.fixture
def api(tmp_path):
    with TestClient(build(tmp_path / "rag.db"), headers=ALICE) as client:
        client.post("/documents", json={"title": "查询", "body": "支持分页。"})
        yield client


def test_reindex_and_delete(api):
    assert not api.post("/search/keyword", json=Q).json()
    for _ in range(2):
        assert api.post("/documents/1/index", json={}).json()["count"] == 1
    assert len(api.get("/documents/1/chunks").json()) == 1
    assert api.post("/rag/ask", json=Q).json()["sources"][0]["key"] == "1@0"
    assert api.delete("/documents/1").status_code == 204
    assert api.post("/rag/ask", json=Q).json()["sources"] == []
    with api.app.state.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT count(*) FROM rag_parts").scalar() == 0


def test_no_cross_tenant(api):
    api.post("/documents/1/index", json={})
    assert api.post("/documents/1/index", json={}, headers=BOB).status_code == 404
    assert api.get("/documents/1/chunks", headers=BOB).status_code == 404
    assert api.post("/rag/ask", json=Q, headers=BOB).json()["sources"] == []
    assert api.post("/rag/ask", json={**Q, "owner": "alice"}).status_code == 422
    assert api.post("/search/keyword", json=Q, headers=BOB).json() == []


def test_effective_window(api):
    old = {"since": "2020-01-01", "until": "2021-01-01"}
    assert api.post("/documents/1/index", json=old).is_success
    assert not api.post("/search/keyword", json=Q).json()
    assert api.post("/documents/1/index", json={"until": str(date.today())}).status_code == 422


def test_stream_and_mode(api):
    assert api.post("/search/hybrid", json=Q).status_code == 503
    api.post("/documents/1/index", json={})
    r = api.post("/rag/stream", json=Q)
    assert r.text.index("event: sources") < r.text.index("event: chunk") < r.text.index("event: done")
    assert "bm25" in api.post("/evaluation/run").json()


def test_vector_mode(tmp_path):
    with TestClient(build(tmp_path / "toy.db", Toy()), headers=ALICE) as client:
        r = client.post("/documents/upload", files={"file": ("a.md", "支持分页。".encode())})
        assert r.status_code == 201
        assert client.post("/documents/1/index", json={}).json()["vector"]
        for route in ("vector", "hybrid", "rerank"):
            assert client.post("/search/" + route, json=Q).json()[0]["key"] == "1@0"
            assert client.post("/search/" + route, json=Q, headers=BOB).json() == []


def test_citation():
    sources = [{"key": "1@0", "quote": "接口查询支持分页。"}]
    assert check(Cited(key=None, quote=None, answer="100条"), sources)["mode"] == "empty"
    assert check(Cited(key="1@0", quote="支持分页", answer="是"), sources)["mode"] == "model"
    for key, quote in [("9@0", "支持分页"), ("1@0", "100条"), ("1@0", "")]:
        with pytest.raises(HTTPException):
            check(Cited(key=key, quote=quote, answer="是"), sources)
