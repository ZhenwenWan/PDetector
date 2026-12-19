"""python -m fvm_carriers_1d {solve,prepare-reference,validate,report}."""
import argparse
import json
from pathlib import Path
import sys

from .reference import TASK,prepare,make_model,save
from .validation import store


def main(argv=None):
    p=argparse.ArgumentParser(description='Independent 1D Poisson/SG finite-volume carrier solver')
    sub=p.add_subparsers(dest='command',required=True)
    archive=sub.add_parser('prepare-reference',help='Archive an explicitly supplied confirmed 2D result without running Elmer')
    archive.add_argument('--source',type=Path,required=True,help='Folder containing a confirmed SIF, VTU and field_checks.json')
    solve=sub.add_parser('solve',help='Solve a configured 1D case without any 2D or Elmer runtime')
    solve.add_argument('--config',type=Path,default=TASK/'examples/centerline.json')
    solve.add_argument('--nodes',type=int,default=801)
    solve.add_argument('--output',type=Path,default=TASK/'results/standalone')
    solve.add_argument('--recombination',choices=['none','srh','reference_affine'])
    solve.add_argument('--tolerance',type=float,default=1e-10)
    solve.add_argument('--max-iterations',type=int,default=120)
    validate=sub.add_parser('validate',help='Analytic tests, refinement and honest 1D vs 2D comparison')
    validate.add_argument('--output',type=Path,default=TASK/'results')
    validate.add_argument('--pdf',action='store_true')
    report=sub.add_parser('report',help='Rebuild the illustrated PDF from saved metrics')
    report.add_argument('--results',type=Path,default=TASK/'results')
    a=p.parse_args(argv)
    if a.command=='prepare-reference':prepare(a.source);return 0
    if a.command=='solve':
        if a.nodes<3 or a.nodes>20001:p.error('--nodes must be 3..20001')
        if a.tolerance<=0 or a.max_iterations<1:p.error('Positive tolerance/iteration limit required')
        config=json.loads(a.config.read_text())
        if a.recombination is not None:config['recombination']=a.recombination
        model=make_model(config,a.nodes)
        try:result=model.solve(tolerance=a.tolerance,max_iterations=a.max_iterations)
        except RuntimeError as error:
            save(a.output/'failure.json',dict(converged=False,reason=str(error),config=config));print(str(error),file=sys.stderr);return 2
        store(a.output,result);save(a.output/'config.json',config)
        save(a.output/'numerical_inputs.json',dict(nodes=a.nodes,tolerance=a.tolerance,max_iterations=a.max_iterations))
        print(json.dumps(result['report'],indent=2));return 0
    if a.command=='validate':
        from .validation import run
        summary=run(a.output)
        if a.pdf:
            from .report import build
            print(build(a.output))
        return 0 if summary['numerical_verification']['passed'] and summary['self_refinement_passed'] and summary['primary_reference_agreement']['agreement_passed'] else 2
    from .report import build
    print(build(a.results));return 0


if __name__=='__main__':raise SystemExit(main())
