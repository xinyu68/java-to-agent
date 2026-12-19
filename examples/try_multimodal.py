"""在 PyCharm 运行，用文字与截图找回对应的报告。"""

from page_lab.charts import Figure, answer, bars, rank

FIGURES = [
    Figure("A/v1/p2/f1", "alice", "退款 成功率 走势", bars(11, 9, 5, 2)),
    Figure("B/v1/p4/f2", "alice", "退款 成功率", bars(2, 5, 8, 11)),
    Figure("C/v1/p3/f1", "alice", "订单 处理时长", bars(2, 5, 9, 11)),
    Figure("D/v1/p1/f1", "bob", "退款 成功率 走势", bars(2, 5, 9, 11)),
]

if __name__ == "__main__":
    screenshot = bars(2, 5, 9, 11)
    for query in ["退款 成功率 走势", "发票 金额"]:
        words, images, ranking, joint = rank(FIGURES, "alice", query, screenshot)
        print("文字", words)
        print("图片", images)
        print("融合", ranking)
        print(answer(FIGURES, "alice", joint))
