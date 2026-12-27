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


# region archive
@dataclass(frozen=True)
class Artifact:
    release: Release
    text: str
    minutes: int


# 发布时保存内容。一个编号只指向一次发布，变更必须产生新编号。
ARCHIVE = {
    key + "@1": Artifact(item, PROMPTS[item.prompt], GRACE[item.rule])
    for key, item in RELEASES.items()
}
ACTIVE = {"blue": "blue@1", "green": "green@1"}


def submit(active):
    artifact_id = ACTIVE[active]
    selected = ARCHIVE[artifact_id]
    return json.dumps({"order": "A17", "minute": 20, "artifact": artifact_id,
                       "release": asdict(selected.release)})


def replay(snapshot, *, archive=ARCHIVE):
    task = json.loads(snapshot)
    version = Release(**task["release"])
    artifact = archive.get(task["artifact"])
    if artifact is None or version != artifact.release:
        raise ValueError("找不到核准版本")
    if task["minute"] > artifact.minutes:
        return version.model, artifact.text
    return version.model, "稍后复查"
# endregion archive


if __name__ == "__main__":
    active = "blue"
    queued = submit(active)
    active = "green"
    print("旧任务", *replay(queued))
    print("新任务", *replay(submit(active)))
    active = "blue"
    print("回滚后", *replay(submit(active)))
    PROMPTS["explain-1"] = "同名新文案"
    print("替换后", *replay(queued))
    try:
        replay(queued, archive={})
    except ValueError as error:
        print(error)
