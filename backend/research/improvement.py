"""Frozen validation-only parent-balanced augmentation; original studies untouched."""
from collections import Counter
from copy import deepcopy
import random
from statistics import mean
from backend.research.common import HOME, PROTOCOLS, ROOT, RUNS, digest, model_registry, now, read_json, write_json
from backend.research.data import load_dataset
from backend.research.protocol import get_protocol
from backend.research.runner import tokenize_example

BASE_PROTOCOL = 'exp-6996d73ccece'
SEEDS = [17, 42, 2026]
CANDIDATES = {
    'balanced_80': {'original_probability': .8, 'original_only_fraction': 0.0},
    'balanced_65': {'original_probability': .65, 'original_only_fraction': 0.0},
    'balanced_50': {'original_probability': .5, 'original_only_fraction': 0.0},
    'curriculum_80': {'original_probability': .8, 'original_only_fraction': .25},
}
METHODS = {'repetition': {'original_probability': 1.0, 'original_only_fraction': 0.0}, **CANDIDATES}
SOURCE_FILES = ('backend/research/runner.py', 'backend/research/metrics.py', 'backend/research/common.py',
                'backend/research/data.py', 'backend/research/protocol.py', 'backend/research/operation_lock.py',
                'backend/research/improvement.py', 'backend/research/runner_v2.py', 'scripts/research_improve.py')


def source_hashes():
    return {name: digest((ROOT / name).read_bytes()) for name in SOURCE_FILES}


def freeze_grid():
    base = get_protocol(BASE_PROTOCOL)
    config = base['config']
    data, originals, _ = load_dataset(config['dataset_id'])
    if model_registry().get('student') != config['student']:
        raise ValueError('Student registry differs from frozen original model')
    if data['id'] != 'qa-e873f9a0a191' or len(data['limited_ids']) != 40:
        raise ValueError('Expected fixed 40-parent dataset')
    if sum(r['split'] == 'validation' for r in originals) != 40:
        raise ValueError('Expected 40 validation examples')
    for name, value in config['runtime_source_sha256'].items():
        if digest((ROOT / 'backend/research' / name).read_bytes()) != value:
            raise ValueError(f'Original runtime changed: {name}')
    sources = source_hashes()
    protocols = {}
    for name, strategy in METHODS.items():
        candidate = deepcopy(config)
        candidate.update(name='Improvement validation: ' + name, stage='pilot', seeds=SEEDS,
                         conditions=['repetition' if name == 'repetition' else 'augmentation'],
                         augmentation_original_probability=strategy['original_probability'],
                         improvement_strategy={'name': name, **strategy},
                         improvement_source_sha256=sources, limited_ids=sorted(data['limited_ids']),
                         original_protocol_id=BASE_PROTOCOL, development_only=True,
                         parent_sampling='Uniform sorted limited parent IDs, Random(seed); independent treatment and variant RNGs.',
                         curriculum_boundary='Treatment decided at example start; original crossing 25% boundary completed.',
                         evaluation='Only existing 40 validation items. Old test80 excluded from tuning and confirmation.',
                         checkpoint_rule='Final fixed-budget adapter, no early stopping; development validation only.')
        identifier = 'exp-' + digest(candidate)[:12]
        record = {'id': identifier, 'registered_at': now(), 'config': candidate, 'config_sha256': digest(candidate)}
        path = PROTOCOLS / (identifier + '.json')
        if not path.exists():
            write_json(path, record)
        protocols[name] = identifier
    names = list(METHODS)
    order = []
    for index, seed in enumerate(SEEDS):
        order.extend({'method': name, 'protocol_id': protocols[name], 'condition': 'repetition' if name == 'repetition' else 'augmentation', 'seed': seed} for name in names[index:] + names[:index])
    spec = {'schema_version': 1, 'protocols': protocols, 'order': order, 'seeds': SEEDS,
            'candidate_grid': CANDIDATES, 'source_sha256': sources,
            'selection': 'Mean validation exact match, then mean token F1, then lower planned synthetic exposure (curriculum .15, balanced80 .20, balanced65 .35, balanced50 .50), then candidate name.',
            'baseline_rule': 'Select among four augmentation candidates; report comparison against newly run repetition regardless of outcome.',
            'isolation': 'Fresh process per condition and seed; rotated order; model_operation lock.',
            'test_policy': 'Previously seen test80 never used. New untouched holdout stays sealed throughout development.'}
    grid_id = 'improve-' + digest(spec)[:12]
    path = HOME / 'improvements' / grid_id / 'grid.json'
    if not path.exists():
        write_json(path, {'id': grid_id, 'frozen_at': now(), 'spec': spec, 'spec_sha256': digest(spec)})
    return read_json(path)


def get_grid(grid_id):
    import re
    if not re.fullmatch(r'improve-[a-f0-9]{12}', grid_id):
        raise ValueError('Invalid grid identifier')
    grid = read_json(HOME / 'improvements' / grid_id / 'grid.json')
    if digest(grid['spec']) != grid['spec_sha256']:
        raise ValueError('Frozen grid changed')
    return grid


def validate_protocol(protocol):
    config = protocol['config']
    if config.get('stage') != 'pilot' or not config.get('development_only'):
        raise ValueError('Improvement runner is validation-only')
    if config.get('improvement_source_sha256') != source_hashes():
        raise ValueError('Runtime changed after freeze; register new grid')
    strategy = config.get('improvement_strategy', {})
    name = strategy.get('name')
    if name not in METHODS or strategy != {'name': name, **METHODS[name]}:
        raise ValueError('Unknown frozen strategy')
    expected = {'token_budget': 262144, 'block_size': 512, 'batch_size': 2, 'rank': 8,
                'learning_rate': 1e-4, 'seeds': SEEDS, 'dataset_id': 'qa-e873f9a0a191'}
    if any(config.get(key) != value for key, value in expected.items()):
        raise ValueError('Fixed comparison settings changed')
    if config['student'] != model_registry().get('student'):
        raise ValueError('Student registry changed')


def packed_training_data(tokenizer, originals, variants, config, condition, seed):
    parent_rng = random.Random(seed)
    treatment_rng = random.Random(f'{seed}:treatment-v2')
    variant_rng = random.Random(f'{seed}:variant-v2')
    train = sorted((r for r in originals if r['split'] == 'train'), key=lambda r: r['id'])
    if not train or len({r['id'] for r in train}) != len(train):
        raise ValueError('Unique training parents required')
    parents = {r['id']: r for r in train}
    grouped = {pid: [] for pid in parents}
    for row in variants:
        pid = row.get('parent_id')
        if pid not in parents or row['split'] != 'train':
            raise ValueError('Variant outside training parents')
        if row['context'] != parents[pid]['context'] or row['answer'] != parents[pid]['answer']:
            raise ValueError('Variant changed passage or answer')
        grouped[pid].append(row)
    for rows in grouped.values():
        rows.sort(key=lambda r: r['id'])
    encoded = {r['id']: tokenize_example(tokenizer, r) for r in train + variants}
    strategy = config['improvement_strategy']
    budget = config['token_budget']
    boundary = int(budget * strategy['original_only_fraction'])
    tokens, masks, draws = [], [], []
    counts, exposure = Counter(), Counter()
    while len(tokens) < budget + 1:
        parent = parent_rng.choice(train)
        pid, start = parent['id'], len(tokens)
        requested = condition == 'augmentation' and start >= boundary and treatment_rng.random() >= strategy['original_probability']
        available = grouped[pid]
        row = variant_rng.choice(available) if requested and available else parent
        ids, mask = encoded[row['id']]
        if not ids:
            raise ValueError('Empty encoded example')
        tokens.extend(ids)
        masks.extend(mask)
        kind = 'variant' if row is not parent else 'original'
        counts[kind] += 1
        used = max(0, min(len(tokens), budget) - min(start, budget))
        exposure[kind] += used
        draws.append({'parent_id': pid, 'example_id': row['id'], 'kind': kind,
                      'start_token': start, 'encoded_tokens': len(ids), 'processed_input_tokens': used,
                      'variant_requested': requested, 'fallback_no_variant': bool(requested and not available)})
    return tokens[:budget + 1], masks[:budget + 1], {
        'original_examples_drawn': counts['original'], 'variant_examples_drawn': counts['variant'],
        'original_input_tokens': exposure['original'], 'variant_input_tokens': exposure['variant'],
        'synthetic_input_fraction': exposure['variant'] / budget,
        'supervised_tokens': sum(masks[1:budget + 1]), 'stream_sha256': digest(tokens[:budget + 1]),
        'parent_sequence_sha256': digest([d['parent_id'] for d in draws]),
        'parent_draw_counts': dict(Counter(d['parent_id'] for d in draws)),
        'sampling_draws': draws, 'curriculum_boundary_tokens': boundary}


def select_candidate(records):
    summaries = []
    for name, strategy in METHODS.items():
        rows = [r for r in records if r['method'] == name]
        if sorted(r['seed'] for r in rows) != sorted(SEEDS):
            raise ValueError('Selection requires every candidate and all three baseline seeds')
        if any(r['status'] != 'completed' or r['validation']['n'] != 40 or 'test' in r for r in rows):
            raise ValueError('Selection requires completed validation-only runs')
        summaries.append({'method': name, 'exact_match': mean(r['validation']['exact_match'] for r in rows),
                          'token_f1': mean(r['validation']['token_f1'] for r in rows),
                          'planned_synthetic_fraction': (1 - strategy['original_probability']) * (1 - strategy['original_only_fraction']),
                          'runs': rows})
    selected = sorted((r for r in summaries if r['method'] != 'repetition'), key=lambda r: (-r['exact_match'], -r['token_f1'], r['planned_synthetic_fraction'], r['method']))[0]
    baseline = next(r for r in summaries if r['method'] == 'repetition')
    return {'selected_method': selected['method'], 'validation_only': True, 'summaries': summaries,
            'exact_match_difference_vs_repetition': selected['exact_match'] - baseline['exact_match'],
            'token_f1_difference_vs_repetition': selected['token_f1'] - baseline['token_f1'],
            'beats_repetition_primary': selected['exact_match'] > baseline['exact_match']}


def summarize_grid(grid_id):
    grid = get_grid(grid_id)
    records = []
    for run in grid['spec']['order']:
        identifier = f"{run['protocol_id']}-{run['condition']}-{run['seed']}"
        record = read_json(RUNS / identifier / 'run.json')
        if record['protocol_id'] != run['protocol_id'] or record['seed'] != run['seed']:
            raise ValueError('Run identity mismatch')
        records.append({'method': run['method'], **record})
    result = {'grid_id': grid_id, 'selected_at': now(), **select_candidate(records)}
    path = HOME / 'improvements' / grid_id / 'selection.json'
    if path.exists():
        return read_json(path)
    write_json(path, result)
    return result
