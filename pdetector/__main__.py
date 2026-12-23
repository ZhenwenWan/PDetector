import argparse
import json
from pathlib import Path
import unittest


def main(argv=None):
    p=argparse.ArgumentParser(description='PDetector / five-layer photodetector design framework')
    s=p.add_subparsers(dest='command',required=True)
    app=s.add_parser('serve');app.add_argument('--port',type=int,default=8766);app.add_argument('--no-browser',action='store_true')
    solve=s.add_parser('solve');solve.add_argument('--config',default='pdetector/examples/five_layer.json');solve.add_argument('--output',default='pdetector/results/custom')
    data=s.add_parser('dataset');data.add_argument('--config',default='pdetector/examples/five_layer.json');data.add_argument('--domain',default='pdetector/examples/domain.json');data.add_argument('--grid-size',type=int,default=5);data.add_argument('--holdouts',type=int,default=8);data.add_argument('--output',default='pdetector/results/dataset_v2')
    data.add_argument('--val-count',type=int,default=10);data.add_argument('--test-count',type=int,default=14);data.add_argument('--legacy-split',action='store_true');data.add_argument('--reuse-train')
    tr=s.add_parser('train');tr.add_argument('--dataset',default='pdetector/results/dataset_v2');tr.add_argument('--settings');tr.add_argument('--output',default='pdetector/results/pinn_v2')
    tr.add_argument('--physics-steps',type=int);tr.add_argument('--physics-weight',type=float)
    ver=s.add_parser('verify-case');ver.add_argument('--config',default='pdetector/examples/five_layer.json');ver.add_argument('--model',default='pdetector/results/pinn/model.zip');ver.add_argument('--output',default='pdetector/results/verification')
    ver.add_argument('--heldout-sample',type=int);ver.add_argument('--dataset',default='pdetector/results/dataset_v2')
    cal=s.add_parser('calibrate');cal.add_argument('--measurement');cal.add_argument('--csv');cal.add_argument('--metadata');cal.add_argument('--loss',choices=['linear','soft_l1','huber']);cal.add_argument('--profile',action='store_true');cal.add_argument('--model',default='pdetector/results/pinn/model.zip');cal.add_argument('--output',default='pdetector/results/calibration')
    ev=s.add_parser('evaluate');ev.add_argument('--dataset',default='pdetector/results/dataset_v2');ev.add_argument('--models',nargs='+',required=True);ev.add_argument('--split',choices=['val','test'],required=True);ev.add_argument('--output',default='pdetector/results/final')
    ab=s.add_parser('ablate');ab.add_argument('--dataset',default='pdetector/results/dataset_v2');ab.add_argument('--output',default='pdetector/results/ablation');ab.add_argument('--seeds',type=int,nargs='+',default=[814,815,816]);ab.add_argument('--final',action='store_true')
    ab.add_argument('--wall-baseline',action='store_true')
    stress=s.add_parser('calibration-stress');stress.add_argument('--model',default='pdetector/results/pinn/model.zip');stress.add_argument('--truth',default='pdetector/results/validation/hidden_device/result.json');stress.add_argument('--output',default='pdetector/results/calibration_stress');stress.add_argument('--repeats',type=int,default=3)
    inv=s.add_parser('inverse-create');inv.add_argument('--spec',required=True);inv.add_argument('--model',default='pdetector/results/pinn/model.zip');inv.add_argument('--output',default='pdetector/results/campaign')
    step=s.add_parser('inverse-step');step.add_argument('--campaign',default='pdetector/results/campaign/campaign.json');step.add_argument('--steps',type=int,default=1)
    ingest=s.add_parser('inverse-ingest');ingest.add_argument('--campaign',required=True);ingest.add_argument('--experiment',required=True)
    s.add_parser('test');s.add_parser('test-all');va=s.add_parser('validate');va.add_argument('--fresh',action='store_true');s.add_parser('report')
    args=p.parse_args(argv);progress=lambda m:print(m,flush=True)
    try:
        from .workspaces import load
        from .exports import export_curve,report
        if args.command=='serve':
            from .server import serve;serve(args.port,not args.no_browser)
        elif args.command=='solve':
            from .workspaces import solve_curve
            r=solve_curve(load(args.config),progress);print(export_curve(r,args.output));return 2 if any(p['status']=='nonconverged' for p in r['points']) else 0
        elif args.command=='dataset':
            from .dataset import generate
            r=generate(args.output,load(args.config),json.loads(Path(args.domain).read_text()),args.grid_size,args.holdouts,progress,
                       val_count=None if args.legacy_split else args.val_count,test_count=None if args.legacy_split else args.test_count,reuse_train=args.reuse_train)
            return 0 if r['complete'] else 2
        elif args.command=='train':
            from .pinn import train
            settings=json.loads(Path(args.settings).read_text()) if args.settings else {}
            if args.physics_steps is not None:settings['physics_steps']=args.physics_steps
            if args.physics_weight is not None:settings['physics_weight']=args.physics_weight
            m=train(args.dataset,args.output,settings,progress);print(json.dumps(m.meta['heldout'],indent=2));return 0 if m.meta['validated'] else 2
        elif args.command=='verify-case':
            from .pinn import verify_case
            config=load(args.config)
            if args.heldout_sample is not None:
                from .dataset import read_split
                rows=read_split(args.dataset,'val')
                if not 0<=args.heldout_sample<len(rows):raise ValueError('Validation sample index out of range')
                config=rows[args.heldout_sample][1]['config']
            r=verify_case(config,args.model,args.output);report('verification',r,args.output);print(r['sample_scope'],r['curve_error'])
        elif args.command=='calibrate':
            from .calibrator import fit,read_csv
            if bool(args.csv)==bool(args.measurement):raise ValueError('Supply exactly one of --csv or --measurement')
            spec=read_csv(args.csv,args.metadata) if args.csv else json.loads(Path(args.measurement).read_text())
            r=fit(spec,args.model,args.output,progress=progress,loss=args.loss,profile=args.profile);report('calibration',r,args.output);print(r['status']);return 0 if r['status']=='identified' else 2
        elif args.command=='evaluate':
            from .evaluation import evaluate
            r=evaluate(args.dataset,args.models,args.output,args.split)
            for model in r['models']:
                print(model['model'])
                for split,score in model['splits'].items():
                    if split!='train':print(f"  {split}: worst RMS {100*score['worst_rms_relative']:.4f}%, median RMS {100*score['median_rms_relative']:.4f}%, max {100*score['maximum_relative']:.4f}%")
            print(Path(args.output)/'FINAL.md')
        elif args.command=='ablate':
            from .benchmarks import ablate,wall_baseline
            if args.final and args.wall_baseline:raise ValueError('Freeze wall controls before --final')
            if args.wall_baseline:wall_baseline(args.dataset,args.output)
            else:ablate(args.dataset,args.output,args.seeds,args.final)
            print(Path(args.output)/('COMPARISON.md' if args.final else 'plan.json'))
        elif args.command=='calibration-stress':
            from .benchmarks import calibration_stress
            calibration_stress(args.model,args.truth,args.output,args.repeats);print(Path(args.output)/'STRESS.md')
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
        elif args.command in ('test','test-all'):
            from .testing import suite
            result=unittest.TextTestRunner(verbosity=2).run(suite());return 0 if result.wasSuccessful() else 2
        elif args.command=='validate':
            from .validation import run
            r=run(fresh=args.fresh);print(json.dumps(r,indent=2));return 0 if r['passed'] else 2
        elif args.command=='report':
            from .report import build;print(build())
    except (ValueError,KeyError,OSError,TypeError,RuntimeError) as e:
        import sys;print('PDetector: '+str(e),file=sys.stderr);return 2
    return 0


if __name__=='__main__':raise SystemExit(main())
