"""One practical new-fact augmentation iteration, separate from unrun grid."""
from copy import deepcopy
from collections import Counter
from backend.research.common import (DATASETS, PROTOCOLS, ROOT, digest, model_registry, now,
    read_json, read_lines, append_line, write_json, checked_directory, text_key)
from backend.research.data import LocalGenerator, load_dataset as load_original, parse_json, validate_qa
from backend.research.metrics import normalize_answer
from backend.research.protocol import get_protocol
from backend.research.improvement import packed_training_data as balanced_sample

BASE = 'qa-e873f9a0a191'
SCHEMA = 'new_fact_augmentation_v1'
ENGINE = 'mlx_quality_v1'
SOURCE_FILES = ['backend/research/quality.py', 'backend/research/quality_runner.py',
                'scripts/research_quality.py', 'backend/research/improvement.py',
                'backend/research/runner.py', 'backend/research/data.py', 'backend/research/common.py',
                'backend/research/metrics.py', 'backend/research/protocol.py']


def sources():
    return {p: digest((ROOT / p).read_bytes()) for p in SOURCE_FILES}


def audit(originals, variants, limited_ids):
    by_id = {r['id']: r for r in originals}
    limited_ids = set(limited_ids)
    if len(limited_ids) != 40 or any(by_id[i]['split'] != 'train' for i in limited_ids):
        raise ValueError('Expected same40 training parents')
    used_q = {text_key(r['question']) for r in originals}
    used_answers = {i: {normalize_answer(by_id[i]['answer'])} for i in limited_ids}
    for row in variants:
        pid = row.get('parent_id')
        if pid not in limited_ids or row['split'] != 'train':
            raise ValueError('Variant must be from limited training parents')
        parent = by_id[pid]
        for key in ('context', 'title', 'source_id', 'url', 'revision_id', 'source_sha256'):
            if row.get(key) != parent.get(key):
                raise ValueError('Variant changed provenance: ' + key)
        validate_qa(row, parent['context'])
        if text_key(row['question']) in used_q or normalize_answer(row['answer']) in used_answers[pid]:
            raise ValueError('Duplicate question or answer fact')
        if row.get('origin') != SCHEMA or row.get('verification') != 'same_teacher_blind_answer_match':
            raise ValueError('Missing explicit new-fact verification')
        used_q.add(text_key(row['question']))
        used_answers[pid].add(normalize_answer(row['answer']))
    counts = Counter(r['parent_id'] for r in variants)
    if any(n > 2 for n in counts.values()):
        raise ValueError('More than two variants per parent')
    return {'same_parent_context_and_provenance': True, 'limited_train_only': True,
            'new_answer_spans': True, 'accepted_variants': len(variants), 'augmented_parents': len(counts),
            'human_reviewed': 0, 'semantic_guarantee': False,
            'limitations': ['Same-teacher checks are correlated, not independent human or model verification.',
                            'Different answer spans do not guarantee wholly independent facts.']}


def prepare():
    base, originals, _ = load_original(BASE)
    spec = {'base_dataset': BASE, 'originals_sha256': base['originals_sha256'], 'data_schema': SCHEMA,
            'teacher': model_registry()['teacher'], 'max_accepted_per_parent': 2, 'max_attempts_per_parent': 4,
            'seed': 17, 'temperature': .65, 'max_generation_tokens': 140,
            'scope': 'Same40 limited training passages only; new answers, not paraphrases.',
            'generation_source_sha256': sources()}
    identifier = 'qa-' + digest(spec)[:12]
    directory = DATASETS / identifier
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'manifest.json').exists():
        return read_json(directory / 'manifest.json')
    write_json(directory / 'generation_plan.json', {'frozen_at': now(), 'specification': spec})
    # Copy original bytes unchanged; no student selection uses either test set.
    (directory / 'originals.jsonl').write_bytes((DATASETS / BASE / 'originals.jsonl').read_bytes())
    (directory / 'variants.jsonl').touch(exist_ok=True)
    variants = read_lines(directory / 'variants.jsonl')
    attempts = read_lines(directory / 'candidate_attempts.jsonl')
    generator = LocalGenerator(directory / 'generation_ledger.jsonl')
    limited = set(base['limited_ids'])
    train = sorted((r for r in originals if r['id'] in limited), key=lambda r: r['id'])
    for index, parent in enumerate(train):
        current = [r for r in variants if r['parent_id'] == parent['id']]
        done = {r['attempt'] for r in attempts if r['parent_id'] == parent['id']}
        for attempt in range(4):
            if len(current) >= 2:
                break
            if attempt in done:
                continue
            excluded = [parent, *current]
            avoid = [{'question': r['question'], 'answer': r['answer']} for r in excluded]
            prompt = ('Create ONE new factual question about a DIFFERENT fact in this passage. '
                      'Do NOT paraphrase any excluded question; use a different short answer. '
                      'The answer must be an EXACT substring copied from the passage, at most8 words. '
                      'Do not include the answer in the question. Return ONLY JSON with keys question and answer.\n\n'
                      f"Passage: {parent['context']}\nExcluded questions and answers: {avoid}")
            seed = int(digest({'parent': parent['id'], 'attempt': attempt, 'seed': 17})[:7], 16)
            raw = generator.ask(prompt, max_tokens=140, temperature=.65, seed=seed)
            record = {'parent_id': parent['id'], 'attempt': attempt, 'at': now(), 'prompt': prompt,
                      'output': raw, 'seed': seed, 'accepted': False}
            try:
                qa = validate_qa(parse_json(raw), parent['context'])
                if normalize_answer(qa['answer']) in {normalize_answer(r['answer']) for r in excluded}:
                    raise ValueError('Answer repeats original or accepted variant')
                if text_key(qa['question']) in {text_key(r['question']) for r in originals + variants}:
                    raise ValueError('Question duplicates original or accepted variant')
                check = generator.ask('Answer using ONLY the passage. Return ONLY the shortest exact answer span, '
                    'with no explanation or formatting. If unanswerable return UNANSWERABLE.\n\n'
                    f"Passage: {parent['context']}\nQuestion: {qa['question']}", max_tokens=45)
                record['blind_check_output'] = check
                if normalize_answer(check.strip().strip('"')) != normalize_answer(qa['answer']):
                    raise ValueError('Same-teacher blind answer disagrees')
                row = {**parent, **qa, 'id': digest({'parent': parent['id'], **qa})[:16],
                       'parent_id': parent['id'], 'origin': SCHEMA,
                       'verification': 'same_teacher_blind_answer_match',
                       'review_status': 'automatic_same_teacher_checked_not_human_reviewed'}
                variants.append(row); current.append(row)
                append_line(directory / 'variants.jsonl', row)
                record.update(accepted=True, variant_id=row['id'])
            except ValueError as exc:
                record['error'] = str(exc)
            append_line(directory / 'candidate_attempts.jsonl', record)
        print(f'New-fact augmentation {index+1}/40: {len(current)} accepted; total {len(variants)}', flush=True)
    check = audit(originals, variants, limited)
    ledger = read_lines(directory / 'generation_ledger.jsonl')
    manifest = {**base, 'id': identifier, 'created_at': now(), 'specification': spec,
                'data_schema': SCHEMA, 'engine': ENGINE, 'variants': len(variants),
                'augmented_parent_count': check['augmented_parents'], 'audit': check,
                'originals_sha256': digest((directory / 'originals.jsonl').read_bytes()),
                'variants_sha256': digest((directory / 'variants.jsonl').read_bytes()),
                'generation_calls': len(ledger), 'generation_seconds': sum(r['seconds'] for r in ledger),
                'generation_input_tokens': sum(r['input_tokens'] for r in ledger),
                'generation_output_tokens': sum(r['output_tokens'] for r in ledger),
                'label_origin': 'Local same-teacher-checked silver labels, new answer facts on original training passages.',
                'verification': 'Exact source span plus blind SAME-teacher answer consistency; no human semantic guarantee.'}
    write_json(directory / 'manifest.json', manifest)
    return manifest


def load_dataset(identifier):
    directory = checked_directory(DATASETS, identifier)
    manifest = read_json(directory / 'manifest.json')
    if manifest.get('data_schema') != SCHEMA:
        raise ValueError('Quality dataset schema required')
    for name in ('originals', 'variants'):
        if digest((directory / f'{name}.jsonl').read_bytes()) != manifest[f'{name}_sha256']:
            raise ValueError('Finalized data changed')
    originals, variants = read_lines(directory / 'originals.jsonl'), read_lines(directory / 'variants.jsonl')
    original, _, _ = load_original(BASE)
    if manifest['originals_sha256'] != original['originals_sha256'] or manifest['limited_ids'] != original['limited_ids']:
        raise ValueError('Original data or fixed limited IDs changed')
    audit(originals, variants, manifest['limited_ids'])
    return manifest, originals, variants


def freeze(dataset_id):
    data, _, _ = load_dataset(dataset_id)
    config = deepcopy(get_protocol('exp-6996d73ccece')['config'])
    config.update(dataset_id=dataset_id, name='One new-fact augmentation iteration', stage='pilot', seeds=[17],
                  conditions=['repetition', 'augmentation'], engine=ENGINE, data_schema=SCHEMA,
                  originals_sha256=data['originals_sha256'], variants_sha256=data['variants_sha256'],
                  limited_ids=data['limited_ids'], quality_source_sha256=sources(),
                  improvement_strategy={'name': 'new_fact_50', 'original_probability': .5, 'original_only_fraction': 0},
                  development_only=True, quality_iteration=1,
                  evaluation='Only original40 validation items; no original test80 or fresh holdout evaluation.',
                  label_validation='Exact span, distinct normalized answer, distinct question, same-teacher blind answer consistency.',
                  sampling='Uniform original40 parent RNG matched across conditions; independent variant/treatment RNGs; fallback to original.')
    identifier = 'exp-' + digest(config)[:12]
    path = PROTOCOLS / (identifier + '.json')
    if not path.exists():
        write_json(path, {'id': identifier, 'registered_at': now(), 'config': config, 'config_sha256': digest(config)})
    return read_json(path)


def validate_protocol(protocol):
    c = protocol['config']
    expected = {'engine': ENGINE, 'data_schema': SCHEMA, 'stage': 'pilot', 'seeds': [17],
                'token_budget': 262144, 'block_size': 512, 'batch_size': 2, 'rank': 8, 'learning_rate': 1e-4}
    if any(c.get(k) != v for k, v in expected.items()) or c['quality_source_sha256'] != sources():
        raise ValueError('Quality protocol settings or source changed')
    if c['student'] != model_registry()['student']:
        raise ValueError('Student registry changed')


# Same matched-parent sampler as unrun improvement.py; permits validated new answer spans.
import random
from backend.research.runner import tokenize_example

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
        if row['context'] != parents[pid]['context'] or row['answer'] not in parents[pid]['context']:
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

