"""Freeze and run the complete validation-only augmentation improvement grid."""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.research.common import HOME, ROOT, RUNS, append_line, now, read_json
from backend.research.improvement import freeze_grid, get_grid, summarize_grid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['freeze', 'suite', 'run', 'summarize'])
    parser.add_argument('--grid')
    parser.add_argument('--protocol')
    parser.add_argument('--condition', choices=['repetition', 'augmentation'])
    parser.add_argument('--seed', type=int)
    args = parser.parse_args()
    if args.command == 'freeze':
        print(freeze_grid()['id'], flush=True)
        return
    if args.command == 'run':
        from backend.research.operation_lock import model_operation
        from backend.research.runner_v2 import run_condition
        with model_operation():
            print(run_condition(args.protocol, args.condition, args.seed), flush=True)
        return
    if args.command == 'summarize':
        print(summarize_grid(args.grid), flush=True)
        return
    grid = get_grid(args.grid)
    ledger = HOME / 'improvements' / args.grid / 'attempts.jsonl'
    for run in grid['spec']['order']:
        identifier = f"{run['protocol_id']}-{run['condition']}-{run['seed']}"
        directory = RUNS / identifier
        directory.mkdir(parents=True, exist_ok=True)
        if (directory / 'run.json').exists():
            print('Already completed:', identifier, flush=True)
            continue
        started = time.monotonic()
        append_line(ledger, {**run, 'event': 'started', 'at': now()})
        print('Starting:', run, now(), flush=True)
        env = {**os.environ, 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'}
        with (directory / 'execution.log').open('a') as logfile:
            process = subprocess.run([sys.executable, str(Path(__file__).resolve()), 'run',
                                      '--protocol', run['protocol_id'], '--condition', run['condition'],
                                      '--seed', str(run['seed'])], cwd=ROOT, env=env,
                                     stdout=logfile, stderr=subprocess.STDOUT)
        append_line(ledger, {**run, 'event': 'finished' if not process.returncode else 'failed',
                            'returncode': process.returncode, 'at': now(), 'wall_seconds': time.monotonic() - started})
        if process.returncode:
            raise SystemExit(f'Run failed: {identifier}; all logs preserved. No failed candidate excluded.')
        print('Completed:', run, read_json(directory / 'run.json')['validation'], flush=True)
    result = summarize_grid(args.grid)
    print('Selection:', result['selected_method'], 'EM difference:', result['exact_match_difference_vs_repetition'], flush=True)


if __name__ == '__main__':
    main()
