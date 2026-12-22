# 解析文本、网页、PDF 与 Word

同一条退款规则可能放在 Markdown、网页、PDF 或 Word 表格里。检索之前先做一次人工可读的对照。页面上有“仅限工作日”，提取后还有没有这几个字？如果解析就丢了条件，后续模型无法凭空补回来。

## 按格式选择读取方法

| 格式 | 首次尝试 | 保留的定位信息 |
|---|---|---|
| TXT、Markdown | `Path.read_text(encoding="utf-8-sig")`，保留标题标记 | 相对文件名、行号、标题 |
| HTML | 定位正文容器，去掉导航、脚本和页脚 | 来源地址、标题层级 |
| Word 的 DOCX | 按正文顺序依次读取段落或表格 | 标题、段落号、行列 |
| 文本 PDF | 逐页提取，人工检查多列顺序和页眉 | PDF 页序号、原文片段 |
| 扫描 PDF | 检查是否仅有图像，必要时独立 OCR | 页码、识别置信度与图片区域 |

## 同一句话的三种载体

以下脚本直接在内存中构造样本。HTML 只收集 p 标签内的文字，适合观察开始标签、结束标签和文字回调。真实站点需要按结构确定正文选择器。

<<< @/../examples/rag_labs/r05_loaders.py#basic [rag_labs/r05_loaders.py]

```text
审核通过后三个工作日内退回。
审核通过后三个工作日内退回。
审核通过后三个工作日内退回。
```

如果只遍历 `doc.paragraphs`，第三份资料就会漏掉。一般的 DOCX 可用 `iter_inner_content()` 按正文顺序处理段落与表格，嵌套表格还需额外遍历。

## 让读者能从 30 找回原来的单元格

在 PyCharm 打开 `rag_labs/r05_loaders.py`。先只看 `sample`，在纸上排好标题、15、30、附注。若把 `doc.paragraphs` 接上 `doc.tables`，附注就会跑到数字前面。先不展开下面的代码，试写一个生成器，让每次 `yield` 返回位置和文字。

::: details 顺序读取的参考实现
<<< @/../examples/rag_labs/r05_loaders.py#order [rag_labs/r05_loaders.py]

`BytesIO` 让样本经历一次真实 DOCX 写入和读取，不需准备本地文件。用 [iter_inner_content](https://python-docx.readthedocs.io/en/latest/api/document.html#docx.document.Document.iter_inner_content) 逐项判断类型。段落和表格分别计数，每张表的行列号从 1 重置。标题在 Word 中也是段落。
:::

运行脚本，前三行是上面的相同句子。最后一行展开后应是下表。看到 30 时，段落计数仍为 1。

| 位置 | 文字 |
|---|---|
| 段1 | 到账时限（分钟） |
| 表1行1列1 | 15 |
| 表1行2列1 | 30 |
| 段2 | 预售除外 |

运行 `tests/test_rag_practice.py` 的 `test_coordinates`。把标题改成两段，预期只有段落号变化。实际入库还应绑定文档 ID 和版本，切块时保留标题与适用条件。只拿到「30」无法判断单位，也不能把它用于预售。合并单元格、嵌套表格和修订内容不在本例覆盖范围。

## 有 PDF 文件时这样试

把一份自编的文本 PDF 放在练习脚本旁，命名为 `guide.pdf`。这段选做代码逐页保留位置。`enumerate` 从 1 开始，纸面印刷页码可能与文件页序号不同。

```python
from pathlib import Path
from pypdf import PdfReader

path = Path(__file__).with_name("guide.pdf")
for page_no, page in enumerate(PdfReader(path).pages, 1):
    text = (page.extract_text() or "").strip()
    print(page_no, len(text), text[:40] or "待检查图像或排版")
```

空文本要单独登记，不能当成成功入库。pypdf 不会替你识别图片里的文字。本章的格式实验独立于最终上传接口，后者只接受 TXT 与 Markdown。外部文件还需限制大小、类型和解析时间。

::: details 自测 · Word 里能看到规则，为什么读取到的段落是空的？
本例文字全部在表格单元格中。先检查 tables，再检查页眉、文本框或扫描图片等其他载体。
:::

::: details 面试追问 · 怎么防止解析库升级悄悄丢掉条款？
保留包含表格、扫描页、脚注和多列排版的合成样本。测试关键句是否出现、定位信息是否还对、空页是否正确告警。
:::

## PDF 有文字，为什么仍然漏了一整张表

一份三页附件的提取结果依次为 860 个字符、1 个字符、0 个字符。第 2 页抽出的唯一内容是页码，第 3 页可能是空白封底。用整份文件的总字符数当通过标准，扫描表就悄悄消失了。

把路由决策写成可检查的小函数。输入的 `has_image` 来自页面对象检查，`expected` 是该版式要求出现的列名。输出只决定下一步，不能凭命中列名确认所有数据行正确。

```python
def route(text, has_image, expected):
    text = (text or "").strip()
    if text and all(word in text for word in expected):
        return "抽查行列"
    return "检查图像区域" if has_image else "人工确认空白或异常"


print(route("CODE MINUTES", False, ["CODE", "MINUTES"]))
print(route("2", True, ["CODE", "MINUTES"]))
print(route("", False, []))
```

三页分别进入抽查、图像检查和人工确认。图片也可能只是商标，矢量绘制的文字还可能既提取不到、又没有图片对象。记录每页的决策及原因，让异常页进入复核队列。处理上传的 PDF 时还要限制页数、解压后资源和处理时长，在隔离的工作进程内执行。

下一节[扫描 PDF 与 Word 对照实验](./ocr)实际识别一份没有文字层的扫描附件。原始输入、识别框和失败样本都可在正文核对。

## 自己动手

在 PyCharm 中运行 `rag_labs/r05_loaders.py`。给 Word 加一个“退款”段落，再放入两行表格。比较只遍历 paragraphs 和读取表格的结果。

::: details 展开参考解法与验收结果
先调用 `doc.add_paragraph("退款")`，再用 `doc.add_table(2,1)`。只看段落会得到标题，逐行读单元格才能取得两条规则。
:::

**文档解析与数据处理** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [pypdf 文本提取](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) · [python-docx 文档对象](https://python-docx.readthedocs.io/en/latest/api/document.html) · [Python HTML 解析器](https://docs.python.org/3.12/library/html.parser.html)
