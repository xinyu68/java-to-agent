import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from rag.core import visible
from rag.service import build
from rag_eval import CASES, DAY, DOCS, evaluate, summarize
from rag_eval.langchain_search import search
from rag_eval.pipeline import judge, predict
from try_rag_eval import write_report


def test_dataset():
    assert len({case.id for case in CASES}) == 100
    assert len({(case.question, case.history) for case in CASES}) == 100
    assert list(Counter(c.group for c in CASES).values()) == [10] * 10
    assert len({d.key for d in DOCS}) == len(DOCS) == 100
    eligible = {c.key for c in visible(DOCS, "alice", DAY)}
    assert len(eligible) == 80
    ids = {s: {k for c in CASES if c.split == s for k in c.gold} for s in ("dev", "check")}
    assert ids["dev"].isdisjoint(ids["check"])
    assert ids["dev"] | ids["check"] <= eligible


def test_method_switch():
    expected = evaluate(rewrite=True)
    assert evaluate(search, rewrite=True) == expected
    scores = summarize(expected)
    assert scores["recall_n"] == scores["evidence_n"] == 70
    assert scores["correct_n"] == 60 and scores["refusal_n"] == 40
    assert scores["passed"] == 0.98
    assert summarize([r for r in expected if r["group"] == "越权"])["recall"] is None


@pytest.mark.parametrize("keys", [["P00-h"], ["P00-i"], ["unknown"], ["P00-d"] * 2,
                                  ["P00-a", "P00-b", "P00-c", "P00-d"]])
def test_bad_retriever_keys(keys):
    with pytest.raises(ValueError):
        predict("查询", "", lambda q, docs, k: keys, False)


def test_partial_and_conflict():
    rows = evaluate(lambda q, docs, k: ["P00-a", "P00-f"])
    multi, conflict = rows[3], rows[9]
    assert multi["recall"] == conflict["recall"] == 0.5
    assert multi["decision"] == "insufficient" and not multi["correct"]
    assert conflict["decision"] == "answer" and not conflict["refusal"]
    assert not multi["passed"] and not conflict["passed"]
    # 换成全拒答，冲突题的拒答动作正确，却没有交付冲突的两条引用。
    empty = evaluate(lambda q, docs, k: [])
    assert empty[9]["refusal"] and not empty[9]["passed"]
    assert summarize(empty)["passed"] == 0.3


def test_wrong_citation_and_wrong_fact_are_distinct():
    case = CASES[0]
    correct = dict(keys=["P00-a", "P01-a"], facts=["5分钟"],
                   citations=["P00-a"], decision="answer")
    assert judge(case, correct)["passed"]
    wrong_id = judge(case, dict(correct, citations=["P01-a"]))
    assert wrong_id["correct"] and not wrong_id["evidence"] and not wrong_id["passed"]
    wrong_num = judge(case, dict(correct, facts=["8分钟"]))
    assert not wrong_num["correct"] and wrong_num["evidence"] and not wrong_num["passed"]


def test_report(tmp_path):
    folder, report = write_report(tmp_path)
    assert report["bm25"]["all"]["passed"] == 0.91
    assert len(report["fixed"]) == 7 and not report["regressed"]
    assert report["unresolved"] == ["Q32", "Q72"]
    assert json.loads((folder / "report.json").read_text("utf8")) == report
    assert len((folder / "expanded.jsonl").read_text("utf8").splitlines()) == 100
    failed = (folder / "expanded-failed.jsonl").read_text("utf8").splitlines()
    assert [json.loads(row)["id"] for row in failed] == report["unresolved"]


# region service
def test_service_trace(tmp_path):
    alice = {"Authorization": "Bearer demo-a"}
    bob = {"Authorization": "Bearer demo-b"}
    query = {"question": "海盐券的退款周期？"}
    with TestClient(build(tmp_path / "rules.db"), headers=alice) as client:
        doc = {"title": "海盐券", "body": "退款周期：6天"}
        doc_id = client.post("/documents", json=doc).json()["id"]
        path = f"/documents/{doc_id}"
        assert client.post("/rag/ask", json=query).json()["sources"] == []
        client.post(path + "/index", json={}).raise_for_status()
        ask = client.post("/rag/ask", json=query).json()
        assert ask["sources"][0]["key"] == f"{doc_id}@0"
        assert "6天" in ask["answer"]
        assert client.post("/rag/ask", json=query, headers=bob).json()["sources"] == []
        client.delete(path).raise_for_status()
        assert client.post("/search/keyword", json=query).json() == []
# endregion service
