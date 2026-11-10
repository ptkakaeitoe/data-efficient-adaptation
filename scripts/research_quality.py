"""One quality iteration, not the unrun four-candidate sampling grid."""
import argparse
import os
import sys
import subprocess
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.research.common import ROOT, RUNS, HOME, append_line, now, read_json, write_json
from backend.research.operation_lock import model_operation
from backend.research.quality import prepare, freeze


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['prepare', 'freeze', 'run', 'suite'])
    p.add_argument('--dataset');p.add_argument('--protocol');p.add_argument('--condition')
    a=p.parse_args()
    if a.command=='prepare':
        with model_operation(): print(prepare(),flush=True)
    elif a.command=='freeze': print(freeze(a.dataset)['id'],flush=True)
    elif a.command=='run':
        from backend.research.quality_runner import run_condition
        with model_operation(): print(run_condition(a.protocol,a.condition,17),flush=True)
    else:
        records=[]
        folder=HOME/'quality'/a.protocol
        for condition in ['repetition','augmentation']:
            directory=RUNS/f'{a.protocol}-{condition}-17';directory.mkdir(parents=True,exist_ok=True)
            if not (directory/'run.json').exists():
                started=time.monotonic()
                append_line(folder/'attempts.jsonl',{'condition':condition,'seed':17,'event':'started','at':now()})
                with (directory/'execution.log').open('a') as log:
                    r=subprocess.run([sys.executable,__file__,'run','--protocol',a.protocol,'--condition',condition],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                                     env={**os.environ,'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'})
                append_line(folder/'attempts.jsonl',{'condition':condition,'seed':17,'event':'finished' if r.returncode==0 else 'failed','returncode':r.returncode,'seconds':time.monotonic()-started,'at':now()})
                if r.returncode:raise SystemExit('Failed run preserved: '+condition)
            row=read_json(directory/'run.json');records.append(row)
            print(condition,row['validation'],flush=True)
        summary={'protocol_id':a.protocol,'created_at':now(),'development_only':True,'seeds':[17],
                 'runs':records,'exact_match_difference':records[1]['validation']['exact_match']-records[0]['validation']['exact_match'],
                 'token_f1_difference':records[1]['validation']['token_f1']-records[0]['validation']['token_f1'],
                 'limitations':'One-seed small-validation iteration; no final holdout claim or statistical significance.'}
        write_json(folder/'comparison.json',summary)
        print(summary,flush=True)

if __name__=='__main__':main()
