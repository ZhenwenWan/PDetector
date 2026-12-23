"""Reproducible whole-device splits and reusable physics-generated experiments."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path
import time
import numpy as np
from scipy.stats import qmc
from simulator.export import write_json
from .workspaces import DEFAULT,DOMAIN,validate,validate_domain,case_at
from .workspaces import solve_curve,currents,fingerprint


def generate(output, base=None, domain=None, grid_size=5, holdouts=8, progress=print,
             val_count=None, test_count=None, reuse_train=None):
    base=validate(DEFAULT if base is None else base)
    domain=validate_domain(base,(__import__('pdetector.workspaces',fromlist=['schema']).schema(base.get('workspace','five_layer'))['domain']) if domain is None else domain)
    if type(grid_size) is not int or not 3<=grid_size<=9 or type(holdouts) is not int or not 4<=holdouts<=40:
        raise ValueError('Grid size must be 3..9; holdouts 4..40')
    if grid_size**len(domain)>250:
        raise ValueError('Limit one generation run to 250 training configurations')
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    if (out/'final_test_access.json').exists():
        raise ValueError('Dataset has entered final testing; create a new output directory')
    if (out/'dataset.json').exists():
        existing=json.loads((out/'dataset.json').read_text())
        if existing.get('format')==2 and existing.get('complete'):
            raise ValueError('Complete three-way dataset is frozen; create a new output directory')
    frozen=fingerprint(base);started=time.perf_counter()
    train=np.array(np.meshgrid(*([np.linspace(0,1,grid_size)]*len(domain)),indexing='ij')).reshape(len(domain),-1).T
    three_way=val_count is not None or test_count is not None
    val_count=10 if val_count is None else val_count
    test_count=14 if test_count is None else test_count
    if three_way and (type(val_count) is not int or type(test_count) is not int or not 4<=val_count<=40 or not 4<=test_count<=40):
        raise ValueError('Validation and test counts must be 4..40')
    held=qmc.LatinHypercube(len(domain),seed=4719).random(val_count if three_way else holdouts)
    test=qmc.LatinHypercube(len(domain),seed=91731).random(test_count)
    if three_way:
        # Near-corner devices are distinct from the training grid, including the
        # thin-layer/high-ionization high-gain region; neither is used to tune gates.
        held[:2]=[np.resize([.03,.97],len(domain)),np.resize([.97,.03],len(domain))]
        test[:2]=[np.resize([.015,.985],len(domain)),np.resize([.985,.015],len(domain))]
    manifest={'format':1,'framework':'PDetector','solver_fingerprint':frozen,'base_config':base,
        'domain':domain,'created_utc':datetime.now(timezone.utc).isoformat(),'train':[],'heldout':[],
        'excluded':[],'split':'Entire configurations; all voltage points stay within one split'}
    if three_way:
        manifest.update(format=2,val=[],test=[],val_seed=4719,test_seed=91731)
        del manifest['heldout']
    splits=[('train',train),('val' if three_way else 'heldout',held)]
    if three_way:splits.append(('test',test))
    for split,values in splits:
        for index,u in enumerate(values):
            c=case_at(base,domain,u);file=f'{split}/{index:04d}.json'
            cached=out/file
            if split=='train' and reuse_train and not cached.exists():
                cached=Path(reuse_train)/file
            curve=json.loads(cached.read_text()) if cached.exists() else None
            if curve is None or curve.get('config')!=c or curve.get('solver_fingerprint')!=frozen:
                curve=solve_curve(c)
            write_json(out/file,curve)
            try:currents(curve)
            except RuntimeError as e:
                manifest['excluded'].append({'split':split,'index':index,'reason':str(e)})
            manifest[split].append({'id':index,'features':u.tolist(),'file':file,
                                   'sha256':hashlib.sha256((out/file).read_bytes()).hexdigest()})
            progress(f'Dataset {split}: {index+1}/{len(values)}')
            write_json(out/'dataset.json',manifest)
    if fingerprint(base)!=frozen:raise RuntimeError('Physics sources changed during generation')
    manifest['seconds']=time.perf_counter()-started
    manifest['complete']=not manifest['excluded']
    assert_disjoint(manifest)
    write_json(out/'dataset.json',manifest)
    return manifest


def assert_disjoint(manifest):
    splits=['train','val','test'] if 'val' in manifest else ['train','heldout']
    seen=[]
    for split in splits:
        for row in manifest[split]:
            u=np.asarray(row['features'],dtype=float)
            if u.shape!=(len(manifest['domain']),) or not np.isfinite(u).all() or np.any((u<0)|(u>1)):
                raise ValueError('Invalid device features')
            if any(np.max(abs(u-v))<=1e-8 for _,v in seen):
                raise ValueError('Duplicate/overlapping whole-device split')
            seen.append((split,u))


def manifest_at(path):
    path=Path(path);path=path/'dataset.json' if path.is_dir() else path
    m=json.loads(path.read_text(encoding='utf-8'))
    if m['solver_fingerprint']!=fingerprint(m['base_config']) or not m.get('complete'):
        raise ValueError('Dataset is stale or contains excluded/nonconverged configurations')
    assert_disjoint(m)
    return path,m


def read_split(path,split):
    path,m=manifest_at(path)
    if split=='val' and 'val' not in m:split='heldout'
    if split not in m or split not in ('train','val','heldout','test'):raise ValueError('Unavailable split: '+split)
    result=[]
    for row in m[split]:
        data=(path.parent/row['file']).read_bytes()
        if row.get('sha256') and hashlib.sha256(data).hexdigest()!=row['sha256']:
            raise ValueError('Frozen dataset curve SHA mismatch')
        result.append((row,json.loads(data)))
    return result


def read(path):
    """Training API: opens train and validation labels only, never test files."""
    _,m=manifest_at(path)
    return m,read_split(path,'train'),read_split(path,'val')
