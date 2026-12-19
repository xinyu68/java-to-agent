# AGENTS.md 与项目级开发规范

一个仓库中有两套构建环境。存量 Java 服务必须兼容 JDK 8，AI 实验使用 JDK 21。你想让助手记住这个约定，结果它每次都把全部 Java 代码当作 Java 8。问题很可能出在**把一条局部约定写成了全局要求**。

## 先给每条约定找位置

| 你希望助手知道的事 | 放在哪里 | 为什么 |
|---|---|---|
| 回答优先用中文 | 个人配置中的全局指令 | 跨项目保持的习惯 |
| 本仓库保留旧客户端兼容 | 根目录 `AGENTS.md` | 多模块共同遵守 |
| 业务模块编译目标是 Java 8 | 模块构建文件与局部说明 | 只适用于该模块，证据是实际构建配置 |
| 本轮只读审查分页补丁 | 任务消息 | 下一次可能需要实现 |
| 昨天最后一次失败的断言 | 交接记录 | 修复后很快过期 |

### Codex 怎样发现项目说明

以下按 Codex 官方文档中的默认发现流程讲解。先取 Codex 主目录中的全局说明，再从项目根目录逐层走到本次**工作目录**。同一目录优先考虑非空的 `AGENTS.override.md`，然后是 `AGENTS.md`，再考虑配置的备用文件名。每层最多取一份。越靠近当前工作目录的项目说明排在后面，可以细化上层的约定。

默认合并大小上限由 `project_doc_max_bytes` 控制，官方文档给出的默认值为 32 KiB。大量日志、测试报告和长篇设计说明适合放在其他文件里，由指令说明什么时候读取。目录层级不会越过更高优先级的约束或授予新的系统权限。

<CodingLab mode="rules" />

实验里先选仓库根，再切换到 `business/`。勾选同目录覆盖文件，观察原本的模块说明是否仍然列出。这里演示的是加载时参与的文件。不要假设从根目录启动的会话会预读所有子目录说明。

## 设计一套小而可检查的规则

```text [示意目录，文件名按实际项目调整]
project/
├── AGENTS.md
├── business/
│   ├── AGENTS.md
│   └── pom.xml
├── ai/
│   ├── AGENTS.md
│   └── pom.xml
└── docs/
    └── decisions.md
```

根目录保留跨服务不变量。把“写优质代码”换成可检验的动作。

```markdown [根目录 AGENTS.md 节选]
- 变更任务列表时，同时核对 Java 入口和 Python 响应字段。
- 列表查询先限制用户范围，再排序和取页。
- 只读审查列触发数据、影响和测试依据。未运行的测试明确标记。
- 保留与任务无关的工作树修改。
```

在业务子目录补充“保持 JDK 8 兼容，运行 HistoryApplication 对应的测试”。AI 子目录保留自己的构建约定。即使项目指令已经声明版本，编译目标仍应由构建文件和测试保证。

::: details 下载包中的三份指令草案
以下材料保留普通模板文件名，打开下载包不会让它们自动成为项目约定。先填写适用内容，再合并到自己的练习工程。

<<< @/../examples/coding/templates/project-rules.md

<<< @/../examples/coding/templates/java-rules.md

<<< @/../examples/coding/templates/python-rules.md
:::

## 我怎样知道指令生效了

在新会话里指定练习项目和工作目录，发送下面的只读任务。

```text [规则核对]
不要改文件。列出你能确认的当前工作目录、项目级约定及来源。
只读检查两个 pom.xml。两个模块是否能使用 record？
区分已加载的指令、你主动查询的文档和从构建配置推断的事实。
```

再亲自对照 IDEA 的 Maven 模型与实际编译目标。回答里复述规则，只能说明助手能看到或检索到这些文字。检查它是否真的遵守，还要审查变更和运行对应测试。

## 换工具时迁移哪些部分

保留通用的架构说明、数据契约和验证入口。不同产品有各自的发现机制，切换时按相应文档调整。

| 工具 | 可查的项目入口 |
|---|---|
| Codex | [AGENTS.md 的发现与覆盖](https://developers.openai.com/codex/guides/agents-md/) |
| Claude Code | [CLAUDE.md 与项目记忆](https://code.claude.com/docs/en/memory) |
| GitHub Copilot | [仓库级 .github/copilot-instructions.md 与路径规则](https://docs.github.com/en/copilot/concepts/prompting-and-context/custom-instructions) |
| Cursor | [项目中的 .cursor/rules/](https://cursor.com/blog/agent-best-practices) |

::: details 自测 · 仓库根与业务目录都有说明，在根目录发起审查为什么漏了业务约束？
默认的查找终点是工作目录。若必须从仓库根工作，可在根说明里写清“改业务模块时读取该目录的开发约定”，并在审查时核实实际读取结果。只打开一个子目录文件并不能保证初始化时已加载子目录规则。
:::

::: details 面试追问 · 一条特别重要的规则怎样才能可靠执行？
把文字转成可执行的校验。例如 Java 8 兼容由对应 JDK 编译，字段白名单由响应结构测试验证。涉及系统访问范围时，使用真实的权限控制和隔离措施。指令用于告知预期。
:::

## 自己动手

在一个空白练习项目中用 IDEA 创建根目录和业务目录的两份说明，在本页实验里还原相同结构。假设业务目录增加一份只包含测试约定的覆盖文件，原普通说明中还有 JDK 8 规则。

::: details 参考解法与验收
同目录只取一份说明，JDK 8 文字可能随普通说明一起被遮住。把仍需要的约定保留在生效文件中，实际编译配置保持不变。再开一个会话，要求给出判断依据并核实测试环境。
:::

**上下文工程与项目知识管理** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Codex 项目指令](https://developers.openai.com/codex/guides/agents-md/) · [沙箱与实际访问范围](https://learn.chatgpt.com/docs/sandboxing)
