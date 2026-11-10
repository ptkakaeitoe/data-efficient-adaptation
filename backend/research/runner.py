"""Actual Metal LoRA training with exact fixed-length token accounting."""
import json
import math
import random
import time
from pathlib import Path

from backend.research.common import RUNS, digest, model_path, now, qa_messages, read_json, write_json
from backend.research.data import load_dataset
from backend.research.metrics import aggregate, score_answer
from backend.research.protocol import get_protocol


def tokenize_example(tokenizer, row):
    prompt = tokenizer.apply_chat_template(qa_messages(row), tokenize=True, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(qa_messages(row, answer=True), tokenize=True, add_generation_prompt=False)
    if full[:len(prompt)] != prompt:
        raise ValueError('Chat template prompt is not a prefix of the completed example')
    return full, [0] * len(prompt) + [1] * (len(full) - len(prompt))


def packed_training_data(tokenizer, originals, variants, config, condition, seed):
    rng = random.Random(seed)
    train = [r for r in originals if r['split'] == 'train']
    encoded = [tokenize_example(tokenizer, r) for r in train]
    augmented = [tokenize_example(tokenizer, r) for r in variants]
    required = config['token_budget'] + 1
    tokens, masks, original_count, variant_count = [], [], 0, 0
    while len(tokens) < required:
        if condition == 'augmentation' and rng.random() >= .5:
            ids, mask = rng.choice(augmented); variant_count += 1
        else:
            ids, mask = rng.choice(encoded); original_count += 1
        tokens.extend(ids); masks.extend(mask)
    return tokens[:required], masks[:required], {'original_examples_drawn': original_count,
            'variant_examples_drawn': variant_count, 'supervised_tokens': sum(masks[1:required]),
            'stream_sha256': digest(tokens[:required])}


def evaluate(model, tokenizer, rows, directory, split, seed, progress=lambda **kwargs: None, cancelled=lambda: False):
    import mlx.core as mx
    import mlx.nn as nn
    from mlx_lm import generate
    from mlx_lm.sample_utils import make_sampler
    predictions = []
    nll_sum = supervised = 0
    start = time.monotonic()
    model.eval()
    for index, row in enumerate(rows):
        if cancelled():
            raise InterruptedError('Evaluation cancelled')
        prompt = tokenizer.apply_chat_template(qa_messages(row), tokenize=False, add_generation_prompt=True)
        output = generate(model, tokenizer, prompt=prompt, max_tokens=32, sampler=make_sampler(temp=0), verbose=False)
        # Fixed cleanup removes surrounding whitespace only; no answer extraction from verbose output.
        prediction = output.strip()
        predictions.append({'id': row['id'], 'title': row['title'], 'seed': seed, 'question': row['question'],
                            'answer': row['answer'], 'prediction': prediction, **score_answer(prediction, row['answer'])})
        ids, mask = tokenize_example(tokenizer, row)
        batch = mx.array([ids], dtype=mx.int32)
        weights = mx.array([mask[1:]], dtype=mx.float32)
        logits = model(batch[:, :-1])
        loss = nn.losses.cross_entropy(logits, batch[:, 1:])
        value = (loss * weights).sum()
        mx.eval(value)
        nll_sum += value.item(); supervised += sum(mask[1:])
        if index % 8 == 0 or index == len(rows) - 1:
            progress(message=f'Evaluating {split}: {index + 1}/{len(rows)}')
            print(f'Eval {split} {index + 1}/{len(rows)}: {prediction!r} | gold={row["answer"]!r}', flush=True)
    metric = aggregate(predictions)
    metric.update({'answer_nll': nll_sum / supervised, 'answer_perplexity': math.exp(min(nll_sum / supervised, 50)),
                   'supervised_tokens': supervised, 'seconds': time.monotonic() - start})
    write_json(directory / f'{split}_predictions.json', predictions)
    write_json(directory / f'{split}_metrics.json', metric)
    return metric


def run_condition(protocol_id, condition, seed, progress=lambda **kwargs: None, cancelled=lambda: False):
    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx.utils import tree_flatten
    from mlx_lm import load
    from mlx_lm.tuner.utils import linear_to_lora_layers

    protocol = get_protocol(protocol_id)
    config = protocol['config']
    if condition not in ['baseline', *config['conditions']]:
        raise ValueError('Unknown condition')
    if condition != 'baseline' and seed not in config['seeds']:
        raise ValueError('Seed is not registered in this protocol')
    data, originals, variants = load_dataset(config['dataset_id'])
    if data['originals_sha256'] != config['originals_sha256'] or data['variants_sha256'] != config['variants_sha256']:
        raise ValueError('Dataset hashes differ from registered protocol')
    identifier = f'{protocol_id}-{condition}-{seed}'
    directory = RUNS / identifier
    directory.mkdir(parents=True, exist_ok=True)
    final_path = directory / 'run.json'
    if final_path.exists():
        return read_json(final_path)
    # Reset per-run allocator peak, including when the app runs a suite in one process.
    mx.clear_cache()
    mx.reset_peak_memory()
    mx.random.seed(seed)
    model, tokenizer = load(config['student']['path'])
    model.set_dtype(mx.float16)
    mx.eval(model.parameters())
    result = {'id': identifier, 'protocol_id': protocol_id, 'condition': condition, 'seed': seed,
              'status': 'running', 'started_at': now(), 'protocol_sha256': protocol['config_sha256'],
              'dataset_id': data['id'], 'train_seconds': 0.0, 'processed_tokens': 0,
              'engine': 'mlx', 'stage': config['stage']}
    write_json(directory / 'running.json', result)
    if condition != 'baseline':
        model.freeze()
        lora = {'rank': config['rank'], 'scale': 16.0, 'dropout': 0.0,
                'keys': ['self_attn.q_proj', 'self_attn.v_proj']}
        linear_to_lora_layers(model, len(model.layers), lora)
        mx.eval(model.parameters())
        result['trainable_parameters'] = sum(v.size for _, v in tree_flatten(model.trainable_parameters()))
        limited = set(data['limited_ids'])
        train_originals = originals if condition == 'full_data' else [r for r in originals if r['split'] != 'train' or r['id'] in limited]
        tokens, masks, sampling = packed_training_data(tokenizer, train_originals, variants, config, condition, seed)
        result.update(sampling)
        block, batch_size = config['block_size'], config['batch_size']
        steps = config['token_budget'] // (block * batch_size)
        warmup = max(1, steps // 10)
        schedule = optim.join_schedules([
            optim.linear_schedule(config['learning_rate'] * .1, config['learning_rate'], warmup),
            optim.cosine_decay(config['learning_rate'], max(1, steps - warmup), end=config['learning_rate'] * .1)
        ], [warmup])
        optimizer = optim.AdamW(learning_rate=schedule, weight_decay=.01)

        def loss_fn(model, x, y, mask):
            loss = nn.losses.cross_entropy(model(x), y)
            return (loss * mask).sum() / mx.maximum(mask.sum(), 1)

        value_and_grad = nn.value_and_grad(model, loss_fn)
        model.train()
        train_start = time.monotonic()
        metrics = []
        for step in range(steps):
            if cancelled():
                raise InterruptedError('Adaptation cancelled')
            offset = step * block * batch_size
            starts = [offset + i * block for i in range(batch_size)]
            x = mx.array([tokens[s:s + block] for s in starts], dtype=mx.int32)
            y = mx.array([tokens[s + 1:s + block + 1] for s in starts], dtype=mx.int32)
            mask = mx.array([masks[s + 1:s + block + 1] for s in starts], dtype=mx.float32)
            loss, grads = value_and_grad(model, x, y, mask)
            grads, _ = optim.clip_grad_norm(grads, 1.0)
            optimizer.update(model, grads)
            mx.eval(model.parameters(), optimizer.state, loss)
            if step == 0 or (step + 1) % 8 == 0 or step == steps - 1:
                elapsed = time.monotonic() - train_start
                point = {'step': step + 1, 'train_loss': float(loss.item()), 'processed_tokens': (step + 1) * block * batch_size,
                         'elapsed_seconds': elapsed}
                metrics.append(point)
                write_json(directory / 'training_metrics.json', metrics)
                progress(progress=.8 * (step + 1) / steps, metrics=metrics,
                         message=f'{condition} seed {seed} · {point["processed_tokens"]:,}/{config["token_budget"]:,} tokens')
                print(json.dumps(point), flush=True)
        result['train_seconds'] = time.monotonic() - train_start
        result['processed_tokens'] = config['token_budget']
        mx.save_safetensors(str(directory / 'adapters.safetensors'), dict(tree_flatten(model.trainable_parameters())))
        write_json(directory / 'adapter_config.json', {'fine_tune_type': 'lora', 'num_layers': len(model.layers), 'lora_parameters': lora})
    result['training_peak_memory_gb'] = mx.get_peak_memory() / 1e9
    # Pilot never touches test data. Main configuration is immutable before any test evaluation.
    split = 'validation' if config['stage'] == 'pilot' else 'test'
    rows = [r for r in originals if r['split'] == split]
    result[split] = evaluate(model, tokenizer, rows, directory, split, seed, progress, cancelled)
    result['peak_memory_gb'] = mx.get_peak_memory() / 1e9
    result['memory_scope'] = 'Peak MLX allocated memory across model load, training and evaluation; not total system RAM'
    if cancelled():
        raise InterruptedError('Run cancelled before publication')
    result.update(status='completed', completed_at=now())
    write_json(final_path, result)
    return result
