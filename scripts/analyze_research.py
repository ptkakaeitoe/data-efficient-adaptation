"""Export the complete frozen comparison; does not train or alter predictions."""
import argparse
import csv
import json
import shutil
import sys
from pathlib import Path
from statistics import mean
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.research.api import export
from backend.research.common import ROOT, RUNS, DATASETS, digest, read_json, write_json
from backend.research.metrics import normalize_answer
from backend.research.protocol import get_protocol

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--protocol',required=True)
args=parser.parse_args()
protocol=get_protocol(args.protocol)
config=protocol['config']
expected=[('baseline',0)]+[(condition,seed) for condition in config['conditions'] for seed in config['seeds']]
for condition,seed in expected:
    path=RUNS/f'{args.protocol}-{condition}-{seed}'/'run.json'
    if not path.exists(): raise SystemExit(f'Incomplete suite: {path.parent.name}')
output=ROOT/'research/results'/args.protocol
output.mkdir(parents=True,exist_ok=True)
result=export(args.protocol)
write_json(output/'comparison.json',result)
(output/'runs.csv').write_text(export(args.protocol,format='csv').body.decode().replace('\r\n','\n'))
write_json(output/'protocol.json',protocol)
shutil.copy2(DATASETS/config['dataset_id']/'manifest.json',output/'dataset_manifest.json')
# This explicitly posthoc descriptive diagnostic is not an alternative accuracy metric.
diagnostics=[]
for run in result['runs']:
    split='test' if run['stage']=='main' else 'validation'
    predictions=read_json(RUNS/run['id']/f'{split}_predictions.json')
    matches=[]
    for row in predictions:
        gold=normalize_answer(row['answer']);pred=normalize_answer(row['prediction'])
        matches.append(bool(gold and (' '+gold+' ') in (' '+pred+' ')))
    diagnostics.append({'id':run['id'],'condition':run['condition'],'seed':run['seed'],
        'n':len(predictions),'reference_token_sequence_present':mean(matches),
        'exact_match':run[split]['exact_match'],'mean_output_words':mean(len(r['prediction'].split()) for r in predictions)})
write_json(output/'posthoc_format_diagnostic.json',{'scope':'Posthoc string-containment diagnostic, not semantic correctness or a replacement primary metric. It can count an answer embedded in a contradiction or irrelevant response.','runs':diagnostics})
write_json(output/'verification.json',{'all_expected_runs_present':True,'expected_runs':len(expected),
    'adapted_run_tokens':sorted({r['processed_tokens'] for r in result['runs'] if r['condition']!='baseline'}),
    'all_completed':all(r['status']=='completed' for r in result['runs']),
    'all_test_n':sorted({r['test']['n'] for r in result['runs']}),
    'all_protocol_hashes_match':all(r['protocol_sha256']==protocol['config_sha256'] for r in result['runs']),
    'frozen_runtime_source_matches':{name:digest((ROOT/'backend/research'/name).read_bytes())==value for name,value in config.get('runtime_source_sha256',{}).items()}})
print(json.dumps({'output':str(output),'summary':result['summary'],
                 'primary_paired_comparison':result.get('primary_paired_comparison'),
                 'paired_comparison':result['paired_comparison']},indent=2))
