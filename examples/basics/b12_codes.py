import re

code = re.compile(r"DOC-(?P<number>[0-9]{3})")
note = "见 DOC-007 和 DOC-010"

print(code.match(note))
found = code.search(note)
if found is not None:
    print(found.group(0))
    print(found.group("number"))
print(code.findall(note))
print(code.fullmatch("DOC-007x"))
