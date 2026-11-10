"""Reserve new article-level holdout before improvement selection; never train here."""
import json
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.research.common import DATASETS, ROOT, append_line, digest, now, read_json, read_lines, text_key, write_json
from backend.research.data import LocalGenerator, audit_records, candidate_records, load_dataset, parse_json, validate_qa
from backend.research.operation_lock import model_operation

BASE='qa-e873f9a0a191'
TARGET=160
SEED=9052026

def main():
    base,originals,variants=load_dataset(BASE)
    exclusion_titles=set(); exclusion_contexts=set(); exclusion_urls=set()
    # Include accepted and rejected examples from every prior dataset, not just the final one.
    for folder in DATASETS.glob('qa-*'):
        for name in ('originals.jsonl','rejected.jsonl'):
            for row in read_lines(folder/name):
                if row.get('title'): exclusion_titles.add(text_key(row['title']))
                if row.get('context'): exclusion_contexts.add(text_key(row['context']))
                if row.get('url'): exclusion_urls.add(row['url'])
    # Once the plan exists it is immutable; resume from that plan rather than resampling.
    plan_path=ROOT/'research/followup_holdout_plan.json'
    if plan_path.exists():
        plan=read_json(plan_path)
        directory=DATASETS/plan['dataset_id']
        candidates=read_lines(directory/'reserved_candidates.jsonl')
    else:
        by_title={};source_hashes={}
        for split in ('train','validation','test'):
            rows,source_hashes[split]=candidate_records('processed:wikipedia',split,100000,SEED)
            for row in rows:
                key=text_key(row['title'])
                if key in exclusion_titles or text_key(row['context']) in exclusion_contexts or row['url'] in exclusion_urls:
                    continue
                by_title.setdefault(key,{**row,'previous_corpus_split':split})
        groups={}
        for row in sorted(by_title.values(),key=lambda r:digest({'seed':SEED,'title':text_key(r['title'])})):
            groups.setdefault(row.get('topic','other'),[]).append(row)
        candidates=[]
        while len(candidates)<500 and any(groups.values()):
            for topic in sorted(groups):
                if groups[topic] and len(candidates)<500:candidates.append(groups[topic].pop(0))
        spec={'schema_version':3,'base_dataset':BASE,'target_new_test_articles':TARGET,'selection_seed':SEED,
              'excluded_title_count':len(exclusion_titles),'source_hashes':source_hashes,
              'reserved_candidates_sha256':digest(candidates),'teacher':base['specification']['teacher'],
              'policy':'Unused articles only; all earlier accepted/rejected QA titles and used URLs/contexts excluded. Selected before validation trials; never inspected for model selection.'}
        identifier='qa-'+digest(spec)[:12]
        directory=DATASETS/identifier;directory.mkdir(parents=True,exist_ok=True)
        for row in candidates:append_line(directory/'reserved_candidates.jsonl',row)
        plan={'dataset_id':identifier,'created_at':now(),'specification':spec,'available_unused_articles':len(by_title),
              'reserved_candidates':len(candidates),'selection_rule':'Fixed hash order with topic round-robin; first160 examples passing unchanged automatic checks. No student-model screening.'}
        write_json(plan_path,plan)
    if (directory/'manifest.json').exists():
        print(json.dumps(read_json(directory/'manifest.json'),indent=2));return
    with model_operation():
        generator=LocalGenerator(directory/'holdout_generation_ledger.jsonl')
        heldout=read_lines(directory/'fresh_test.jsonl')
        attempted={text_key(r['title']) for r in heldout+read_lines(directory/'rejected.jsonl')}
        for source in candidates:
            if len(heldout)>=TARGET:break
            if text_key(source['title']) in attempted:continue
            raw=generator.ask('Create ONE factual reading-comprehension question about the passage. '
                'The answer must be a short EXACT substring copied from the passage, at most 8 words. '
                'Do not include the answer in the question. Avoid questions about the title itself. '
                'Return ONLY JSON with keys "question" and "answer".\n'
                'Example: {"question":"In which year did the event occur?","answer":"1948"}\n\n'
                f"Article: {source['title']}\nPassage: {source['context']}")
            try:
                qa=validate_qa(parse_json(raw),source['context'])
                if not generator.consistent(qa['question'],qa['answer'],source['context']):
                    raise ValueError('Same-teacher second-pass answer did not match reference')
                if any(text_key(r['question'])==text_key(qa['question']) for r in heldout+originals):
                    raise ValueError('Duplicate earlier question')
            except ValueError as exc:
                append_line(directory/'rejected.jsonl',{'title':source['title'],'split':'test','error':str(exc),'output':raw});continue
            row={'id':digest({'title':source['title'],**qa})[:16],'split':'test',**qa,'context':source['context'],
                 'title':source['title'],'topic':source.get('topic','other'),'source_id':source.get('id'),
                 'url':source['url'],'revision_id':source.get('revision_id'),'license':source.get('license','CC BY-SA 4.0'),
                 'origin':'local_model_source_grounded_qa','review_status':'automatic_same_teacher_checked_not_human_reviewed',
                 'source_sha256':digest(source['context'].encode()),'previous_corpus_split':source['previous_corpus_split']}
            append_line(directory/'fresh_test.jsonl',row);heldout.append(row)
            if len(heldout)%20==0:print(f'Prepared sealed new holdout: {len(heldout)}/{TARGET}',flush=True)
        if len(heldout)<TARGET:raise ValueError(f'Only {len(heldout)} accepted holdout examples; target {TARGET}. Do not lower target after inspecting results.')
        combined=[r for r in originals if r['split']!='test']+heldout
        # Finalization writes new files only; it never modifies the first study.
        for name,rows in [('originals',combined),('variants',variants)]:
            (directory/(name+'.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
        audit=audit_records(combined,variants,set(base['limited_ids']))
        ledger=read_lines(directory/'holdout_generation_ledger.jsonl')
        manifest={**base,'id':plan['dataset_id'],'name':'Myanmar follow-up with new unseen holdout','created_at':now(),
                  'specification':plan['specification'],'counts':dict(Counter(r['split'] for r in combined)),
                  'originals_sha256':digest((directory/'originals.jsonl').read_bytes()),
                  'variants_sha256':digest((directory/'variants.jsonl').read_bytes()),'audit':audit,
                  'previous_dataset':BASE,'old_test_reused':False,
                  'verification':'Exact-span and separate pass of same teacher. No human verification. New holdout not used for model selection.',
                  'base_preparation_seconds':base['generation_seconds'],
                  'base_preparation_calls':base['generation_calls'],
                  'base_preparation_input_tokens':base['generation_input_tokens'],
                  'base_preparation_output_tokens':base['generation_output_tokens'],
                  'fresh_holdout_generation_calls':len(ledger),
                  'fresh_holdout_input_tokens':sum(r['input_tokens'] for r in ledger),
                  'fresh_holdout_output_tokens':sum(r['output_tokens'] for r in ledger),
                  'generation_calls':base['generation_calls']+len(ledger),
                  'generation_input_tokens':base['generation_input_tokens']+sum(r['input_tokens'] for r in ledger),
                  'generation_output_tokens':base['generation_output_tokens']+sum(r['output_tokens'] for r in ledger),
                  'fresh_holdout_generation_seconds':sum(r['seconds'] for r in ledger),
                  'generation_seconds':base['generation_seconds']+sum(r['seconds'] for r in ledger)}
        write_json(directory/'manifest.json',manifest)
        print(json.dumps({'dataset_id':manifest['id'],'counts':manifest['counts'],'audit':audit,'new_holdout_seconds':manifest['fresh_holdout_generation_seconds']},indent=2))

if __name__=='__main__':main()
