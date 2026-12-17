docs = {"A4": "退款申请审核通过后，资金将在三个工作日内原路退回。",
        "A5": "实物商品运输进度可以通过运单号查询。"}

for word in ["退款", "银行卡", "原路退回"]:
    matches = [key for key, body in docs.items() if word in body]
    print(word, matches)
