"""只支持本教程约定的三类事件。输入是 iter_lines() 返回的行与相对时间。"""
import json


def frames(lines):
    kind, data = "", []
    for ms, line in lines:
        if line.startswith(":"):
            continue
        if line == "":
            if data:
                yield ms, kind, json.loads("\n".join(data))
            kind, data = "", []
        elif line.startswith("event:"):
            kind = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].lstrip())


def consume(lines, history):
    parts, first = [], None
    for ms, kind, data in frames(lines):
        if kind == "chunk" and data.get("text"):
            if first is None:
                first = ms
            parts.append(data["text"])
        elif kind == "failed":
            return "失败", first
        elif kind == "done" and parts:
            history.append("".join(parts))
            return "已保存", first
        else:
            return "协议错误", first
    return "中断", first


start = [(10, ": ping"), (10, ""), (35, "event: chunk"),
         (35, 'data: {"text":"支持"}'), (40, "")]
failure = [(50, "event: failed"), (50, 'data: {"code":502}'), (50, "")]
success = [(60, "event: done"), (60, 'data: {"doc_id":7}'), (60, "")]

if __name__ == "__main__":
    saved = []
    for tail in [failure, [], success]:
        print(consume(start + tail, saved), saved)
