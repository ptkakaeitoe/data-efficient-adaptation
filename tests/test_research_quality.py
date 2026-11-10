from copy import deepcopy
import pytest
from backend.research.quality import audit, SCHEMA, packed_training_data
class Tokenizer:
    def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=False):
        return [1,2,3] if len(messages)==1 else [1,2,3,4,5]


def dataset():
    originals=[{'id':str(i),'split':'train','title':str(i),'context':'Alpha was founded in 1950 and renamed in 1960.',
                'question':f'When was site {i} founded?','answer':'1950'} for i in range(40)]
    variants=[{**r,'id':r['id']+'v','parent_id':r['id'],'question':f'When was site {r["id"]} renamed?',
               'answer':'1960','origin':SCHEMA,'verification':'same_teacher_blind_answer_match'} for r in originals]
    return originals,variants


def test_new_answers_valid_old_guarantee_not_claimed():
    originals,variants=dataset()
    assert audit(originals,variants,[r['id'] for r in originals])['new_answer_spans']
    config={'token_budget':4096,'improvement_strategy':{'original_probability':.5,'original_only_fraction':0}}
    tokens,masks,meta=packed_training_data(Tokenizer(),originals,variants,config,'augmentation',17)
    assert len(tokens)==len(masks)==4097
    assert meta['variant_examples_drawn']>0


@pytest.mark.parametrize('mutation',[{'answer':'1950'}, {'answer':'not present'}, {'split':'test'},
    {'title':'different'}, {'url':'different'}, {'context':'different'}, {'verification':'unchecked'},
    {'question':'Was it renamed in 1960?'}, {'parent_id':'unknown'}])
def test_reject_bad_quality_rows(mutation):
    originals,variants=dataset()
    variants=deepcopy(variants);variants[0].update(mutation)
    with pytest.raises(ValueError):audit(originals,variants,[r['id'] for r in originals])
