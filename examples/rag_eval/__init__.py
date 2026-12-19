"""分层评测入口。"""
from .corpus import CASES, DAY, DOCS
from .pipeline import evaluate, lexical, summarize

__all__ = ["CASES", "DAY", "DOCS", "evaluate", "lexical", "summarize"]
