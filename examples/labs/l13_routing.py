from dataclasses import dataclass, field

# 标题表可用于搜索，正文表只在读取通过检查后访问
titles = {7: "分页规范", 8: "分页内部说明", 9: "排序规范"}
bodies = {7: "上限 80 条。", 8: "未发布草案。", 9: "按时间排序。"}


@dataclass
class Scope:
    user: str
    grants: dict[str, set[int]]
    remaining: int = 3
    candidates: set[int] = field(default_factory=set)
    seen: set[int] = field(default_factory=set)

    def dispatch(self, name, value):
        if self.remaining <= 0:
            return "停止"
        self.remaining -= 1
        visible = self.grants.get(self.user, set())
        if name == "find_document":
            self.candidates.clear()
            if not isinstance(value, str) or not value.strip():
                return "拒绝"
            hits = {doc: title for doc, title in titles.items()
                    if doc in visible and value.strip() in title}
            self.candidates.update(hits)
            return hits
        if name != "read_document" or type(value) is not int:
            return "拒绝"
        if value not in self.candidates or value not in visible or value not in bodies:
            return "拒绝"
        if value in self.seen:
            return "重复"
        self.seen.add(value)
        return {"body": bodies[value]}


if __name__ == "__main__":
    permissions = {"alice": {7, 9}, "bob": {8}}
    scope = Scope("alice", permissions)
    print(scope.dispatch("find_document", "分页"))
    print(scope.dispatch("read_document", 8))
    permissions["alice"].remove(7)
    print(scope.dispatch("read_document", 7))
    print(scope.dispatch("read_document", 7))
