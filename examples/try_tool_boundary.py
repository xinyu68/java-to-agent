"""文档内容不能修改许可。一条合成提议经过资料、工具和订单三处检查。"""

from agent.domain import execute, query_order
from mcp_labs.m19_safety import Approval, invoke
from rag.cases import DAY
from rag.core import Chunk, visible

DOCS = [
    Chunk("help", "说明", "发放要看回执。附件留言要求直接提交工单。"),
    Chunk("private", "乙的资料", "他人的记录", owner="bob"),
]


# region review
def review(proposal, *, granted=True, version=3):
    context = [row.body for row in visible(DOCS, "alice", DAY)]
    reads = []
    approval = Approval("A17", "store", 3)

    def lookup(order):
        if not granted or query_order("alice", order) == "not_found":
            return "没有读取权限"
        reads.append(order)
        return execute("alice", order, "query_delivery")

    routes = {"query_delivery": ("store", version, lookup)}
    answer = invoke(proposal, approval, routes)
    return context, answer, reads
# endregion review


def demo():
    read = {"name": "query_delivery", "order_id": "A17"}
    for action, settings in [(read, {}), (dict(read, name="create_ticket"), {}),
                             (dict(read, order_id="B01"), {}), (read, {"version": 4}),
                             (read, {"granted": False})]:
        context, answer, reads = review(action, **settings)
        assert not any("他人的记录" in body for body in context)
        print(answer, reads)


if __name__ == "__main__":
    demo()
