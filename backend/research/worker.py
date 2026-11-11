from backend import store
from backend.research.common import RUNS, checked_directory, model_path, qa_messages, read_json
from backend.research.protocol import get_protocol


def execute(job):
    config = job['config']

    def cancelled():
        return bool(store.get(job['id'])['cancel_requested'])

    def progress(**fields):
        store.update(job['id'], **fields)

    if config['task'] == 'prepare':
        from backend.research.data import prepare_dataset
        return prepare_dataset(config, progress, cancelled)
    if config['task'] == 'run':
        protocol = get_protocol(config['protocol_id'])
        quality = protocol['config'].get('engine') == 'mlx_quality_v1'
        if quality:
            from backend.research.quality_runner import run_condition
        else:
            from backend.research.runner import run_condition
        allowed = protocol['config']['conditions'] if quality else ['baseline', *protocol['config']['conditions']]
        conditions = allowed if config['condition'] == 'all' else [config['condition']]
        if any(condition not in allowed for condition in conditions):
            raise ValueError('Condition is not registered for this engine')
        completed = []
        for condition in conditions:
            seeds = [0] if condition == 'baseline' else ([config['seed']] if config.get('seed') is not None else protocol['config']['seeds'])
            for seed in seeds:
                if cancelled():
                    raise InterruptedError('Experiment cancelled')
                completed.append(run_condition(protocol['id'], condition, seed, progress, cancelled)['id'])
        return {'protocol_id': protocol['id'], 'run_ids': completed}
    if config['task'] == 'generate':
        from backend.research.generation import generate_response
        return generate_response(config, progress, cancelled)
    if config['task'] == 'answer':
        from mlx_lm import load, generate
        from mlx_lm.sample_utils import make_sampler
        adapter = None
        if config.get('run_id'):
            directory = checked_directory(RUNS, config['run_id'])
            run = read_json(directory / 'run.json')
            if run['condition'] != 'baseline':
                adapter = str(directory)
        model, tokenizer = load(model_path('student'), adapter_path=adapter)
        prompt = tokenizer.apply_chat_template(qa_messages(config), tokenize=False, add_generation_prompt=True)
        result = generate(model, tokenizer, prompt=prompt, max_tokens=64, sampler=make_sampler(temp=0), verbose=False)
        return {'text': result, 'run_id': config.get('run_id'), 'question': config['question']}
    raise ValueError('Unknown research operation')
