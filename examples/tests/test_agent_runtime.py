import asyncio

from try_agent_runtime import Limits, cancel_in_flight, read, run


def test_cancel_before_next_read():
    assert asyncio.run(cancel_in_flight()) == [
        "query_order#1", "query_payment#1", "closed", "cancelled"
    ]


def test_timeout_budget_and_retry():
    async def never(*args):
        await asyncio.Event().wait()

    for limits, events, state in [
        (Limits(total=0.04, step=1), ["query_order#1", "deadline"], "unknown"),
        (Limits(step=0.02), ["query_order#1", "read_timeout",
                             "query_order#2", "read_timeout"], "unknown"),
        (Limits(step=0.02, max_reads=1), ["query_order#1", "read_timeout"], "budget"),
    ]:
        trace = []
        assert asyncio.run(run("A17", trace, observe=never, limits=limits)) == (state, {})
        assert trace == events


def test_recovery_and_denial():
    seen = []

    async def transient(*args):
        seen.append(args[-1])
        if len(seen) == 1:
            raise TimeoutError
        return await read(*args)

    async def wrong(*args):
        return "create_ticket"

    trace = []
    assert asyncio.run(run("A17", trace, observe=transient))[0] == "review"
    assert len(seen) == 5
    assert asyncio.run(run("A17", [], pick=wrong, observe=transient)) == ("blocked", {})
    assert len(seen) == 5
    assert asyncio.run(run("A17", [], owner="bob")) == ("not_found", {"query_order": "not_found"})
    assert asyncio.run(run("B01", [], owner="bob"))[0] == "no_evidence"
    assert asyncio.run(run("T30", []))[0] == "unknown"


def test_forget_and_replay():
    from langgraph.store.memory import InMemoryStore

    from try_agent_memory import preference, remember

    store = InMemoryStore()
    a = ("shop-a", "alice", "preferences")
    b = ("shop-b", "alice", "preferences")
    assert remember(store, a, 1, "英文", confirmed=False) == "ignored"
    assert remember(store, a, 2, "中文", confirmed=True) == "saved"
    assert preference(store, a) == "中文" and preference(store, b) is None
    assert remember(store, a, 3, None, confirmed=True) == "forgotten"
    assert remember(store, a, 2, "英文", confirmed=True) == "stale"
    assert store.get(a, "language").value == {"revision": 3}
    assert preference(store, a) is None
