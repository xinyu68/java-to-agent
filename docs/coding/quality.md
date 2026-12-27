# 如何建立可靠的代码质量保障体系

列表功能准备合并。助手在总结中写了“测试通过”。你希望知道它究竟跑了哪组测试、是否碰到了修改过的逻辑、哪些仍未验证。一次交付能留下怎样的证据，取决于第一条测试是在什么时候设计的。

## 从一次可以预测的失败开始

选一个容易被忽略的需求。如果页面恰好有两条记录，页面大小也是 2，还要不要显示“下一页”？

```python [test_next_page.py]
def cursor(rows, limit):
    page = rows[:limit]
    return page[-1] if len(page) == limit else None

def test_full_last_page():
    assert cursor(["03", "02"], 2) is None

def test_one_more():
    assert cursor(["03", "02", "01"], 2) == "02"
```

第一项只给两行，第二项多给一行。错误实现切片以后看到的都是 03、02，因而两次都交回 02。

```text [失败摘要]
FAILED test_full_last_page
AssertionError: assert '02' is None
1 failed, 1 passed
```

这就是测试驱动开发中有价值的“红灯”。测试代码能导入，数据准备成功，失败落在业务断言。若失败是 `ModuleNotFoundError`，应先修好解释器或依赖，这还不能证明你捕捉到了产品错误。

修复时让数据库在权限和游标条件之后多取一条，下面函数约定 `rows` 已经是至多 `limit + 1` 条的有序结果，且 `limit` 已通过正整数校验。

```python [test_cursor_fixed.py]
def cursor(rows, limit):
    return rows[limit - 1] if len(rows) > limit else None

def test_full_last_page():
    assert cursor(["03", "02"], 2) is None

def test_one_more():
    assert cursor(["03", "02", "01"], 2) == "02"

def test_short_page():
    assert cursor([], 2) is None
    assert cursor(["03"], 2) is None
```

```text [pytest 结果摘要]
3 passed
```

多出来的 01 负责证明还有下一页，真正返回给调用方的末条是 02。只改这行判断，却让 SQL 仍然只取 `limit` 行，后续页面依然会丢失。完整查询见[第 14 章](./sql)。

## 把质量检查安排在恰当的位置

| 检查时机 | 本次需求如何验证 | 仍需留意 |
|---|---|---|
| 改动中 | PyCharm 跑一条刚失败的用例 | 测试失败原因与当前需求一致 |
| 提交前 | Java 编译、JUnit，Python Ruff 和 pytest | 运行的测试数量是否意外变少 |
| 集成后 | 两个真实服务串起来跑 `verify_history.py` | 使用实际 Java 入口，不能只测 Python |
| 准备合并时 | 人工读 Diff，对照需求逐条验收 | 看删掉了什么，尤其是测试、权限与数据范围 |
| 发布后 | 监测新版本 4xx、5xx、翻页失败和空页异常 | 缺少回滚条件的发布方案要先补齐 |

Ruff 可以快速发现未使用的名字、导入问题等。它不会知道 Alice 的下一页应该只有 01。最慢的跨进程测试需要额外环境，把本地单测放在前面能先发现一大批成本较低的问题。

## 把质量检查交给 CI

以下 GitHub Actions 配置是教学示意，假定仓库有 `examples/`、依赖清单和源码。它展示如何把本地验证分到不同工作目录。这份配置没有在远程运行。

```yaml [示范工作流的完整结构]
name: history-checks
on: [pull_request]
permissions:
  contents: read
jobs:
  verify:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"
      - uses: actions/setup-java@v5
        with:
          distribution: temurin
          java-version: "8"
      - name: Install
        run: python -m pip install -r examples/requirements.txt
      - name: Check Python
        working-directory: examples
        run: |
          python -m ruff check coding/history tests/test_coding_history.py
          python -m pytest -q tests/test_coding_history.py
      - name: Check Java
        working-directory: examples/coding/history/java
        run: mvn -B test
```

这里的 CI 用例没有启动 8030 和 8031，也没有配置发布权限。把联调作为另一个步骤时，需要启动服务、等待就绪、给验证设截止时间，并在失败时保留经过脱敏的关键信息。把错误忽略或允许整项失败会改变这份报告的含义。上面的 YAML 是教学示例，不能当作某次线上运行的记录。

## 让 AI 交代验证边界

```text [验收提示]
按本轮实际变更列出验证表。每个结论标明测试名、测试输入、
预期、实际观察和替身范围。未执行的项目写明原因。
检查是否修改旧断言、跳过测试、吞掉异常或扩大了修改范围。
不要为追求绿色结果放宽原需求，不要自动提交或发布。
```

如果助手只在本机跑过 `HistoryTest`，就不应把“两个服务实际互通”列为已验证。反过来，成功请求一次也不能替代拒绝非法游标和越权访问的回归测试。

::: details 同事把断言改成“数量小于等于 2”，这条测试还保留了什么？
只保留了数量上限。总是返回空页的实现也能通过。至少再检查精确顺序、身份、下一页锚点和返回字段。对非法输入独立验证失败语义。
:::

::: details 发现 CI 偶尔出错，可以直接多运行几次吗？
先保留首次失败输入、堆栈、执行版本和环境。若明确是临时外部错误，可以有限重试并记录次数。相同业务用例忽绿忽红时，应排查共享数据、系统时间、排序、竞态和隔离，保留能放大问题的复现方式。
:::

## 改坏一处，哪项测试会报警

以下对照都从修正后的同一份代码开始，一次只改一处，再还原。这样能知道究竟是哪条断言区分了好坏。

| 变化 | 恰好两条 | 三取二 | 空页及单条 |
|---|---|---|---|
| 只把 `>` 写成 `>=` | 失败，多发 02 | 通过 | 通过 |
| 只把 `rows[limit - 1]` 写成 `rows[-1]` | 通过 | 失败，错发 01 | 通过 |
| 还原 | 通过 | 通过 | 通过 |

如果把第一条断言改成“返回 02”，第一种错误也能通过，客户端却仍然要多翻一次空页。审查测试时先核对业务输入和预期来源，再看运行结果。

**AI Code Review 与自动化测试** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Ruff 检查器](https://docs.astral.sh/ruff/linter/) · [GitHub Actions 工作流语法](https://docs.github.com/en/actions/using-workflows/workflow-syntax-for-github-actions) · [第十篇的契约与部署](../hybrid/deploy) · [进入下一组故障排查](./logs)
