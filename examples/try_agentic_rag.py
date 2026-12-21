"""可核对的二次检索。默认离线，显式开启时只发一组固定合成字段。"""
import json
import os
from dataclasses import dataclass

from rag.cases import DAY, DOCS
from rag.core import bm25, ordered, visible

TITLES = {"普通": "普通订单到账", "预售": "预售例外"}
APPROVED = {("alice", "A1"): "普通", ("alice", "A2"): "预售", ("alice", "V2"): "普通"}


@dataclass(frozen=True)
class Result:
    status: str
    rounds: tuple[tuple[str, ...], ...] = ()
    evidence: str | None = None


def search(query, records):
    return tuple(ordered(bm25(query, records), 3))


# region gate
def investigate(query, kind, delivery, choose=None, *, owner="alice", day=DAY):
    if delivery == "sent":
        return Result("delivered")
    if delivery != "empty":
        return Result("unknown")
    if kind not in TITLES:
        return Result("ask_kind")

    records = visible(DOCS, owner, day)
    rounds = []
    for attempt in range(2):
        hits = search(query, records)
        rounds.append(hits)
        proof = [key for key in hits if APPROVED.get((owner, key)) == kind]
        if len(proof) == 1:
            return Result("found", tuple(rounds), proof[0])
        if len(proof) > 1:
            return Result("conflict", tuple(rounds))
        if attempt or choose is None:
            break
        proposal = choose(kind, hits)
        if proposal == "stop":
            break
        if proposal != kind:
            return Result("blocked", tuple(rounds))
        rewrite = TITLES[proposal]
        if query == rewrite:
            break
        query = rewrite
    return Result("insufficient", tuple(rounds))
# endregion gate


def scripted(kind, hits):
    return kind


# region model
def model_choice(client, model):
    def choose(kind, hits):
        reply = client.responses.create(
            model=model, store=False, max_output_tokens=512,
            instructions="只用一个词回答。根据商品类型选择普通或预售查询，无法确定则回答 stop。",
            input=json.dumps({"kind": kind, "first_hits": hits}, ensure_ascii=False),
        )
        if reply.status != "completed":
            return "stop"
        if any(part.type == "refusal" for item in reply.output if item.type == "message"
               for part in item.content):
            return "stop"
        return reply.output_text.strip() or "stop"
    return choose
# endregion model


TRIAL = ("钱被扣了，买的东西怎么还没来？", "普通", "empty")


def demo():
    for args in [TRIAL, ("订单多久到账？", "预售", "empty"),
                 ("普通订单到账", "普通", "empty"),
                 ("要等多久", None, "empty"), ("要等多久", "普通", "timeout")]:
        for label, policy in [("固定", None), ("自适应回放", scripted)]:
            result = investigate(*args, choose=policy)
            print(label, result.status, result.evidence, result.rounds)
    if os.getenv("TUTORIAL_AGENTIC_RAG") == "1":
        from openai import OpenAI

        print("真实调用一次，只发送合成商品类型和候选编号，可能计费")
        with OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url="https://api.openai.com/v1",
                    timeout=15, max_retries=0) as client:
            policy = model_choice(client, os.environ["OPENAI_MODEL"])
            print("在线选择", investigate(*TRIAL, choose=policy))


if __name__ == "__main__":
    demo()
