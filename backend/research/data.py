"""Source-grounded QA construction and train-only paraphrase augmentation."""
import json
import random
import re
import time
from collections import Counter
from pathlib import Path

from backend.datasets import dataset_path
from backend.research.common import (DATASETS, append_line, checked_directory, digest,
                                     model_path, model_registry, now, read_json, read_lines,
                                     text_key, write_json)
from backend.research.metrics import normalize_answer


def parse_json(text):
    match = re.search(r'\{.*\}', text, re.S)
    if not match:
        raise ValueError('Generator did not return a JSON object')
    value = json.loads(match.group())
    if not isinstance(value, dict):
        raise ValueError('Expected JSON object')
    return value


def validate_qa(value, context):
    question, answer = value.get('question'), value.get('answer')
    if not isinstance(question, str) or not isinstance(answer, str):
        raise ValueError('Missing question or answer')
    question, answer = question.strip(), answer.strip()
    if not (12 <= len(question) <= 240) or not question.endswith('?'):
        raise ValueError('Expected one short question')
    if not answer or len(answer.split()) > 12 or len(answer) > 100:
        raise ValueError('Answer must be a short extractive span')
    if re.search(r'[\u1000-\u109f\u4e00-\u9fff]', answer):
        raise ValueError('Keep reference answers in the English-language task scope')
    # Exact, case-sensitive source containment is auditable, but does not establish semantic correctness.
    if answer not in context or text_key(answer) in text_key(question):
        raise ValueError('Answer is absent from source or leaked in question')
    return {'question': question, 'answer': answer}


def candidate_records(dataset_id, split, count, seed):
    path, info = dataset_path(dataset_id)
    if info['kind'] != 'prepared':
        raise ValueError('Choose a prepared Wikipedia dataset with article-provenance JSONL splits')
    source = path.parent / f'{split}.jsonl'
    if not source.is_file():
        raise ValueError(f'Missing {split}.jsonl with article provenance')
    by_title = {}
    for record in read_lines(source):
        text = record.get('text', '')
        if not isinstance(text, str) or not record.get('title') or not record.get('url'):
            continue
        words = text.split()
        if not 55 <= len(words) <= 180:
            continue
        # Short source passages fit the fixed student context; preserve complete sentences.
        text = ' '.join(words[:120])
        end = max(text.rfind('. '), text.rfind('! '), text.rfind('? '))
        if len(words) > 120 and end >= len(text) // 2:
            text = text[:end + 1]
        if len(text.split()) < 45:
            continue
        key = text_key(record['title'])
        by_title.setdefault(key, {**record, 'context': text})
    records = list(by_title.values())
    random.Random(seed).shuffle(records)
    # Round-robin topic groups to avoid selecting only one topic.
    groups = {}
    for row in records:
        groups.setdefault(row.get('topic', 'other'), []).append(row)
    result = []
    while any(groups.values()) and len(result) < count:
        for topic in sorted(groups):
            if groups[topic] and len(result) < count:
                result.append(groups[topic].pop())
    return result, digest(source.read_bytes())


class LocalGenerator:
    def __init__(self, ledger=None):
        import mlx.core as mx
        from mlx_lm import load
        self.model, self.tokenizer = load(model_path('teacher'))
        self.mx = mx
        self.calls = 0
        self.seconds = 0.0
        self.ledger = ledger

    def ask(self, prompt, max_tokens=180, temperature=0, seed=2026):
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_sampler
        encoded = self.tokenizer.apply_chat_template([{'role': 'user', 'content': prompt}],
                                                     tokenize=False, add_generation_prompt=True)
        start = time.monotonic()
        self.mx.random.seed(seed)
        output = generate(self.model, self.tokenizer, prompt=encoded, max_tokens=max_tokens,
                          sampler=make_sampler(temp=temperature), verbose=False)
        seconds = time.monotonic() - start
        self.calls += 1
        self.seconds += seconds
        if self.ledger:
            append_line(self.ledger, {'created_at': now(), 'prompt_sha256': digest(prompt.encode()),
                                     'input_tokens': len(self.tokenizer.encode(encoded)),
                                     'output_tokens': len(self.tokenizer.encode(output)),
                                     'seconds': seconds, 'temperature': temperature, 'seed': seed})
        return output

    def consistent(self, question, answer, context):
        output = self.ask('Answer using ONLY the passage. Return ONLY the shortest exact answer span, '
                          'with no explanation or formatting. If the question cannot be answered from '
                          'the passage, return UNANSWERABLE.\n\n'
                          f'Passage: {context}\nQuestion: {question}', max_tokens=45)
        return normalize_answer(output.strip().strip('"')) == normalize_answer(answer)


def prepare_dataset(config, progress=lambda **kwargs: None, cancelled=lambda: False):
    spec = {k: config[k] for k in ('dataset_id', 'train_articles', 'validation_articles', 'test_articles', 'seed')}
    spec['teacher'] = model_registry().get('teacher', {})
    spec['schema_version'] = 2
    spec['filtering'] = 'Exact span, English answer, and independent round-trip answer consistency; silver labels'
    source_sets, source_hashes = {}, {}
    for split, key in [('train', 'train_articles'), ('validation', 'validation_articles'), ('test', 'test_articles')]:
        source_sets[split], source_hashes[split] = candidate_records(config['dataset_id'], split, config[key] * 4, config['seed'])
    spec['source_hashes'] = source_hashes
    identifier = 'qa-' + digest(spec)[:12]
    directory = DATASETS / identifier
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'manifest.json').exists():
        return read_json(directory / 'manifest.json')
    generator = LocalGenerator(directory / 'generation_ledger.jsonl')
    accepted = read_lines(directory / 'originals.jsonl')
    seen_titles = {text_key(r['title']) for r in accepted}
    seen_contexts = {text_key(r['context']) for r in accepted}
    seen_questions = {text_key(r['question']) for r in accepted}
    total = sum(config[k] for k in ('train_articles', 'validation_articles', 'test_articles'))
    for split, key in [('train', 'train_articles'), ('validation', 'validation_articles'), ('test', 'test_articles')]:
        existing = sum(r['split'] == split for r in accepted)
        for source in source_sets[split]:
            if cancelled():
                raise InterruptedError('Dataset preparation cancelled')
            if existing >= config[key]:
                break
            if text_key(source['title']) in seen_titles or text_key(source['context']) in seen_contexts:
                continue
            raw = generator.ask('Create ONE factual reading-comprehension question about the passage. '
                                'The answer must be a short EXACT substring copied from the passage, at most 8 words. '
                                'Do not include the answer in the question. Avoid questions about the title itself. '
                                'Return ONLY JSON with keys "question" and "answer".\n'
                                'Example: {"question":"In which year did the event occur?","answer":"1948"}\n\n'
                                f"Article: {source['title']}\nPassage: {source['context']}")
            try:
                qa = validate_qa(parse_json(raw), source['context'])
                if text_key(qa['question']) in seen_questions:
                    raise ValueError('Duplicate question')
                if not generator.consistent(qa['question'], qa['answer'], source['context']):
                    raise ValueError('Independent answer did not match the generated reference')
            except ValueError as exc:
                append_line(directory / 'rejected.jsonl', {'title': source['title'], 'split': split, 'error': str(exc), 'output': raw})
                continue
            row = {'id': digest({'title': source['title'], **qa})[:16], 'split': split, **qa,
                   'context': source['context'], 'title': source['title'], 'topic': source.get('topic', 'other'),
                   'source_id': source.get('id'), 'url': source['url'], 'revision_id': source.get('revision_id'),
                   'license': source.get('license', 'CC BY-SA 4.0'), 'origin': 'local_model_source_grounded_qa',
                   'review_status': 'automatic_span_and_roundtrip_checked', 'source_sha256': digest(source['context'].encode())}
            append_line(directory / 'originals.jsonl', row)
            accepted.append(row)
            seen_titles.add(text_key(row['title'])); seen_contexts.add(text_key(row['context'])); seen_questions.add(text_key(row['question']))
            existing += 1
            progress(progress=len(accepted) / total * .75, message=f'Constructing {split}: {existing}/{config[key]}', result={'dataset_id': identifier})
            print(f'QA {split} {existing}/{config[key]}: {qa["question"]} → {qa["answer"]}', flush=True)
        if existing < config[key]:
            raise ValueError(f'Only {existing} valid {split} examples; requested {config[key]}. Lower the size or expand source data.')
    train = [r for r in accepted if r['split'] == 'train']
    selected = sorted(train, key=lambda r: digest({'seed': config['seed'], 'id': r['id']}))[:max(4, len(train) // 4)]
    limited_ids = {r['id'] for r in selected}
    variants = read_lines(directory / 'variants.jsonl')
    for position, original in enumerate(selected):
        if cancelled():
            raise InterruptedError('Augmentation cancelled')
        current = [r for r in variants if r['parent_id'] == original['id']]
        used = {text_key(original['question']), *(text_key(r['question']) for r in current)}
        for attempt in range(12):
            if len(current) >= 2:
                break
            raw = generator.ask('Rewrite the question in a DIFFERENT natural way, keeping exactly the same meaning '
                                'and the same short answer. Do not add facts or mention the answer in the question. '
                                'Return ONLY JSON with keys "question" and "answer". Copy the supplied answer unchanged.\n\n'
                                f"Passage: {original['context']}\nQuestion: {original['question']}\n"
                                f"Answer: {original['answer']}\nAvoid these wordings: {json.dumps(sorted(used))}", max_tokens=140,
                                temperature=.7, seed=int(digest({'id': original['id'], 'attempt': attempt})[:7], 16))
            try:
                qa = validate_qa(parse_json(raw), original['context'])
                if qa['answer'] != original['answer'] or text_key(qa['question']) in used:
                    raise ValueError('Answer changed or wording duplicated')
                if not generator.consistent(qa['question'], qa['answer'], original['context']):
                    raise ValueError('Paraphrase failed independent round-trip answer consistency')
            except ValueError as exc:
                append_line(directory / 'rejected_variants.jsonl', {'parent_id': original['id'], 'error': str(exc), 'output': raw})
                continue
            variant = {**original, **qa, 'id': digest({'parent': original['id'], **qa})[:16],
                       'parent_id': original['id'], 'origin': 'local_model_question_paraphrase',
                       'review_status': 'automatic_span_and_roundtrip_checked_not_human_reviewed'}
            append_line(directory / 'variants.jsonl', variant)
            current.append(variant); variants.append(variant); used.add(text_key(qa['question']))
        # A simpler question-only instruction avoids the small teacher copying
        # the entire input JSON unchanged. Every accepted candidate still receives
        # exactly the same source-span and independent-answer checks.
        for attempt in range(8):
            if len(current) >= 2:
                break
            raw = generator.ask('Rewrite the following question using a DIFFERENT sentence structure. '
                                'Keep its meaning exactly the same. Return ONLY the rewritten question, '
                                'not JSON and not the answer.\n'
                                'Example: When was the school founded?\nRewrite: In which year was the school established?\n'
                                'Example: Where is the temple located?\nRewrite: What is the location of the temple?\n\n'
                                f"Question: {original['question']}\nRewrite:", max_tokens=80, temperature=.8,
                                seed=int(digest({'id': original['id'], 'plain_attempt': attempt})[:7], 16))
            question = raw.strip().strip('"').split('\n')[0].strip()
            try:
                qa = validate_qa({'question': question, 'answer': original['answer']}, original['context'])
                if text_key(qa['question']) in used:
                    raise ValueError('Question-only rewrite duplicated wording')
                if not generator.consistent(qa['question'], qa['answer'], original['context']):
                    raise ValueError('Question-only rewrite failed round-trip consistency')
            except ValueError as exc:
                append_line(directory / 'rejected_variants.jsonl', {'parent_id': original['id'], 'error': str(exc), 'output': raw})
                continue
            variant = {**original, **qa, 'id': digest({'parent': original['id'], **qa})[:16],
                       'parent_id': original['id'], 'origin': 'local_model_question_paraphrase',
                       'review_status': 'automatic_span_and_roundtrip_checked_not_human_reviewed'}
            append_line(directory / 'variants.jsonl', variant)
            current.append(variant); variants.append(variant); used.add(text_key(qa['question']))
        if not current:
            append_line(directory / 'unaugmented_parents.jsonl', {'id': original['id'], 'reason': 'No candidate passed automatic checks in 12 attempts'})
        progress(progress=.75 + .25 * (position + 1) / len(selected), message=f'Paraphrasing {position + 1}/{len(selected)}')
    audit = audit_records(accepted, variants, limited_ids)
    if len(variants) < len(selected):
        raise ValueError('Insufficient accepted paraphrases; inspect filtering logs before training')
    ledger = read_lines(directory / 'generation_ledger.jsonl')
    manifest = {'id': identifier, 'name': 'Myanmar reading comprehension', 'created_at': now(),
                'specification': spec, 'counts': dict(Counter(r['split'] for r in accepted)),
                'limited_ids': sorted(limited_ids), 'limited_articles': len(limited_ids), 'variants': len(variants),
                'augmented_parent_count': len({r['parent_id'] for r in variants}),
                'augmentation_calls_this_session': generator.calls, 'generation_seconds_this_session': generator.seconds,
                'generation_calls': len(ledger), 'generation_seconds': sum(r['seconds'] for r in ledger),
                'generation_input_tokens': sum(r['input_tokens'] for r in ledger),
                'generation_output_tokens': sum(r['output_tokens'] for r in ledger),
                'originals_sha256': digest((directory / 'originals.jsonl').read_bytes()),
                'variants_sha256': digest((directory / 'variants.jsonl').read_bytes()), 'audit': audit,
                'label_origin': 'All original QA labels and variants were generated locally; no human annotation is claimed.',
                'verification': 'Automatic exact answer containment and independent round-trip consistency; semantic correctness is not guaranteed.'}
    write_json(directory / 'manifest.json', manifest)
    return manifest


def audit_records(originals, variants, limited_ids):
    groups = {name: {text_key(r['title']) for r in originals if r['split'] == name} for name in ('train', 'validation', 'test')}
    overlap = {a + '/' + b: len(groups[a] & groups[b]) for a, b in [('train', 'validation'), ('train', 'test'), ('validation', 'test')]}
    if any(overlap.values()):
        raise ValueError('Article leakage between splits')
    by_id = {r['id']: r for r in originals}
    for row in variants:
        parent = by_id.get(row.get('parent_id'))
        if not parent or parent['id'] not in limited_ids or row['split'] != 'train':
            raise ValueError('Variant does not originate in the limited training subset')
        if row['answer'] != parent['answer'] or row['context'] != parent['context']:
            raise ValueError('Variant changed source or answer')
    if any(r['answer'] not in r['context'] for r in originals + variants):
        raise ValueError('Unsupported answer span')
    return {'article_overlap': overlap, 'answer_containment': True, 'train_only_variants': True,
            'originals': len(originals), 'human_reviewed': 0,
            'limitations': ['Exact title matching does not detect all redirects or near-duplicates.',
                            'Answer-span containment does not verify question semantics.']}


def load_dataset(identifier):
    directory = checked_directory(DATASETS, identifier)
    manifest = read_json(directory / 'manifest.json')
    for name in ('originals', 'variants'):
        if digest((directory / f'{name}.jsonl').read_bytes()) != manifest[f'{name}_sha256']:
            raise ValueError('Dataset changed after finalization; create a new version')
    originals, variants = read_lines(directory / 'originals.jsonl'), read_lines(directory / 'variants.jsonl')
    audit_records(originals, variants, set(manifest['limited_ids']))
    return manifest, originals, variants
