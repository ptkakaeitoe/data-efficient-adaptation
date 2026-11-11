"""Local playground inference, kept separate from experiment evaluation."""
from backend.research.common import RUNS, checked_directory, model_path, qa_messages, read_json

MODELS = {'smollm2': ('student', 'SmolLM2'), 'qwen': ('teacher', 'Qwen')}


def generation_target(model_id, run_id=None):
    if model_id not in MODELS:
        raise ValueError('Choose SmolLM2 or Qwen')
    role, label = MODELS[model_id]
    if run_id and model_id != 'smollm2':
        raise ValueError('Trained checkpoints are available only for SmolLM2')
    adapter = None
    if run_id:
        directory = checked_directory(RUNS, run_id)
        run = read_json(directory / 'run.json')
        if run.get('status') != 'completed':
            raise ValueError('Choose a completed checkpoint')
        if run['condition'] != 'baseline':
            if not (directory / 'adapters.safetensors').is_file():
                raise ValueError('The selected checkpoint is missing its adapter')
            adapter = str(directory)
            label += ' · trained'
    return model_path(role), adapter, label


def generate_response(config, progress, cancelled):
    from mlx_lm import load, stream_generate
    from mlx_lm.sample_utils import make_sampler

    if cancelled():
        raise InterruptedError('Generation cancelled')
    path, adapter, label = generation_target(config['model'], config.get('run_id'))
    progress(message=f'Loading {label}')
    model, tokenizer = load(path, adapter_path=adapter)
    if cancelled():
        raise InterruptedError('Generation cancelled')
    context = config.get('context', '').strip()
    messages = qa_messages({'question': config['prompt'], 'context': context}) if context else [
        {'role': 'user', 'content': config['prompt']}]
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    progress(message=f'Generating with {label}')
    parts = []
    finish_reason = None
    for chunk in stream_generate(model, tokenizer, prompt=prompt,
                                 max_tokens=config.get('max_tokens', 256), sampler=make_sampler(temp=0)):
        if cancelled():
            raise InterruptedError('Generation cancelled')
        parts.append(chunk.text)
        finish_reason = chunk.finish_reason
    return {'text': ''.join(parts), 'model': config['model'], 'model_label': label,
            'run_id': config.get('run_id'), 'prompt': config['prompt'], 'finish_reason': finish_reason}
