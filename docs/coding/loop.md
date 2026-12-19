# Coding Agent 的内部工作原理

把同一份错误分页代码交给两个助手。一个得到“测试通过”，另一个却指出 Alice 的第一页少了一条。先别急着换模型。两次执行拿到的样本一样吗？测试发生在修改之前还是之后？工具有没有真的运行？

本章用一个能逐步复现的简化模型说明 **观察、选择动作、执行、验证和停止**。不同产品的工具、模型与内部实现会变化，以下教学回放不代表某个产品的私有实现。

## 先动一次执行循环

需求是按用户查调查记录，每页取两条。按时间与编号排好后，04 属于 Bob，其余 03、02、01 都属于 Alice。两种输入下，Alice 的第一页都应该是 03、02。

先点“下一步”走完混合身份的过程，再换成单一身份。留意为什么候选补丁完全相同，智能体却收到了不同的反馈。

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

## 手写一个有停止条件的循环

这次不请求在线模型。用两个确定的候选程序模拟“第一次提议”和“根据反例修正”。复制到 PyCharm 运行，代码只对内存里的教学数据操作。为了专注控制流程，这里假设输入已经排序好。

```python [repair_loop.py]
rows = [("04", "bob"), ("03", "alice"), ("02", "alice"), ("01", "alice")]
expected = ["03", "02"]

def check(revision, sample):
    def visible(items):
        return [key for key, owner in items if owner == "alice"]

    if revision == 1:
        actual = visible(sample[:2])
    elif revision == 2:
        actual = visible(sample)[:2]
    else:
        raise ValueError("未知候选版本")
    return actual, actual == expected

def run(sample, budget):
    revision = 1
    for _ in range(budget):
        actual, passed = check(revision, sample)
        print(revision, actual, passed)
        if passed:
            return "REVIEW"
        if revision == 2:
            return "NEED_HELP"
        revision = 2
    return "BUDGET_EXHAUSTED"

print(run(rows, 2))
print(run(rows[1:], 2))
print(run(rows, 1))
```

```text
1 ['03'] False
2 ['03', '02'] True
REVIEW
1 ['03', '02'] True
REVIEW
1 ['03'] False
BUDGET_EXHAUSTED
```

第一轮失败后，`revision = 2` 模拟一次修复决策。第二种输入没有 Bob，旧实现也获得了 REVIEW。第三次把测试预算减到一次，修复方案虽然已经被选中，却没有接受测试，执行器必须停止并说明缺少证据。

`REVIEW` 的意思是当前样本通过，交给人检查。练习中没有自动合并或自动发布动作。

## 失败以后应该做什么

| 反馈 | 下一步 | 不该直接得出的结论 |
|---|---|---|
| 预期 03、02，实际 03 | 打印过滤、排序与切片前后的编号 | 数据库一定丢了记录 |
| 运行器找不到解释器 | 先修正测试环境，标注未执行 | 功能测试失败 |
| 同一错误在两版补丁中反复出现 | 换反例、定位假设，必要时交给人 | 只要一直重试就能解决 |
| 验证要求超出授权范围 | 停止对应动作，报告缺少的验证 | 可以自行扩大权限 |
| 仅有单一用户数据且断言通过 | 主动补一个含其他用户的样本 | 已验证隔离与分页 |

实际系统还应设置总时限、工具调用上限和预算。只限制模型轮数，仍然可能卡在某次耗时很长的工具调用里。可以回看[第六篇的执行控制](../agent/limits)。

::: details 自测 · 怎样区分“测试失败”和“没跑测试”？
至少分开记录是否启动、是否执行目标用例、预期与实测值、对应补丁版本。启动失败或者没有收集到任何用例，都不能写作“断言不成立”，也不能当作通过。
:::

::: details 面试追问 · 两次执行的 REVIEW 都能接受吗？
两次都可以交给人工审查。第一次已经有混合身份的反例，第二次缺少这个输入。审查者可以要求第二次增加反例，并检查第一份补丁有没有遗漏游标、排序和返回字段等条件。
:::

## 自己动手

把第二个候选改成依然只取一条，运行混合用户输入。然后把运行预算从 2 增加到 10，预测会不会出现十次失败。

::: details 参考解法与验收
只改 `elif revision == 2` 下的语句，并在脚本末尾追加一次调用。

```python
# 将第二个候选的计算替换为 actual = visible(sample)[:1]
print(run(rows, 10))
```

最后三行依次是 `1 ['03'] False`、`2 ['03'] False`、`NEED_HELP`。没有第三个候选可尝试，预算还有余量也必须停止。若出现 `REVIEW`，检查是否改错了分支，或误把 `expected` 一并改成一条。
:::

**AI Coding 基础与底层原理** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Claude Code 的执行循环](https://code.claude.com/docs/en/how-claude-code-works) · [工具边界与沙箱](https://learn.chatgpt.com/docs/sandboxing) · [手写 Agent 执行循环](../agent/loop)
