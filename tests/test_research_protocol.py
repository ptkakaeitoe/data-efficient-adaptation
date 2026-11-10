import pytest
from backend.research.metrics import paired_bootstrap
from backend.research.runner import packed_training_data

class Tokenizer:
    def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=False):
        return [1, 2, 3] if len(messages) == 1 else [1, 2, 3, 4, 5]

def test_exact_budget_and_determinism():
    rows = [{"split":"train","question":"What is here?","context":"A place is here.","answer":"place"}]
    for condition in ("repetition", "augmentation", "full_data"):
        a = packed_training_data(Tokenizer(), rows, rows, {"token_budget":4096}, condition, 17)
        b = packed_training_data(Tokenizer(), rows, rows, {"token_budget":4096}, condition, 17)
        assert a == b
        assert len(a[0]) == len(a[1]) == 4097
        assert a[2]["supervised_tokens"] == sum(a[1][1:])

def test_bootstrap_primary_metric():
    rep = [{"seed":s,"id":i,"exact_match":0.0,"token_f1":0.5} for s in [17,42,2026] for i in ["a","b"]]
    aug = [{**r,"exact_match":1.0} for r in rep]
    primary = paired_bootstrap(rep, aug, repetitions=100, metric="exact_match")
    assert primary["difference"] == 1.0
    assert primary["ci95"] == [1.0,1.0]
    assert paired_bootstrap(rep, aug, repetitions=100)["difference"] == 0.0
    with pytest.raises(ValueError):
        paired_bootstrap(rep, aug, metric="accuracy")
