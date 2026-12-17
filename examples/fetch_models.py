"""只下载固定版本公开模型，合计约 321 MB。没有上传文档或调用付费 API。"""
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

from rag.neural import CACHE, FILES, valid


def fetch(name, rev, part, digest):
    target = CACHE / rev / Path(part).name
    if valid(target, digest):
        print("已校验", name, part)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/Xenova/{name}/resolve/{rev}/{part}"
    with NamedTemporaryFile(dir=target.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
            response.raise_for_status()
            with tmp.open("wb") as out:
                for block in response.iter_bytes():
                    out.write(block)
        if not valid(tmp, digest):
            raise ValueError("下载校验不匹配")
        tmp.replace(target)
        print("已下载", name, part)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    for key, (revision, vocab, graph) in FILES.items():
        fetch(key, revision, "tokenizer.json", vocab)
        fetch(key, revision, "onnx/model_quantized.onnx", graph)
