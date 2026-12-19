"""在 PyCharm 右键运行。只有显式选择 TUTORIAL_PROVIDER 时才发一次真实请求。"""
import os

import httpx

from model_lab.providers import URLS, ask, credentials
from model_lab.replay import QUESTIONS, replay


def compare():
    with httpx.Client(transport=httpx.MockTransport(replay), trust_env=False) as client:
        for api in URLS:
            print("离线模拟", api)
            for case, question in QUESTIONS.items():
                result = ask(client, api, "offline", "demo", question, stream=case == "cut")
                print(case, result.state, result.tokens, result.doc_id)


if __name__ == "__main__":
    selected = os.getenv("TUTORIAL_PROVIDER", "").strip()
    if not selected:
        compare()
    elif selected in URLS:
        key, model = credentials(selected)
        print("真实模型，可能产生费用", selected)
        with httpx.Client(timeout=45, trust_env=False) as client:
            result = ask(client, selected, key, model, QUESTIONS["tool"])
            print(result.state, result.tokens, result.doc_id)
    else:
        raise ValueError("仅支持 responses、chat、anthropic")
