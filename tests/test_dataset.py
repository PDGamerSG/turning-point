from turning_point.dataset import Example, read_jsonl, write_jsonl


def test_round_trip(tmp_path):
    talk = [{"role": "user", "content": "caf\u00e9\n\u2028 line"}]
    made = [Example("whole", "export_job", seed, 1, talk, "DONE") for seed in range(3)]
    write_jsonl(tmp_path / "a.jsonl", made)
    assert read_jsonl(tmp_path / "a.jsonl") == made
