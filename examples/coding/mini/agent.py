"""规划、定位、提出编辑、执行验证、按反馈修复。候选只存活在独立临时目录。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .repo import checkout, locate
from .runner import Edit, check, patch

TASK = "为 list_tasks 增加可选状态筛选，保持原调用、用户隔离和分页条数。"


def replay(context, failures):
    """离线策略故意先给一个错误方案，再根据反例修正。"""
    if any(f["test"] == "fill_page" and f["actual"] == ["02"] for f in failures):
        return {"placement": "before_limit"}
    return {"placement": "after_limit"}


def online(client, model):
    def choose(context, failures):
        reply = client.responses.parse(
            model=model, store=False, text_format=Edit,
            instructions="只在两个候选中选择把状态条件放在取前 N 项之前或之后。根据失败样例修正。",
            input=json.dumps({"task": TASK, "code": context, "failures": failures},
                             ensure_ascii=False),
        )
        if reply.output_parsed is None:
            raise ValueError("没有可用的结构化编辑")
        return reply.output_parsed.model_dump()

    return choose


def run(choose=replay, *, rounds=2):
    if type(rounds) is not int or not 1 <= rounds <= 3:
        raise ValueError("只允许 1 至 3 轮")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        checkout(root)
        context = locate(root, "list_tasks")
        failures = check(root)
        report = {"task": TASK, "context": context, "baseline": failures, "steps": []}
        if not failures:
            return dict(report, status="NO_CHANGE")
        for index in range(rounds):
            edit = Edit.model_validate(choose(context, failures))
            candidate = root / f"round-{index + 1}"
            candidate.mkdir()
            checkout(candidate)
            diff = patch(candidate, edit)
            failures = check(candidate)
            report["steps"].append({"edit": edit.placement, "failures": failures, "diff": diff})
            if not failures:
                return dict(report, status="REVIEW_REQUIRED")
        return dict(report, status="STOPPED")
