from pydantic import BaseModel, Field, model_validator

from backend.research.common import PROTOCOLS, ROOT, digest, model_registry, now, read_json, write_json
from backend.research.data import load_dataset


class ProtocolRequest(BaseModel):
    dataset_id: str = Field(pattern=r'^qa-[a-f0-9]{12}$')
    name: str = Field(default='Myanmar augmentation comparison', min_length=1, max_length=100)
    token_budget: int = Field(default=262144, ge=4096, le=2097152)
    block_size: int = Field(default=512, ge=128, le=1024)
    batch_size: int = Field(default=2, ge=1, le=8)
    rank: int = Field(default=8, ge=2, le=32)
    learning_rate: float = Field(default=.0001, ge=.000001, le=.001)
    seeds: list[int] = Field(default=[17, 42, 2026], min_length=1, max_length=5)
    stage: str = Field(default='main', pattern=r'^(pilot|main)$')

    @model_validator(mode='after')
    def complete_batches(self):
        if self.token_budget % (self.block_size * self.batch_size):
            raise ValueError('Token budget must be divisible by context length × batch size')
        if len(set(self.seeds)) != len(self.seeds) or any(s < 0 or s >= 2**31 for s in self.seeds):
            raise ValueError('Use distinct nonnegative seeds below 2**31')
        return self


def create_protocol(request):
    data, _, _ = load_dataset(request.dataset_id)
    registry = model_registry()
    if 'student' not in registry:
        raise ValueError('Download the pretrained student model first')
    config = request.model_dump()
    config.update({'schema_version': 2, 'student': registry['student'],
                   'originals_sha256': data['originals_sha256'], 'variants_sha256': data['variants_sha256'],
                   'conditions': ['repetition', 'augmentation', 'full_data'],
                   'augmentation_original_probability': .5,
                   'method': 'LoRA q_proj/v_proj in every transformer block; scale 16; dropout 0',
                   'optimizer': 'AdamW, weight_decay=0.01; linear 10% warmup then cosine decay to 10% initial LR',
                   'primary_metric': 'Normalized exact match on extractive reading comprehension',
                   'secondary_metric': 'Macro token F1, answer-only NLL/perplexity, runtime and peak MLX allocated memory',
                   'checkpoint_rule': 'Final fixed-budget adapter without early stopping. Pilot evaluates validation after training; main evaluates test after training.',
                   'token_budget_scope': 'All processed input tokens, including prompts. Answer-supervised tokens may differ and are reported separately.',
                   'packing': 'Concatenated examples in fixed 512-token blocks; cross-example attention and block-boundary truncation are not masked.',
                   'label_validation': 'Exact span and a separate pass of the SAME teacher model; not independent-model or human verification.',
                   'runtime_source_sha256': {name: digest((ROOT / 'backend/research' / name).read_bytes()) for name in ('runner.py', 'metrics.py', 'common.py')},
                   'generation': {'temperature': 0, 'max_new_tokens': 32},
                   'evaluation': 'Pilot uses validation only. Main uses a sealed test set after hyperparameters are frozen.',
                   'data_origin': data['label_origin']})
    identifier = 'exp-' + digest(config)[:12]
    path = PROTOCOLS / f'{identifier}.json'
    if path.exists():
        return read_json(path)
    protocol = {'id': identifier, 'registered_at': now(), 'config': config, 'config_sha256': digest(config)}
    write_json(path, protocol)
    return protocol


def get_protocol(identifier):
    import re
    if not re.fullmatch(r'exp-[a-f0-9]{12}', identifier):
        raise ValueError('Invalid experiment identifier')
    protocol = read_json(PROTOCOLS / f'{identifier}.json')
    if digest(protocol['config']) != protocol['config_sha256']:
        raise ValueError('Registered protocol changed')
    return protocol
