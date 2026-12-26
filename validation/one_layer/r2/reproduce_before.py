"""Reproduce the reviewed defect using the pinned legacy module, without edits.

Run in a disposable R2 checkout: python -m validation.one_layer.r2.reproduce_before.
Only this diagnostic imports the original calibrator source from Git e7b6a97;
released modules on disk and frozen evidence are not replaced.
"""
from copy import deepcopy
from pathlib import Path
import numpy as np
import subprocess,types,argparse
from ..run import read,write,MODEL,ROOT

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path(__file__).parent/'evidence/development/before')
    args=parser.parse_args()
    module=types.ModuleType('pdetector._calibrator_r1')
    source=subprocess.check_output(['git','show','e7b6a97455634759f560d385d861393ff20e3d8c:pdetector/calibrator.py'],cwd=ROOT)
    exec(compile(source,'git:e7b6a97:pdetector/calibrator.py','exec'),module.__dict__)
    fit=module.fit
    out=args.output
    original=read(ROOT/'validation/one_layer/evidence/calibrator/C01/measurement.json')
    outputs=[]
    for label,fraction in [('original',.25),('repeat',.85)]:
        spec=deepcopy(original)
        for u in spec['unknowns']:
            a,b=u['bounds'];u['initial']=a+fraction*(b-a)
        outputs.append(fit(spec,MODEL,out/label,starts=4,progress=lambda _:None))
    a,b=outputs
    result={'case':'C01','same_observation':True,'initial_fractions':[.25,.85],
        'effective_sigma_A':[a['effective_sigma_A'],b['effective_sigma_A']],
        'relative_weight_change_max':float(np.max(abs(np.array(a['effective_sigma_A'])/b['effective_sigma_A']-1))),
        'chi2_effective':[a['chi2_effective'],b['chi2_effective']],
        'status':[a['status'],b['status']]}
    assert result['relative_weight_change_max']>.01
    write(out/'weighting_defect.json',result)
    print(result,flush=True)

if __name__=='__main__':main()
