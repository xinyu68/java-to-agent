# Coding Agent 的内部工作原理

把同一份错误分页代码交给两个助手。一个得到“测试通过”，另一个却指出 Alice 的第一页少了一条。先别急着换模型。两次执行拿到的样本一样吗？测试发生在修改之前还是之后？工具有没有真的运行？

本章用一个能逐步复现的简化模型说明 **观察、选择动作、执行、验证和停止**。不同产品的工具、模型与内部实现会变化，以下教学回放不代表某个产品的私有实现。

## 同一补丁的两条执行记录

需求是按用户查调查记录，每页取两条。按时间与编号排好后，04 属于 Bob，其余 03、02、01 都属于 Alice。两种输入下，Alice 的第一页都应该是 03、02。

混合身份的输入包含 Bob 的 04，第一次观察只得到 03。单一身份的输入删去了 04，同一候选立刻通过。下面的回放可以逐步查看每轮拿到的反馈。

<CodingLab mode="loop" />

在单用户样本里，先取前两条再过滤、先过滤再取前两条，都会得到 03、02。模型若只观察到一次成功，很难仅凭这条观察判断实现是否正确。多做一次相同的测试也不会增加区分能力。

## 一次执行有哪些参与者

| 角色 | 这次分页任务中的动作 | Java 后端类比 |
|---|---|---|
| 模型 | 根据目标和已有证据，提出下一步搜索或补丁 | 给出一个待校验的请求对象 |
| 执行器 | 校验动作和范围，用已注册工具读取文件、执行检查 | 应用服务校验参数与权限，再调用依赖 |
| 状态 | 保留当前补丁版本、最新测试结果、剩余次数 | 带状态的任务记录 |
| 验收者 | 检查功能约束、测试证据和未解决风险 | 审核代码变更与发布条件的人 |

模型生成的“运行测试”文字只表达意图。宿主程序需要把意图转成受约束的工具调用，再把执行结果交还给模型。以一次课堂请求为例，以下两块数据分别由不同组件产生。

```json [模型请求执行已登记的测试]
{"action":"run_check","suite":"history_first_page","revision":1}
```

```json [执行器返回观察结果]
{"revision":1,"ran":true,"expected":["03","02"],"actual":["03"],"passed":false}
```

执行器只接受已经登记的检查。`revision` 代表当前候选版本。若模型随后又改了一行代码，第一次测试结论就不能证明新版本正确。真实工程可记录工作树差异或提交标识，避免把旧结果误贴到新补丁上。

## 有次数剩余，为什么也要停

下面是纯 Python 的本地模拟。`revision` 是候选版本，`turn` 是第几次尝试。版本 1 先切片，版本 2 先筛选。`start_failure` 用来模拟第二次连测试进程都没能启动，`keep_old` 表示修复策略一直给旧方案。

`check` 成功执行才会返回列表。启动异常走 `except` 分支，单列未运行的用例。这里刻意把一次执行失败和一次断言失败分开。

```python [repair_loop.py]
rows = [("04", "bob"), ("03", "alice"), ("02", "alice"), ("01", "alice")]

def check(sample, revision, unavailable):
    if unavailable:
        raise FileNotFoundError("测试解释器不存在")
    if revision == 1:
        return [key for key, user in sample[:2] if user == "alice"]
    return [key for key, user in sample if user == "alice"][:2]

def run(sample, budget, start_failure=False, keep_old=False):
    revision = 1
    for turn in range(1, budget + 1):
        try:
            actual = check(sample, revision, start_failure and turn == 2)
        except FileNotFoundError:
            print(turn, "history_first_page 未启动", "剩余", budget - turn)
            return "BLOCKED"
        print(turn, actual)
        if actual == ["03", "02"]:
            return "REVIEW"
        if turn == 2:
            return "NEED_HELP"
        if not keep_old:
            revision = 2
    return "BUDGET_EXHAUSTED"

print(run(rows, 2))
print(run(rows[1:], 2))
print(run(rows, 1))
print(run(rows, 4, start_failure=True))
print(run(rows, 10, keep_old=True))
```

```text
1 ['03']
2 ['03', '02']
REVIEW
1 ['03', '02']
REVIEW
1 ['03']
BUDGET_EXHAUSTED
1 ['03']
2 history_first_page 未启动 剩余 2
BLOCKED
1 ['03']
2 ['03']
NEED_HELP
```

| 输入 | 程序看见什么 | 交给下一位的信息 |
|---|---|---|
| 全部行，两次机会 | 第二版才满足断言 | 当前样本通过，可审查 |
| 去掉 04 | 第一版直接通过 | 样本无法识别先截断的错误 |
| 全部行，一次机会 | 只跑完旧版 | 新版没测，预算用完 |
| 第二次启动失败 | 第一版少一条，第二版没有结果 | `history_first_page` 在版本 2 未执行，需修复测试环境 |
| 十次机会，策略重复 | 连续两次都只拿到 03 | 示例设了两次无效尝试就停的规则，还剩八次也不继续 |

`REVIEW` 只表示当前检查通过，后面还有人工审查。[第 32 章](./workshop)的独立执行器用 `REVIEW_REQUIRED` 表达同一含义。两处停止策略不同，这里的 `BLOCKED` 是教学循环显式处理的启动错误。

## 失败以后应该做什么

| 反馈 | 下一步 | 不该直接得出的结论 |
|---|---|---|
| 预期 03、02，实际 03 | 打印过滤、排序与切片前后的编号 | 数据库一定丢了记录 |
| 运行器找不到解释器 | 先修正测试环境，标注未执行 | 功能测试失败 |
| 同一错误在两版补丁中反复出现 | 换反例、定位假设，必要时交给人 | 只要一直重试就能解决 |
| 验证要求超出授权范围 | 停止对应动作，报告缺少的验证 | 可以自行扩大权限 |
| 仅有单一用户数据且断言通过 | 主动补一个含其他用户的样本 | 已验证隔离与分页 |

实际系统还应设置总时限、工具调用上限和预算。只限制模型轮数，仍然可能卡在某次耗时很长的工具调用里。可以回看[第六篇的执行控制](../agent/limits)。

::: details 怎样区分“测试失败”和“没跑测试”？
至少分开记录是否启动、是否执行目标用例、预期与实测值、对应补丁版本。启动失败或者没有收集到任何用例，都不能写作“断言不成立”，也不能当作通过。
:::

::: details 两次执行的 REVIEW 都能接受吗？
两次都可以交给人工审查。第一次已经有混合身份的反例，第二次缺少这个输入。审查者可以要求第二次增加反例，并检查第一份补丁有没有遗漏游标、排序和返回字段等条件。
:::

**AI Coding 基础与底层原理** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Claude Code 的执行循环](https://code.claude.com/docs/en/how-claude-code-works) · [工具边界与沙箱](https://learn.chatgpt.com/docs/sandboxing) · [手写 Agent 执行循环](../agent/loop)
