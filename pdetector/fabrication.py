"""Measured fabrication feedback, separate from exact simulator assimilation.

Frozen one-layer response model + uncertain additive nominal-to-property bias.
No process recipe model and no measured manufacturing validation are implied.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import time
import numpy as np
from scipy.optimize import minimize
from .pinn import load, errors
from .calibrator import fit
from .workspaces import validate, solve_curve, currents
from .inverse import portable, resolve_model


def objective(target, prediction):
    a=np.asarray(target,dtype=float);b=np.asarray(prediction,dtype=float)
    scale=float(np.sqrt(np.mean(a*a)))
    if not np.isfinite(scale) or scale<=1e-10:raise ValueError('Target RMS current must exceed the 1e-10 A instrument floor')
    return float(np.sqrt(np.mean((b-a)**2))/scale)


def save(path,state):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.tmp')
    temporary.write_text(json.dumps(state,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    for attempt in range(8):
        try:os.replace(temporary,path);break
        except PermissionError:
            if attempt==7:raise
            time.sleep(.02*(attempt+1))


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def checked_model(state):
    path=resolve_model(state['model_path'])
    if hashlib.sha256(path.read_bytes()).hexdigest()!=state['model_sha256']:raise ValueError('Frozen fabrication model changed')
    model=load(path)
    if model.guard(state['base_config']):raise ValueError('Fabrication model is stale or incompatible')
    return model


def forecast_covariance(state,round_number):
    """Elapsed random-walk uncertainty since the last actually applied update."""
    last=state.get('bias_update_round',max((e['round'] for e in state['experiments']
        if e.get('feedback_update_applied',e.get('update_accepted',False))),default=0))
    elapsed=max(1,round_number-last)
    return np.array(state['bias_covariance_unit'])+elapsed*np.diag(np.array(state['process_drift_unit'])**2)


def create(spec,model_path,output):
    model=load(model_path);c=validate(spec.get('config',model.meta['base_config']))
    if c.get('workspace')!='one_layer':raise ValueError('Measured fabrication feedback is available only in the one-layer workspace')
    if model.guard(c):raise ValueError('Fabrication feedback requires the compatible validated one-layer model')
    if set(model.meta['domain'])!={'doping_cm3','mobility_scale'}:raise ValueError('This bias model supports doping and mobility only')
    target=deepcopy(spec['target']);v=target.get('voltages_V');y=np.asarray(target.get('current_A',[]),dtype=float)
    if v!=c['voltages_V'] or y.shape!=(len(v),) or not np.isfinite(y).all():raise ValueError('Target must use the complete compatible bias grid')
    objective(y,y)
    options=deepcopy(spec.get('options',model.meta['domain']))
    if set(options)!=set(model.meta['domain']):raise ValueError('Select both nominal doping and mobility bounds')
    for k,b in options.items():
        a,z=model.meta['domain'][k]
        if not isinstance(b,list) or len(b)!=2 or not a<=b[0]<b[1]<=z:raise ValueError('Nominal bounds exceed trained domain: '+k)
    budget=spec.get('budget',6);tolerance=target.get('nrmse_tolerance',.02)
    if type(budget) is not int or not 1<=budget<=20:raise ValueError('Experiment budget must be 1..20')
    if not isinstance(tolerance,(int,float)) or not np.isfinite(tolerance) or not .001<=tolerance<=.5:raise ValueError('NRMSE tolerance must be .001..0.5')
    process={}
    for key,default in [('process_scatter_unit',[.015,.015]),('process_drift_unit',[.01,.01])]:
        value=spec.get(key,default)
        if not isinstance(value,list) or len(value)!=2 or any(isinstance(v,bool) or not isinstance(v,(int,float)) for v in value) or not np.isfinite(value).all() or np.any((np.array(value)<0)|(np.array(value)>1)):
            raise ValueError(key+' needs two finite unit-coordinate standard deviations in [0,1]')
        process[key]=deepcopy(value)
    plan=deepcopy(spec.get('measurement_plan'))
    if plan is not None:
        if not isinstance(plan,dict) or set(plan)!={'relative_sigma','absolute_floor_A'} or any(isinstance(v,bool) or not isinstance(v,(int,float)) for v in plan.values()) or not np.isfinite(list(plan.values())).all() or not 0<=plan['relative_sigma']<=1 or plan['absolute_floor_A']<1e-10:
            raise ValueError('measurement_plan needs relative_sigma in [0,1] and absolute_floor_A >=1e-10 A')
    state={'format':2,'kind':'measured_fabrication_feedback','base_config':c,'target':target,'options':options,
        'model_path':portable(model_path),'model_sha256':hashlib.sha256(Path(model_path).read_bytes()).hexdigest(),
        'budget':budget,'nrmse_tolerance':tolerance,'status':'ready','pending':None,'experiments':[],'history':[],
        'bias_mean_unit':[0.,0.],'bias_covariance_unit':(np.eye(2)*.25**2).tolist(),
        **process,'measurement_plan':plan,'bias_update_round':0,
        'calibration_accepted_count':0,'feedback_update_applied_count':0,
        'scope':'Synthetic-capable nominal-material-to-response prototype; not a growth-recipe model or real-wafer validation',
        'uncertainty_scope':'Latent-device band includes elapsed random-walk drift and process scatter. Observation band additionally needs a declared instrument plan. Both are local heuristic approximations, not certified coverage.',
        'stopping_rule':'Fixed experiment budget; record first tolerance crossing but retain all observations',
        'first_success_round':None}
    save(Path(output)/'campaign.json',state);return state


def propose(path,design=None,use_feedback=True):
    state=read(path);model=checked_model(state)
    if state['pending']:return state
    if len(state['experiments'])>=state['budget']:raise ValueError('Fixed fabrication experiment budget exhausted')
    names=list(model.meta['domain']);spans=np.array([b-a for a,b in model.meta['domain'].values()])
    origin=np.array([a for a,b in model.meta['domain'].values()])
    bounds=[((a-origin[j])/spans[j],(b-origin[j])/spans[j]) for j,(a,b) in enumerate(state['options'][n] for n in names)]
    bias=np.array(state['bias_mean_unit']) if use_feedback else np.zeros(2)
    def expected(u):return np.array(u)+bias
    def loss(u):
        x=expected(u)
        if np.any((x<0)|(x>1)):return 1e3+float(np.sum(np.maximum(0,-x)**2+np.maximum(0,x-1)**2))
        return objective(state['target']['current_A'],model.predict_units([x])[0][0])
    screening=[]
    if design is not None:
        if set(design)!=set(names):raise ValueError('Explicit nominal design needs exactly the two trained features')
        u=np.array([(design[n]-origin[j])/spans[j] for j,n in enumerate(names)])
        if not np.isfinite(u).all() or any(not a<=x<=b for x,(a,b) in zip(u,bounds)):raise ValueError('Nominal design outside manufacturing bounds')
    else:
        rng=np.random.default_rng(814+len(state['experiments']))
        starts=[np.mean(bounds,axis=1)]+[np.array([rng.uniform(a,b) for a,b in bounds]) for _ in range(7)]
        trials=[minimize(loss,s,bounds=bounds,method='L-BFGS-B',options={'maxiter':80}) for s in starts]
        screening=[{'start_unit':s.tolist(),'candidate_unit':r.x.tolist(),'objective':loss(r.x),'optimizer_success':bool(r.success)} for s,r in zip(starts,trials)]
        u=min(trials,key=lambda r:loss(r.x)).x
    x=expected(u)
    if np.any((x<0)|(x>1)):raise ValueError('Expected material lies outside frozen surrogate domain; obtain a broader verified model')
    nominal=validate(dict(state['base_config'],**dict(zip(names,(origin+spans*u).tolist()))))
    estimated=validate(dict(state['base_config'],**dict(zip(names,(origin+spans*x).tolist()))))
    model.reject_reserved(nominal);model.reject_reserved(estimated)
    predicted,ensemble=model.predict(estimated)
    reference=solve_curve(estimated,progress=lambda _:None);verified=currents(reference)
    gate=errors(verified,predicted)
    if gate['rms_relative']>.02 or gate['maximum_relative']>.05:raise ValueError('Independent candidate physics verification failed; no fabrication recommendation issued')
    cov=forecast_covariance(state,len(state['experiments'])+1)+np.diag(np.array(state['process_scatter_unit'])**2)
    delta=1e-5;jac=[]
    for j in range(2):
        lo=x.copy();hi=x.copy();lo[j]=max(0,x[j]-delta);hi[j]=min(1,x[j]+delta)
        jac.append((model.predict_units([hi])[0][0]-model.predict_units([lo])[0][0])/(hi[j]-lo[j]))
    jac=np.array(jac).T;sig=np.sqrt(np.maximum(0,np.einsum('ij,jk,ik->i',jac,cov,jac))+ensemble**2)
    plan=state.get('measurement_plan')
    instrument=np.maximum(abs(predicted)*plan['relative_sigma'],plan['absolute_floor_A']) if plan is not None else None
    ident=f"proposal-{len(state['experiments'])+1:03d}"
    state['pending']={'proposal_id':ident,'round':len(state['experiments'])+1,'nominal_config':nominal,
        'expected_material_config':estimated,'predicted_current_A':predicted.tolist(),
        'predictive_sigma_A':sig.tolist(),'latent_predictive_sigma_A':sig.tolist(),
        'predictive_sigma_kind':'latent_device','predictive_covariance_unit':cov.tolist(),
        'planned_instrument_sigma_A':instrument.tolist() if instrument is not None else None,
        'observation_predictive_sigma_A':np.hypot(sig,instrument).tolist() if instrument is not None else None,
        'physics_verified_current_A':verified.tolist(),
        'verification_error':gate,'expected_nrmse':objective(state['target']['current_A'],verified),
        'bias_used_unit':bias.tolist(),'feedback_used':bool(use_feedback),'screening_trials':screening}
    save(Path(path).parent/ident/'physics_verification.json',reference)
    save(path,state);return state


def ingest(path,measurement):
    """Only engineer-observable quantities enter this interface. Truth is forbidden."""
    state=read(path);model=checked_model(state);pending=state['pending']
    if not pending:raise ValueError('Propose and verify a nominal design before submitting its measurement')
    required={'proposal_id','experiment_id','provenance','voltages_V','current_A','sigma_A','conditions'}
    allowed=required|{'material_measurements'}
    if not isinstance(measurement,dict) or not required<=set(measurement) or set(measurement)-allowed:
        raise ValueError('Measurement schema allows observed data only; no hidden realized properties or solver profiles')
    if measurement['proposal_id']!=pending['proposal_id']:raise ValueError('Measurement does not match pending proposal')
    eid=measurement['experiment_id']
    if not isinstance(eid,str) or not eid.strip() or len(eid)>120 or any(e['measurement']['experiment_id']==eid for e in state['experiments']):raise ValueError('Supply a unique experiment ID')
    provenance=measurement['provenance']
    if not isinstance(provenance,dict) or set(provenance)!={'kind','source_id'} or provenance['kind'] not in ('synthetic_measurement','laboratory_measurement') or not isinstance(provenance['source_id'],str) or not provenance['source_id'].strip():raise ValueError('Declare measurement kind and source ID')
    if measurement['voltages_V']!=state['target']['voltages_V']:raise ValueError('Measurement bias grid differs from verified target grid')
    c=deepcopy(pending['expected_material_config']);conditions=measurement['conditions']
    if not isinstance(conditions,dict) or not {'ambient_K','wavelength_nm'}<=set(conditions):raise ValueError('Supply known measurement temperature and wavelength')
    if set(conditions)-set(c) or any(c[k]!=v for k,v in conditions.items()):raise ValueError('Measurement conditions differ from frozen model')
    observed=np.array(measurement['current_A'],dtype=float);sigma=np.array(measurement['sigma_A'],dtype=float)
    if observed.shape!=(len(c['voltages_V']),) or sigma.shape!=observed.shape or not np.isfinite(observed).all() or not np.isfinite(sigma).all() or np.any(sigma<1e-10):raise ValueError('Supply finite signed currents and sigma >= 1e-10 A instrument floor')
    material=measurement.get('material_measurements',{});priors={}
    if not isinstance(material,dict) or set(material)-set(model.meta['domain']):raise ValueError('Only independently measured doping or mobility are supported')
    for n,m in material.items():
        if not isinstance(m,dict) or set(m)!={'value','sigma'} or not np.isfinite([m['value'],m['sigma']]).all() or m['sigma']<=0:raise ValueError('Independent material measurement needs finite value and positive sigma')
        priors[n]={'mean':m['value'],'sigma':m['sigma']}
    specs=[{'name':n,'bounds':bounds,'initial':c[n]} for n,bounds in model.meta['domain'].items()]
    spec={'config':c,'conditions':conditions,'voltages_V':measurement['voltages_V'],'current_A':observed.tolist(),
        'sigma_A':sigma.tolist(),'unknowns':specs,'priors':priors,'provenance':deepcopy(provenance)}
    directory=Path(path).parent/pending['proposal_id']
    result=fit(spec,resolve_model(state['model_path']),directory/'calibration',starts=4,progress=lambda _:None)
    accepted=result['status']=='identified' and not result['non_unique'] and result['reduced_chi2_effective']<=9
    names=list(model.meta['domain']);spans=np.array([b-a for a,b in model.meta['domain'].values()])
    inferred={n:result['parameters'][n]['value'] for n in names}
    old_mean=deepcopy(state['bias_mean_unit']);old_cov=deepcopy(state['bias_covariance_unit'])
    applied=bool(accepted and pending['feedback_used'])
    if applied:
        sample=np.array([(inferred[n]-pending['nominal_config'][n])/spans[j] for j,n in enumerate(names)])
        observation_cov=np.array(result['covariance_physical'])/np.outer(spans,spans)+np.diag(np.array(state['process_scatter_unit'])**2)
        covariance=forecast_covariance(state,pending['round'])
        gain=covariance@np.linalg.pinv(covariance+observation_cov)
        mean=np.array(old_mean)+gain@(sample-np.array(old_mean));updated=(np.eye(2)-gain)@covariance
        state['bias_mean_unit']=mean.tolist();state['bias_covariance_unit']=((updated+updated.T)/2).tolist()
        state['bias_update_round']=pending['round']
    error=objective(state['target']['current_A'],observed)
    entry={'round':pending['round'],'proposal':pending,'measurement':deepcopy(measurement),
        'inferred_properties':inferred,'calibration_status':result['status'],'calibration_non_unique':result['non_unique'],
        'calibration_accepted':bool(accepted),'update_accepted':applied,'feedback_update_applied':applied,
        'calibration_flags':{k:result[k] for k in ('bound_limited','high_correlation','ill_conditioned')},
        'conditional_observation_sigma_A':np.hypot(pending.get('latent_predictive_sigma_A',pending['predictive_sigma_A']),sigma).tolist(),
        'rollback_reason':None if applied else ('Feedback disabled; calibration retained for audit only' if accepted else 'Ambiguous, bounded, incompatible with response model, or poor fit; prior bias model retained'),
        'bias_before_unit':old_mean,'covariance_before_unit':old_cov,
        'bias_after_unit':deepcopy(state['bias_mean_unit']),'covariance_after_unit':deepcopy(state['bias_covariance_unit']),
        'objective_nrmse':error,'zero_bias_residual_A':float(observed[0]-state['target']['current_A'][0]),
        'zero_bias_residual_instrument_sigma':float((observed[0]-state['target']['current_A'][0])/sigma[0])}
    state['experiments'].append(entry);best=min(e['objective_nrmse'] for e in state['experiments'])
    state['history'].append({'round':pending['round'],'current_nrmse':error,'best_nrmse':best,
        'calibration_accepted':bool(accepted),'update_accepted':applied,'feedback_update_applied':applied})
    state['calibration_accepted_count']=sum(e.get('calibration_accepted',e['update_accepted']) for e in state['experiments'])
    state['feedback_update_applied_count']=sum(e.get('feedback_update_applied',e['update_accepted']) for e in state['experiments'])
    if error<=state['nrmse_tolerance'] and state['first_success_round'] is None:state['first_success_round']=pending['round']
    state['pending']=None;state['status']='budget_complete' if len(state['experiments'])>=state['budget'] else 'ready'
    save(directory/'measurement.json',measurement);save(path,state);return state
