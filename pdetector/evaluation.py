"""Explicit, audited post-selection evaluation. Never imported by training."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import numpy as np
import torch
from simulator.export import write_json
from apd1dsolver.solver import NREF
from .dataset import manifest_at, read_split
from .pinn import load, errors, DTYPE
from .constraints import fields_to_normalized, normalized_to_unknowns, device_for


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def summarize(rows):
    return {'worst_rms_relative':max(r['rms_relative'] for r in rows),
            'median_rms_relative':float(np.median([r['rms_relative'] for r in rows])),
            'maximum_relative':max(r['maximum_relative'] for r in rows),
            'per_device':rows}


def score(model, data, fields=False):
    units=[r['features'] for r,_ in data]
    predicted=model.predict_units(units)[0]
    rows=[];residuals=[];field_errors=[]
    for (row,curve),current in zip(data,predicted):
        entry={'id':row['id'],'features':row['features'],**errors([p['current_A'] for p in curve['points']],current)}
        rows.append(entry)
        if not fields:continue
        c=curve['config'];normal=model.fields(row['features'])
        truth=fields_to_normalized(curve['profiles'],model.meta['phi_scale'],c['ambient_K'])
        # Native scales are always derived from the same reference state for every arm.
        for j,v in enumerate(c['voltages_V']):
            d=device_for(c,v,truth[j],model.meta['phi_scale'])
            y=normalized_to_unknowns(torch.tensor(normal[j],dtype=DTYPE),model.meta['phi_scale'],c['ambient_K']).numpy()
            raw=d.residual(y)
            residuals.append(float(np.sqrt(np.mean(raw**2))))
        physical=np.stack((normal[:,:,0]*model.meta['phi_scale'],
                           NREF*np.exp(np.clip(normal[:,:,1]*30,-150,150)),
                           NREF*np.exp(np.clip(normal[:,:,2]*30,-150,150)),
                           c['ambient_K']+normal[:,:,3]*10),axis=-1)
        actual=np.stack([np.column_stack([p[k] for k in ('potential_V','electron_m3','hole_m3','temperature_K')]) for p in curve['profiles']])
        ferr={name:float(np.linalg.norm(physical[:,:,k]-actual[:,:,k])/max(np.linalg.norm(actual[:,:,k]),1e-30))
              for k,name in enumerate(('potential','n','p','T'))}
        ferr['carrier_log_normalized_rms']=float(np.sqrt(np.mean((normal[:,:,1:3]-truth[:,:,1:3])**2)))
        field_errors.append(ferr);entry['field_relative_l2']=ferr
    result=summarize(rows)
    if fields:
        result['field_relative_l2_mean']={k:float(np.mean([f[k] for f in field_errors])) for k in field_errors[0]}
        result['mean_FVM_residual_norm']=float(np.mean(residuals))
        result['residual_device_bias_pairs']=len(residuals)
        result['residual_definition']='RMS native dimensionless residual, reference-state carrier scaling; all nodes, equations and biases'
    return result


def evaluate(dataset, models, output, split='test', fields=True):
    path,m=manifest_at(dataset);out=Path(output)
    paths=[Path(p)/'model.zip' if Path(p).is_dir() else Path(p) for p in models]
    frozen=[{'path':p.as_posix(),'sha256':sha(p)} for p in paths]
    manifest_sha=sha(path)
    loaded=[load(p) for p in paths]
    for model in loaded:
        if model.meta.get('dataset_manifest_sha256')!=manifest_sha:
            raise ValueError('Model is not bound to this frozen dataset manifest')
    ledger=path.parent/'final_test_access.json'
    if split=='test':
        if 'test' not in m:raise ValueError('Legacy heldouts are validation only; no untouched test set')
        record={'test_accessed_once':True,'status':'started','utc':datetime.now(timezone.utc).isoformat(),
                'dataset_sha256':manifest_sha,'frozen_models':frozen,'test_curve_sha256':[r['sha256'] for r in m['test']],
                'output':str(out.resolve()),'policy':'Models frozen before opening test labels. No post-test selection.'}
        try:
            with ledger.open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
        except FileExistsError:
            raise ValueError('Frozen test set already accessed; reuse its recorded final report') from None
    elif split!='val':raise ValueError('Evaluation split must be val or test')
    data={s:read_split(path,s) for s in (('train','val','test') if split=='test' and fields else ('val','test') if split=='test' else ('val',))}
    reports=[]
    for index,(file,model) in enumerate(zip(paths,loaded)):
        scores={s:score(model,rows,fields) for s,rows in data.items()}
        result={'model':str(file),'model_sha256':frozen[index]['sha256'],'validated':model.meta['validated'],
                'training_seconds':model.meta['training_seconds'],'splits':scores}
        if fields and split=='test':
            result['comprehensive_mean_FVM_residual_norm']=float(np.average(
                [scores[s]['mean_FVM_residual_norm'] for s in data],weights=[len(data[s]) for s in data]))
        reports.append(result)
        print(f'Final evaluation {index+1}/{len(paths)}: {file}',flush=True)
    report={'dataset_sha256':manifest_sha,'test_accessed_once':split=='test','models':reports}
    write_json(out/'evaluation.json',report)
    lines=['# Frozen final evaluation','',
           '| Model | Split | Worst RMS % | Median RMS % | Max point % |',
           '|---|---|---:|---:|---:|']
    for r in reports:
        for s,metrics in r['splits'].items():
            if s=='train':continue
            lines.append(f"| {r['model']} | {s} | {100*metrics['worst_rms_relative']:.4f} | {100*metrics['median_rms_relative']:.4f} | {100*metrics['maximum_relative']:.4f} |")
    for r in reports:
        lines += ['',f"## {r['model']}",'','| Split/device | Unit features | RMS % | Max % |','|---|---|---:|---:|']
        for s,metrics in r['splits'].items():
            if s=='train':continue
            for row in metrics['per_device']:
                lines.append(f"| {s}/{row['id']} | {row['features']} | {100*row['rms_relative']:.4f} | {100*row['maximum_relative']:.4f} |")
    out.mkdir(parents=True,exist_ok=True);(out/'FINAL.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    if split=='test':
        record.update(status='complete',report_sha256=sha(out/'evaluation.json'))
        write_json(ledger,record)
    return report
