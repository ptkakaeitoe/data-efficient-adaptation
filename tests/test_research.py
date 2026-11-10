import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.research.data import audit_records, validate_qa
from backend.research.metrics import aggregate, paired_bootstrap, score_answer, summarize_runs
from backend.research.protocol import ProtocolRequest


def test_extractively_present_answer_does_not_permit_leaked_question():
    assert validate_qa({'question': 'Which city is the capital?', 'answer': 'Naypyidaw'}, 'Its capital is Naypyidaw.')['answer'] == 'Naypyidaw'
    for value in [{'question': 'Is Naypyidaw the capital?', 'answer': 'Naypyidaw'},
                  {'question': 'Which city is the capital?', 'answer': 'Bangkok'},
                  {'question': 'Which city is the capital?', 'answer': None}]:
        with pytest.raises(ValueError):
            validate_qa(value, 'Its capital is Naypyidaw.')


def test_metrics_follow_normalized_multiset_overlap():
    assert score_answer('The Yangon!', 'Yangon')['exact_match'] == 1
    assert score_answer('Yangon Yangon', 'Yangon')['token_f1'] == pytest.approx(2/3)
    assert score_answer('', 'Yangon')['token_f1'] == 0
    assert aggregate([score_answer('A', 'A'), score_answer('Mandalay', 'Yangon')])['exact_match'] == .5


def test_article_and_variant_leakage_are_rejected():
    row = {'id': 'a', 'title': 'Myanmar', 'split': 'train', 'answer': '1948', 'context': 'Independence in 1948.'}
    valid = {**row, 'id': 'b', 'title': 'Yangon', 'split': 'validation'}
    assert audit_records([row, valid], [], {'a'})['article_overlap']['train/validation'] == 0
    with pytest.raises(ValueError, match='leakage'):
        audit_records([row, {**valid, 'title': 'MYANMAR'}], [], {'a'})
    with pytest.raises(ValueError, match='limited training'):
        audit_records([row, valid], [{**valid, 'parent_id': 'b'}], {'a'})
    with pytest.raises(ValueError, match='changed source'):
        audit_records([row], [{**row, 'parent_id': 'a', 'answer': 'wrong'}], {'a'})


def test_budget_requires_identical_complete_batches():
    request = ProtocolRequest(dataset_id='qa-' + 'a'*12)
    assert request.token_budget // (request.block_size * request.batch_size) == 256
    with pytest.raises(ValueError, match='divisible'):
        ProtocolRequest(dataset_id='qa-' + 'a'*12, token_budget=4100)
    with pytest.raises(ValueError, match='distinct'):
        ProtocolRequest(dataset_id='qa-' + 'a'*12, seeds=[17,17])


def test_paired_uncertainty_rejects_missing_seeds_or_items():
    left = [{'seed': s, 'id': i, 'token_f1': 0.0} for s in [17,42] for i in ['a','b']]
    right = [{**r, 'token_f1': .5} for r in left]
    summary = paired_bootstrap(left, right, repetitions=100)
    assert summary['difference'] == .5
    assert summary['ci95'] == [.5,.5]
    with pytest.raises(ValueError, match='identical'):
        paired_bootstrap(left, right[:-1])


def test_pilots_and_failed_runs_do_not_enter_test_summary():
    runs = [{'condition':'repetition','status':'completed','seed':17,'test':{'exact_match':.5,'token_f1':.6}},
            {'condition':'repetition','status':'completed','seed':42,'validation':{'exact_match':1,'token_f1':1}},
            {'condition':'repetition','status':'failed','seed':2026,'test':{'exact_match':1,'token_f1':1}}]
    result = summarize_runs(runs)
    assert result[0]['runs'] == 1
    assert result[0]['exact_match'] == .5
    assert result[0]['exact_match_sd'] is None


def test_research_endpoints_do_not_accept_arbitrary_paths(tmp_path, monkeypatch):
    from backend import app as service, store
    from backend.research import api
    monkeypatch.setattr(store, 'RUNTIME', tmp_path/'studio')
    monkeypatch.setattr(api, 'DATASETS', tmp_path/'datasets')
    monkeypatch.setattr(api, 'PROTOCOLS', tmp_path/'protocols')
    monkeypatch.setattr(api, 'RUNS', tmp_path/'runs')
    with TestClient(service.app) as client:
        assert client.get('/api/research/state').status_code == 200
        assert client.get('/api/research/runs/..%2FREADME.md/predictions').status_code in (404,422)
        assert client.post('/api/research/run', json={'protocol_id':'../../README.md'}).status_code == 422
        assert client.post('/api/research/protocols', json={'dataset_id':'../../README.md'}).status_code == 422
        assert client.post('/api/research/answer', json={'question':'Which city?', 'context':'A valid passage long enough to read.', 'run_id':'../../README.md'}).status_code == 422
