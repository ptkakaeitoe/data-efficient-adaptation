"""Run the frozen local comparison in isolated processes and preserve every log."""
import argparse
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.research.common import ROOT, RUNS, now, read_json, write_json
from backend.research.protocol import get_protocol

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--protocol', required=True)
args = parser.parse_args()
protocol = get_protocol(args.protocol)
conditions = protocol['config']['conditions']
order = [('baseline', 0)]
for index, seed in enumerate(protocol['config']['seeds']):
    order.extend((condition, seed) for condition in conditions[index % len(conditions):] + conditions[:index % len(conditions)])
plan_path = ROOT / 'research' / (args.protocol + '-execution.json')
if not plan_path.exists():
    write_json(plan_path, {'protocol_id': args.protocol, 'created_at': now(), 'order': order,
                          'isolation': 'Fresh Python process per condition and seed',
                          'budget_rationale': 'Default 262144-token budget retained after 16384-token validation-only feasibility pilot; no test-informed tuning.'})
for condition, seed in order:
    identifier = f'{args.protocol}-{condition}-{seed}'
    directory = RUNS / identifier
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'run.json').exists():
        print('Already completed:', identifier, flush=True)
        continue
    print('Starting:', identifier, now(), flush=True)
    with (directory / 'execution.log').open('a') as logfile:
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/research.py'), 'run', '--protocol', args.protocol,
                                 '--condition', condition, '--seed', str(seed)], cwd=ROOT, stdout=logfile, stderr=subprocess.STDOUT)
    if result.returncode:
        raise SystemExit(f'Run failed: {identifier}; inspect its execution.log')
    record = read_json(directory / 'run.json')
    print('Completed:', identifier, record.get('test') or record.get('validation'), flush=True)
print('Suite completed:', args.protocol, now(), flush=True)
