"""直接运行仅回放合成任务。可选联网练习最多发出两次模型请求，可能计费。"""
import os

from coding.mini.agent import online, run


def show(report):
    ctx = report["context"]
    print("定位", ctx["file"], ctx["line"], "调用点", ctx["callers"])
    print("基线失败", len(report["baseline"]))
    for i, step in enumerate(report["steps"], 1):
        print("第", i, "轮", step["edit"], "失败", [f["test"] for f in step["failures"]])
    if report["steps"]:
        print(report["steps"][-1]["diff"].rstrip())
    print(report["status"])


if __name__ == "__main__":
    if os.getenv("CODING_LAB_LIVE") == "1":
        from openai import OpenAI

        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=15, max_retries=0,
                        base_url="https://api.openai.com/v1")
        show(run(online(client, os.environ["OPENAI_MODEL"])))
    else:
        report = run()
        show(report)
        assert report["status"] == "REVIEW_REQUIRED" and len(report["steps"]) == 2
