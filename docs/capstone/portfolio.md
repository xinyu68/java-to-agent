# 整理可复现的 AI 开源项目

假设一位同事只有五分钟，他打开项目时看不到你的开发机，也不知道你调试过哪些分支。他最需要的是一个能复现的输入，以及判断输出是否正确的方法。

## README 开头先给一个可核对的承诺

```markdown
# ReconcileAI 智能对账工作台

输入一笔教学订单和排查时刻，输出当时可见的流水、适用条款与建议。
示例只处理合成数据，不执行补账。

使用 Python 3.12 在 PyCharm 打开 document-workshop。
安装根目录 requirements.txt，运行 main_reconcile.py。
打开本机 8022，查询 REC-017。
10:05 应显示等待并提示 10:15 起复查，10:12 应显示对齐。
不配置模型服务即可运行。真实模型与容器联调为选修。
```

不要只写「支持 RAG 和 Agent」。把运行入口、前置条件、输入、预期、成本和业务边界写在一起。即使读者不懂框架也能判断是否跑对了。

## 给维护者的三张图

**架构图**先画系统边界。浏览器只访问 FastAPI，Java 读取一份版本化只读快照，数据库不暴露给浏览器。完整组件关系见[架构设计](./architecture)。

**时序图**记录一轮实际交互。箭头旁写出真正跨边界的关键字段。

```text [等待人工复核的时序]
操作人 → 工作台       REC-018，10:20
工作台 → 调查图       有效身份、时刻和模式
调查图 → Java         订单、时刻、快照版本、traceparent
Java → 调查图         BZ-018，9000 分
调查图 → 规则库       R03，教学日与租户
调查图 → 任务记录     差额 1000 分，WAITING_REVIEW
复核人 → 工作台       原 task_id 和复核意见
工作台 → 任务记录     REVIEWED，原金额与依据保留
```

**状态图**分别画事实和处理进度。`amount` 保持原样，处理进度从 `WAITING_REVIEW` 变为 `REVIEWED`。如果在复核时把事实改成 `matched`，就丢失了复核原因。

## 一条设计决策怎么写

| 内容 | 示例 |
|---|---|
| 问题 | 模型有时会遗漏流水号，如何让报告可追溯 |
| 约束 | 每笔有效证据必须出现，模型故障不能阻塞基础核对 |
| 选择 | 程序计算事实，模型只决定有限动作和版式，输出经过集合与状态校验 |
| 代价 | 自由表达能力受限，每类业务状态需要维护模板 |
| 复核方式 | 注入伪造证据，确认出现 fallback，并且只引用可信编号 |

把一次没有收益的实验也留下。比如六题检索里重排前后 Hit@3 都是 6/6，第一名却仍有错误。这比只保留最高分更有助于下一位开发者决定是否继续投入。

## 一份评测报告必须能解释失败

报告如果只保留一个绿色的“全部通过”，很难知道是没有失败，还是导出时丢了失败项。下面故意复制并改错一道题的期望值。原题要求 10:05 的 REC-017 处于 `wait`，副本却写成了 `matched`。系统本身完全不变。

`dataclasses.replace` 复制不可变题目，只替换一个字段。`patch.object` 在代码块内暂时把开发集换成副本，退出后自动恢复。每轮都调用 `evaluate.run`，再从导出的 JSON 读回结果。临时目录关闭后文件自动清理。

```python
import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from reconcile import evaluate

def export(folder, name):
    reports = evaluate.run("dev")
    file = Path(folder) / (name + ".json")
    file.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    for report in json.loads(file.read_text(encoding="utf-8")):
        errors = [(c["id"], c["reason"]) for c in report["cases"] if not c["ok"]]
        print(name, report["mode"], report["passed"], report["total"], errors)

with TemporaryDirectory() as folder:
    incorrect = replace(evaluate.DEV[0], expected="matched")
    with patch.object(evaluate, "DEV", [incorrect, *evaluate.DEV[1:]]):
        export(folder, "副本")
    export(folder, "恢复")
```

```text
副本 rules 19 20 [('dev-01', '状态')]
副本 workflow 19 20 [('dev-01', '状态')]
副本 agent 19 20 [('dev-01', '状态')]
恢复 rules 20 20 []
恢复 workflow 20 20 []
恢复 agent 20 20 []
```

分母不变，三种实现都在同一题失败。报告里的 `expected=matched`、`actual=wait` 把分歧精确到状态。回看原始可见时间，10:05 确实看不到 BZ-017，错的是改动过的答案。只改模型提示词没有理由解决这个问题。

## 一个能被复核的交付摘要

| 项目 | 本次记录 |
|---|---|
| 运行范围 | 2026-12-27，本机 Python 3.12，合成数据，离线选择器，未发付费模型请求 |
| 业务题 | 三种模式各 20/20、10/10。8 道冒烟题是开发集子集 |
| 路径题 | `routes-v1`，两组各 6 道。纯规则各 5/6，漏回放依据。其余两种各 6/6 |
| 耗时 | 本次开发题 Agent 中位 26.61 ms，最慢 dev-18 为 45.72 ms，不含排队和人工处理 |
| 检索 | 六个小样本，混合与重排均为 6/6，仍有“双扣”排第一出错 |
| 失败和回退 | 旧接口忽略 `review_only`，副本回退后从 4 笔回到 7 笔，重新应用后恢复 |
| 环境限制 | 服务进程和本机数据库已联调，容器整组启动、真实用户流量与供应商账单没有实测 |

示例工程中的 `reconcile/delivery.md` 保留相同口径。若用作作品说明，教程提供的实现、本人验证过的行为和个人新增设计需要分开列出。公开内容只保留教学数据与可解释的结果，移除账号、本机路径和凭据。

准备给同事交接时，可以对照[完整交付说明](../delivery/scope)，看看谁负责验收、哪些动作被排除、出了问题怎么退回。

**项目交付与独立开发验收 · 31 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
