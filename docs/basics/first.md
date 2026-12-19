# 从 Java 方法到 Python 函数

有人把标题填成了 `"  部署手册  "`，也有人只敲了三个空格。我们希望去掉标题两端的空白，清理后如果一个字也没有，就显示“未命名”。

两种学法都可以从下面的例子开始。先预测输出，读到自测时展开核对。有电脑时，可以直接跳到[第一次打开工程](#第一次打开工程)，在 PyCharm 里边改边跑。

## 同一个需求，两种写法

::: code-group

<<< @/../examples/basics/b01_first.py [basics/b01_first.py]

```java [Java · 类中的方法]
static String titleOf(String raw) {
    String title = raw.trim();
    return title.isEmpty() ? "未命名" : title;
}
```

:::

两种写法对这两组普通空格输入给出相同的结果。Java 标签里展示的是方法定义，Python 例子末尾还调用了两次函数。

```text
部署手册
未命名
```

| 传给 raw 的字符串 | strip() 之后 | 条件结果 | 返回 |
|---|---|---|---|
| `"  部署手册  "` | `"部署手册"` | 真 | 清理后的标题 |
| `"   "` | `""` | 假 | `"未命名"` |

空字符串在条件中为假。只含空格的字符串仍有长度，所以**先清理，再判断**很关键。

## 从一行代码写到一个函数

先把函数拆开，看看清理字符串这一步改变了什么。

```python
raw = "  部署手册  "
print(repr(raw), repr(raw.strip()))
```

结果是 `'  部署手册  ' '部署手册'`。`repr` 把看不见的首尾空格包进引号里。保留第一行赋值，把第二行展开为一次判断。

```python
title = raw.strip()
if not title:
    title = "未命名"
print(title)
```

`print(title)` 与 `if` 左侧对齐，所以两个输入都会打印。把它向右缩进四个空格再运行，只有空标题才会打印。这是 Python 用缩进表示代码块的直接效果。

把判断封装成函数以后，调用者可以拿返回值去展示、保存或继续加工。下面是完整的展开写法。

```python
def title_of(raw: str) -> str:
    title = raw.strip()
    if not title:
        title = "未命名"
    return title


print(title_of("  部署手册  "))
print(title_of("   "))
```

| 代码 | 执行含义 |
|---|---|
| `def title_of` | 定义函数，名字通常用小写单词和下划线 |
| `raw: str` | 接收一个参数，标注预期为字符串 |
| `-> str` | 标注预期返回字符串，类似 Java 方法签名前的返回类型 |
| 行末的 `:` | 接下来是一个缩进的代码块 |
| `title if title else "未命名"` | 先判断中间的条件，再选择左边或右边的值 |

::: tip 一个可以亲自验证的差异
试着调用 `title_of(123)`。PyCharm 会提示类型问题。如果仍运行，解释器会进入函数，直到整数上没有 `strip` 才抛出 `AttributeError`。后面的 FastAPI 会读取类型注解并在调用前处理 HTTP 参数。那一步由框架完成。
:::

## 顺着解释器走一遍

1. 回到本章开头的精简写法。解释器遇到 `def` 时创建函数，把它绑定到 `title_of`。这时还没执行函数体。冒号下面缩进的两行属于函数，通常缩进四个空格。
2. 到第一个 `print` 时，先计算括号内的调用。`raw` 得到原始标题，`strip()` 返回去掉两端空白的**新字符串**。
3. `return` 把值交还调用者。`title if title else "未命名"` 先看条件，空串按假处理。运行窗口应先后出现 `部署手册` 和 `未命名`。

Java 的 `trim()` 和 Python 的 `strip()` 对部分 Unicode 空白处理不同。先用普通空格，再测试全角空格。以后写检索接口，空标题的处理规则就能复用。

::: details 自测 · 如果把判断写成 raw.strip() if raw else "未命名"，三个空格会得到什么？
会得到空字符串。条件检查的是原始输入，三个空格的长度为 3，所以选中了 `raw.strip()` 这一支。若把返回值交给 `print`，看到的就只是一行空白。
:::

## 第一次打开工程

网站会在原有章节之间补充新的练习。示例文件沿用原编号，请按代码窗口中的**完整文件名**查找。[前三篇运行入口](../reference#extension)列出了新实验和对应现象。

在 PyCharm 选择 **File → Open**，打开教程源码中的 `examples` 文件夹。如果手边只有网页，就[下载配套工程](/workshop.zip)并解压，打开其中的 `document-workshop`。选对目录时，你会直接看到 `basics`、`engineering`、`web` 和 `pyproject.toml`。

选择 Python 3.12 解释器。工程里已有 `.venv` 时可以直接选它，找不到时跟着[环境配置](./pycharm)创建。基础篇只依赖标准库，先不用安装 FastAPI。

展开 `basics`，右键 `b01_first.py` → **Run**，在底部 Run 面板看到两行输出。接着右键 `basics` → **New → Python File**，文件名填 `practice_title`。后面的练习写在这里，随时可以切回原文件对照。

## 第一个断点

点 `title = raw.strip()` 左边的行号槽，出现红点后右键文件选 **Debug**。看 Variables 里的 `raw`，点 Step Over 再看 `title`。点 Resume，会在第二次调用停下。若看到 `IndentationError`，检查函数体是否对齐，尤其是复制后混入的制表符。

## 自己动手

在 `practice_title.py` 独立写出两种版本，用同一组输入比较结果。

增加第三个输入 `"  Java  API  "`，先预测中间的两个空格是否还在。再把默认标题改成“草稿”。

::: details 展开参考解法与验收结果
中间的空格会保留。改动 `return` 的最后一个字符串，再加一行 `print(title_of("  Java  API  "))`。三行输出应为“部署手册”“草稿”和“Java  API”。把 `return` 写成 `print` 则调用方会收到 `None`，后续拼接标题会失败。
:::

延伸阅读 · [Python 函数定义](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#defining-functions)
