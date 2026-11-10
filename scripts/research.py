"""Command-line interface to the same research engine used by the app."""
import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('prepare')
    p.add_argument('--dataset', default='processed:wikipedia')
    p.add_argument('--train', type=int, default=160)
    p.add_argument('--validation', type=int, default=40)
    p.add_argument('--test', type=int, default=80)
    p.add_argument('--seed', type=int, default=2026)
    p = sub.add_parser('register')
    p.add_argument('--dataset', required=True)
    p.add_argument('--budget', type=int, default=262144)
    p.add_argument('--stage', choices=['pilot', 'main'], default='main')
    p.add_argument('--seeds', default='17,42,2026')
    p = sub.add_parser('run')
    p.add_argument('--protocol', required=True)
    p.add_argument('--condition', choices=['baseline', 'repetition', 'augmentation', 'full_data', 'all'], default='all')
    p.add_argument('--seed', type=int)
    args = parser.parse_args()
    from backend.research.operation_lock import model_operation, OperationBusyError
    try:
        with model_operation() if args.command in {'prepare', 'run'} else nullcontext():
            result = execute(args)
    except OperationBusyError as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps(result, indent=2), flush=True)


def execute(args):
    if args.command == 'prepare':
        from backend.research.data import prepare_dataset
        result = prepare_dataset({'dataset_id': args.dataset, 'train_articles': args.train,
                                  'validation_articles': args.validation, 'test_articles': args.test, 'seed': args.seed})
    elif args.command == 'register':
        from backend.research.protocol import ProtocolRequest, create_protocol
        result = create_protocol(ProtocolRequest(dataset_id=args.dataset, token_budget=args.budget,
                                                 stage=args.stage, seeds=[int(s) for s in args.seeds.split(',')]))
    else:
        from backend.research.protocol import get_protocol
        from backend.research.runner import run_condition
        protocol = get_protocol(args.protocol)
        result = []
        conditions = ['baseline', *protocol['config']['conditions']] if args.condition == 'all' else [args.condition]
        for condition in conditions:
            seeds = [0] if condition == 'baseline' else ([args.seed] if args.seed is not None else protocol['config']['seeds'])
            for seed in seeds:
                result.append(run_condition(args.protocol, condition, seed))
    return result


if __name__ == '__main__':
    main()
