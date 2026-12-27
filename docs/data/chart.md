# 用 pandas 复算指标并画对照图

<script setup>
import RefundLab from '../.vitepress/theme/RefundLab.vue'
</script>

拿到两行地区汇总，能不能直接把地区比例相加再除以二？一月东区是 1/3，西区是 0/1。如果把两个地区同等看待，平均约 16.7%。若问“店铺 A 的订单里有多少退过款”，四笔订单每笔权重相同，答案是 25%。

## 图里怎么检查重复

下面的图只在浏览器里用[八笔合成支付](./database)重新计算，不连接数据库。默认显示二月份，以订单为单位。切换复选框可以观察把 05 的两条记录全算进去后数字会怎样变。

<RefundLab />

二月按订单计，05 和 07 各贡献 1，合计 2/4。按记录计，05 贡献 2，07 贡献 1，得到 3/4。三月分母是零，不画百分比。即使三月 1 日有一条退款完成记录，支付订单也不属于三月。

## pandas 看到的是怎样的数据

`DataFrame` 可以理解为带列名的一张表。我们在 SQL 层已经按地区完成了去重，这里每一行是一组“月份、地区、支付笔数、退款订单笔数”。不会把全部退款明细拉进 Python。

| month | area | paid | done |
|---|---|---:|---:|
| 2026-01 | 东 | 3 | 1 |
| 2026-01 | 西 | 1 | 0 |
| 2026-02 | 东 | 2 | 1 |
| 2026-02 | 西 | 2 | 1 |

下方是 `try_data_frame.py` 中的聚合段。`pd` 是 pandas 的常用导入名。`db` 指向临时样本库。先把同月的两列计数相加，接着按行相除，最后转回普通字典列表。

<<< @/../examples/try_data_frame.py#frame [try_data_frame.py · summarize]

```text [pandas 3.1.2 本地输出，按月分行]
[{'month': '2026-01', 'paid': 4, 'done': 1, 'share': 0.25},
 {'month': '2026-02', 'paid': 4, 'done': 2, 'share': 0.5}]
```

- `groupby("month", as_index=False)` 按月份分组，结果仍把月放在普通列里。
- `[["paid", "done"]].sum()` 只汇总计数，不对月份和地区做加法。
- `where(grouped["paid"] > 0)` 让已存在但分母为零的行不产生有效比例。若一个月根本没有行，`groupby` 不会自动生成该月，图表层还要对照业务月历。

这里 pandas 复算的是地区到全店的汇总，底层还是同一份 SQL 结果。它可以帮助发现比例平均算错，不能独自证明 SQL 没漏单。另一条独立 SQL 放在[评估页](./evaluation)。

可选复现时在单独的 PyCharm 解释器中安装 pandas 并运行 `try_data_frame.py`。默认路径用标准库就能给出相同比例。更多分组参数见 [pandas DataFrame.groupby](https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.groupby.html)。

**分析、报告与评估 · 09 / 12** · [本篇目录](../catalog#data) · [运行与复现](../reference#data) · [下载示例工程](/workshop.zip)
