"""Physics-informed neural surrogate with a reduced-order field decoder.

Whole-device split, neural ensemble, actual FVM residual/BC/current losses,
portable numeric-only model bundles, guarded verification and warm updates.
"""
from copy import deepcopy
from datetime import datetime,timezone
import io
import json
from pathlib import Path
import time
import zipfile
import numpy as np
import torch
from torch import nn
from simulator.export import write_json
from .workspaces import validate,case_at
from .workspaces import fingerprint,solve_curve,currents
from .constraints import fields_to_normalized,normalized_to_unknowns,device_for,constraint_loss

torch.set_num_threads(1)
DTYPE=torch.float64
FLOOR=1e-10
ACCEPTANCE={'rms_relative':.02,'maximum_relative':.05,'current_floor_A':FLOOR}


def polynomial(x):
    columns=[torch.ones((len(x),1),dtype=x.dtype),x]
    columns += [x[:,i:i+1]*x[:,j:j+1] for i in range(x.shape[1]) for j in range(i,x.shape[1])]
    return torch.cat(columns,dim=1)


def network(dim,out,width=48):
    net=nn.Sequential(nn.Linear(dim,width),nn.Tanh(),nn.Linear(width,width),nn.Tanh(),nn.Linear(width,out)).to(dtype=DTYPE)
    nn.init.zeros_(net[-1].weight);nn.init.zeros_(net[-1].bias)
    return net


def errors(reference,predicted):
    a=abs(np.asarray(predicted)-reference)/np.maximum(abs(np.asarray(reference)),FLOOR)
    return {'rms_relative':float(np.sqrt(np.mean(a*a))),'maximum_relative':float(np.max(a))}


class Model:
    def __init__(self,metadata,arrays):
        self.meta=metadata;self.arrays=arrays;self.nv=len(metadata['base_config']['voltages_V'])
        self.modes=arrays['basis'].shape[0]
        self.nets=[]
        for i in range(metadata['ensemble']):
            net=network(len(metadata['domain']),self.nv+self.modes,metadata['width'])
            state={key:torch.tensor(arrays[f'net_{i}_{key}'],dtype=DTYPE) for key in net.state_dict()}
            net.load_state_dict(state);net.eval();self.nets.append(net)

    def raw(self,unit,member=None):
        x=torch.as_tensor(np.asarray(unit)*2-1,dtype=DTYPE)
        trend=polynomial(x)@torch.as_tensor(self.arrays['trend'],dtype=DTYPE)
        with torch.no_grad():
            values=torch.stack([trend+net(x) for net in (self.nets if member is None else [self.nets[member]])]).numpy()
        return values

    def predict_units(self,unit):
        values=self.raw(unit)
        log=values[:,:,:self.nv]*self.arrays['current_std']+self.arrays['current_mean']
        curves=FLOOR*np.sinh(log)
        return curves.mean(axis=0),curves.std(axis=0)

    def fields(self,unit):
        values=self.raw([unit]).mean(axis=0)[0,self.nv:]
        coefficients=values*self.arrays['coeff_std']
        flat=self.arrays['field_mean']+coefficients@self.arrays['basis']
        return flat.reshape(self.nv,-1,4)

    def unit(self,c):
        return [(c[k]-a)/(b-a) for k,(a,b) in self.meta['domain'].items()]

    def reject_reserved(self,c):
        u=np.asarray(self.unit(c))
        for key in ('val_x','heldout_x','test_x'):
            reserved=self.arrays.get(key,np.empty((0,len(u))))
            if len(reserved) and np.any(np.max(abs(reserved-u),axis=1)<=1e-8):
                raise ValueError('Cannot assimilate a held-out validation or frozen test device into training')

    def guard(self,raw,require_valid=True):
        c=validate(raw);base=deepcopy(self.meta['base_config']);candidate=deepcopy(c)
        if self.meta.get('format')!=1 or self.meta.get('kind')!='discrete_PINN':
            return 'Not a supported PDetector PINN bundle'
        if self.meta['solver_fingerprint']!=fingerprint(base):return 'Physics fingerprint changed; regenerate and retrain'
        if require_valid and not self.meta.get('validated'):return 'PINN has not passed held-out acceptance limits'
        grid=np.array(base['voltages_V'])
        if any(not np.any(np.isclose(v,grid,rtol=0,atol=1e-9)) for v in c['voltages_V']):
            return 'Voltage points are outside the verified grid'
        candidate['voltages_V']=base['voltages_V']
        for k,(a,b) in self.meta['domain'].items():
            if not a<=c[k]<=b:return k+' is outside the trained domain'
            candidate[k]=base[k]
        if candidate!=base:return 'A fixed design, material or operating condition differs from training'
        return None

    def predict(self,c,require_valid=True):
        c=validate(c)
        reason=self.guard(c,require_valid)
        if reason:raise ValueError(reason)
        mean,std=self.predict_units([self.unit(c)])
        grid=np.array(self.meta['base_config']['voltages_V'])
        ids=[int(np.argmin(abs(grid-v))) for v in c['voltages_V']]
        return mean[0,ids],std[0,ids]


def save(model,output):
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    array_data=io.BytesIO();np.savez_compressed(array_data,**model.arrays)
    metadata=json.dumps(model.meta,indent=2,allow_nan=False).encode()
    with zipfile.ZipFile(out/'model.zip','w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('metadata.json',metadata);z.writestr('arrays.npz',array_data.getvalue())
    write_json(out/'metadata.json',model.meta)
    return out/'model.zip'


def load(path):
    path=Path(path);path=path/'model.zip' if path.is_dir() else path
    with zipfile.ZipFile(path) as z:
        if set(z.namelist())!={'metadata.json','arrays.npz'} or sum(f.file_size for f in z.infolist())>100_000_000:
            raise ValueError('Invalid or oversized numeric model bundle')
        meta=json.loads(z.read('metadata.json'))
        if meta.get('format')!=1 or meta.get('kind')!='discrete_PINN' or not 1<=meta.get('ensemble',0)<=5 or not 8<=meta.get('width',0)<=128:
            raise ValueError('Unsupported PINN model metadata')
        validate(meta['base_config'])
        with np.load(io.BytesIO(z.read('arrays.npz')),allow_pickle=False) as archive:
            arrays={k:archive[k].copy() for k in archive.files}
        if any(not np.isfinite(a).all() for a in arrays.values()):raise ValueError('Nonfinite PINN arrays')
    return Model(meta,arrays)


def prepare(manifest,training,heldout,modes=16):
    base=manifest['base_config'];phi_scale=max(base['voltages_V'])+2.
    fields=np.array([fields_to_normalized(curve['profiles'],phi_scale,base['ambient_K']).ravel() for _,curve in training])
    field_mean=fields.mean(axis=0)
    _,singular,basis=np.linalg.svd(fields-field_mean,full_matrices=False)
    modes=min(modes,len(training)-1)
    basis=basis[:modes]
    coeff=(fields-field_mean)@basis.T
    coeff_std=np.maximum(coeff.std(axis=0),1e-9)
    log=np.arcsinh(np.array([currents(curve) for _,curve in training])/FLOOR)
    current_mean=log.mean(axis=0);current_std=np.maximum(log.std(axis=0),.05)
    arrays={'field_mean':field_mean,'basis':basis,'coeff_std':coeff_std,
        'current_mean':current_mean,'current_std':current_std,
        'train_x':np.array([row['features'] for row,_ in training]),
        'train_current':np.array([currents(curve) for _,curve in training]),
        'train_coeff':coeff/coeff_std,
        'heldout_x':np.array([row['features'] for row,_ in heldout]),
        'heldout_current':np.array([currents(curve) for _,curve in heldout])}
    arrays['val_x']=arrays['heldout_x'].copy()
    arrays['train_fields']=fields.reshape(len(training),len(base['voltages_V']),-1,4)
    arrays['test_x']=np.array([r['features'] for r in manifest.get('test',[])]).reshape(-1,len(manifest['domain']))
    meta={'format':1,'kind':'discrete_PINN','framework':'PDetector','version':1,
        'created_utc':datetime.now(timezone.utc).isoformat(),'solver_fingerprint':manifest['solver_fingerprint'],
        'base_config':base,'domain':manifest['domain'],'phi_scale':phi_scale,
        'ensemble':3,'width':48,'acceptance':ACCEPTANCE,'validated':False,
        'basis_modes':modes,'field_reconstruction_rms':float(np.sqrt(np.mean((field_mean+coeff@basis-fields)**2))),
        'basis_variance_retained':float(np.sum(singular[:modes]**2)/max(np.sum(singular**2),1e-30)),
        'split':manifest['split'],'heldout_used_for_training':False,
        'learning':'Neural reduced field decoder + I-V head; APD1DSolver finite-volume residual, boundary and terminal-current losses',
        'pde_derivatives':'Autograd chain rule through native sparse residual Jacobians; discrete collocation',
        'field_status':'Approximate neural fields; not Newton-converged physics solutions'}
    meta.update(gating_split='val' if 'val' in manifest else 'legacy_heldout',
                dataset_manifest_sha256=manifest.get('_sha256'),test_labels_used_for_training=False)
    return meta,arrays


def fit_arrays(meta,arrays,output,settings=None,progress=print,warm=None):
    for key in ('val_x','heldout_x','test_x'):
        for u in arrays.get(key,[]):
            if np.any(np.max(abs(arrays['train_x']-u),axis=1)<=1e-8):
                raise ValueError('Training arrays overlap reserved validation/test devices')
    settings=dict({'adam_epochs':1600,'lbfgs_steps':350,'physics_steps':80,'physics_weight':.03,'ensemble':3,'width':48,
                   'seed':814,'balanced':False,'broad_collocation':False},**(settings or {}))
    data_steps=settings.get('data_steps',0)
    if type(data_steps) is not int or not 0<=data_steps<=1000:raise ValueError('data_steps must be 0..1000')
    data_budget=settings.get('data_budget_seconds',0.)
    if not isinstance(data_budget,(int,float)) or not np.isfinite(data_budget) or not 0<=data_budget<=600:
        raise ValueError('data_budget_seconds must be finite and in 0..600')
    if data_budget and (settings['physics_steps'] or settings['physics_weight']):
        raise ValueError('Extra data budget is reserved for the pure-data wall-budget control')
    for k in ('adam_epochs','lbfgs_steps','physics_steps','ensemble','width'):
        if type(settings[k]) is not int:raise ValueError(k+' must be an integer')
    if not 50<=settings['adam_epochs']<=10000 or not 10<=settings['lbfgs_steps']<=2000 or not 0<=settings['physics_steps']<=1000 or not 1<=settings['ensemble']<=5 or not 8<=settings['width']<=128 or not 0<=settings['physics_weight']<=1:
        raise ValueError('Training settings outside supported bounds; physics steps and weight must be nonnegative')
    if type(settings['seed']) is not int:raise ValueError('seed must be an integer')
    started=time.perf_counter();torch.manual_seed(settings['seed'])
    meta=deepcopy(meta);meta.update(ensemble=settings['ensemble'],width=settings['width'],training_settings=settings)
    nv=len(meta['base_config']['voltages_V']);k=arrays['basis'].shape[0]
    target=np.column_stack(((np.arcsinh(arrays['train_current']/FLOOR)-arrays['current_mean'])/arrays['current_std'],arrays['train_coeff']))
    X=torch.tensor(arrays['train_x']*2-1,dtype=DTYPE);Y=torch.tensor(target,dtype=DTYPE)
    P=polynomial(X)
    # Residual networks retain the coordinate system of their warm-start trend.
    trend=warm.arrays['trend'].copy() if warm is not None else np.linalg.lstsq(P.numpy(),target,rcond=1e-10)[0]
    arrays['trend']=trend;T=torch.tensor(trend,dtype=DTYPE)
    base=P@T;field_mean=torch.tensor(arrays['field_mean'],dtype=DTYPE)
    basis=torch.tensor(arrays['basis'],dtype=DTYPE)
    coeff_std=torch.tensor(arrays['coeff_std'],dtype=DTYPE)
    cm=torch.tensor(arrays['current_mean'],dtype=DTYPE);cs=torch.tensor(arrays['current_std'],dtype=DTYPE)
    n=field_mean.numel()//(nv*4)
    sampled=[(i,j) for i in sorted(set([0,len(X)//2,len(X)-1])) for j in [nv//2,nv-1]]
    if settings['broad_collocation']:
        sampled=[(i,j) for i in range(len(X)) for j in sorted(set([0,nv//2,max(0,nv-2),nv-1]))]
    devices={}

    def native(net,i,j):
        values=base[i]+net(X[i:i+1])[0]
        sl=slice(j*n*4,(j+1)*n*4)
        normalized=(field_mean[sl]+(values[nv:]*coeff_std)@basis[:,sl]).reshape(n,4)
        key=(i,j)
        if key not in devices:
            target_field=(field_mean[sl]+(Y[i,nv:]*coeff_std)@basis[:,sl]).reshape(n,4).numpy()
            if 'train_fields' in arrays:target_field=arrays['train_fields'][i,j]
            c=case_at(meta['base_config'],meta['domain'],arrays['train_x'][i])
            devices[key]=device_for(c,meta['base_config']['voltages_V'][j],target_field,meta['phi_scale'])
        y=normalized_to_unknowns(normalized,meta['phi_scale'],meta['base_config']['ambient_K'])
        return constraint_loss(y,values[j]*cs[j]+cm[j],devices[key],max(abs(arrays['train_current'][i,j]),1e-8))

    histories=[]
    for member in range(meta['ensemble']):
        torch.manual_seed(settings['seed']+member);net=network(X.shape[1],nv+k,meta['width'])
        if warm is not None and member<len(warm.nets) and warm.meta['width']==meta['width']:
            net.load_state_dict(warm.nets[member].state_dict())
        opt=torch.optim.Adam(net.parameters(),lr=.004)
        for step in range(settings['adam_epochs']):
            opt.zero_grad();loss=((base+net(X)-Y)**2).mean();loss.backward();opt.step()
        optimizer=torch.optim.LBFGS(net.parameters(),max_iter=settings['lbfgs_steps'],tolerance_grad=1e-10,tolerance_change=1e-13,line_search_fn='strong_wolfe')
        def closure():
            optimizer.zero_grad();loss=((base+net(X)-Y)**2).mean();loss.backward();return loss
        optimizer.step(closure)
        active=settings['physics_steps']>0 and settings['physics_weight']>0
        before=float(np.mean([float(native(net,i,j)[0].detach()) for i,j in sampled])) if active else None
        trace=[];opt=torch.optim.Adam(net.parameters(),lr=1e-5)
        for _ in range(data_steps):
            opt.zero_grad();loss=((base+net(X)-Y)**2).mean();loss.backward();opt.step()
        polish_closures=0
        if data_budget:
            deadline=started+(member+1)*data_budget/meta['ensemble']
            while time.perf_counter()<deadline:
                optimizer=torch.optim.LBFGS(net.parameters(),max_iter=20,tolerance_grad=1e-12,
                    tolerance_change=1e-15,line_search_fn='strong_wolfe')
                def polish():
                    nonlocal polish_closures
                    polish_closures+=1
                    optimizer.zero_grad();loss=((base+net(X)-Y)**2).mean();loss.backward();return loss
                optimizer.step(polish)
        balance=None
        for step in range(settings['physics_steps'] if active else 0):
            opt.zero_grad();data_loss=((base+net(X)-Y)**2).mean()
            i,j=sampled[step%len(sampled)]
            pde,parts=native(net,i,j)
            if settings['balanced'] and balance is None:
                gd=torch.autograd.grad(data_loss,tuple(net.parameters()),retain_graph=True)
                gp=torch.autograd.grad(pde,tuple(net.parameters()),retain_graph=True)
                dn=torch.sqrt(sum(g.square().sum() for g in gd))
                pn=torch.sqrt(sum(g.square().sum() for g in gp))
                balance=float(torch.clamp(30*dn/(pn+1e-30),min=1e-12,max=1e6))
            weight=balance if settings['balanced'] else settings['physics_weight']
            loss=30*data_loss+weight*pde
            if not torch.isfinite(loss):raise RuntimeError('Nonfinite PINN objective; model not exported')
            loss.backward();norm=torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
            opt.step()
            if step%10==0 or step==settings['physics_steps']-1:
                trace.append({'step':step,'data_loss':float(data_loss.detach()),'physics_loss':float(pde.detach()),'gradient_norm':float(norm),**parts})
        after=float(np.mean([float(native(net,i,j)[0].detach()) for i,j in sampled])) if active else None
        histories.append({'member':member,'physics_loss_before':before,'physics_loss_after':after,
                          'balanced_weight':balance,'collocation_pairs':sampled,'history':trace,
                          'budget_polish_closures':polish_closures})
        for key,value in net.state_dict().items():arrays[f'net_{member}_{key}']=value.detach().numpy().copy()
        progress(f'PINN member {member+1}/{meta["ensemble"]}: physics loss {before} -> {after}')
    model=Model(meta,arrays)
    predicted,std=model.predict_units(arrays['heldout_x'])
    per_device=[{'device_id':i,**errors(ref,p)} for i,(ref,p) in enumerate(zip(arrays['heldout_current'],predicted))]
    worst_rms=max(r['rms_relative'] for r in per_device);worst_max=max(r['maximum_relative'] for r in per_device)
    meta.update(validated=bool(worst_rms<=.02 and worst_max<=.05),heldout=per_device,val=per_device,
        worst_curve_rms_relative=worst_rms,maximum_relative=worst_max,train_devices=len(X),heldout_devices=len(predicted),
        physics_training=histories,training_seconds=time.perf_counter()-started,
        source_fingerprint_matches=meta['solver_fingerprint']==fingerprint(meta['base_config']))
    if not meta['source_fingerprint_matches']:raise RuntimeError('Physics sources changed during training')
    model=Model(meta,arrays);save(model,output)
    write_json(Path(output)/'training_history.json',histories)
    write_json(Path(output)/'validation.json',{k:v for k,v in meta.items() if k!='physics_training'})
    return model


def train(dataset,output,settings=None,progress=print):
    from .dataset import read
    m,training,held=read(dataset)
    import hashlib
    path=Path(dataset);path=path/'dataset.json' if path.is_dir() else path
    m['_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    metadata,arrays=prepare(m,training,held)
    return fit_arrays(metadata,arrays,output,settings,progress)


def update(model,experiments,output,settings=None,progress=print,trial_id=None):
    """Assimilate only new simulator experiments; never train on the holdouts."""
    arrays={k:v.copy() for k,v in model.arrays.items()}
    meta=deepcopy(model.meta);nv=model.nv
    added=[]
    for curve in experiments:
        if curve.get('engine')!='physics' or curve['solver_fingerprint']!=fingerprint(curve['config']):
            raise ValueError('Only current-physics simulator experiments may update this model')
        reason=model.guard(curve['config'])
        if reason:raise ValueError(reason)
        u=np.array(model.unit(curve['config']))
        model.reject_reserved(curve['config'])
        if np.any(np.max(abs(arrays['train_x']-u),axis=1)<1e-8):continue
        f=fields_to_normalized(curve['profiles'],meta['phi_scale'],meta['base_config']['ambient_K']).ravel()
        if 'train_fields' in arrays:
            arrays['train_fields']=np.concatenate((arrays['train_fields'],f.reshape(1,nv,-1,4)),axis=0)
        coefficients=(f-arrays['field_mean'])@arrays['basis'].T/arrays['coeff_std']
        arrays['train_x']=np.vstack((arrays['train_x'],u))
        arrays['train_current']=np.vstack((arrays['train_current'],currents(curve)))
        arrays['train_coeff']=np.vstack((arrays['train_coeff'],coefficients));added.append(u.tolist())
    # Allocate from sibling trials as well as the accepted parent version.
    versions=[model.meta.get('trial_id',model.meta.get('version',1))]
    for path in Path(output).parent.glob('*/metadata.json'):
        other=json.loads(path.read_text());versions.append(other.get('trial_id',other.get('version',1)))
    next_id=max(versions)+1 if trial_id is None else trial_id
    if type(next_id) is not int or next_id<=max(versions):raise ValueError('trial_id must increase monotonically')
    meta.update(version=next_id,trial_id=next_id,parent_version=model.meta.get('version',1),assimilated_features=added)
    short=dict({'adam_epochs':300,'lbfgs_steps':120,'physics_steps':30},**(settings or {}))
    return fit_arrays(meta,arrays,output,short,progress,warm=model)


def curve(raw,model_path,fallback=True):
    c=validate(raw)
    try:
        model=load(model_path);reason=model.guard(c)
    except (ValueError,KeyError,OSError,zipfile.BadZipFile) as e:reason='Model unavailable: '+str(e)
    if reason:
        if not fallback:raise ValueError(reason)
        result=solve_curve(c);result['fallback_reason']=reason;return result
    mean,std=model.predict(c)
    return {'framework':'PDetector','config':c,'layers':__import__('pdetector.workspaces',fromlist=['reference']).reference(c,0).layers,
        'engine':'PINN','solver_fingerprint':model.meta['solver_fingerprint'],
        'points':[{'voltage_V':v,'current_A':float(y),'ensemble_std_A':float(s),'status':'predicted'} for v,y,s in zip(c['voltages_V'],mean,std)],
        'profiles':[],'model_version':model.meta.get('version',1)}


def verify_case(raw,model_path,output=None):
    c=validate(raw);started=time.perf_counter();reference=solve_curve(c);physics_seconds=time.perf_counter()-started
    started=time.perf_counter();prediction=curve(c,model_path);prediction_seconds=time.perf_counter()-started
    result={'config':c,'reference':reference,'prediction':prediction,
        'curve_error':errors(currents(reference),[p['current_A'] for p in prediction['points']]),
        'physics_seconds':physics_seconds,'prediction_seconds':prediction_seconds,
        'speedup':physics_seconds/prediction_seconds,'prediction_engine':prediction['engine']}
    if prediction['engine']=='PINN':
        model=load(model_path)
        u=np.asarray(model.unit(c))
        result['sample_scope']='in-sample' if np.any(np.max(abs(model.arrays['train_x']-u),axis=1)<=1e-8) else 'out-of-sample'
    else:result['sample_scope']='physics-fallback'
    if output:write_json(Path(output)/'verification.json',result)
    return result
