# 跨模块开发与复杂需求交付

Java 的三项测试通过，Python 列表模块的七项测试也通过。可以告诉产品“历史记录功能已经可用了”吗？答案取决于测试真正经过的路径。

```text [三条验证路径]
MockMvc → Java 控制器 → 模拟的 Python 响应
TestClient → FastAPI → 临时 SQLite
HTTPX → 真实 Java 进程 → 真实 FastAPI 进程 → 临时 SQLite
```

前两条适合发现各自实现中的错误。第三条才能证明真实请求头、参数、返回体与运行配置能跨过进程边界。下面把三条路径分别走一遍。

## 先划清修改范围

| 模块 | 本次交付 | 不需要动的部分 |
|---|---|---|
| Java | `coding/history/java` 下的列表入口、DTO、上游客户端与测试 | 原工单创建、预留审批权和 SSE 转发 |
| Python | `coding/history/api.py` 与 `query.py` | LangGraph 调查图、模型路由、规则检索 |
| 数据 | `coding/history/fixtures.py` 的合成样本与临时库索引 | 原来的练习数据、生产表变更 |
| 验收 | `tests/test_coding_history.py` 和 `verify_history.py` | 原有业务测试的预期值 |

列表功能在单独的教学模块中，所以测试失败时可以暂停列表服务，回到第十篇原来的 8020 和 8021 入口。真实系统要在原服务内迭代，还应先确定兼容窗口、数据库迁移和退回旧版本的方法。

## 两套测试各能证明什么

两组测试的重点不同。Java 检查不合法的查询不能被转发，合法输入要带着正确身份到达指定地址。Python 检查相同时间的排序、翻页期间插入新任务、错误锚点与空列表。两组测试均使用本地材料，不需要运行模型或连接外部数据库。

::: details 展开 Python 验收用例，查看插入发生在两次查询之间的具体位置
<<< @/../examples/tests/test_coding_history.py

`test_insert_between_pages` 先记住 02，再通过原有 `POST /tasks` 新增一条记录。继续查询时只看见 01，刷新首页才看到新的任务号。该测试只验证受理和翻页，不启动 Worker。
:::

## 同一组请求通过两个真实入口

下面按默认端口展示 `verify_history.py` 的输出。实测使用单独分配的本机端口运行 Java 8 进程与 FastAPI 服务，按相同顺序调用脚本里的 `verify`。两条路径都读取同一份临时库。

```text [正常输出]
8030 Alice 03 02 → 01，Bob 04，越权游标与非法参数均拒绝
8031 Alice 03 02 → 01，Bob 04，越权游标与非法参数均拒绝
两端返回的三份分页结果一致
```

`verify_history.py` 返回成功所需的条件比“两个响应一样”更严格。先用人工推导的任务号和字段逐项检查每个入口，再比较 Alice 两页、Bob 一页。这样即使两个入口一起返回了相同的错误记录，也无法通过。

<<< @/../examples/verify_history.py

错误响应分两层比较。同一个入口收到他人的游标和不存在的游标时，状态和正文都应相同。跨入口对比时，要求的状态一致，正文允许不同。Java 入口会省略上游错误正文，FastAPI 则保留自己的校验细节。若客户端需要一个稳定的错误对象，应在规格中另行约定并增加对应断言。

## 上游中断时，两个请求为什么表现不同

本机实测保留 Java 进程，先暂停 Python 监听，再在相同地址恢复。两次查询都带 Alice 的同一身份，唯一差异是页大小。

| Python 状态 | `limit=2` | `limit=51` |
|---|---:|---:|
| 正常 | 200 | 422 |
| 不可连接 | 502 | 422 |
| 恢复 | 200 | 422 |

下面的观察脚本只访问 Java。端口采用下载包的默认值。

```python [watch_gateway.py]
import httpx

with httpx.Client(base_url="http://127.0.0.1:8031", timeout=6, trust_env=False) as api:
    for limit in (2, 51):
        r = api.get("/tasks", headers={"X-Demo-Key": "demo-a"}, params={"limit": limit})
        print(limit, r.status_code)
```

```text [仅 Java 运行]
2 502
51 422
```

合法请求需要访问上游，所以返回 502。非法输入在本地被拦截，仍然返回 422。恢复 8030 后再次运行，第一行变成 `2 200`，第二行不变。这个对照可以验证“错误来自哪一端”的推断。

| 现象 | 优先检查 |
|---|---|
| 客户端连接 8031 被拒绝 | Java 主类、端口以及启动日志 |
| 8030 正常，但 8031 返回 502 | Java 的 `history.python.url`、读取超时与上游错误 |
| 第一条就出现 401 | 是否携带了唯一可识别的课堂身份 |
| 第一页正常，第二页 422 | 是否原样传回 cursor，是否切换用户或换了一份数据 |
| 返回 200 但固定任务号断言失败 | 是否误连到另一套服务，或已经向临时库新增了任务 |

## 把一次交付交给独立审查

```text [审查指令 · 从需求反查证据]
先读历史列表规格与 H01–H05，不要先看实现者的总结。
列出每项要求对应的测试名、真实调用边界和仍然遗漏的反例。
检查字段越界、重复参数、同秒记录、头部插入和用户隔离。
如果发现缺陷，写出能复现的最小输入与预期。只审查，不直接改代码。
```

最终交付说明应标出哪些结论有实测支撑。本章验证了固定样本下的跨语言分页、基本参数与身份边界。没有验证生产登录、真实吞吐、大规模数据迁移或模型质量。发布真实应用前不能把这些项目一并勾选。

::: details 两端的测试里都用了同一个 verify 函数，会不会掩盖共同错误？
可能。共享检查适合验证两侧契约一致。仍要保留独立设计的边界用例和人工核对过的固定答案，例如首屏后插入新任务、每页一条且时间相同。还可以故意破坏实现，再观察哪些测试会失败。
:::

::: details 如果 Java 和 Python 必须分批上线呢？
先在数据提供方部署兼容的新增读取接口并做直连验证，再放开 Java 入口，最后切换客户端。回退时先关闭新入口或客户端入口，避免它继续调用已经撤回的接口。新增索引是否保留应单独评估。
:::

## 再从 Bob 的视角看一次

服务恢复后用 `demo-b` 查询，只有尾号 04，`next_cursor` 为 `null`。Alice 和 Bob 的正确结果不同。只比较两个入口对 Alice 是否相同，仍可能漏掉 Java 写死了 Alice 身份的错误。

::: details 可选 · 在 IDE 复现正常联调
- IDEA 导入 `coding/history/java/pom.xml`，项目和 Maven Runner 使用 JDK 8。`HistoryTest` 可单独运行。PyCharm 使用下载包的 Python 3.12 环境，`tests/test_coding_history.py` 使用 pytest。
- PyCharm 运行 `main_history.py`，默认地址为 `127.0.0.1:8030`。这一步会准备一个新的临时库。
- IDEA 运行 `lab.history.HistoryApplication`，默认监听 8031。这里与第十篇的 8021 是不同入口。
- 两个进程都就绪时，PyCharm 另开运行窗口执行 `verify_history.py`。它只读固定样本。若已经插入过新任务，重新启动课堂 Python 服务会重建临时样本。
- 查看完结果后可停止这两个课堂进程。
:::

**AI 辅助日常业务开发** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [FastAPI 测试](https://fastapi.tiangolo.com/tutorial/testing/) · [pytest 临时测试环境](https://docs.pytest.org/en/stable/how-to/fixtures.html) · [下一章，审查 AI 生成的代码](./review)
