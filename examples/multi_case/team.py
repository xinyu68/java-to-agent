"""每个调查任务只处理一个订单。角色仅提出动作，读取与判定由应用掌控。"""
from time import perf_counter

from pydantic import ValidationError

from agent.domain import READS, choices, verdict
from mcp_workshop.reader import ReadFailure, read
from rag.cases import DOCS

# 课堂快照只核准这两个条款，实际系统应按服务端身份和生效时间核验版本。
APPROVED = {d.key: d.body for d in DOCS if d.key in {"A1", "A2"}}
MODES = ("fixed", "single", "team")
GRANTS = {
    "fixed": READS, "single": READS,
    "investigator": READS[:3], "specialist": READS[3:],
}


async def first(role, options, context):
    """可复现的离线选择器。真实模型可替换此函数。"""
    return options[0]


def approved_rule(kind):
    key = "A2" if kind == "预售" else "A1"
    return {"id": key, "text": APPROVED[key]}


def review(facts, minute):
    status = verdict(facts, minute)
    if status in {"review", "wait", "presale"}:
        rule = facts["search_rules"]
        if rule != approved_rule(facts["query_order"]):
            return "conflict"
    return status


async def inspect_order(client, order, minute, mode, pick=first):
    if mode not in MODES:
        raise ValueError("unknown_mode")
    facts, trace = {}, []

    def report(status):
        return {"order": order, "status": status, "facts": facts, "trace": trace}

    for _ in READS:
        if mode == "fixed":
            if facts.get("query_order") == "not_found":
                break
            allowed = [READS[len(facts)]]
        else:
            allowed = choices(facts)
        if not allowed:
            break

        role = mode
        context = dict(facts)
        if mode == "team":
            role = "specialist" if allowed == ["search_rules"] else "investigator"
            if role == "specialist":
                context = {"kind": facts["query_order"]}
        options = tuple(name for name in allowed if name in GRANTS[role])
        name = options[0] if mode == "fixed" else await pick(role, options, context)
        if name not in options:
            return report("blocked")
        start = perf_counter()
        step = {"role": role, "tool": name}
        trace.append(step)
        try:
            value = await read(client, name, order)
            if name == "search_rules" and value:
                if value != approved_rule(facts["query_order"]):
                    step["error"] = "invalid_evidence"
                    return report("conflict")
            facts[name] = value
        except ValidationError:
            step["error"] = "invalid_payload"
            return report("unavailable")
        except ReadFailure as error:
            step["error"] = str(error)
            return report("unavailable")
        finally:
            step["ms"] = round((perf_counter() - start) * 1000, 2)

    status = review(facts, minute)
    if mode == "team" and status in {"wait", "review", "presale"}:
        material = {"kind": facts["query_order"], "rule": dict(facts["search_rules"])}
        citation = await pick("specialist", ("cite", "hold"), material)
        trace.append({"role": "specialist", "cited": citation == "cite"})
        if citation != "cite":
            return report("hold")
        # 评审只能要求暂缓，不能改写证据或提升权限。
        proposal = {"status": status, "minute": minute, "rule": dict(facts["search_rules"]),
                    "kind": facts["query_order"], "delivery": facts["query_delivery"]}
        action = await pick("reviewer", ("accept", "hold"), proposal)
        trace.append({"role": "reviewer", "accepted": action == "accept"})
        if action != "accept":
            return report("hold")
    return report(status)
