"""SQuAD-style automatic metrics; no claim of human factuality assessment."""
import re
import string
from collections import Counter
from statistics import mean, stdev


def normalize_answer(text):
    text = text.lower()
    text = ''.join(c for c in text if c not in string.punctuation)
    text = re.sub(r'\b(a|an|the)\b', ' ', text)
    return ' '.join(text.split())


def score_answer(prediction, answer):
    pred, gold = normalize_answer(prediction), normalize_answer(answer)
    p, g = pred.split(), gold.split()
    common = sum((Counter(p) & Counter(g)).values())
    f1 = (2 * common / (len(p) + len(g))) if common else float(p == g)
    return {'exact_match': float(pred == gold), 'token_f1': f1}


def aggregate(rows):
    if not rows:
        return {'n': 0, 'exact_match': None, 'token_f1': None}
    return {'n': len(rows), **{key: mean(r[key] for r in rows) for key in ('exact_match', 'token_f1')}}


def summarize_runs(runs):
    result = []
    for condition in ('baseline', 'repetition', 'augmentation', 'full_data'):
        selected = [r for r in runs if r.get('condition') == condition and r.get('status') == 'completed' and r.get('test')]
        if not selected:
            continue
        row = {'condition': condition, 'runs': len(selected), 'seeds': [r['seed'] for r in selected]}
        for key in ('exact_match', 'token_f1'):
            values = [r['test'][key] for r in selected]
            row[key] = mean(values)
            row[key + '_sd'] = stdev(values) if len(values) > 1 else None
        for key in ('train_seconds', 'peak_memory_gb', 'processed_tokens'):
            values = [r[key] for r in selected if r.get(key) is not None]
            row[key] = mean(values) if values else None
        result.append(row)
    return result


def paired_bootstrap(repetition, augmentation, seed=2026, repetitions=2000, metric="token_f1"):
    """Paired item bootstrap, averaged over matched seeds; interval is item uncertainty only."""
    import random
    if metric not in ("exact_match", "token_f1"):
        raise ValueError("Choose exact_match or token_f1")
    if repetitions < 100:
        raise ValueError("Use at least 100 bootstrap resamples")
    rep = {(r['seed'], r['id']): r for r in repetition}
    aug = {(r['seed'], r['id']): r for r in augmentation}
    if set(rep) != set(aug) or not rep:
        raise ValueError('Paired predictions must cover identical seeds and examples')
    ids = sorted({identifier for _, identifier in rep})
    seeds = sorted({s for s, _ in rep})
    if len(rep) != len(ids) * len(seeds):
        raise ValueError('Incomplete paired seed grid')
    differences = {identifier: mean(aug[(s, identifier)][metric] - rep[(s, identifier)][metric] for s in seeds) for identifier in ids}
    rng = random.Random(seed)
    samples = sorted(mean(differences[rng.choice(ids)] for _ in ids) for _ in range(repetitions))
    return {'metric': metric, 'difference': mean(differences.values()),
            'ci95': [samples[int(repetitions * .025)], samples[min(repetitions - 1, int(repetitions * .975))]],
            'examples': len(ids), 'matched_seeds': seeds, 'resamples': repetitions,
            'scope': 'Paired bootstrap over test articles after averaging matched training seeds; not population-wide or seed uncertainty.'}
