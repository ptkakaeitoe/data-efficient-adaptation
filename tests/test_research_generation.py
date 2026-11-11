"""Playground model selection and lifecycle checks, without real model loading."""
import json
import sys
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.research import api, generation, worker


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(api.router)
    monkeypatch.setattr(generation, 'model_path', lambda role: f'/models/{role}')
    monkeypatch.setattr(api, 'launch_research', lambda name, config: {'name':name, 'config':config})
    return TestClient(app)


@pytest.mark.parametrize('model,label', [('smollm2','SmolLM2'),('qwen','Qwen')])
def test_generate_selects_requested_model(client, model, label):
    response=client.post('/api/research/generate', json={'model':model,'prompt':'Say hello'})
    assert response.status_code == 202
    assert response.json()['config'] == {'task':'generate','model':model,'run_id':None,'prompt':'Say hello','context':'','max_tokens':256}
    assert label in response.json()['name']


@pytest.mark.parametrize('payload', [
    {'model':'unknown','prompt':'Hello'}, {'prompt':'   '}, {'prompt':''},
    {'prompt':'x'*6001}, {'prompt':'Hello','context':'x'*6001},
    {'prompt':'Hello','max_tokens':0}, {'prompt':'Hello','max_tokens':1025},
    {'model':'qwen','prompt':'Hello','run_id':'run-test'},
])
def test_generate_rejects_invalid_requests(client, payload):
    assert client.post('/api/research/generate', json=payload).status_code == 422


def test_missing_model_is_reported_before_launch(client, monkeypatch):
    def missing(role):
        raise ValueError('Model is not installed')
    monkeypatch.setattr(generation,'model_path',missing)
    response=client.post('/api/research/generate',json={'model':'qwen','prompt':'Hello'})
    assert response.status_code==422 and 'not installed' in response.json()['detail']


def test_only_complete_existing_adapters_can_be_selected(tmp_path, monkeypatch):
    monkeypatch.setattr(generation,'RUNS',tmp_path)
    monkeypatch.setattr(generation,'model_path',lambda _: '/models/student')
    folder=tmp_path/'run-test'; folder.mkdir()
    (folder/'run.json').write_text(json.dumps({'condition':'repetition','status':'running'}))
    with pytest.raises(ValueError,match='completed'): generation.generation_target('smollm2','run-test')
    (folder/'run.json').write_text(json.dumps({'condition':'repetition','status':'completed'}))
    with pytest.raises(ValueError,match='missing its adapter'): generation.generation_target('smollm2','run-test')
    (folder/'adapters.safetensors').touch()
    assert generation.generation_target('smollm2','run-test') == ('/models/student',str(folder),'SmolLM2 · trained')
    with pytest.raises(ValueError,match='Invalid identifier'): generation.generation_target('smollm2','../run-test')


@pytest.fixture
def fake_mlx(monkeypatch):
    calls={}
    class Tokenizer:
        def apply_chat_template(self,messages,**kwargs):
            calls['messages']=messages
            return 'formatted prompt'
    def load(path,adapter_path=None):
        calls['path']=path; calls['adapter']=adapter_path
        return object(),Tokenizer()
    def stream_generate(*args,**kwargs):
        calls['generation']=kwargs
        yield SimpleNamespace(text='Hello ',finish_reason=None)
        yield SimpleNamespace(text='world',finish_reason='stop')
    monkeypatch.setitem(sys.modules,'mlx_lm',SimpleNamespace(load=load,stream_generate=stream_generate))
    monkeypatch.setitem(sys.modules,'mlx_lm.sample_utils',SimpleNamespace(make_sampler=lambda **kwargs:kwargs))
    monkeypatch.setattr(generation,'model_path',lambda role:f'/models/{role}')
    return calls


@pytest.mark.parametrize('model,role',[('smollm2','student'),('qwen','teacher')])
def test_worker_uses_model_and_free_prompt(model,role,fake_mlx):
    result=generation.generate_response({'model':model,'prompt':'Hello','max_tokens':32},lambda **fields:None,lambda:False)
    assert fake_mlx['path']==f'/models/{role}'
    assert fake_mlx['adapter'] is None
    assert fake_mlx['messages']==[{'role':'user','content':'Hello'}]
    assert fake_mlx['generation']['max_tokens']==32
    assert result['text']=='Hello world' and result['model']==model
    assert result['finish_reason']=='stop'


def test_source_text_uses_grounded_prompt(fake_mlx):
    generation.generate_response({'model':'qwen','prompt':'Capital?','context':'Capital is Naypyidaw.'},lambda **fields:None,lambda:False)
    prompt=fake_mlx['messages'][0]['content']
    assert 'using only the passage' in prompt and 'Capital is Naypyidaw.' in prompt


def test_generation_can_cancel_before_load_and_during_stream(fake_mlx):
    with pytest.raises(InterruptedError):
        generation.generate_response({'model':'qwen','prompt':'Hello'},lambda **fields:None,lambda:True)
    assert 'path' not in fake_mlx
    checks=iter([False,False,False,True])
    with pytest.raises(InterruptedError):
        generation.generate_response({'model':'qwen','prompt':'Hello'},lambda **fields:None,lambda:next(checks))


def test_worker_dispatches_generation(monkeypatch):
    monkeypatch.setattr(generation,'generate_response',lambda config,*args:{'text':config['prompt']})
    assert worker.execute({'id':'fixture','config':{'task':'generate','model':'qwen','prompt':'Hello'}})=={'text':'Hello'}
