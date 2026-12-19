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

请先独立给出一条评论。再在已经启用该 Skill 的练习环境中选择 `java-code-review`，发出以下请求。

```text [只读审查]
只审查分页行为，不改源文件。
latest 按 created、id 双降序返回全体用户最近的若干条。
04 属于 Bob，03 和 02 属于 Alice，顺序如上。
给出一条可以直接转成测试的发现，区分确定的回归与尚待核实的风险。
```

有用的发现应能定位到 `latest(limit)`。Alice 请求两条时，截断拿到 04、03，过滤后只剩 03。需求要求 03、02。实际少了一条。至于是否已经向 Alice 泄露 Bob 的完整记录，仅凭这段代码还无法确认，审查时应分开表述。

## 五份技能怎样选

下载包中 `coding/skills/` 下的五个目录彼此独立。发现异常时直接从故障调查开始，无需把五项排成固定流水线。

| 你手里的任务 | 适合的技能 | 希望拿到的结果 |
|---|---|---|
| “恢复上次记录”语义不清 | `requirement-analysis` | 可确认的行为差异、异常条件和排除项 |
| 从 Java 接口找到 Python 查询 | `project-explorer` | 有来源的调用链与改动范围 |
| 审查一份业务补丁 | `java-code-review` | 能复现的发现与未测项 |
| 找一组能识别错误分页的样本 | `test-design` | 预期值与错误实现的对照 |
| 调查 J1 的两张工单 | `bug-investigation` | 第一处偏差、证据与反证 |

::: details 按需展开另外四份完整 SKILL.md
<<< @/../examples/coding/skills/requirement-analysis/SKILL.md

<<< @/../examples/coding/skills/project-explorer/SKILL.md

<<< @/../examples/coding/skills/test-design/SKILL.md

<<< @/../examples/coding/skills/bug-investigation/SKILL.md
:::

## 怎样在自己的练习仓库中试用

1. 解压[示例工程](/workshop.zip)。先审阅目标目录下的文件。本篇五份只有 Markdown 说明，不附带执行脚本。
2. 在独立练习仓库中用 IDE 新建 `.agents/skills/`，仅复制你要试用的整个技能目录。例如最终路径为 `.agents/skills/java-code-review/SKILL.md`。已有同名技能时先对照内容，保留原文件。
3. 在该仓库打开新的 Codex 会话。以 Codex CLI 或 IDE 扩展为例，可通过 `$` 选择技能。若你的客户端提供技能菜单，也可显式选择。各客户端的入口可能不同。
4. 先验证能否显式选择并产生有依据的审查，再去掉名称，观察自然语言请求能否匹配。未出现时检查工作目录、目录名、文件大小写、元数据与当前客户端设置。自动触发效果取决于环境和实际请求。

::: details 自测 · 每次任务都要扫描全部技能的正文吗？
通常先根据可用技能与任务选择，选中后才读正文，需要时才取参考资料。名称要能辨认任务，正文只写影响判断的约束。不同客户端和版本展示的初始信息会有差别。
:::

::: details 面试追问 · 如何发现一个技能误触发？
准备三组请求。明确需要审查的应定位问题，相邻任务如“只解释 stream 的语法”不应进入完整审查，明确“只读”的任务不应改文件。同时检查输出依据、行为范围和成本，不能仅靠报告中出现技能名称断定有效。
:::

## 自己动手

把前面的 `limit` 改成 1，只让 `test-design` 设计一个最小反例，不要运行测试。接着独立给出预期，再对照审查结论。

::: details 参考解法与验收
只需 04 属于 Bob、03 属于 Alice，04 更近。Alice 请求一条，错误实现返回空页，应返回 03。只完成设计时，记录“预期失败，尚未运行”。真正执行后再补实际结果与版本。
:::

**Skills、MCP 与研发自动化** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Codex Skills 发现与调用](https://learn.chatgpt.com/docs/build-skills) · [项目指令](./rules) · [AI 审查](./review)
