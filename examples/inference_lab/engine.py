"""两种明确分开的后端。默认不加载模型。"""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

# SmolLM2-135M-Instruct。只核验公开版本中的配置、分词器和选择的单份权重。
REVISION = "12fd25f77366fa6b3b4b768ec3050bf629380bac"
DIGEST = {
    "config.json": "8eb740e8bbe4cff95ea7b4588d17a2432deb16e8075bc5828ff7ba9be94d982a",
    "tokenizer.json": "9ca9acddb6525a194ec8ac7a87f24fbba7232a9a15ffa1af0c1224fcd888e47c",
    "model_int8.onnx": "a7c33f9ef85d06734cc9d1f943f7e2ba57c77e769df727f4d3e217d9f672b0cc",
    "model_q4.onnx": "933577110303a2964096d19b6f15d3b4639bef7f99481ac0b61d9f3ad72f392a",
}
QUESTION = "What is the capital of France?"


def checked(folder, name):
    path = folder / name
    if not path.is_file():
        raise FileNotFoundError(f"缺少 {name}，请核对本地样本目录")
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != DIGEST[name]:
        raise ValueError(f"{name} 和指定发布版本不一致")
    return path


# region estimate
def kv_bytes(tokens, *, layers=30, heads=3, width=64, item_bytes=4, requests=1):
    sizes = (tokens, layers, heads, width, item_bytes, requests)
    if any(type(n) is not int or n <= 0 for n in sizes):
        raise ValueError("每个维度都必须是正整数")
    return 2 * layers * heads * width * item_bytes * tokens * requests
# endregion estimate


class Replay:
    name = "lab-replay"
    source = "fixture"

    def encode(self, text):
        return list(text)

    def generate(self, ids, limit):
        chunks = ["本地", "回放", "完成"]
        for index, text in enumerate(chunks[:limit], 1):
            yield text, index, 0
        yield None, min(limit, len(chunks)), 0


class Local:
    source = "onnx-cpu"

    # region load
    def __init__(self, folder: Path, variant: str):
        if variant not in ("int8", "q4"):
            raise ValueError("未知的本机模型规格")
        config = json.loads(checked(folder, "config.json").read_text("utf-8"))
        tokenizer_file = checked(folder, "tokenizer.json")
        weights = checked(folder, f"model_{variant}.onnx")
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.name = f"lab-smol-{variant}"
        self.tokenizer = Tokenizer.from_file(str(tokenizer_file))
        self.stop = config["eos_token_id"]
        self.layers = config["num_hidden_layers"]
        self.size = weights.stat().st_size
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self.model = ort.InferenceSession(
            str(weights), sess_options=opts, providers=["CPUExecutionProvider"]
        )
    # endregion load

    # region tokenize
    def encode(self, text):
        if "<|" in text:
            raise ValueError("教学入口不接收模板控制标记")
        prompt = ("<|im_start|>system\nAnswer in one short sentence.<|im_end|>\n"
                  f"<|im_start|>user\n{text}<|im_end|>\n<|im_start|>assistant\n")
        return self.tokenizer.encode(prompt, add_special_tokens=False).ids
    # endregion tokenize

    # region infer
    def generate(self, ids, limit) -> Iterator[tuple[str | None, int, int]]:
        import numpy as np
        from tokenizers.decoders import DecodeStream

        decoder = DecodeStream(skip_special_tokens=True)
        cache = {
            f"past_key_values.{level}.{kind}": np.empty((1, 3, 0, 64), dtype=np.float32)
            for level in range(self.layers) for kind in ("key", "value")
        }
        past = 0
        window = ids
        count = 0
        for _ in range(limit):
            end = past + len(window)
            feed = {
                "input_ids": np.asarray([window], dtype=np.int64),
                "attention_mask": np.ones((1, end), dtype=np.int64),
                "position_ids": np.arange(past, end, dtype=np.int64)[None, :],
                **cache,
            }
            logits, *states = self.model.run(None, feed)
            cache = dict(zip(cache, states, strict=True))
            past = end
            next_id = int(logits[0, -1].argmax())
            if next_id == self.stop:
                break
            count += 1
            chunk = decoder.step(self.tokenizer, next_id)
            if chunk:
                yield chunk, count, sum(v.nbytes for v in states)
            window = [next_id]
        yield None, count, sum(v.nbytes for v in cache.values())
    # endregion infer


def load(variant="replay", folder=None):
    if variant == "replay":
        return Replay()
    return Local(Path(folder or Path(__file__).resolve().parents[1] / "data/smollm2"), variant)
