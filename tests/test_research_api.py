"""Research HTTP contract checks using isolated fixtures, never live artifacts."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.research import api


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(api.router)
    return TestClient(app)


def test_record_filters_search_and_pagination(client, monkeypatch):
    rows = [dict(id=str(i), title=f'Article {i}', question='Which city?', answer='Yangon',
                 split='train' if i < 3 else 'test') for i in range(4)]
    variants = [{**rows[0], 'id': 'v1'}]
    monkeypatch.setattr(api, 'load_records_dataset', lambda _: ({'limited_ids': ['0']}, rows, variants))
    assert client.get('/api/research/datasets/qa-example/records?split=train&offset=1&limit=1').json()['items'] == [rows[1]]
    assert client.get('/api/research/datasets/qa-example/records?split=limited').json()['total'] == 1
    assert client.get('/api/research/datasets/qa-example/records?split=variants').json()['items'] == variants
    assert client.get('/api/research/datasets/qa-example/records?q=ARTICLE%203').json()['items'] == [rows[3]]
    assert client.get('/api/research/datasets/qa-example/records?q=absent').json()['total'] == 0
    assert client.get('/api/research/datasets/qa-example/records?offset=-1').status_code == 422


def test_export_primary_em_and_secondary_f1(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'RUNS', tmp_path)
    protocol = {'id': 'exp-example', 'config': {'stage': 'main'}}
    monkeypatch.setattr(api, 'get_protocol', lambda _: protocol)
    for condition, em, f1 in [('repetition', 0, .25), ('augmentation', 1, .75)]:
        folder = tmp_path / condition
        folder.mkdir()
        run = dict(id=condition, protocol_id='exp-example', condition=condition,
                   status='completed', stage='main', seed=17, supervised_tokens=123, training_peak_memory_gb=.456, test={'exact_match':em,'token_f1':f1})
        (folder / 'run.json').write_text(json.dumps(run))
        (folder / 'test_predictions.json').write_text(json.dumps([dict(id='q1',seed=17,exact_match=em,token_f1=f1)]))
    data = client.get('/api/research/protocols/exp-example/export').json()
    assert data['primary_paired_comparison']['metric'] == 'exact_match'
    assert data['primary_paired_comparison']['difference'] == 1
    assert data['paired_comparison']['metric'] == 'token_f1'
    assert data['paired_comparison']['difference'] == .5
    csv = client.get('/api/research/protocols/exp-example/export?format=csv')
    assert csv.status_code == 200 and 'text/csv' in csv.headers['content-type']
    assert 'exact_match,token_f1' in csv.text
    import csv as csv_module
    rows = list(csv_module.DictReader(csv.text.splitlines()))
    assert rows[0]['supervised_tokens'] == '123'
    assert rows[0]['training_peak_memory_gb'] == '0.456'


def test_pilot_export_never_claims_test_comparison(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'RUNS', tmp_path)
    monkeypatch.setattr(api, 'get_protocol', lambda _: {'config': {'stage': 'pilot'}})
    result = client.get('/api/research/protocols/exp-example/export').json()
    assert result['summary'] == []
    assert result['primary_paired_comparison'] == result['paired_comparison'] == {}


def test_missing_paper_is_explicit(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'ROOT', tmp_path)
    assert client.get('/api/research/paper').status_code == 404


def test_quality_records_dispatch_by_manifest(client, monkeypatch):
    import sys
    from types import SimpleNamespace
    row = dict(id='new', title='Fixture', question='Which year?', answer='1948', split='train', parent_id='original')
    monkeypatch.setattr(api, 'dataset_manifest', lambda _: {'data_schema':'new_fact_augmentation_v1'})
    monkeypatch.setitem(sys.modules, 'backend.research.quality', SimpleNamespace(load_dataset=lambda _: ({'limited_ids':['original']}, [], [row])))
    monkeypatch.setattr(api, 'load_dataset', lambda _: pytest.fail('Original loader must not process new-answer variants'))
    response = client.get('/api/research/datasets/qa-example/records?split=variants')
    assert response.status_code == 200 and response.json()['items'] == [row]


def test_quality_rejects_generic_registration_and_unregistered_condition(client, monkeypatch):
    monkeypatch.setattr(api, 'dataset_manifest', lambda _: {'data_schema':'new_fact_augmentation_v1'})
    monkeypatch.setattr(api, 'create_protocol', lambda _: pytest.fail('Generic registration forbidden'))
    result = client.post('/api/research/protocols', json={'dataset_id':'qa-'+'a'*12})
    assert result.status_code == 422 and 'fixed validation-only' in result.json()['detail']
    monkeypatch.setattr(api, 'get_protocol', lambda _: {'config':{'engine':'mlx_quality_v1','conditions':['repetition','augmentation'],'seeds':[17]}})
    monkeypatch.setattr(api, 'launch_research', lambda *args: pytest.fail('Unregistered condition cannot launch'))
    assert client.post('/api/research/run', json={'protocol_id':'exp-'+'a'*12,'condition':'baseline'}).status_code == 422
    assert client.post('/api/research/run', json={'protocol_id':'exp-'+'a'*12,'condition':'full_data'}).status_code == 422


def test_quality_worker_dispatches_only_registered_pair(monkeypatch):
    import sys
    from types import SimpleNamespace
    from backend.research import worker
    calls = []
    def fake_run(protocol, condition, seed, *args):
        calls.append((condition, seed))
        return {'id':condition}
    monkeypatch.setitem(sys.modules, 'backend.research.quality_runner', SimpleNamespace(run_condition=fake_run))
    monkeypatch.setattr(worker, 'get_protocol', lambda _: {'id':'fixture','config':{'engine':'mlx_quality_v1','conditions':['repetition','augmentation'],'seeds':[17]}})
    monkeypatch.setattr(worker.store, 'get', lambda _: {'cancel_requested':False})
    result = worker.execute({'id':'fixture','config':{'task':'run','protocol_id':'fixture','condition':'all'}})
    assert calls == [('repetition',17),('augmentation',17)]
    assert result['run_ids'] == ['repetition','augmentation']
