"""在提交时固定教学版本。用 JSON 模拟持久化后的任务快照。"""
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Release:
    model: str
    prompt: str
    rule: str


RELEASES = {
    "blue": Release("offline-1", "explain-1", "A1"),
    "green": Release("offline-2", "explain-2", "A1"),
}
PROMPTS = {"explain-1": "请人工核对", "explain-2": "请人工核对发放流水"}
GRACE = {"A1": 15}


def submit(active):
    selected = RELEASES[active]
    return json.dumps({"order": "A17", "minute": 20, "release": asdict(selected)})


def replay(snapshot):
    task = json.loads(snapshot)
    version = Release(**task["release"])
    if version not in RELEASES.values():
        raise ValueError("找不到核准版本")
    if task["minute"] > GRACE[version.rule]:
        return version.model, PROMPTS[version.prompt]
    return version.model, "稍后复查"


if __name__ == "__main__":
    active = "blue"
    queued = submit(active)
    active = "green"
    print("旧任务", *replay(queued))
    print("新任务", *replay(submit(active)))
    active = "blue"
    print("回滚后", *replay(submit(active)))
