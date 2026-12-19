from dataclasses import replace
from datetime import UTC, datetime

import pytest

from page_lab.charts import answer, bars, features, rank
from page_lab.snapshot import Block, codes, expand, publish
from page_lab.table import REPLAY, Cell, restore
from try_multimodal import FIGURES
from try_ocr import check, make_docx, parse_docx


def test_scan_and_word_align_even_if_boxes_are_shuffled():
    raw = make_docx()
    title, scope, rules, note = parse_docx(raw)
    assert (title, scope, note) == ("扣款后等待时间", "仅限普通订单", "预售按发货日核对。")
    assert rules == {"7101": ("15", 3), "7102": ("30", 4)}
    result = check(raw, reversed(REPLAY))
    assert "7101 = 15 分钟" in result[0] and "(441, 158, 492, 198)" in result[0]
    assert "7102 = 30 分钟" in result[1] and "表1行4" in result[1]


@pytest.mark.parametrize(("pos", "change", "error"), [
    (1, {"text": "HOURS"}, "单位"),
    (3, {"score": 0.5}, "低分"),
    (3, {"bbox": (100, 158, 212, 198)}, "列位置"),
    (4, {"text": "7101"}, "重复"),
    (5, {"text": "3O"}, "分钟数"),
    (5, {"bbox": (441, 158, 492, 198)}, "缺列或多列"),
])
def test_unsafe_cells_are_not_indexed(pos, change, error):
    cells = [Cell(*r) for r in REPLAY]
    cells[pos] = replace(cells[pos], **change)
    with pytest.raises(ValueError, match=error):
        restore(cells)


def test_high_score_does_not_override_the_original():
    raw = REPLAY.copy()
    raw[-1] = (raw[-1][0], "80", 0.9999)
    with pytest.raises(ValueError, match="7102 两份原件"):
        check(make_docx(), raw)


def test_both_modalities_and_owner_are_required():
    image = bars(2, 5, 9, 11)
    words, images, ranking, joint = rank(FIGURES, "alice", "退款 成功率 走势", image)
    assert words == ["A/v1/p2/f1", "B/v1/p4/f2"]
    assert images == ["C/v1/p3/f1", "B/v1/p4/f2"]
    assert ranking == ["B/v1/p4/f2", "A/v1/p2/f1", "C/v1/p3/f1"]
    assert joint == ["B/v1/p4/f2"]
    assert "逐期升高 [B/v1/p4/f2]" in answer(FIGURES, "alice", joint)
    assert "资料不足" in answer(FIGURES, "bob", joint)
    assert rank(FIGURES, "alice", "发票 金额", image)[-1] == []
    assert "资料不足" in answer(FIGURES, "alice", [])
    with pytest.raises(ValueError, match="空图"):
        features(bars(0, 0, 0, 0))


def test_overlap_means_ambiguity():
    extra = replace(FIGURES[1], key="B/v2/p4/f2")
    rows = FIGURES + [extra]
    *_, joint = rank(rows, "alice", "退款 成功率", bars(2, 5, 8, 11))
    assert len(joint) == 2
    assert "不唯一" in answer(rows, "alice", joint)


BEGIN = datetime(2026, 6, 1, tzinfo=UTC)
END = datetime(2026, 7, 1, tzinfo=UTC)
BLOCK = Block("a", "handbook/section1", 2, "shop", "reader", BEGIN, END, "普通订单")


def test_publish_all_or_keep_previous():
    snapshot = (1, ())
    with pytest.raises(ValueError, match="清单"):
        snapshot = publish(snapshot[0], {"a", "b"}, [BLOCK])
    assert snapshot == (1, ())
    with pytest.raises(ValueError, match="时区"):
        publish(1, {"a"}, [replace(BLOCK, start=BEGIN.replace(tzinfo=None))])
    with pytest.raises(ValueError, match="版本"):
        publish(2, {"a"}, [BLOCK])


def test_expansion_applies_current_grants_and_business_time():
    rows = [
        BLOCK,
        replace(BLOCK, key="b", text="预售除外"),
        replace(BLOCK, key="c", tenant="other", text="其他组织"),
        replace(BLOCK, key="d", role="admin", text="内部备注"),
    ]
    snapshot = publish(1, {"a", "b", "c", "d"}, rows)
    assert expand(snapshot, "a", "shop", {"reader"}, BEGIN) == ["普通订单", "预售除外"]
    assert expand(snapshot, "a", "shop", set(), BEGIN) == []
    assert expand(snapshot, "a", "shop", {"reader"}, END) == []
    assert expand(snapshot, "c", "shop", {"reader"}, BEGIN) == []


def test_exact_identifiers():
    assert codes("看R04和R02，另有 R040 XR04 R04_1") == {"R04", "R02"}
    assert codes("R040") == set()
