"""评审器依据已核实的观察检查草稿。样本均于 10:00 扣款，10:20 排查。"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Draft:
    order: str
    status: str
    citation: str | None


def evaluate(draft, order, delivery, rule):
    if draft.order != order:
        return "wrong_order"
    if delivery == "timeout":
        return "pass" if (draft.status, draft.citation) == ("unknown", None) else "unsupported"
    if delivery != "empty" or rule not in {"A1", "A2"}:
        return "insufficient"
    if draft.citation != rule:
        return "check_citation"
    expected = "presale" if rule == "A2" else "review"
    return "pass" if draft.status == expected else "check_status"


def review(draft, order, delivery, rule, fixes=2):
    history = []
    for turn in range(fixes + 1):
        result = evaluate(draft, order, delivery, rule)
        history.append(result)
        if result == "pass":
            return history, draft.status
        if turn == fixes or result not in {"check_citation", "check_status"}:
            break
        # 用可预测的脚本代替模型改稿，每次只修正收到反馈的字段。
        if result == "check_citation":
            draft = replace(draft, citation=rule)
        else:
            draft = replace(draft, status="presale" if rule == "A2" else "review")
    return history, "hold"


if __name__ == "__main__":
    initial = Draft("P40", "review", "A1")
    print(*review(initial, "P40", "empty", "A2"))
    print(*review(initial, "P40", "empty", "A2", fixes=1))
    print(*review(Draft("T30", "review", "A1"), "T30", "timeout", None))
    print(*review(Draft("T30", "unknown", None), "T30", "timeout", None))
