import argparse
import json
from pathlib import Path
import unittest


def main(argv=None):
    p=argparse.ArgumentParser(description='PDetector / five-layer photodetector design framework')
    s=p.add_subparsers(dest='command',required=True)
    app=s.add_parser('serve');app.add_argument('--port',type=int,default=8766);app.add_argument('--no-browser',action='store_true')
    solve=s.add_parser('solve');solve.add_argument('--config',default='pdetector/examples/five_layer.json');solve.add_argument('--output',default='pdetector/results/custom')
    data=s.add_parser('dataset');data.add_argument('--config',default='pdetector/examples/five_layer.json');data.add_argument('--domain',default='pdetector/examples/domain.json');data.add_argument('--grid-size',type=int,default=5);data.add_argument('--holdouts',type=int,default=8);data.add_argument('--output',default='pdetector/results/dataset')
    tr=s.add_parser('train');tr.add_argument('--dataset',default='pdetector/results/dataset');tr.add_argument('--settings');tr.add_argument('--output',default='pdetector/results/pinn')
    ver=s.add_parser('verify-case');ver.add_argument('--config',default='pdetector/examples/five_layer.json');ver.add_argument('--model',default='pdetector/results/pinn/model.zip');ver.add_argument('--output',default='pdetector/results/verification')
    cal=s.add_parser('calibrate');cal.add_argument('--measurement',required=True);cal.add_argument('--model',default='pdetector/results/pinn/model.zip');cal.add_argument('--output',default='pdetector/results/calibration')
    inv=s.add_parser('inverse-create');inv.add_argument('--spec',required=True);inv.add_argument('--model',default='pdetector/results/pinn/model.zip');inv.add_argument('--output',default='pdetector/results/campaign')
    step=s.add_parser('inverse-step');step.add_argument('--campaign',default='pdetector/results/campaign/campaign.json');step.add_argument('--steps',type=int,default=1)
    ingest=s.add_parser('inverse-ingest');ingest.add_argument('--campaign',required=True);ingest.add_argument('--experiment',required=True)
    s.add_parser('test');s.add_parser('validate');s.add_parser('report')
    args=p.parse_args(argv);progress=lambda m:print(m,flush=True)
    try:
        from .config import load
        from .exports import export_curve,report
        if args.command=='serve':
            from .server import serve;serve(args.port,not args.no_browser)
        elif args.command=='solve':
            from .physics import solve_curve
            r=solve_curve(load(args.config),progress);print(export_curve(r,args.output));return 2 if any(p['status']=='nonconverged' for p in r['points']) else 0
        elif args.command=='dataset':
            from .dataset import generate
            r=generate(args.output,load(args.config),json.loads(Path(args.domain).read_text()),args.grid_size,args.holdouts,progress)
            return 0 if r['complete'] else 2
        elif args.command=='train':
            from .pinn import train
            settings=json.loads(Path(args.settings).read_text()) if args.settings else None
            m=train(args.dataset,args.output,settings,progress);print(json.dumps(m.meta['heldout'],indent=2));return 0 if m.meta['validated'] else 2
        elif args.command=='verify-case':
            from .pinn import verify_case
            r=verify_case(load(args.config),args.model,args.output);report('verification',r,args.output);print(r['curve_error'])
        elif args.command=='calibrate':
            from .calibrator import fit
            r=fit(json.loads(Path(args.measurement).read_text()),args.model,args.output,progress=progress);report('calibration',r,args.output);print(r['status']);return 0 if r['status']=='identified' else 2
        elif args.command=='inverse-create':
            from .inverse import create
            r=create(json.loads(Path(args.spec).read_text()),args.model,args.output);report('campaign',r,args.output)
        elif args.command=='inverse-step':
            from .inverse import step
            if not 1<=args.steps<=10:raise ValueError('Use 1..10 iterations')
            for _ in range(args.steps):r=step(args.campaign,progress)
            report('campaign',r,Path(args.campaign).parent);print(r['status'])
        elif args.command=='inverse-ingest':
            from .inverse import ingest
            r=ingest(args.campaign,json.loads(Path(args.experiment).read_text()),progress);report('campaign',r,Path(args.campaign).parent)
        elif args.command=='test':
            result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('pdetector.test_framework'));return 0 if result.wasSuccessful() else 2
        elif args.command=='validate':
            from .validation import run
            r=run();print(json.dumps(r,indent=2));return 0 if r['passed'] else 2
        elif args.command=='report':
            from .report import build;print(build())
    except (ValueError,KeyError,OSError,TypeError,RuntimeError) as e:
        import sys;print('PDetector: '+str(e),file=sys.stderr);return 2
    return 0


if __name__=='__main__':raise SystemExit(main())
