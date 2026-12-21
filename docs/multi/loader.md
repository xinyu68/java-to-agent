<script setup>
import MultiLab from '../.vitepress/theme/MultiLab.vue'
</script>

# 自己实现一个 Skills 管理系统

收到“核对支付”四个字时，先找到合适的技能，确认本次能否使用，最后才读取正文和调用操作。下面做一个可以在 PyCharm 单步调试的本地加载器。它不连接外部模型，也不会运行 Markdown 中的代码。

## 先在网页上走一遍

依次试“核对支付”“退款”“你好”“查询订单并检查支付”。观察哪些输入允许加载正文，哪些需要拒绝或澄清。实验使用内置样本，不会访问你的本地文件。

<MultiLab mode="skills" />

## 准备四个受信任的技能

配套工程已经包含这些文件。使用 PyCharm 打开工程根目录，按[环境说明](../reference#multi)安装默认依赖。下面脚本中的 `import yaml` 来自 PyYAML。

```text [相对于工程根目录]
multi_labs/
├── u08_loader.py
└── skills/
    ├── order-query/SKILL.md
    ├── payment-check/SKILL.md
    ├── refund-analysis/SKILL.md
    └── report-generator/SKILL.md
```

不方便打开项目时，先看其中一份文件。另三份结构相同。第一行和第四行的 `---` 分出元数据，空行后是技能正文。

```markdown
---
name: payment-check
description: 核对支付状态，扣款记录与用户描述不符时使用。
---

核对支付状态，保留订单号，到账情况另查。
```

| 注册名 | 本课匹配词 | 宿主提供的动作 |
|---|---|---|
| order-query | 订单 | 返回合成订单 A17 的商品类型 |
| payment-check | 支付 | 返回合成订单 A17 的付款结果 |
| refund-analysis | 退款 | 当前没有权限 |
| report-generator | 报告 | 生成一行待补充的草稿 |

如果想从空目录独立复现，可以复制上面的文件三次，分别更换目录和 `name`，再写匹配的描述和非空正文。演示只针对预先指定的 A17，输入文字用于选择任务，不会从中提取和切换订单号。

## 实现发现、匹配与按需读取

<<< @/../examples/multi_labs/u08_loader.py [multi_labs/u08_loader.py]

```text
['order-query', 'payment-check', 'refund-analysis', 'report-generator']
payment-check | 核对支付状态，保留订单号，到账情况另查。 | A17 paid
refund-analysis 无权执行
请明确一个任务
请明确一个任务
```

### 1. 发现注册项

`Path(__file__).with_name("skills")` 找到脚本同级的目录。加载器只遍历 `KEYWORDS` 中的四个登记名。`read_skill` 逐行读取文件头，在第二个分隔符处停止，再用 `yaml.safe_load` 解析头部。默认 `body=False`，所以只返回描述。

这一步并没有把四份操作手册都放进请求。可以在 `return text if not body else stream.read().strip()` 处打断点。条件表达式只计算选中的分支，只有激活时才会执行 `stream.read()`。

### 2. 只处理目标明确的请求

`catalog` 保存已发现的名字和描述。`hits` 仅在这些名字里按登记的关键词匹配。课堂脚本故意采用可预测的字符串规则，描述用于展示和校验，**没有用模型理解语义**。

“查询订单并检查支付”命中两项。这里采用一次只处理一个任务的策略，请求用户澄清。另一种设计可以把两项交给[任务规划器](./planning)，在确认订单可见后再查支付。

### 3. 在执行前检查权限

`refund-analysis` 虽然可发现，却没有出现在 `ACTIONS` 中。命中退款时，程序在读取正文之前就返回“无权执行”。若连技能的存在也属于敏感信息，应在构造目录之前按身份过滤可发现的名字。

本例把已批准的函数放进字典，类似 Spring 中按业务键注册的策略实现。只有通过检查，程序才重新打开选中的文件，取得正文，并调用对应的本地函数。输出用竖线分开技能名、正文、模拟业务结果。**真正执行的逻辑由宿主编写，脚本没有把自然语言翻译成可执行代码。**

## 接入模型时还要做什么

1. 向模型提供经过权限过滤的名称和描述，要求只返回技能标识。程序检查候选是否仍然有效，不能接受模型给出的任意文件路径。
2. 把通过审核的技能正文交给后续推理步骤，同时只展示本轮允许的工具。工具调用仍经过参数、身份和业务范围检查。
3. 记录技能版本、选择依据、实际动作和失败原因，便于比较修改技能前后的效果。生产环境还要保证发现与激活针对同一受信版本。

`yaml.safe_load` 只负责这里的元数据解析。它无法确认指令是否可信。示例假设目录由课程维护者审核，文件较小且不会在读取时被替换。不要直接用它扫描第三方上传包。

::: details 自测 · 修改 payment-check 的正文后，最后一列会跟着变吗？
不会。中间列来自文件，最后一列来自 `ACTIONS` 的固定查询函数。可以借此区分“读取操作说明”和“实际执行操作”。
:::

::: details 面试追问 · 为什么一个合法问题“查一下有没有扣款”会要求澄清？
字典中登记的触发词是“支付”。这个问法没有包含该词。可以增加同义词、使用检索缩小候选，或交给模型分类。用一组包含未命中、多义和易混意图的样本比较误选率与拒绝率。
:::

## 重现一次“发现时是旧版，执行时变成新版”

右键运行 `try_skill_snapshot.py`。脚本读取随包的 payment-check 正文，之后只改临时副本。把审核通过的正文摘要与版本一起登记。运行到实际读取时，先检查当前权限与版本，再读取内容，返回的就是刚刚核对过的那份文本。

<<< @/../examples/try_skill_snapshot.py#pin [try_skill_snapshot.py · 加载已固定的版本]

```text
核对支付状态，保留订单号，到账情况另查。
mismatch
changed
核对支付状态，保留订单号，到账情况另查。 状态未知时停止。
denied
```

第二行磁盘内容已经变了，登记的仍是 v1。第三行发布目录已切到 v2，但任务还绑定 v1。第四行任务重新确认 v2。最后管理员停用该技能。对比这三种拒绝原因，分别决定核对发布物、重新规划或停止执行。

::: details 有了摘要还需要可信来源吗？
需要。摘要只能比较内容是否与预期一致。如果读者同时控制正文和预期摘要，检查就没有信任依据。示例只演示受信任登记表下的版本一致性，不安装技能，也不会给它新增任何业务权限。
:::

## 自己动手

在 PyCharm 运行 `multi_labs/u08_loader.py`。给支付技能加一个“扣款”别名，同时确保“支付和扣款”只会选中同一项一次，“扣款和退款”仍需澄清。

::: details 展开参考解法与验收结果
将 `handle` 中计算 `hits` 的那一行替换为下面的代码。按技能遍历，每个名字最多加入一次。

```python
aliases = {"payment-check": ("支付", "扣款")}
hits = [
    name for name in catalog
    if any(word in question for word in aliases.get(name, (KEYWORDS[name],)))
]
```

把主程序的输入元组改成 `("查一下有没有扣款", "支付和扣款", "扣款和退款", "退款")`。前两行都以 `payment-check` 开头并显示 `A17 paid`，第三行要求澄清，第四行仍然无权执行。
:::

**上下文工程与 Skills** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [Agent Skills 客户端实现指南](https://agentskills.io/client-implementation/adding-skills-support) · [Agent Skills 文件规范](https://agentskills.io/specification)
