"""Reproducible whole-device splits and reusable physics-generated experiments."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import numpy as np
from scipy.stats import qmc
from simulator.export import write_json
from .config import DEFAULT,DOMAIN,validate,validate_domain,case_at
from .physics import solve_curve,currents,fingerprint


def generate(output, base=None, domain=None, grid_size=5, holdouts=8, progress=print):
    base=validate(DEFAULT if base is None else base)
    domain=validate_domain(base,DOMAIN if domain is None else domain)
    if type(grid_size) is not int or not 3<=grid_size<=9 or type(holdouts) is not int or not 4<=holdouts<=40:
        raise ValueError('Grid size must be 3..9; holdouts 4..40')
    if grid_size**len(domain)>250:
        raise ValueError('Limit one generation run to 250 training configurations')
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    frozen=fingerprint();started=time.perf_counter()
    train=np.array(np.meshgrid(*([np.linspace(0,1,grid_size)]*len(domain)),indexing='ij')).reshape(len(domain),-1).T
    held=qmc.LatinHypercube(len(domain),seed=4719).random(holdouts)
    manifest={'format':1,'framework':'PDetector','solver_fingerprint':frozen,'base_config':base,
        'domain':domain,'created_utc':datetime.now(timezone.utc).isoformat(),'train':[],'heldout':[],
        'excluded':[],'split':'Entire configurations; all voltage points stay within one split'}
    for split,values in [('train',train),('heldout',held)]:
        for index,u in enumerate(values):
            c=case_at(base,domain,u);file=f'{split}/{index:04d}.json'
            curve=solve_curve(c)
            write_json(out/file,curve)
            try:currents(curve)
            except RuntimeError as e:
                manifest['excluded'].append({'split':split,'index':index,'reason':str(e)})
            manifest[split].append({'id':index,'features':u.tolist(),'file':file})
            progress(f'Dataset {split}: {index+1}/{len(values)}')
            write_json(out/'dataset.json',manifest)
    if fingerprint()!=frozen:raise RuntimeError('Physics sources changed during generation')
    manifest['seconds']=time.perf_counter()-started
    manifest['complete']=not manifest['excluded']
    write_json(out/'dataset.json',manifest)
    return manifest


def read(path):
    path=Path(path);path=path/'dataset.json' if path.is_dir() else path
    m=json.loads(path.read_text(encoding='utf-8'))
    if m['solver_fingerprint']!=fingerprint() or not m.get('complete'):
        raise ValueError('Dataset is stale or contains excluded/nonconverged configurations')
    return m,[(row,json.loads((path.parent/row['file']).read_text())) for row in m['train']],[(row,json.loads((path.parent/row['file']).read_text())) for row in m['heldout']]
