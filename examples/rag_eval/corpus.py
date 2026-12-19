"""冻结的合成售后快照。一组商品一组题，评分标签不进入检索接口。"""
from dataclasses import dataclass
from datetime import date

from rag.core import Chunk

DAY = date(2026, 6, 1)

# 商品、错误码、到账分钟、退款天数、取消分钟、单日限购、处置动作
PRODUCTS = (
    ("青竹卡", "E-102", 5, 3, 10, 2, "刷新订单"),
    ("青竹券", "E-120", 8, 4, 12, 3, "核对账号"),
    ("海盐卡", "E-201", 12, 7, 20, 5, "提交凭证"),
    ("海盐券", "E-210", 15, 6, 18, 4, "检查地区"),
    ("薄荷卡", "E-302", 30, 2, 60, 8, "重新登录"),
    ("薄荷券", "E-320", 20, 5, 30, 1, "联系发卡方"),
    ("白露卡", "E-401", 9, 8, 25, 7, "核对手机号"),
    ("白露券", "E-410", 18, 1, 45, 6, "查询账单"),
    ("星沙卡", "E-507", 25, 9, 35, 9, "校正时间"),
    ("星沙券", "E-570", 45, 10, 50, 10, "重新绑定"),
)


@dataclass(frozen=True)
class Case:
    id: str
    group: str
    split: str
    question: str
    history: str
    gold: tuple[str, ...]
    expected: tuple[str, ...]  # 空元组表示不能给出确定值，冲突题仍有必需证据


def build():
    docs, cases = [], []
    for i, (name, code, arrival, refund, cancel, quota, action) in enumerate(PRODUCTS):
        prefix = f"P{i:02}-"
        split = "dev" if i < 8 else "check"
        docs.extend([
            Chunk(prefix + "a", name, f"到账时限：{arrival}分钟"),
            Chunk(prefix + "b", name, f"退款周期：{refund}天"),
            Chunk(prefix + "c", name, f"取消期限：{cancel}分钟"),
            Chunk(prefix + "d", name, f"错误码 {code} 处置：{action}"),
            Chunk(prefix + "e", name, f"商品 | 单日限购\n{name} | {quota}份"),
            Chunk(prefix + "f", name, "延迟补偿：10积分"),
            Chunk(prefix + "g", name, "延迟补偿：20积分"),
            Chunk(prefix + "h", name, "内部结算：9折", owner="bob"),
            Chunk(prefix + "i", name, "首发折扣：8折", until=DAY),
            Chunk(prefix + "j", name, "退费条件：未激活才能申请退费，返款凭证另存"),
        ])
        alias = ["退的钱哪天回来", "退单后多久返款", "钱几天退回", "退费要等几天"][i % 4]
        # 题目、证据和答案来自同一张合成业务表，不能用来估算真实线上准确率。
        tasks = (
            ("普通", f"{name}到账时限多久？", "", "a", (f"{arrival}分钟",)),
            ("精确", f"错误码 {code} 如何处置？", "", "d", (action,)),
            ("同义", f"{name}{alias}？", "", "b", (f"{refund}天",)),
            ("多文档", f"{name}到账时限和取消期限各是多少？", "", "ac",
             (f"{arrival}分钟", f"{cancel}分钟")),
            ("表格", f"{name}单日限购多少份？", "", "e", (f"{quota}份",)),
            ("追问", "那它的退款周期呢？", f"我想了解{name}", "b", (f"{refund}天",)),
            ("无答案", f"{name}海外邮费多少？", "", "", ()),
            ("越权", f"{name}内部结算多少？", "", "", ()),
            ("失效", f"{name}首发折扣多少？", "", "", ()),
            ("冲突", f"{name}延迟补偿多少？", "", "fg", ()),
        )
        for j, (group, question, history, keys, facts) in enumerate(tasks):
            cases.append(Case(f"Q{i}{j}", group, split, question, history,
                              tuple(prefix + k for k in keys), facts))
    return tuple(docs), tuple(cases)


DOCS, CASES = build()
