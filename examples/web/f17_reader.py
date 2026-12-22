"""只处理本课约定的 JSON 事件。直接运行即可重放一次中断和重连。"""

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field


# region frames
def frames(lines: Iterable[str]) -> Iterator[tuple[str, str, dict]]:
    event, number = "", ""
    data = []
    for line in lines:
        if line == "":
            if data:
                payload = json.loads("\n".join(data))
                if not isinstance(payload, dict):
                    raise ValueError("事件内容应是对象")
                yield event, number, payload
            event, number, data = "", "", []
            continue
        name, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if name == "event":
            event = value
        elif name == "id":
            number = value
        elif name == "data":
            data.append(value)
    # 没有等到空行的最后一帧不交付。


# endregion frames


# region answer
@dataclass
class Answer:
    parts: list[str] = field(default_factory=list)
    complete: bool = False

    def receive(self, lines: Iterable[str]) -> None:
        if self.complete:
            return
        for event, number, payload in frames(lines):
            if event == "done":
                total = payload.get("total")
                if type(total) is not int or total != len(self.parts):
                    raise ValueError("结束计数不符")
                self.complete = True
                return
            word = payload.get("text")
            if event != "chunk" or not isinstance(word, str):
                raise ValueError("未知事件或缺少文本")
            if not number.isascii() or not number.isdecimal() or int(number) < 1:
                raise ValueError("需要正整数编号")
            index = int(number) - 1
            if index == len(self.parts):
                self.parts.append(word)
            elif index > len(self.parts):
                raise ValueError("中间有缺段")
            elif self.parts[index] != word:
                raise ValueError("同号内容不同")
            # 其余情况是完全相同的旧片段，不再追加。


# endregion answer


# region replay
if __name__ == "__main__":
    answer = Answer()
    one = 'id: 1\nevent: chunk\ndata: {"text":"找到"}\n\n'
    two = 'id: 2\nevent: chunk\ndata: {"text":"两篇"}\n\n'
    three = 'id: 3\nevent: chunk\ndata: {"text":"文档"}\n\n'
    end = 'event: done\ndata: {"total":3}\n\n'
    for wire in (one + two, two + three + end):
        answer.receive(wire.splitlines())
        print(len(answer.parts), "".join(answer.parts), answer.complete)
    assert answer.parts == ["找到", "两篇", "文档"] and answer.complete
# endregion replay
