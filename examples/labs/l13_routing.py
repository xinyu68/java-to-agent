from dataclasses import dataclass, field


@dataclass
class Scope:
    allowed: set[int]
    remaining: int = 2
    seen: set[int] = field(default_factory=set)

    def check(self, name, doc_id):
        if self.remaining <= 0:
            return "停止"
        self.remaining -= 1
        if name != "read_document" or type(doc_id) is not int or doc_id not in self.allowed:
            return "拒绝"
        if doc_id in self.seen:
            return "重复"
        self.seen.add(doc_id)
        return "交给权限查询"


scope = Scope({7})
for number in [7, 7, 8]:
    print(scope.check("read_document", number))
