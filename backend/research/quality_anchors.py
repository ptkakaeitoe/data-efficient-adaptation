"""Iteration2: deterministic answer-anchored fill; frozen v1 runtime unchanged."""
import argparse
from copy import deepcopy
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from backend.research.common import DATASETS, PROTOCOLS, ROOT, digest, model_registry, now, read_json, read_lines, append_line, write_json, text_key
from backend.research.data import LocalGenerator, validate_qa
from backend.research.metrics import normalize_answer
from backend.research.operation_lock import model_operation
from backend.research.protocol import get_protocol
from backend.research.quality import SCHEMA, ENGINE, load_dataset, audit, sources, validate_protocol

PARENT_DATASET = 'qa-36f72080802d'
PARENT_PROTOCOL = 'exp-4806632d2eb0'
STOP = {'the', 'a', 'an', 'it', 'its', 'in', 'on', 'at', 'he', 'she', 'his', 'her', 'they', 'their', 'this', 'that', 'these', 'those', 'there', 'when', 'where', 'which', 'who', 'what', 'after', 'before', 'during', 'from', 'also', 'however', 'although', 'as', 'by', 'and', 'or', 'but'}
ALGORITHM = ('Exact regex spans: four-digit dates 1000-2099; 2-5 title-case/acronym words; single title-case/acronym words excluding fixed stopwords. '
             'Exclude normalized answer overlap in either substring direction with original or accepted answers; remove duplicate normalized spans. '
             'Rank dates, multiword names, single names, each by SHA256(seed17,parent_id,span). At most4 distinct anchors per parent, stop at2 total variants. '
             'Regex names are heuristic candidates, not asserted named entities; blind source-answer verification still required.')


def overlapping(left, right):
    a, b = normalize_answer(left), normalize_answer(right)
    return not a or not b or a in b or b in a


def candidate_anchors(parent, variants):
    context = parent['context']
    excluded = [parent['answer'], *(r['answer'] for r in variants if r['parent_id'] == parent['id'])]
    word = r'(?:[A-Z][a-z]+|[A-Z]{2,})'
    patterns = [r'\b(?:1[0-9]{3}|20[0-9]{2})\b', rf'\b{word}(?:[ -]{word}){{1,4}}\b', rf'\b{word}\b']
    found = {}
    for kind, pattern in enumerate(patterns):
        for match in re.finditer(pattern, context):
            span = match.group()
            if len(span) > 100 or len(span.split()) > 8 or normalize_answer(span) in STOP:
                continue
            if any(overlapping(span, old) for old in excluded):
                continue
            found.setdefault(normalize_answer(span), {'answer': span, 'kind': kind, 'start': match.start(), 'end': match.end()})
    return sorted(found.values(), key=lambda r: (r['kind'], digest({'seed':17, 'parent_id':parent['id'], 'span':r['answer']})))


def prepare():
    parent_manifest, originals, inherited = load_dataset(PARENT_DATASET)
    limited = set(parent_manifest['limited_ids'])
    parents = sorted((r for r in originals if r['id'] in limited), key=lambda r:r['id'])
    anchors = {r['id']: candidate_anchors(r, inherited)[:4] for r in parents}
    spec = {'data_schema': SCHEMA, 'quality_iteration': 2, 'parent_dataset': PARENT_DATASET,
            'base_dataset': 'qa-e873f9a0a191', 'teacher': model_registry()['teacher'],
            'algorithm': ALGORITHM, 'anchors': anchors, 'max_total_variants_per_parent': 2,
            'max_anchor_attempts_per_parent':4, 'generation_temperature': .4, 'generation_max_tokens':80,
            'seed':17, 'generator_source_sha256':digest(Path(__file__).read_bytes()),
            'inherited_variants_sha256':parent_manifest['variants_sha256'],
            'originals_sha256':parent_manifest['originals_sha256']}
    identifier = 'qa-' + digest(spec)[:12]
    directory = DATASETS / identifier
    directory.mkdir(parents=True, exist_ok=True)
    if (directory/'manifest.json').exists():
        return read_json(directory/'manifest.json')
    if not (directory/'generation_plan.json').exists():
        write_json(directory/'generation_plan.json', {'frozen_at':now(), 'specification':spec})
    else:
        if read_json(directory/'generation_plan.json')['specification'] != spec:
            raise ValueError('Anchor plan changed')
    (directory/'originals.jsonl').write_bytes((DATASETS/PARENT_DATASET/'originals.jsonl').read_bytes())
    if not (directory/'variants.jsonl').exists():
        (directory/'variants.jsonl').write_bytes((DATASETS/PARENT_DATASET/'variants.jsonl').read_bytes())
    variants = read_lines(directory/'variants.jsonl')
    previous = read_lines(directory/'candidate_attempts.jsonl')
    done = {(r['parent_id'],r['attempt']) for r in previous}
    generator = LocalGenerator(directory/'generation_ledger.jsonl')
    for index, parent in enumerate(parents):
        current = [r for r in variants if r['parent_id']==parent['id']]
        for attempt, anchor in enumerate(anchors[parent['id']]):
            if len(current)>=2:
                break
            if (parent['id'],attempt) in done:
                continue
            answer = anchor['answer']
            record = {'parent_id':parent['id'], 'attempt':attempt, 'anchor':anchor, 'at':now(), 'accepted':False}
            if any(overlapping(answer,r['answer']) for r in current):
                record['error']='Anchor overlaps an already accepted answer'
                append_line(directory/'candidate_attempts.jsonl',record)
                continue
            prompt = ('Write ONE short factual question answered by the supplied answer span, using only the passage. '
                      'The correct answer must be exactly the supplied span. Do NOT include that answer or its spelling in the question. '
                      'Ask about the fact relating to this answer, not about the spelling of the text. '
                      'Return ONLY the question, ending with a question mark, with no JSON or explanation.\n\n'
                      f"Passage: {parent['context']}\nRequired answer span: {answer}\nQuestion:")
            seed=int(digest({'parent':parent['id'],'anchor':answer,'seed':17})[:7],16)
            raw=generator.ask(prompt,max_tokens=80,temperature=.4,seed=seed)
            record.update(prompt=prompt,output=raw,seed=seed)
            try:
                qa=validate_qa({'question':raw.strip().strip('"'),'answer':answer},parent['context'])
                if text_key(qa['question']) in {text_key(r['question']) for r in originals+variants}:
                    raise ValueError('Question duplicates original or accepted variant')
                check_prompt=('Answer using ONLY the passage. Return ONLY the shortest exact answer span, '
                              'with no explanation or formatting. If unanswerable return UNANSWERABLE.\n\n'
                              f"Passage: {parent['context']}\nQuestion: {qa['question']}")
                check=generator.ask(check_prompt,max_tokens=45)
                record.update(blind_check_prompt=check_prompt,blind_check_output=check)
                if normalize_answer(check.strip().strip('"'))!=normalize_answer(answer):
                    raise ValueError('Same-teacher blind answer disagrees')
                row={**parent,**qa,'id':digest({'parent':parent['id'],**qa})[:16],
                     'parent_id':parent['id'],'origin':SCHEMA,'generation_strategy':'answer_anchored_fill_v2',
                     'verification':'same_teacher_blind_answer_match',
                     'review_status':'automatic_same_teacher_checked_not_human_reviewed'}
                variants.append(row);current.append(row)
                append_line(directory/'variants.jsonl',row)
                record.update(accepted=True,variant_id=row['id'])
            except ValueError as exc:
                record['error']=str(exc)
            append_line(directory/'candidate_attempts.jsonl',record)
        print(f'Anchor fill {index+1}/40: {len(current)} variants; total {len(variants)}',flush=True)
    check=audit(originals,variants,limited)
    ledger=read_lines(directory/'generation_ledger.jsonl')
    costs={'generation_calls':len(ledger),'generation_seconds':sum(r['seconds'] for r in ledger),
           'generation_input_tokens':sum(r['input_tokens'] for r in ledger),
           'generation_output_tokens':sum(r['output_tokens'] for r in ledger)}
    manifest={**parent_manifest,'id':identifier,'created_at':now(),'specification':spec,
              'data_schema':SCHEMA,'engine':ENGINE,'quality_iteration':2,'generation_strategy':'answer_anchored_fill_v2',
              'variants':len(variants),'augmented_parent_count':check['augmented_parents'],'audit':check,
              'inherited_variant_count':len(inherited),'new_variant_count':len(variants)-len(inherited),
              'iteration_generation_costs':costs,
              'augmentation_calls_this_session':costs['generation_calls'],
              'generation_seconds_this_session':costs['generation_seconds'],
              'originals_sha256':digest((directory/'originals.jsonl').read_bytes()),
              'variants_sha256':digest((directory/'variants.jsonl').read_bytes())}
    manifest.pop('session_metadata_correction',None)
    for key,value in costs.items():manifest[key]=parent_manifest[key]+value
    write_json(directory/'manifest.json',manifest)
    return manifest


def freeze(dataset_id):
    data,_,_=load_dataset(dataset_id)
    if data.get('quality_iteration')!=2:
        raise ValueError('Expected anchor iteration2 dataset')
    config=deepcopy(get_protocol(PARENT_PROTOCOL)['config'])
    config.update(dataset_id=dataset_id,name='Answer-anchored new-fact iteration2',quality_iteration=2,
                  generation_strategy='answer_anchored_fill_v2',parent_protocol_id=PARENT_PROTOCOL,
                  generation_source_sha256={'backend/research/quality_anchors.py':digest(Path(__file__).read_bytes())},
                  originals_sha256=data['originals_sha256'],variants_sha256=data['variants_sha256'],
                  quality_source_sha256=sources(),baseline_rule='New repetition run, unchanged original40, seed17, exact same sampler and settings.')
    identifier='exp-'+digest(config)[:12]
    protocol={'id':identifier,'registered_at':now(),'config':config,'config_sha256':digest(config)}
    validate_protocol(protocol)
    path=PROTOCOLS/(identifier+'.json')
    if not path.exists():write_json(path,protocol)
    return read_json(path)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['prepare','freeze','all']);p.add_argument('--dataset')
    args=p.parse_args()
    if args.command=='freeze':print(freeze(args.dataset)['id'],flush=True);return
    with model_operation():data=prepare()
    print('DATASET',data['id'],flush=True)
    if args.command=='all':
        protocol=freeze(data['id']);print('PROTOCOL',protocol['id'],flush=True)
        result=subprocess.run([sys.executable,str(ROOT/'scripts/research_quality.py'),'suite','--protocol',protocol['id']],cwd=ROOT)
        raise SystemExit(result.returncode)

if __name__=='__main__':main()
