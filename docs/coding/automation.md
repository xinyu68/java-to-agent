# 构建自动化研发工作流

昨天提交 A 的三个检查都通过了。今天提交 B 修改了游标处理，Python 和 Java 各自通过，跨语言契约测试还没开始。看板上能看到三个绿色图标，现在可以批准 B 吗？

先别看颜色。**检查名字、代码版本和最终状态都要匹配。** 下面用一个能在本地运行的小程序，把这条原则落实为可执行的判断。

## 选择自动化的位置

| 时机 | 适合执行的事 | 失败后怎么处理 |
|---|---|---|
| 工具动作前 | 判断工作范围、提示敏感操作 | 超范围就停下，交给人核对 |
| 编辑后 | 快速格式检查、局部测试 | 记录失败位置，修复后重试 |
| 提交前 | 检查差异、兼容性与关键用例 | 保留未提交的工作，列出阻塞项 |
| 拉取请求更新时 | 在干净环境验证当前版本 | 同一版本必需项通过后进入人工审查 |
| 发布后 | 读取真实入口，检查行为与回滚条件 | 依据明确授权处理异常 |

Git Hook、编程客户端 Hook 和 CI 工作流是三套不同的触发机制。它们可以共享同一个检查脚本，但看到的文件、工作目录、凭据和触发频率都可能不同。

## 哪三个结果属于同一版代码

`coding/gate.py` 只收集当前版本的 Python、Java 和契约检查。第一次表里虽有三项成功，但其中的契约结果来自旧版。

<<< @/../examples/coding/gate.py

```text
('HOLD', ['contract'])
('REVIEW_REQUIRED', [])
```

第一轮的 `contract` 属于 v1，直接排除。第二轮补入 v2 的成功记录，流程进入人工审查。判定器只接收调用者已经取得的结构化数据，不能证明来源可信。真实集成需要从可信 CI 读取仓库、运行批次、提交 SHA 与检查结果，处理重新运行时的新旧批次。

若同一版本、同一名字出现两份结果，本例拒绝猜哪份对应当前尝试。先由采集层按明确规则选出有效批次，再交给判定器。用列表最后一个值覆盖前一个值会让网络返回顺序决定结果。

## 怎样使用客户端 Hooks

Codex 的本地 Hooks 可以针对工具调用前后等事件运行预先配置的逻辑。比如 `PreToolUse` 做范围检查，`PostToolUse` 记录需要补测的模块。具体事件、输入和信任要求按[当前官方文档](https://developers.openai.com/codex/hooks/)核对。项目级配置涉及代码执行，先检查实际运行的程序、参数与权限，确认来源可信后才在隔离环境启用。

下面的纯函数使用自定义教学输入，不需要安装 Hook。实际事件字段由客户端定义。

```python [checks_for_change.py]
def checks_for_change(paths):
    checks = set()
    for path in paths:
        if path.endswith(".java"):
            checks.add("java")
        if path.endswith(".py"):
            checks.add("python")
        if path.endswith(("HistoryController.java", "query.py", "api.py")):
            checks.add("contract")
    return sorted(checks)

print(checks_for_change(["history/query.py", "history/api.py"]))
```

```text
['contract', 'python']
```

快速选择器帮助开发者获得较快反馈。它不决定哪些检查可以从最终 CI 中省略。上面的函数不会发现改动依赖锁文件、父 POM 或间接共享模型带来的影响，真实项目要对未知路径保守处理。

## 设计一条能停止的工作流

```text [人工设定的任务约束]
只处理这次分页需求。最多修改两轮，不修改验收预期。
第一次失败先分类。若是依赖未就绪，说明环境问题。
若是业务断言失败，根据最小反例修复并重跑。
两轮仍失败则停止，保留差异和失败输出。
全部通过后给出待审查的 Diff，不自动合并或对外发布。
```

本教程的示例工程可以在 PyCharm 中运行 pytest。要迁移到 GitHub Actions，可用下面这段**步骤片段**作为参考。它假设工作流已检出源码、选好 Python 3.12、安装依赖，工作目录是教程源码仓库根，下载包用户不需要创建工作流。

```yaml [已有 job 的 steps 片段]
- name: Run local coding exercises
  working-directory: examples
  run: |
    python -m ruff check coding
    python -m pytest -q tests/test_coding_agent.py
```

这一步只检查一部分 Python 代码。要声称已完成跨语言验收，还需检查 Java 构建与实际联调。记录运行批次、代码版本、失败输出和未测项，再决定能否交付。

::: details skipped 和 success 是否可以一视同仁？
本例的三个检查都被定义为必需。跳过就意味着没有对应证明。条件性任务需要显式的不适用规则，并保留判定依据。不能把任意 skipped 翻译成已验证。
:::

::: details 为什么 Hook 不能承担全部质量保障？
客户端可能没启用 Hook，也可能使用不同环境。Hook 适合尽早反馈。CI 用统一环境复查，关键业务由测试和审查兜底。权限与凭据范围还需在运行环境中独立限制。
:::

## 同一版本跑了两次，为什么不能拿最后一条

`v2` 的 Python 和 Java 已通过。假设契约第一次跳过，稍后又执行成功。这个判定器没有运行批次字段，不能假设消息到达的顺序等于执行的顺序。

```python [配套判定器的另一组输入]
from coding.gate import Check, evaluate

records = [Check("python", "v2", "success"), Check("java", "v2", "success"),
           Check("contract", "v2", "skipped")]
print(evaluate("v2", records))
records.append(Check("contract", "v2", "success"))
try:
    print(evaluate("v2", records))
except ValueError as exc:
    print(exc)
```

```text
('HOLD', ['contract'])
同一版本存在多次结果，请先确定有效运行批次
```

第一行还能判断缺哪项。第二行连该采信哪一份报告都无法确定。采集端先按代码版本、检查名和运行批次找到同一次有效执行，再把每项唯一的结果交给判定器。即使都通过也只进入人工审查。

**Skills、MCP 与研发自动化** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Codex Hooks](https://developers.openai.com/codex/hooks/) · [GitHub Actions 工作流](https://docs.github.com/en/actions/concepts/workflows-and-actions/workflows) · [Mini Coding Agent](./architecture)
