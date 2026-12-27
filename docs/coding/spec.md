# Spec-Driven Development 规范驱动开发

给 Agent 的消息最初可能只有“加一个历史查询”。经过前面三章，我们已经知道了业务范围、实际入口和分页策略。现在把决定固定下来，避免写 Java 的人以为每页默认 10 条，写 Python 的人以为默认 20 条，测试又按 50 条来验收。

**一份能指导开发的规格，应让两个没有参加需求讨论的人对同一组输入给出相同判断。** 这里用一页 Markdown 就能开始。

## 一份可以直接拿去评审的规格

```text [history-spec.md · 本次交付内容]
目标
  用户可从自己的调查列表找回任务号，继续查看详情。

范围
  新增 GET /tasks。保留已有任务受理与详情语义。
  仅连续翻页。本次不做状态筛选、总数统计、跳页和管理端查询。

调用约定
  X-Demo-Key 必须且只能出现一次。课堂仅支持 demo-a 与 demo-b。
  limit 可省略，默认 2。接受 1 到 50 的十进制正整数，不带前导零。
  cursor 首次省略，后续原样传回 next_cursor。
  未知参数、重复参数、空游标和不可用的锚点均返回 422。
  只有身份缺失或无效、其他参数正确时返回 401。

读取规则
  限定当前用户。排序按 created 倒序，再按唯一 id 倒序。
  只取锚点之后的记录。头部新增记录通过刷新首页查看。
  不存在和不属于当前用户的锚点给出相同的拒绝结果。

输出
  200，字段只包含 items 和 next_cursor。
  items 中每项只允许 task_id、created、status。
  created 表示 Unix 秒，status 表示任务状态。
  无下一页时 next_cursor 显式为 null。空列表同样返回 200。
```

这里还刻意保留了一个边界。如果身份和参数同时错误，两端的校验顺序可能不同。要严格要求统一优先级，应单独确认并补充契约测试。不要让 Agent 从一个单错误示例推断所有组合的响应。

## 把一句业务规则改写成一个场景

Given、When、Then 可以分别理解为已知条件、触发动作和观察结果。下面只借用这个结构描述样例，阅读时不需要安装测试框架。

```text [H03 · 同秒的分页边界]
Given  Alice 的任务 03 和 02 同在第 200 秒创建，另有较早的 01
When   她设置 limit=1，读取第一页，再带回返回的游标读取第二页
Then   第一页只有 03，第二页只有 02，第三页是 01，第三页游标为空
```

这条描述缺少“第三页怎样请求”。每次取到响应后，程序都把 `next_cursor` 写到下一次请求的 `cursor` 里。`zfill(32)` 把表里的两位简写在左侧补零，得到完整任务号。

```python [same_time.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient

from coding.history.api import history_app
from coding.history.fixtures import example_store

with TemporaryDirectory() as folder:
    store = example_store(Path(folder) / "spec.sqlite3")
    try:
        with TestClient(history_app(store)) as api:
            params = {"limit": 1}
            for expected in ("03", "02", "01"):
                r = api.get("/tasks", headers={"X-Demo-Key": "demo-a"}, params=params)
                page = r.raise_for_status().json()
                assert [row["task_id"] for row in page["items"]] == [expected.zfill(32)]
                print(expected, page["next_cursor"] is not None)
                params["cursor"] = page["next_cursor"]
            assert params["cursor"] is None
    finally:
        store.engine.dispose()
```

```text
03 True
02 True
01 False
```

上例使用配套工程的进程内应用和临时数据库。打印的布尔值表示这一页有没有下一个游标。若第二次请求拿到 01，先查游标的比较条件是否遗漏了任务号。

## 用验收表约束自动生成的测试

| 编号 | 输入与变化 | 必须观察 | 配套测试 |
|---|---|---|---|
| H01 | Alice、Bob 分别查第一页 | 03、02 与 04 分开，字段没有越界 | `test_page_contract` |
| H02 | 第一页之后新增 Alice 的任务 | 继续只有 01，刷新首屏看到新记录 | `test_insert_between_pages` |
| H03 | 每页 1 条，03 和 02 时间相同 | 03、02、01 顺序稳定，最后一页恰好满页也要结束 | `test_same_time_order_and_last_full_page` |
| H04 | 用他人的游标查询，再删除该锚点查询 | 两次拒绝结果一致，空列表正确 | `test_unknown_and_invisible_cursor_are_indistinguishable` |
| H05 | 缺少身份、重复参数、limit 超界 | 对应 401 或 422，不放行 | `test_page_contract` 与 `test_invalid_parameters` |

注意 H01 和 H04 的区别。前者查正常列表，后者主动给出其他用户的游标。只测正常列表看不出游标查询是否泄露了存在性。

## 给 Agent 下达分步任务

```text [只实现一项可观察的变化]
读取 history-spec.md，先复述 H03 的失败条件。
先提交一个有明确期望的测试，说明旧实现如何失败。
再补最小的查询与接口改动。禁止改原有的受理、审批和任务状态定义。
分开列出本次实际运行的测试、没有运行的检查以及尚未覆盖的场景。
如果需要改变规格，先把原要求和建议变化写出来。
```

“旧实现如何失败”要有具体含义。若功能尚未添加，第一次失败可能仅仅说明 GET 路由缺失。要验证测试能识别错误分页，可以在练习副本把排序边界暂时简化为 `created < anchor_created`。H03 应在第二页发现跳过了 02，恢复正确条件后再通过。

实现顺序和阅读顺序可以不同。Java 入口可以先靠模拟上游验证，Python 查询可以先用 SQLite 验证。最终仍然要把两个真实进程连起来，不能拿两个各自匹配自己假设的替身宣布联调通过。

::: details 什么样的规格会让 AI 过度实现？
“支持灵活搜索、保证高性能、适配所有用户”无法确定交付边界。明确字段、用户范围、分页边界和本轮不做的功能。对性能先说明测量环境与指标，再决定要优化什么。
:::

::: details 规格改变后，原来的测试应该删掉吗？
先区分被替换的行为和仍需保持的契约。以状态筛选为例，新增传入 status 的用例，同时保留不传筛选条件时的原有顺序、权限和分页结果。原来拒绝未知字段的测试要保留一个真正未知的字段。
:::

## 看起来都代表 3，为什么 03 要单独测试

这个接口先约定了查询字符串的写法，再定义允许的数值。`limit=03` 过早转成整数后只剩 3，原来的前导零已经无法判断。两个 `limit` 如果被框架悄悄取了一个，也可能丢掉调用者的真实输入。

| 原始请求 | 预期 | Python 入口实测 | Java 入口实测 |
|---|---|---|---|
| `?limit=03` | 拒绝前导零 | 422，格式不匹配 | 422 |
| `?limit=1&limit=2` | 拒绝重复值 | 422，参数不能重复 | 422 |
| 不带分页参数 | 使用默认值 2 | 200，03 和 02 | 200，03 和 02 |

`test_invalid_parameters` 单独覆盖了前导零，`test_page_contract` 通过 `verify_history.verify` 覆盖前导零和重复参数。Java 的 `invalidRequestsStopHere` 用模拟上游检查两项都不会转发。最后，[双服务回归](./integration)又将同一组输入交给两个真实入口。两边的错误正文允许不同。

## 空列表与末页

用户没有记录时，第一次合法请求返回 `200` 和 `{"items":[],"next_cursor":null}`。用户只有一条记录而 `limit=1` 时，响应里有这一条，游标仍是 `null`。两者都应停止翻页。把字符串 `"null"` 当成游标再发一次会违反格式约定。

**AI 辅助需求分析与系统设计** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [GitHub Spec Kit](https://github.com/github/spec-kit) · [Gherkin 场景语法](https://cucumber.io/docs/gherkin/reference/) · [Java 入口实现](./java)
