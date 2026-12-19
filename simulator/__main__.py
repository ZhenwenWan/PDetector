"""python -m simulator {serve,config,solve,train,calibrate,synthetic,baseline,test}."""
import argparse
import json
from pathlib import Path
import sys


def main(argv=None):
    p = argparse.ArgumentParser(description='Layered InP APD simulator, guarded surrogate and I-V calibrator')
    s = p.add_subparsers(dest='command', required=True)
    serve = s.add_parser('serve', help='Open the local browser interface')
    serve.add_argument('--port', type=int, default=8765)
    serve.add_argument('--no-browser', action='store_true')
    config = s.add_parser('config')
    config.add_argument('--output', default='simulator/examples/three_layer.json')
    solve = s.add_parser('solve')
    solve.add_argument('--config', default='simulator/examples/three_layer.json')
    solve.add_argument('--output', default='simulator/results/custom')
    solve.add_argument('--surrogate', help='Optional model.json; guarded physics fallback')
    train = s.add_parser('train')
    train.add_argument('--config', default='simulator/examples/three_layer.json')
    train.add_argument('--domain', help='JSON map of parameter paths to [lower, upper]')
    train.add_argument('--grid-size', type=int, default=6)
    train.add_argument('--holdouts', type=int, default=12)
    train.add_argument('--output', default='simulator/results/surrogate')
    fit = s.add_parser('calibrate')
    fit.add_argument('--measurement', required=True)
    fit.add_argument('--csv', help='Optional CSV with voltage_V,current_A,sigma_A columns')
    fit.add_argument('--starts', type=int, default=3)
    fit.add_argument('--max-nfev', type=int, default=30)
    fit.add_argument('--output', default='simulator/results/fit')
    synthetic = s.add_parser('synthetic')
    synthetic.add_argument('--output', default='simulator/results/synthetic')
    baseline = s.add_parser('baseline')
    baseline.add_argument('--output', default='simulator/results/baseline')
    s.add_parser('verify', help='Recheck the delivered dataset, fit and acceptance evidence')
    mesh = s.add_parser('mesh-check', help='Self-refinement of the default layered device')
    mesh.add_argument('--output', default='simulator/results/mesh')
    s.add_parser('test')
    args = p.parse_args(argv)
    try:
        from .config import DEFAULT, load
        from .export import write_json, export_curve
        if args.command == 'serve':
            from .server import serve
            serve(args.port, not args.no_browser)
        elif args.command == 'config':
            write_json(args.output, DEFAULT)
            print(args.output)
        elif args.command == 'solve':
            c = load(args.config)
            if args.surrogate:
                from .surrogate import predict
                curve = predict(c, args.surrogate)
            else:
                from .physics import solve_curve
                curve = solve_curve(c)
            print(export_curve(curve, args.output))
            print('engine:', curve['engine'], curve.get('fallback_reason', ''))
            return 2 if any(p['status'] == 'nonconverged' for p in curve['points']) else 0
        elif args.command == 'train':
            from .surrogate import train
            domain = json.loads(Path(args.domain).read_text()) if args.domain else None
            result = train(args.output, load(args.config), domain, args.grid_size, args.holdouts)
            print(json.dumps({k: result[k] for k in ('validated', 'worst_curve_rms_relative', 'maximum_relative', 'timing')}, indent=2))
            return 0 if result['validated'] else 2
        elif args.command == 'calibrate':
            from .calibrate import read_measurement, fit
            r = fit(read_measurement(args.measurement, args.csv), args.output, args.starts, args.max_nfev)
            print(json.dumps({k: r[k] for k in ('status', 'parameters', 'second_measurement')}, indent=2))
            return 0 if r['status'] == 'identified' else 2
        elif args.command == 'synthetic':
            from .calibrate import synthetic
            synthetic(args.output)
            print(Path(args.output)/'synthetic_measurement.json')
        elif args.command == 'baseline':
            from .baseline import run
            r = run(args.output)
            print(json.dumps(r['summary'], indent=2))
            return 0 if r['reproduced_expected_status'] else 2
        elif args.command == 'verify':
            from .verification import verify
            r = verify()
            print(json.dumps(r, indent=2))
            return 0 if r['passed'] else 2
        elif args.command == 'mesh-check':
            from .mesh_check import run
            r = run(args.output)
            print(json.dumps(r, indent=2))
            return 0 if r['passed'] else 2
        elif args.command == 'test':
            import unittest
            result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('simulator.test_workflows'))
            return 0 if result.wasSuccessful() else 2
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as error:
        print('Simulator: '+str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
