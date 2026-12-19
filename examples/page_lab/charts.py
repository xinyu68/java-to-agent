"""只处理 12×16 的黑白柱形缩略图，演示可手算的双路召回。"""

from collections import Counter
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Figure:
    key: str
    owner: str
    caption: str
    pixels: np.ndarray


def bars(*heights: int) -> np.ndarray:
    if len(heights) != 4 or not all(0 <= h <= 12 for h in heights):
        raise ValueError("需要四个 0 到 12 的高度")
    pixels = np.zeros((12, 16), dtype=np.uint8)
    for i, h in enumerate(heights):
        pixels[12 - h:, i * 4 + 1:i * 4 + 3] = 1
    return pixels


# region features
def features(pixels):
    if pixels.shape != (12, 16) or not np.isin(pixels, [0, 1]).all():
        raise ValueError("需要 12×16 二值图")
    heights = pixels.reshape(12, 4, 4).sum(axis=(0, 2)) / 2
    length = np.linalg.norm(heights)
    if length == 0:
        raise ValueError("空图没有方向")
    return heights / length
# endregion features


# region ranks
def rank(figures, owner, question, picture):
    visible = [f for f in figures if f.owner == owner]
    terms = set(question.split())
    vector = features(picture)
    matches = {f.key: len(terms & set(f.caption.split())) for f in visible}
    scores = {f.key: float(vector @ features(f.pixels)) for f in visible}
    words = sorted((k for k in matches if matches[k]), key=lambda k: (-matches[k], k))
    images = sorted((k for k in scores if scores[k] >= 0.99), key=lambda k: (-scores[k], k))

    votes = Counter()
    for route in [words, images]:
        for place, key in enumerate(route, 1):
            votes[key] += 1 / (10 + place)
    ranking = sorted(votes, key=lambda k: (-votes[k], k))
    joint = [k for k in ranking if k in words and k in images]
    return words, images, ranking, joint
# endregion ranks


def answer(figures, owner, joint):
    if len(joint) != 1:
        return "资料不足或候选不唯一"
    item = next((f for f in figures if f.owner == owner and f.key == joint[0]), None)
    if item is None:
        return "资料不足或候选不唯一"
    if not np.all(np.diff(features(item.pixels)) > 0):
        return "无法确认逐期上升"
    return f"{item.caption}，四根柱逐期升高 [{item.key}]"
