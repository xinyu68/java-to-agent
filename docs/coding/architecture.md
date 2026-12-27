# Coding Agent 的系统架构设计

从这章开始，我们自己实现一个很小的编程智能体。目标是拿到一份功能需求，定位代码，生成可读的改动，运行测试，并根据失败的样本调整方案。自动执行到人工审查为止。

**本实验只修改它自己生成的合成副本。** 它只会解一道题，这样可以逐步检查检索、编辑、测试和停止条件。实际开发工具中关于模型、代码索引或运行环境的私有实现不在推断范围内。

## 先收窄一道真实需求

[前面的分页实战](./integration)已经可以按用户查询。现在用户想找“最近完成的两项调查”。为单独研究筛选顺序，我们抽出以下最小函数，输入已经有序，省去网络、数据库和游标。案例使用简写状态 `DONE` 和 `OPEN`，不修改实战一的状态枚举和接口。

```python [history.py · 初始版本]
def list_tasks(rows, owner, limit):
    visible = [r for r in rows if r["owner"] == owner]
    return visible[:limit]
```

要求加一个可选的 `status` 参数，不传时保持原调用。这里把 Alice 看见的所有任务和她要找的 DONE 分开。

| 顺序 | id | owner | status |
|---|---|---|---|
| 1 | 04 | bob | DONE |
| 2 | 03 | alice | OPEN |
| 3 | 02 | alice | DONE |
| 4 | 01 | alice | DONE |

若先给 Alice 取两条再筛选，只剩 02。用户要的是 02 和 01。更容易忽略的情况是 `limit=1`，先取再筛会返回空列表，明明存在完成记录。这两条反例是反馈循环的关键。

## 模型给完建议之后，谁在继续工作

这里把围绕模型、负责提供资料和控制执行的程序称为 **Agent Harness**。例如有人要求给列表加上状态筛选。模型可以提出修改顺序，但原仓库中哪些文件可以动、怎样执行测试、什么时候必须停下来，都是运行程序要负责的事情。

```text [这次修改实际经过的步骤]
需求与旧验收 → 读取定义和调用处 → 比较两个允许的修改位置
                                      ↓
交给人审阅 ← 原有用法和新用法都通过 ← 在临时副本上验证
                        ↑               ↓
                        └── 只反馈失败的输入与预期
```

| 放在哪里 | 本例负责什么 | 无法替代什么 |
|---|---|---|
| 上下文 | 当前函数、调用方、失败记录和约束 | 缺失的业务决策要明确留下 |
| Skill | 可以沉淀“先看旧调用，再查分页边界”的审查步骤 | 文字约定无法限制文件写入 |
| 本地工具或 MCP 服务 | 提供范围受控的搜索、测试或查询 | 工具能否执行仍需宿主与服务端检查 |
| 子任务 | 独立复核参数绑定和数据隔离 | 最终是否合并仍需一处明确的决定 |
| 执行与记录 | 校验候选、比对原文件、运行测试、保存结果并停止 | 测试全绿也不能覆盖未经检查的调用 |

这个实验不需要同时引入所有组件。下面的运行器直接提供本地函数，用固定样本验收。若换一个模型，允许的文件、验收条件和停止规则依然可以沿用。

## 把“会改代码”拆成可验证的步骤

```text [一次执行的资料流]
固定任务与验收 → 创建临时仓库 → 搜索定义和调用点
                                   ↓
                            执行基线测试
                                   ↓
                  选择修改位置 → 生成候选 Diff
                         ↑             ↓
                         └─ 失败反馈 ← 运行固定测试
                                       ↓
                           人工审查 / 停止并报告
```

| 角色 | 配套实现 | 它能决定什么 |
|---|---|---|
| 任务规划 | `mini/agent.py` 中的 `run` | 固定步骤、轮数、停止状态 |
| 仓库读取和检索 | `mini/repo.py` | 只从指定的三个合成文件取材料 |
| 候选选择 | `replay` 或 `online` | 选择过滤放在截取前还是后 |
| 补丁生成 | `mini/runner.py` 中的 `render`、`patch` | 在已知基线上生成受限编辑与差异 |
| 测试与审查 | `check` 和外层验收测试 | 判断预期是否满足、是否允许进入审查 |
| 报告 | `verify_coding.py` | 展示查到的符号、反例、Diff 和最终状态 |

规划逻辑是显式写出的。这里不需要模型重新发明“写补丁之前先找代码”这样的步骤。把不确定的判断收窄到两个编辑方案，还有一个好处，收到意外的文件路径或命令可以直接拒绝。

## 定义模型与执行器之间的协议

`Literal` 把一个字段限制在两个字符串里，`extra="forbid"` 拒绝未声明的字段。这里把三种返回值送给同一个 Pydantic 校验器。

```python [最小任务协议，使用 Pydantic 2]
from typing import Literal
from pydantic import BaseModel, ConfigDict, ValidationError

class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    placement: Literal["after_limit", "before_limit"]

for value in [
    {"placement": "after_limit"},
    {"placement": "before_limit", "path": "api.py"},
    {"placement": "unknown"},
]:
    try:
        print(Edit.model_validate(value).placement)
    except ValidationError as exc:
        print(exc.errors()[0]["type"])
```

```text
after_limit
extra_forbidden
literal_error
```

注意第一条合法，却会导致业务错误。协议检查决定“是否属于支持的动作”，测试决定“动作是否解决需求”。任何一层都不能代替另一层。

## 提前设计退出条件

- 初始实现已经满足验收，报告 `NO_CHANGE`，无需为完成任务而制造修改。
- 候选通过五项检查，报告 `REVIEW_REQUIRED`，留给人查看 Diff。
- 达到约定轮数仍有失败，报告 `STOPPED`，保留失败明细。
- 结构不合法、运行超时、环境损坏或模型拒答时，让异常终止运行。当前实现不会把异常包装成成功报告。

::: details 如果模型建议把 limit 改大来“修复”空页怎么办？
当前协议没有这样的动作，拒绝即可。即使允许修改，增大 limit 仍然可能漏掉更靠后的匹配项，还会改变调用方约束。用一长串 OPEN 后跟一个 DONE 就能构造反例。
:::

::: details 这个示例和通用编程工具差多少？
它针对一个已知任务，候选空间由人定义，离线策略预设了纠错条件。通用工具要处理陌生仓库、不确定的搜索路径、跨文件编辑、真实环境和更复杂的验证。这个实验能展示控制流程，不能据此推断通用编码能力。
:::

## 多一个 path，到底有没有写文件

模型交回 `{"placement":"before_limit","path":"api.py"}`。位置选对了，动作却多带一个文件名。校验器报 `extra_forbidden`，这还不能单独证明校验发生在写入之前。

配套测试把两个真实函数包在计数器中。`wraps` 让调用仍然执行原函数，`call_count` 记录次数。`pytest.raises` 捕获预期错误，接着仍然能检查调用次数。

<<< @/../examples/tests/test_coding_agent.py#reject

| 调用 | 实测次数 | 原因 |
|---|---:|---|
| `check` | 1 | 提议出现前已经在原始副本上跑过基线 |
| `patch` | 0 | 动作校验失败，没有应用补丁 |
| 对候选运行 `check` | 0 | 没有候选，不能拿基线结果来宣称修复成功 |

换成合法的动作，仍需逐项核对结果。不传状态时 Alice 得 03、02，查 DONE 得 02、01，Bob 查 OPEN 得空。最后一个反例能发现把 Alice 的 03 误算到 Bob 名下的错误。

**从零开发一个 Coding Agent** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Pydantic 模型](https://docs.pydantic.dev/latest/concepts/models/) · [结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs) · [下一章的代码检索](./search)
