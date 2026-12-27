# 开发自己的 AI Coding Skills

同事每次让你审查分页代码，你都要重复解释“先搜入口，再核对权限和游标，写出最小反例”。当这段工作已经稳定，换一个仓库依然有用，就值得把方法做成一个 Skill。这个 Skill 应当帮助审查者做出更好的判断，也要知道什么时候该停下来。

## 先判断需要的机制

| 需要长期保留的内容 | 建议位置 | 示例 |
|---|---|---|
| 每次工作都应知道的仓库约束 | 项目指令 | 本服务兼容 JDK 8 |
| 碰到特定类型的任务才用的方法 | Skill | 审查 Java 分页回归 |
| 可执行、可重复判定的检查 | 测试或脚本 | 同一时刻的 03 必须排在 02 前 |
| 需要从其他系统读取的事实 | 受控工具或 MCP | 按任务号查一段脱敏日志 |

[第八篇](../catalog#multi)讨论过 Skills 的原理。本章把它落到已有团队的代码审查中。判断一个 Skill 写得好不好，可以先看它会让助手多检查哪一项关键事实。

## 从一份审查技能读起

下面是下载包中可直接阅读和改写的文件。

<<< @/../examples/coding/skills/java-code-review/SKILL.md

开头用 YAML 声明名称和适用范围。目录名与名称保持一致。正文说明要追踪哪些行为，如何判断问题成立，以及只请求审查时要停在哪里。通用的 Java 语法无需复制进来。更长的检查表可拆成按需读取的参考文件，有稳定判定条件的部分可以交给脚本。

## 一份补丁，怎么验收审查质量

```diff [分页查询的候选改动，刻意保留缺陷]
- return repository.pageForUser(owner, limit);
+ return repository.latest(limit).stream()
+     .filter(row -> owner.equals(row.owner()))
+     .collect(Collectors.toList());
```

这份只读审查请求把 `latest` 的行为写明，避免审查者只能根据方法名猜测查询范围。

```text [只读审查]
只审查分页行为，不改源文件。
latest 按 created、id 双降序返回全体用户最近的若干条。
04 属于 Bob，03 和 02 属于 Alice，顺序如上。
给出一条可以直接转成测试的发现，区分确定的回归与尚待核实的风险。
```

有用的发现应能定位到 `latest(limit)`。Alice 请求两条时，截断拿到 04、03，过滤后只剩 03。需求要求 03、02。实际少了一条。至于是否已经向 Alice 泄露 Bob 的完整记录，仅凭这段代码还无法确认，审查时应分开表述。

## 六份技能各自适用于什么任务

下载包中 `coding/skills/` 下的六个目录彼此独立。发现异常时可以直接从故障调查开始。

| 你手里的任务 | 适合的技能 | 希望拿到的结果 |
|---|---|---|
| “恢复上次记录”语义不清 | `requirement-analysis` | 可确认的行为差异、异常条件和排除项 |
| 从 Java 接口找到 Python 查询 | `project-explorer` | 有来源的调用链与改动范围 |
| 审查一份业务补丁 | `java-code-review` | 能复现的发现与未测项 |
| 核对历史列表的筛选和取页顺序 | `history-review` | 截断位置、最小输入、是否漏行 |
| 找一组能识别错误分页的样本 | `test-design` | 预期值与错误实现的对照 |
| 调查 J1 的两张工单 | `bug-investigation` | 第一处偏差、证据与反证 |

::: details 按需展开另外四份完整 SKILL.md
<<< @/../examples/coding/skills/requirement-analysis/SKILL.md

<<< @/../examples/coding/skills/project-explorer/SKILL.md

<<< @/../examples/coding/skills/test-design/SKILL.md

<<< @/../examples/coding/skills/bug-investigation/SKILL.md
:::

## 专门审分页时，怎样防止“见到 limit 就报错”

先看两份候选。它们都调用 `latest`，差别在于被截断的是谁的记录。例子里的 `rows` 已经从新到旧排好，`latest` 只负责取前几项。

```diff [两种候选分别与相同的旧接口比较]
- return page_for_user(rows, owner, limit)
+ return [r for r in latest(rows, limit) if r["owner"] == owner]
```

```diff [另一种实现]
- return page_for_user(rows, owner, limit)
+ visible = [r for r in rows if r["owner"] == owner]
+ return latest(visible, limit)
```

只需要新的一行 04 属于 Bob，旧的一行 03 属于 Alice，页长为 1。第一份先拿 04，剩下空页。第二份先得到 03，再取一条，满足需求。只请求设计时，上述结论应记为**根据代码推演，未运行**。

下面是 `history-review` 的完整文件。它要求查清上游是否已经筛选，还约束了证据不足时的说法。

<<< @/../examples/coding/skills/history-review/SKILL.md

独立脚本 `verify_coding_review.py` 实际运行了上述两份固定候选。只有第一份落入异常清单。

<<< @/../examples/verify_coding_review.py

```text
wrong 预期 ['03'] 实得 []
correct 预期 ['03'] 实得 ['03']
```

这组结果证明了样本有区分能力。技能文件通过了格式校验，示例没有调用在线模型，因此无法据此给出自动触发率或 AI 审查准确率。

::: details 可选 · Codex 如何发现项目中的技能
[示例工程](/workshop.zip)把六份说明放在 `coding/skills/`，阅读代码不会自动启用它们。Codex 的仓库级入口示例为 `.agents/skills/history-review/SKILL.md`，其中 `history-review` 是包含说明文件的目录。试用时只需选定需要的目录并保留原有同名内容。显式选择、根据描述匹配的区别见 [Codex Skills 文档](https://developers.openai.com/codex/skills/)。
:::

::: details 每次任务都要扫描全部技能的正文吗？
通常先根据可用技能与任务选择，选中后才读正文，需要时才取参考资料。名称要能辨认任务，正文只写影响判断的约束。不同客户端和版本展示的初始信息会有差别。
:::

::: details 如何发现一个技能误触发？
准备三组请求。明确需要审查的应定位问题，相邻任务如“只解释 stream 的语法”不应进入完整审查，明确“只读”的任务不应改文件。同时检查输出依据、行为范围和成本，不能仅靠报告中出现技能名称断定有效。
:::

**Skills、MCP 与研发自动化** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Codex Skills 发现与调用](https://learn.chatgpt.com/docs/build-skills) · [项目指令](./rules) · [AI 审查](./review)
