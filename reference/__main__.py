import argparse
from dataclasses import asdict
import json
from pathlib import Path
import unittest
from .model import ReferenceConfig, solve_path, export_case, ConvergenceError


def main(argv=None):
    p=argparse.ArgumentParser(description='Reference: five-layer all-InP APD and steady-state animation')
    s=p.add_subparsers(dest='command',required=True)
    v=s.add_parser('validate');v.add_argument('--output',default='reference/results')
    r=s.add_parser('report');r.add_argument('--results',default='reference/results')
    a=s.add_parser('animate')
    s.add_parser('test')
    s.add_parser('bias-audit')
    c=s.add_parser('config');c.add_argument('--output',default='reference/reference_config.json')
    so=s.add_parser('solve');so.add_argument('--config',default='reference/reference_config.json');so.add_argument('--output',default='reference/results/custom')
    args=p.parse_args(argv)
    try:
        if args.command=='validate':
            from .validation import run
            data=run(args.output)
            return 0 if data['status']=='passed' else 2
        if args.command=='report':
            from .report import create
            create(args.results)
        elif args.command=='animate':
            from .animation.build import build
            build()
        elif args.command=='bias-audit':
            from .bias_audit import audit
            audit()
        elif args.command=='test':
            suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in
                ['reference.test_reference','apd1dsolver.test_solver','fvm_carriers_1d.test_solver'])
            return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 2
        elif args.command=='config':
            Path(args.output).write_text(json.dumps(asdict(ReferenceConfig()),indent=2)+'\n')
            print(args.output)
        elif args.command=='solve':
            config=ReferenceConfig(**json.loads(Path(args.config).read_text()))
            device,result=solve_path(config,output=args.output)[-1]
            export_case(result,device.config,Path(args.output)/'final')
            print(json.dumps(result['report'],indent=2))
    except (ConvergenceError,ValueError,TypeError,OSError) as error:
        import sys
        print('Reference failed: '+str(error),file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':raise SystemExit(main())
