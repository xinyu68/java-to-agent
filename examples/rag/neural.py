"""读取固定版本的 ONNX 权重，默认不联网。"""
import hashlib
from pathlib import Path

import numpy as np

CACHE = Path.home() / ".cache" / "java-to-agent"
FILES = {
    "bge-small-zh-v1.5": (
        "75c43b069aac4d136ba6bc1122f995fedcfd2781",
        "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
        "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
    ),
    "bge-reranker-base": (
        "280bcc27a84e0b898c251e06fddb25171bd9b101",
        "48564c5c7d3fa64d85d95e65414a542385f88b0f128fd8d4163fd7a57f2be05c",
        "dd98f3e67837d23210a6b7550c08cced4f61845b940ac45be3565840a10f3244",
    ),
}


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


class Network:
    def __init__(self, name):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        rev, t_hash, m_hash = FILES[name]
        vocab = CACHE / rev / "tokenizer.json"
        graph = CACHE / rev / "model_quantized.onnx"
        if not valid(vocab, t_hash) or not valid(graph, m_hash):
            raise RuntimeError("请先运行 fetch_models.py 获取并校验权重")
        self.tokens = Tokenizer.from_file(str(vocab))
        self.tokens.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(graph), options, providers=["CPUExecutionProvider"])

    def run(self, *texts):
        encoding = self.tokens.encode(*texts)
        values = {"input_ids": encoding.ids, "attention_mask": encoding.attention_mask,
                  "token_type_ids": encoding.type_ids}
        feed = {i.name: np.array([values[i.name]], dtype=np.int64)
                for i in self.session.get_inputs()}
        return self.session.run(None, feed)[0]


class Models:
    def __init__(self):
        self.encoder = Network("bge-small-zh-v1.5")
        self.ranker = Network("bge-reranker-base")

    # region encode
    def encode(self, texts, query=False):
        prefix = "为这个句子生成表示以用于检索相关文章：" if query else ""
        rows = np.stack([self.encoder.run(prefix + text)[0, 0] for text in texts])
        if rows.ndim != 2 or rows.shape[1] != 512 or not np.isfinite(rows).all():
            raise ValueError("编码维度或数值异常")
        norms = np.linalg.norm(rows, axis=1, keepdims=True)
        if not np.isfinite(norms).all() or (norms == 0).any():
            raise ValueError("存在非法范数或零向量")
        return rows / norms
    # endregion encode

    def rank(self, query, texts):
        return [float(self.ranker.run(query, t).item()) for t in texts]
