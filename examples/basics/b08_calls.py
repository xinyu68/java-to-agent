# region start
def show_notice():
    print("正在读取目录")


print("开始")
show_notice()
print("结束")
# endregion start


# region pass_title
def show_title(title):
    print("《" + title + "》")


show_title("接口设计")
show_title("部署手册")
# endregion pass_title


# region returned
def clean_title(raw):
    return raw.strip()


title = clean_title("  部署手册  ")
print(title)
print(len(title))
# endregion returned


# region printed
def print_title(raw):
    print(raw.strip())


result = print_title("  部署手册  ")
print(result)
# endregion printed


# region local
def next_page(page):
    page = page + 1
    return page


page = 2
following = next_page(page)
print(page)
print(following)
# endregion local


# region modify
def mark_read(labels):
    labels.append("已读")


tags = ["教程"]
mark_read(tags)
print(tags)
# endregion modify


# region pair
def split_doc(text):
    parts = text.partition("\n")
    heading, separator, body = parts
    title = heading.removeprefix("# ")
    return title.strip(), body.strip()


doc = split_doc("# 目录\n 正文 ")
print(doc)
title, body = doc
print(title)
print(body)
# endregion pair


# region named
def page_label(title, page=1):
    return f"《{title}》第 {page} 页"


print(page_label("接口"))
print(page_label("接口", 3))
print(page_label("接口", page=3))
print(page_label(page=3, title="接口"))
# endregion named


# region isolated
def add_tag(tag, tags=None):
    if tags is None:
        result = []
    else:
        result = tags.copy()
    result.append(tag)
    return result


print(add_tag("Java"))
print(add_tag("Python"))
original = ["后端"]
print(add_tag("API", original))
print(original)
# endregion isolated
