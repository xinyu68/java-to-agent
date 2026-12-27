from try_multi_restart import replay


def test_pending_writes_cross_process():
    assert replay() == {"delivery": 2, "payment": 1, "report": 1}
