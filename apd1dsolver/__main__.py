"""CLI: python -m apd1dsolver solve|validate|report."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
from .cases import build, sweep
from .solver import save_result, ConvergenceError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    solve = sub.add_parser('solve')
    solve.add_argument('--config', default='apd1dsolver/examples/inp_resistor.json')
    solve.add_argument('--output', default='apd1dsolver/results/solve')
    solve.add_argument('--voltage', type=float)
    solve.add_argument('--nodes', type=int)
    solve.add_argument('--steps', type=int, default=11, help='Continuation points including zero')
    validate = sub.add_parser('validate')
    validate.add_argument('--output', default='apd1dsolver/results')
    validate.add_argument('--report', action='store_true')
    report = sub.add_parser('report')
    report.add_argument('--results', default='apd1dsolver/results')
    args = parser.parse_args(argv)
    try:
        if args.command == 'solve':
            config = json.loads(Path(args.config).read_text())
            if args.nodes is not None:
                config['nodes'] = args.nodes
            if args.voltage is not None:
                config['voltage_V'] = args.voltage
            if args.steps < 2:
                raise ValueError('At least two continuation points required')
            results = sweep(config, np.linspace(0, config.get('voltage_V', 0), args.steps))
            output = Path(args.output)
            for index, (_, r, c) in enumerate(results):
                save_result(r, output/'sweep'/f'{index:03d}', c)
            save_result(results[-1][1], output, results[-1][2])
            print(json.dumps(results[-1][1]['report'], indent=2))
        elif args.command == 'validate':
            from .validation import run_validation
            data = run_validation(args.output)
            print(f"{sum(c['passed'] for c in data['checks'])}/{len(data['checks'])} verification gates passed")
            if args.report:
                from .report import create_report
                print(create_report(args.output))
            return 0 if data['status'] == 'passed' else 2
        else:
            from .report import create_report
            print(create_report(args.results))
    except (ConvergenceError, ValueError, OSError) as error:
        print(f'APD1DSolver failed: {error}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
