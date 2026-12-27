# 如何审查 AI 生成的代码

项目刚加上“我的调查记录”。助手说，列表已经按用户隔离，空页、正常页测试都通过了。你在 IDE 里看到一个绿色勾。此时你能批准合并吗？

下面只核实一句承诺，“只要 Alice 有两条以上记录，首次请求 `limit=2` 就能看到她最新的两条”。一个可以反驳的承诺，比“分页没有问题”更容易检查。

## 两行差异里藏着两个决定

<CodingLab mode="diff" />

这份示意变更同时移动了用户条件、删掉了同秒排序用的第二个字段。只看“代码少了几行”，很难判断影响。

## 把一行改动变成一份反例

Alice 的身份已经由服务端核实。帮助她查第一页时，Java 转发 `GET /tasks?limit=2`，Python 读取任务表。为方便口算，以下只写 32 位任务号的末两位。

| 任务 | 归属 | 创建时间 | 状态 |
|---|---|---:|---|
| 04 | Bob | 300 | SUCCEEDED |
| 03 | Alice | 200 | SUCCEEDED |
| 02 | Alice | 200 | CANCELLED |
| 01 | Alice | 100 | SUCCEEDED |

下面是一次看起来更短的改写。代码用列表模拟数据库，`r[0]` 是任务号，`r[1]` 是用户，`r[2]` 是时间。没有电脑时可以直接按表推演。

```diff
- visible = [r for r in rows if r[1] == owner]
- ranked = sorted(visible, key=lambda r: (r[2], r[0]), reverse=True)
- page = ranked[:limit]
+ ranked = sorted(rows, key=lambda r: r[2], reverse=True)
+ page = [r for r in ranked[:limit] if r[1] == owner]
```

全局排序后先截出 04 和 03，再去掉 Bob 的 04，只剩下 03。Alice 明明还有 02 和 01，却可能看到一页只有一条，甚至被告知已到末页。这个反例能证明漏项，单凭它还不能声称 Bob 的正文已经泄露。

如果源数据里 02 排在 03 前面，Python 的稳定排序会保留同一时间下的输入顺序，得到的第一条从 03 变成了 02。SQL 也不能保证只按创建时间排序时的同值顺序。需要给两条同秒记录一个明确先后关系。

## 写一条可复核的审查意见

> **建议阻止合并。** 在构造 page 的地方，先截全局前两条再过滤用户。用 04 属于 Bob，03、02、01 属于 Alice 的样本，Alice 第一页实际只有 03，预期为 03、02。请把归属条件移到 SQL 的 WHERE，在同一查询中按 created 和 id 双降序排序。再增加同秒且输入顺序相反的测试，核对下一页只有 01。

一条可执行的意见应包含改动位置、触发条件、用户影响、预期结果和验证办法。再准备一条与上述问题无关的反例，例如把别人的任务号用作游标。即使列表主查询正确，解析游标的查询仍可能忘记用户条件。

::: details 对照第 14 章的实际实现，检查多取的一行去了哪里
<<< @/../examples/coding/history/query.py

先按 owner 定义可见集合，再在同一范围内找游标边界。查询多取一条来判断后面是否有数据。下一页的锚点必须取自本页最后一条**返回给读者的记录**。用多取的那一条作为锚点，会直接跳过它。
:::

## 在工作中怎样用 AI 做第二轮审查

先用 IDEA 或 PyCharm 的 Git 变更窗口核对实际文件列表。打开当前文件的差异视图，检查新增行依赖的原上下文。如果项目用了暂存区，要分别看未暂存和已暂存变更。比较分支时还要确认选对了目标分支。未跟踪文件可能根本没有出现在当前 Diff 里。

把任务范围说清楚，可以让助手先只读检查，避免审查时把原现场改掉。

```text [可以直接复制的审查任务]
只读审查这次 GET /tasks 的变更，不要修改代码。
分别追踪身份来源、游标解析、SQL、返回字段和 Java 转发。
每个发现给出文件位置、最小输入、预期与实际结果、用户影响。
标明哪些是已经验证的事实，哪些是假设。没有具体反例的风格建议放到末尾。
```

审查回复也要逐条验证。若助手要求添加 `owner` 查询参数，回到契约，用户身份由可信入口解析，允许客户端随意指定 owner 会改变授权边界。可以拒绝这条建议并补拒绝未知参数的测试。

::: details 两个用户从未查询到对方的字段，可以判定分页正确吗？
不能。隔离、完整性、顺序、页面衔接和返回字段各有不同的反例。当前错误版本即使一条越权记录都没返回，也已经让合法用户漏看数据。
:::

::: details 只有五分钟审一份大 Diff，先看哪里？
沿着用户操作找能造成不可逆写入、越权或错误决策的位置。优先看身份、查询条件、事务、异常处理变化和被删掉的断言。明确哪些文件暂未审完，涉及多个独立需求时要求拆分。
:::

## 分开证明两处错误

这次输入顺序为 02、03、01、04。`page` 接受两项独立选择，是否在截断之前按归属过滤、是否在同秒时按编号排序。每次只改一个决定。

```python [review_page.py]
rows = [("02", "alice", 200), ("03", "alice", 200),
        ("01", "alice", 100), ("04", "bob", 300)]

def page(filter_first, tie_break):
    items = rows
    if filter_first:
        items = [r for r in items if r[1] == "alice"]
    ranked = sorted(items, key=lambda r: (r[2], r[0] if tie_break else ""), reverse=True)
    return [r[0] for r in ranked[:1] if r[1] == "alice"]

print("只错过滤位置", page(False, True))
print("只缺第二排序列", page(True, False))
print("两处都修复", page(True, True))
```

```text
只错过滤位置 []
只缺第二排序列 ['02']
两处都修复 ['03']
```

第一行的唯一名额被 Bob 占走。第二行已经排除了 Bob，但 02 和 03 的排序键一样，保留了原输入次序。把这两个反例分开，就能判断一份补丁到底修到了哪一步。

**AI Code Review 与自动化测试** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Git Diff 的比较范围](https://git-scm.com/docs/git-diff) · [PostgreSQL 排序与分页](https://www.postgresql.org/docs/current/queries-limit.html) · [GitHub Copilot 代码审查](https://docs.github.com/en/copilot/concepts/agents/code-review)
