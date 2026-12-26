# region strip
title = "  接口  说明  "
clean = title.strip()
print("[" + title + "]")
print("[" + clean + "]")
# endregion strip

# region sides
title = "  目录  "
print(repr(title.lstrip()))
print(repr(title.rstrip()))
print(repr(title.strip()))
# endregion sides

# region prefix
heading = "# 目录 #"
print(heading.removeprefix("# "))
print(heading.removesuffix(" #"))
print(heading.strip("# "))
print(" 目录".removeprefix("# "))
# endregion prefix

# region search
title = "接口设计与接口测试"
print("接口" in title)
print(title.startswith("接口"))
print(title.endswith("测试"))
print(title.count("接口"))
print(title.find("接口"))
print(title.find("接口", 1))
print(title.find("缓存"))
# endregion search

# region replace
title = "接口设计与接口测试"
print(title.replace("接口", "API"))
print(title.replace("接口", "API", 1))
print(title)
# endregion replace

# region case
name = "Guide.MD"
print(name.endswith(".md"))
lower_name = name.lower()
print(lower_name)
print(lower_name.endswith(".md"))
print(name.upper())
print(name)
# endregion case

# region format
title = "接口设计"
pages = 5
print(f"《{title}》共 {pages} 页")
print(f"还有 {pages - 2} 页")
# endregion format

# region progress
done = 2
total = 3
percent = done / total * 100
print(f"进度 {percent:.2f}%")
print(f"进度 {percent:.0f}%")
print(percent)
# endregion progress
