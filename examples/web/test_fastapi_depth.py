"""在 PyCharm 直接运行此 pytest 文件，每组实验有自己的应用、数据库或内存状态。"""

from importlib import import_module

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "f01_pipeline",
        "f04_contract",
        "f08_scope",
        "f11_boundary",
        "f11_overlap",
        "f12_blocks",
        "f13_relations",
        "f14_pool",
        "f15_race",
        "f17_resume",
        "f18_retry",
    ],
)
def test_depth(module):
    import_module(f"web.{module}").verify()
