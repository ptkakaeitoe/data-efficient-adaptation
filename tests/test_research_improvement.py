from copy import deepcopy
import random
import pytest
from backend.research.improvement import METHODS, SEEDS, packed_training_data, select_candidate
from backend.research.metrics import summarize_runs


class Tokenizer:
    def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=False):
        prompt = [1, 2, 3]
        if len(messages) == 1:
            return prompt
        length = 5 if 'variant' not in messages[0]['content'] else 11
        return prompt + [4] * (length - len(prompt))


def data():
    originals = [{'id': str(i), 'split': 'train', 'context': 'An answer.', 'answer': 'answer', 'question': 'Question?'} for i in range(40)]
    variants = [{**r, 'id': r['id'] + 'v', 'parent_id': r['id'], 'question': 'variant?'} for r in originals[:30]]
    return originals, variants


def sample(name, seed=17, budget=4096):
    originals, variants = data()
    config = {'token_budget': budget, 'improvement_strategy': METHODS[name]}
    return packed_training_data(Tokenizer(), originals, variants, config, 'repetition' if name == 'repetition' else 'augmentation', seed)


@pytest.mark.parametrize('name', list(METHODS))
def test_exact_budget_masking_determinism(name):
    tokens, masks, audit = sample(name)
    assert sample(name) == (tokens, masks, audit)
    assert len(tokens) == len(masks) == 4097
    assert audit['original_input_tokens'] + audit['variant_input_tokens'] == 4096
    assert audit['supervised_tokens'] == sum(masks[1:])
    assert masks[:3] == [0, 0, 0]
    assert masks[3] == 1
    for draw in audit['sampling_draws']:
        if draw['kind'] == 'variant':
            assert draw['example_id'] == draw['parent_id'] + 'v'


def test_parent_sequence_matched_despite_variable_lengths():
    rep = sample('repetition')[2]['sampling_draws']
    ids = sorted(str(i) for i in range(40))
    rng = random.Random(17)
    assert [r['parent_id'] for r in rep] == [rng.choice(ids) for _ in rep]
    for name in METHODS:
        draws = sample(name)[2]['sampling_draws']
        assert [r['parent_id'] for r in draws] == [r['parent_id'] for r in rep[:len(draws)]]


def test_curriculum_boundary_and_fallback():
    audit = sample('curriculum_80', budget=20000)[2]
    draws = audit['sampling_draws']
    assert all(d['kind'] == 'original' for d in draws if d['start_token'] < 5000)
    assert any(d['kind'] == 'variant' for d in draws if d['start_token'] >= 5000)
    assert any(d['fallback_no_variant'] for d in draws)
    assert all(d['kind'] == 'original' for d in draws if d['fallback_no_variant'])


def test_reject_variant_leakage():
    originals, variants = data()
    for mutation in ({'parent_id': 'not-training'}, {'context': 'wrong'}, {'answer': 'wrong'}, {'split': 'test'}):
        bad = deepcopy(variants)
        bad[0].update(mutation)
        with pytest.raises(ValueError):
            packed_training_data(Tokenizer(), originals, bad, {'token_budget': 100, 'improvement_strategy': METHODS['balanced_80']}, 'augmentation', 17)


def results():
    return [{'method': name, 'seed': seed, 'status': 'completed', 'validation': {'n': 40, 'exact_match': .5, 'token_f1': .6}}
            for name in METHODS for seed in SEEDS]


def test_fixed_tie_break_and_losing_outcome_retained():
    rows = results()
    for row in rows:
        if row['method'] == 'repetition':
            row['validation']['exact_match'] = .9
    result = select_candidate(rows)
    assert result['selected_method'] == 'curriculum_80'
    assert result['beats_repetition_primary'] is False
    assert len(result['summaries']) == 5
    assert result['exact_match_difference_vs_repetition'] == pytest.approx(-.4)
    assert summarize_runs(rows) == []


def test_em_precedes_f1_and_missing_seeds_rejected():
    rows = results()
    for row in rows:
        if row['method'] == 'balanced_50':
            row['validation'].update(exact_match=.51, token_f1=.51)
    assert select_candidate(rows)['selected_method'] == 'balanced_50'
    with pytest.raises(ValueError):
        select_candidate(rows[:-1])
    rows[0]['test'] = {}
    with pytest.raises(ValueError):
        select_candidate(rows)
