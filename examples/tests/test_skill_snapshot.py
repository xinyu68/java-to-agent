from try_skill_snapshot import Release, load, stamp


def test_release_scope(tmp_path):
    file = tmp_path / "payment.md"
    v1 = Release(1, stamp("检查"))
    v2 = Release(2, stamp("补充"))
    assert load(file, None, v1, can_read=True) == "denied"
    assert load(file, v1, v1, can_read=False) == "denied"
    file.write_text("检查", "utf8")
    assert load(file, v1, v1, can_read=True) == "检查"
    file.write_text("补充", "utf8")
    assert load(file, v1, v1, can_read=True) == "mismatch"
    assert load(file, v2, v1, can_read=True) == "changed"
    assert load(file, v2, v2, can_read=True) == "补充"
