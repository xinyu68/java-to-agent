# 函数、lambda 与闭包

三篇文档的标题是“部署”“API 文档”“问”。想把短标题排在前面，`len` 能算长度，`sorted` 能排序。怎么让排序的代码用上计算长度的函数，还能把标题原样留下来？

## 把函数交出去

`sorted` 有一个名叫 `key` 的参数。它接收一个函数，排序时会对每一项调用这个函数，用得到的值决定顺序。`key=len` 表示把 `len` 本身交给 `sorted`。

<<< @/../examples/basics/b14_wrapping.py#key [basics/b14_wrapping.py]

```text
['问', '部署', 'API 文档']
['部署', 'API 文档', '问']
```

| 原来的标题 | 排序时求出的值 | 排好后的位置 |
|---|---|---|
| `"部署"` | `len("部署")` 得到 2 | 第二个 |
| `"API 文档"` | `len("API 文档")` 得到 6，空格也算一个字符 | 第三个 |
| `"问"` | `len("问")` 得到 1 | 第一个 |

`sorted` 比较的是 2、6、1，最后放进新列表的仍然是原来的三个标题。第二行输出也说明原列表的顺序没有改变。

`len` 和 `len(titles)` 只差一对带参数的括号，交给 `key` 的东西却完全不同。

- `key=len` 把函数交出去。以后每拿到一个标题，就能调用它。
- `key=len(titles)` 会提前求出列表长度 3。排序时尝试把 3 当函数调用，会报 `TypeError: 'int' object is not callable`。

同理，`sorted(["ABC", "d"], key=str.lower)` 用小写的 `"abc"` 和 `"d"` 比较，得到 `['ABC', 'd']`。标题本身保留原来的大小写。

## lambda 是怎样的函数

现在每一项都是带标题和页数的字典，想按页数从少到多排列。可以先定义一个函数接收字典，返回里面的 `pages` 字段。

当这个函数只用一次、计算又很短时，还可以把它写在 `key=` 后面。`lambda row: row["pages"]` 创建一个没有单独取名的函数，叫作**匿名函数**。

| 读到的部分 | 含义 |
|---|---|
| `lambda` | 在这里创建一个函数 |
| `row` | 这个函数接收一个参数，每次拿到一条文档记录 |
| 冒号后面的 `row["pages"]` | 求出页数并返回，省去了 `return` |

<<< @/../examples/basics/b14_wrapping.py#lambda [basics/b14_wrapping.py]

```text
['索引', '复习', '部署']
True
```

`page_count` 和 `lambda row: row["pages"]` 都把第一项转成排序用的 5，后两项转成 2。页数相等时，“索引”仍然排在“复习”之前。Python 的排序会保留相同排序值之间的原始顺序，这叫作**稳定排序**。

最后一行 `a == b` 说明两种写法得到了相同的结果。Java 里常见的 `row -> row.getPages()` 也能传达同样的取值规则。Python 的 `lambda` 主体只能写一个表达式。逻辑需要多步处理或有独立业务含义时，用 `def` 起个名字通常更好读。

## 函数里面还可以定义函数

现在希望把标题两端的空格去掉，再加上书名号。负责清理的函数只在排版时使用，可以把它的定义写在 `display` 里面。这样写出来的 `clean` 叫作**内部函数**。

<<< @/../examples/basics/b14_wrapping.py#nested [basics/b14_wrapping.py]

```text
《目录》
```

先看缩进。`def clean` 和外层的 `return` 对齐，两行都属于 `display`。只有 `return text.strip()` 属于 `clean`。

1. 读到 `def display` 时，只定义外层函数。
2. 调用 `display(" 目录 ")` 时，才执行里面的 `def clean`。
3. `clean(title)` 把“目录”交回来，`display` 再加上书名号，交给外面的 `print`。

例子中 `clean` 是这次调用中的局部名字。在函数外直接写 `clean(" 目录 ")` 会报 `NameError`，因为外面没有这个名字。

## return 后面跟着函数名

函数能作为参数传进去，也能作为结果返回。下面的 `return clean` 没有调用括号，它会把刚定义好的函数交给外面。

<<< @/../examples/basics/b14_wrapping.py#return_function [basics/b14_wrapping.py]

```text
目录
索引
```

`cleaner = make_cleaner()` 完成时还没有任何标题被清理。外面的 `cleaner` 已经指向内部定义的函数，之后 `cleaner(" 目录 ")` 才会调用它。这个函数可以用很多次。

| 写法 | 括号在什么时候执行 | 最后拿到什么 |
|---|---|---|
| `return clean` | 外层返回时没有调用 `clean` | 函数，可以以后再调用 |
| `return clean(" 目录 ")` | 外层返回之前先调用 `clean` | 字符串 `"目录"` |

第二种情况如果再写 `cleaner("索引")`，相当于试图调用一个字符串。这个错误和前面的 `key=len(titles)` 原因相同。

## 闭包，外层函数返回以后，前缀在哪里

编辑页面要给标题加“草稿-”，对外展示则加“发布-”。标题每次都变，前缀只需要选一次。可以让外层函数接收前缀，返回一个已经知道前缀的内部函数。

当内部函数使用了外层函数中的局部变量，即使外层函数已经返回，内部函数仍然能访问它。这样的函数连同它保留的外层变量绑定，通常称作**闭包**。

<<< @/../examples/basics/b14_wrapping.py#closure [basics/b14_wrapping.py]

```text
草稿-目录
发布-目录
草稿-索引
```

| 代码 | 当前发生了什么 |
|---|---|
| `draft = make_label("草稿-")` | 创建一个 `label`，它能访问这次调用中的 `prefix` |
| `final = make_label("发布-")` | 再创建一个 `label`，这次的 `prefix` 是“发布-” |
| `draft(" 目录 ")` | 第一个函数接收标题，使用“草稿-” |
| `final(" 目录 ")` | 第二个函数接收同一个标题，使用“发布-” |
| `draft("索引")` | 又调用第一个函数，前缀仍然是“草稿-” |

`prefix` 来自创建函数时的外层调用，`title` 来自后来使用函数时的内层调用。把这两次调用分开看，就能解释为什么只传入一个标题也能得到带前缀的文字。

## 闭包里的值可以变化吗

前缀一直没有变化。换成一个计数器，每调用一次就要让计数加一。内部函数只读取外层的 `count` 时，可以直接读。要给这个名字重新赋值，需要先写 `nonlocal count`，告诉 Python 这次赋值要更新外层函数里的 `count`。

<<< @/../examples/basics/b14_wrapping.py#counter [basics/b14_wrapping.py]

```text
1
2
1
```

`a` 和 `b` 分别来自两次 `make_counter()` 调用，各自从 0 开始。前两次都是 `a()`，所以数字接着上一次增长。第三次是第一次调用 `b()`，它仍然从 1 开始。

这里省略 `nonlocal count` 会出现 `UnboundLocalError`。函数体给 `count` 赋了值，Python 会把它认作内部函数自己的局部名字。右边 `count + 1` 要先读取这个局部名字，却还没有给它初始值。

::: details 为什么在循环里创建两个函数，最后都变成了“发布”？
前面调用了两次 `make_label`，每次都有一个独立的 `prefix`。下面只有一次外层调用，`for` 循环给同一个局部名字 `prefix` 先后赋了两次值。`labels.append(label)` 把函数保存起来，等循环结束以后再调用。

<<< @/../examples/basics/b14_wrapping.py#captured [basics/b14_wrapping.py]

```text
发布-目录
发布-目录
```

两个内部函数都在真正执行时读取同一个 `prefix`。这时循环已经结束，最后一个值是“发布-”。闭包保留了读取外层变量的途径，没有在每次定义时自动把当时的文字复制一份。

让每个函数保留自己的前缀，可以沿用前面的 `make_label`，每一轮都调用一次它。

```python
def make_label(prefix):
    def label(title):
        return prefix + title

    return label


names = ["草稿-", "发布-"]
first, second = [make_label(p) for p in names]
print(first("目录"))
print(second("目录"))
```

```text
草稿-目录
发布-目录
```

循环里每调用一次 `make_label(p)`，就产生一份新的局部变量。两段程序只有创建函数的方式不同，调用方式完全一样。
:::

前缀可以被闭包记住，传进去的函数同样可以。下一章的[装饰器](./decorators)会用这个特点，给已有函数加上调用记录，同时保留它原来的返回结果。

延伸查阅 · [Python 3.12 lambda 表达式](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#lambda-expressions) · [排序与 key 函数](https://docs.python.org/zh-cn/3.12/howto/sorting.html#key-functions) · [nonlocal 语句](https://docs.python.org/zh-cn/3.12/reference/simple_stmts.html#the-nonlocal-statement) · [循环内的函数为什么用到了同一个值](https://docs.python.org/zh-cn/3.12/faq/programming.html#why-do-lambdas-defined-in-a-loop-with-different-values-all-return-the-same-result)
