from dataclasses import replace
from datetime import date

import pytest

from try_evidence import ALICE, QUESTION, RULES, ask, split_question, verify


def test_aliases_do_not_swallow_constraints():
    assert split_question("扣款后多久到账？退的钱多久能到？") == ["到账", "退款"]
    assert split_question("退的钱多久能到？退款要多久？") == ["退款"]
    for raw in ["不想退款要多久？", "退的钱多久能到？R04怎么办？", "2025年退款要多久？"]:
        assert split_question(raw) == []
    assert ask("普通商品，退款要多久？发票呢？") == (None, ["请确认具体问题"])


def test_conflict_detected_before_budget_and_order_does_not_break_it():
    expected = ["普通商品·到账 扣款后最多15分钟到账。 [A/v1/p2]", "普通商品·退款 条款不一致，请复核"]
    assert ask(QUESTION)[1] == expected
    assert ask(QUESTION, rows=iter(RULES))[1] == expected
    assert ask(QUESTION, rows=tuple(reversed(RULES)))[1] == expected
    assert ask(QUESTION, budget=1)[1] == ["普通商品·到账 证据放不下", expected[1]]


def test_end_is_exclusive_and_new_version_is_citable_only_when_unambiguous():
    rows = tuple(r for r in RULES if r.key != "C/v1/p3")
    assert "请复核" in ask(QUESTION, rows=rows, at=date(2026, 5, 31))[1][1]
    assert ask(QUESTION, rows=rows)[1][1] == "普通商品·退款 审核通过后3个工作日内退回。 [B/v2/p4]"
    price = len(f"[{rows[1].key}]{rows[1].text}")
    assert "证据放不下" in ask(QUESTION, rows=rows, budget=price - 1)[1][1]
    assert "[B/v2/p4]" in ask(QUESTION, rows=rows, budget=price)[1][1]


def test_quote_and_field_are_both_bound_to_the_sent_record():
    rule = RULES[1]
    assert verify(rule, rule.key, rule.text, 3, "工作日")
    assert not verify(rule, "B/v1/p1", rule.text, 3, "工作日")
    assert not verify(rule, rule.key, "3个工作日", 3, "工作日")
    assert not verify(rule, rule.key, rule.text, 3, "自然日")
    assert not verify(rule, rule.key, rule.text, 5, "工作日")
    contaminated = replace(rule, text="不适用。" + rule.text)
    assert "引用未通过" in ask(QUESTION, rows=(contaminated,))[1][1]


@pytest.mark.parametrize("change", [
    {"tenant": "west"}, {"user": "bob"}, {"session": "s2"},
    {"revision": 2}, {"roles": frozenset({"reader"})},
])
def test_state_must_match_current_identity(change):
    previous, _ = ask(QUESTION)
    assert ask("那退款呢？", previous=previous, scope=replace(ALICE, **change)) == (
        None, ["请确认商品类型"]
    )


def test_new_topic_replaces_old_one_and_revocation_survives_explicit_retry():
    old, _ = ask(QUESTION)
    new, lines = ask("预售商品，退款要多久？", previous=old)
    assert lines == ["预售商品·退款 审核通过后2个工作日内退回。 [D/v1/p1]"]
    assert ask("那退款呢？", previous=new)[1] == lines
    revoked = replace(ALICE, revision=2, roles=frozenset({"reader"}))
    assert ask("普通商品，退款要多久？", scope=revoked)[1] == ["普通商品·退款 资料不足"]
