"""Research API: immutable datasets/protocols, isolated jobs, real result exports."""
import csv
import io
import sys
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response, FileResponse
from pydantic import BaseModel, Field

from backend import store
from backend.research.common import (DATASETS, PROTOCOLS, RUNS, ROOT, checked_directory,
                                     model_registry, read_json)
from backend.research.data import load_dataset
from backend.research.metrics import paired_bootstrap, summarize_runs
from backend.research.protocol import ProtocolRequest, create_protocol, get_protocol

router = APIRouter(prefix='/api/research', tags=['Research'])


def translate(task):
    try:
        return task()
    except (ValueError, FileNotFoundError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc


def documents(root, pattern):
    result = []
    for path in root.glob(pattern):
        if not path.resolve().is_relative_to(root.resolve()):
            continue
        try:
            result.append(read_json(path))
        except (ValueError, OSError):
            continue
    return result


@router.get('/state')
def state():
    from backend.app import reconcile
    reconcile()
    protocols = sorted(documents(PROTOCOLS, '*.json'), key=lambda r: r['registered_at'], reverse=True)
    runs = sorted(documents(RUNS, '*/run.json'), key=lambda r: r['completed_at'], reverse=True)
    return {'question': 'Under a fixed fine-tuning budget, does synthetic augmentation outperform repeating limited domain data?',
            'datasets': sorted(documents(DATASETS, '*/manifest.json'), key=lambda r: r['created_at'], reverse=True),
            'protocols': protocols, 'runs': runs,
            'jobs': [j for j in store.all_jobs() if j['kind'] == 'research'],
            'models': model_registry(), 'runtime_ready': (ROOT / '.venv-research/bin/python').is_file(),
            'summary': {p['id']: summarize_runs([r for r in runs if r['protocol_id'] == p['id']]) for p in protocols}}


@router.get('/literature')
def literature():
    path = ROOT / 'research/literature.json'
    return read_json(path) if path.exists() else {'references': []}


@router.get('/paper')
def paper():
    path = ROOT / 'research/Data_Efficient_Adaptation_Paper.docx'
    if not path.is_file():
        path = ROOT / 'research/Data_Efficient_Adaptation_Chapter_1.docx'
    if not path.is_file():
        raise HTTPException(404, 'No paper artifact is available yet')
    return FileResponse(path, filename=path.name, media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')


class PreparationRequest(BaseModel):
    dataset_id: str = Field(default='processed:wikipedia', max_length=200)
    train_articles: int = Field(default=160, ge=16, le=2000)
    validation_articles: int = Field(default=40, ge=8, le=100)
    test_articles: int = Field(default=80, ge=16, le=150)
    seed: int = Field(default=2026, ge=0, le=2**31 - 1)


def launch_research(name, config):
    from backend.app import launch
    executable = ROOT / '.venv-research' / 'bin' / 'python'
    if not executable.is_file():
        raise HTTPException(422, 'Install the research runtime first; see README')
    return launch('research', name, config)


@router.post('/prepare', status_code=202)
def prepare(request: PreparationRequest):
    from backend.research.data import candidate_records
    translate(lambda: candidate_records(request.dataset_id, 'train', 1, request.seed))
    return launch_research('Construct source-grounded QA and paraphrases', {'task': 'prepare', **request.model_dump()})


def dataset_manifest(identifier):
    return read_json(checked_directory(DATASETS, identifier) / 'manifest.json')


def load_records_dataset(identifier):
    manifest = dataset_manifest(identifier)
    if manifest.get('data_schema') == 'new_fact_augmentation_v1':
        from backend.research.quality import load_dataset as load_quality
        return load_quality(identifier)
    return load_dataset(identifier)


@router.post('/protocols', status_code=201)
def register(request: ProtocolRequest):
    manifest = translate(lambda: dataset_manifest(request.dataset_id))
    if manifest.get('data_schema') == 'new_fact_augmentation_v1':
        raise HTTPException(422, 'New-fact datasets require the fixed validation-only quality protocol. Select the existing recorded protocol, or use the matching first-pass or answer-anchored registration command in README.')
    return translate(lambda: create_protocol(request))


class RunRequest(BaseModel):
    protocol_id: str = Field(pattern=r'^exp-[a-f0-9]{12}$')
    condition: Literal['all', 'baseline', 'repetition', 'augmentation', 'full_data'] = 'all'
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


@router.post('/run', status_code=202)
def run(request: RunRequest):
    protocol = translate(lambda: get_protocol(request.protocol_id))
    if protocol['config'].get('engine') == 'mlx_quality_v1' and request.condition not in ('all', *protocol['config']['conditions']):
        raise HTTPException(422, 'Quality iteration supports only its registered repetition and augmentation conditions')
    if request.seed is not None and request.condition != 'baseline' and request.seed not in protocol['config']['seeds']:
        raise HTTPException(422, 'Choose a registered seed')
    return launch_research(f"{protocol['config']['stage'].title()} comparison · {request.condition}", {'task': 'run', **request.model_dump()})


@router.get('/datasets/{identifier}/records')
def records(identifier: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
            split: Literal['all', 'train', 'validation', 'test', 'variants', 'limited'] = 'all', q: str = Query('', max_length=200)):
    manifest, originals, variants = translate(lambda: load_records_dataset(identifier))
    rows = variants if split == 'variants' else originals
    if split == 'limited':
        rows = [r for r in rows if r['id'] in manifest['limited_ids']]
    elif split in ('train', 'validation', 'test'):
        rows = [r for r in rows if r['split'] == split]
    if q:
        rows = [r for r in rows if q.casefold() in ' '.join(r[k] for k in ('title', 'question', 'answer')).casefold()]
    return {'items': rows[offset:offset + limit], 'total': len(rows), 'offset': offset, 'limit': limit}


@router.get('/runs/{identifier}/predictions')
def predictions(identifier: str):
    directory = translate(lambda: checked_directory(RUNS, identifier))
    run = translate(lambda: read_json(directory / 'run.json'))
    split = 'validation' if run['stage'] == 'pilot' else 'test'
    return translate(lambda: read_json(directory / f'{split}_predictions.json'))


@router.get('/protocols/{identifier}/export')
def export(identifier: str, format: Literal['json', 'csv'] = 'json'):
    protocol = translate(lambda: get_protocol(identifier))
    runs = [r for r in documents(RUNS, '*/run.json') if r['protocol_id'] == identifier]
    summary = summarize_runs(runs)
    if format == 'csv':
        stream = io.StringIO()
        names = ['condition', 'seed', 'stage', 'processed_tokens', 'supervised_tokens', 'train_seconds', 'training_peak_memory_gb', 'peak_memory_gb', 'exact_match', 'token_f1', 'answer_nll']
        writer = csv.DictWriter(stream, fieldnames=names); writer.writeheader()
        for run in runs:
            metric = run.get('test') or run.get('validation') or {}
            writer.writerow({key: run.get(key, metric.get(key, '')) for key in names})
        return Response(stream.getvalue(), media_type='text/csv', headers={'Content-Disposition': f'attachment; filename="{identifier}.csv"'})
    paired = {}
    primary_paired = {}
    if protocol['config']['stage'] == 'main':
        values = {}
        for condition in ('repetition', 'augmentation'):
            values[condition] = [row for run in runs if run['condition'] == condition
                                 for row in read_json(RUNS / run['id'] / 'test_predictions.json')]
        if values['repetition'] and values['augmentation']:
            try:
                paired = paired_bootstrap(values['repetition'], values['augmentation'])
                primary_paired = paired_bootstrap(values['repetition'], values['augmentation'], metric='exact_match')
            except ValueError:
                paired = {'status': 'Awaiting a complete matched-seed comparison'}
                primary_paired = dict(paired)
    return {'protocol': protocol, 'runs': runs, 'summary': summary, 'paired_comparison': paired, 'primary_paired_comparison': primary_paired}


class AnswerRequest(BaseModel):
    run_id: str | None = Field(default=None, max_length=120)
    question: str = Field(min_length=3, max_length=300)
    context: str = Field(min_length=20, max_length=6000)


@router.post('/answer', status_code=202)
def answer(request: AnswerRequest):
    if request.run_id:
        directory = translate(lambda: checked_directory(RUNS, request.run_id))
        translate(lambda: read_json(directory / 'run.json'))
    return launch_research('Source-grounded answer', {'task': 'answer', **request.model_dump()})


class GenerateRequest(BaseModel):
    model: Literal['smollm2', 'qwen'] = 'smollm2'
    run_id: str | None = Field(default=None, max_length=120)
    prompt: str = Field(min_length=1, max_length=6000)
    context: str = Field(default='', max_length=6000)
    max_tokens: int = Field(default=256, ge=16, le=1024)


@router.post('/generate', status_code=202)
def generate(request: GenerateRequest):
    from backend.research.generation import generation_target
    if not request.prompt.strip():
        raise HTTPException(422, 'Enter a prompt')
    _, _, label = translate(lambda: generation_target(request.model, request.run_id))
    return launch_research(f'Generate · {label}', {'task': 'generate', **request.model_dump()})
