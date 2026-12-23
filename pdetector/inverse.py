"""Persistent simulator-in-the-loop target matching and experiment assimilation."""
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
import time
import numpy as np
from scipy.optimize import minimize
from scipy.stats import qmc
from simulator.export import write_json
from .workspaces import validate,case_at
from .workspaces import solve_curve,currents,fingerprint
from .pinn import load,update,errors

REPO=Path(__file__).resolve().parents[1]


def portable(path):
    path=Path(path).resolve()
    return path.relative_to(REPO).as_posix() if path.is_relative_to(REPO) else str(path)


def resolve_model(path):
    value=Path(path)
    return value if value.is_absolute() else REPO/value


def objective(target,prediction):
    return float(np.sqrt(np.mean(((np.asarray(prediction)-target)/np.maximum(abs(np.asarray(target)),1e-10))**2)))


def create(spec,model_path,output,pool_size=768):
    if type(pool_size) is not int or not 64<=pool_size<=5000:raise ValueError('Candidate pool: 64..5000 options')
    model=load(model_path);c=validate(spec.get('config',model.meta['base_config']))
    target=spec.get('target',{});c['voltages_V']=target.get('voltages_V',c['voltages_V']);c=validate(c)
    if c['voltages_V']!=model.meta['base_config']['voltages_V']:raise ValueError('Campaigns use the complete verified model voltage grid')
    reason=model.guard(c)
    if reason:raise ValueError('Inverse design requires a compatible validated PINN: '+reason)
    y=np.asarray(target.get('current_A',[]),dtype=float)
    if y.shape!=(len(c['voltages_V']),) or not np.isfinite(y).all():raise ValueError('Target needs one finite signed current per verified voltage')
    options=spec.get('options',model.meta['domain'])
    if not isinstance(options,dict) or not options:raise ValueError('Select design options to narrow')
    for name,bounds in options.items():
        if name not in model.meta['domain'] or len(bounds)!=2:raise ValueError('Options must be trained PINN features')
        a,b=model.meta['domain'][name]
        if not a<=bounds[0]<bounds[1]<=b:raise ValueError('Search bounds exceed trained interval: '+name)
    tolerance=target.get('rms_tolerance',.02)
    if not isinstance(tolerance,(int,float)) or not .001<=tolerance<=.5:raise ValueError('Target RMS tolerance must be .001..0.5')
    pool=qmc.LatinHypercube(len(options),seed=2026).random(pool_size)
    candidates=[]
    for u in pool:
        design=dict(c,**{name:float(a+v*(b-a)) for (name,(a,b)),v in zip(options.items(),u)})
        candidates.append(model.unit(design))
    state={'format':1,'framework':'PDetector','created_utc':datetime.now(timezone.utc).isoformat(),
        'base_config':c,'target':{'voltages_V':c['voltages_V'],'current_A':y.tolist(),'rms_tolerance':tolerance},
        'options':options,'model_path':portable(model_path),'initial_model_path':portable(model_path),
        'solver_fingerprint':fingerprint(c),'pool':candidates,'experiments':[],'history':[],
        'status':'ready','uncertainty_scope':'Heuristic search envelope, not confidence or infeasibility proof',
        'observation_definition':'Experimental curves are independent simulator solves driven by a design-option set'}
    state['initial_summary']=analyze(state,model)[0]
    write_json(Path(output)/'campaign.json',state)
    return state


def analyze(state,model):
    units=np.array(state['pool']);mean,std=model.predict_units(units)
    target=np.array(state['target']['current_A']);den=np.maximum(abs(target),1e-10)
    error=np.sqrt(np.mean(((mean-target)/den)**2,axis=1))
    spread=np.sqrt(np.mean((std/den)**2,axis=1))
    observed=np.array([model.unit(e['config']) for e in state['experiments']])
    distance=np.min(np.linalg.norm(units[:,None,:]-observed[None,:,:],axis=2),axis=1) if len(observed) else np.ones(len(units))*np.sqrt(units.shape[1])
    # Explicitly heuristic exploration margin: more simulator observations
    # reduce the distance term; validation/ensemble error never vanishes.
    margin=2*model.meta['worst_curve_rms_relative']+2*spread+.03*distance/np.sqrt(units.shape[1])
    retain=error<=state['target']['rms_tolerance']+margin
    feasible=units[retain]
    ranges={}
    if len(feasible):
        for j,(name,(a,b)) in enumerate(model.meta['domain'].items()):
            if name in state['options']:ranges[name]=[float(a+(b-a)*feasible[:,j].min()),float(a+(b-a)*feasible[:,j].max())]
    return {'retained_count':int(retain.sum()),'pool_size':len(units),'ranges':ranges,
        'best_predicted_rms':float(error.min()),'heuristic':True},mean,std,error,margin,retain,distance


def step(campaign_path,progress=print,proposed_design=None):
    path=Path(campaign_path);out=path.parent
    state=json.loads(path.read_text());model=load(resolve_model(state['model_path']))
    if state['solver_fingerprint']!=fingerprint(state.get('base_config')):raise ValueError('Campaign physics is stale; start from a regenerated model')
    if state.get('pending_update'):
        return finish_update(state,model,path,progress)
    summary,mean,std,error,margin,retained,distance=analyze(state,model)
    target=np.array(state['target']['current_A']);units=np.array(state['pool']);names=list(state['options'])
    iteration=len(state['experiments'])+1
    if proposed_design is None:
        if iteration==1:
            # Optimize the trained model only inside physical and trained bounds.
            def to_unit(z):
                c=dict(state['base_config'],**{name:float(a+u*(b-a)) for (name,(a,b)),u in zip(state['options'].items(),z)})
                return np.array(model.unit(c))
            def cost(z):return objective(target,model.predict_units([to_unit(z)])[0][0])
            seeds=np.random.default_rng(71).random((8,len(names)))
            fits=[minimize(cost,z,bounds=[(0,1)]*len(names),method='L-BFGS-B',options={'maxiter':120}) for z in seeds]
            best=min(fits,key=lambda f:f.fun);u=to_unit(best.x)
            state['pool'].append(u.tolist())
        else:
            eligible=retained & (distance>1e-4)
            if not np.any(eligible):eligible=distance>1e-4
            if not np.any(eligible):raise ValueError('No untested candidate remains')
            acquisition=error-.6*margin-.005*distance
            # Alternate target exploitation and informative envelope exploration.
            if iteration%2==0:acquisition=-margin+.2*error
            index=int(np.argmin(np.where(eligible,acquisition,np.inf)));u=units[index]
        c=case_at(model.meta['base_config'],model.meta['domain'],u)
    else:
        c=validate(dict(state['base_config'],**proposed_design))
        if set(proposed_design)-set(state['options']):raise ValueError('Only selected design options may be proposed')
        reason=model.guard(c)
        if reason:raise ValueError(reason)
        for name,(a,b) in state['options'].items():
            if not a<=c[name]<=b:raise ValueError('Proposal outside campaign bounds')
    # Keep every unselected model feature locked to this campaign's known value.
    for name in model.meta['domain']:
        if name not in state['options']:c[name]=state['base_config'][name]
    c['voltages_V']=state['target']['voltages_V']
    model.reject_reserved(c)
    if any(np.linalg.norm(np.array(model.unit(c))-model.unit(e['config']))<1e-8 for e in state['experiments']):
        raise ValueError('This option set was already tested')
    progress(f'Inverse iteration {iteration}: independent simulator experiment')
    prediction=model.predict(c)[0];experiment=solve_curve(c,progress=progress);actual=currents(experiment)
    experiment_file=f'experiment_{iteration:03d}.json';write_json(out/experiment_file,experiment)
    entry={'iteration':iteration,'config':c,'curve_file':experiment_file,
        'objective_rms':objective(target,actual),'predicted_rms':objective(target,prediction),
        'model_discrepancy':errors(actual,prediction),'observed_current_A':actual.tolist()}
    state['experiments'].append(entry)
    state['pending_update']=True
    write_json(path,state)
    return finish_update(state,model,path,progress)


def finish_update(state,model,path,progress):
    out=path.parent;iteration=len(state['experiments']);entry=state['experiments'][-1]
    progress('Assimilating simulator evidence into a new PINN version')
    experiment_curves=[json.loads((out/e['curve_file']).read_text()) for e in state['experiments']]
    updated=update(model,experiment_curves,out/f'model_v{iteration+1}',progress=progress)
    accepted=updated.meta['validated']
    if accepted:state['model_path']=portable(out/f'model_v{iteration+1}/model.zip');model=updated
    summary,*_=analyze(state,model)
    best_observed=min(e['objective_rms'] for e in state['experiments'])
    state['history'].append({'iteration':iteration,**summary,'best_observed_rms':best_observed,
        'tested_rms':entry['objective_rms'],'updated_model_accepted':accepted,'model_version':model.meta['version'],
        'trial_id':updated.meta['trial_id'],
        'new_model_rms_error':updated.meta['worst_curve_rms_relative'],'new_model_max_error':updated.meta['maximum_relative']})
    state['status']='target_met' if best_observed<=state['target']['rms_tolerance'] else 'searching'
    state['latest_summary']=summary
    state['best_experiment']=min(state['experiments'],key=lambda e:e['objective_rms'])
    state['pending_update']=False
    write_json(path,state)
    # Evidence is durable after each iteration, so a later server restart can
    # continue from the accepted model and existing simulator observations.
    return state


def ingest(campaign_path,curve,progress=print):
    """Use an existing simulator-generated I-V experiment without solving again."""
    path=Path(campaign_path);state=json.loads(path.read_text());model=load(resolve_model(state['model_path']))
    if state.get('pending_update'):raise ValueError('Finish the pending model update first')
    if curve.get('engine')!='physics' or curve.get('solver_fingerprint')!=fingerprint(curve.get('config',{})):
        raise ValueError('Import a current PDetector simulator result, including its profiles')
    c=validate(curve['config']);reason=model.guard(c)
    if reason:raise ValueError(reason)
    model.reject_reserved(c)
    if c['voltages_V']!=state['target']['voltages_V']:raise ValueError('Experiment voltage grid differs from campaign')
    expected=deepcopy(state['base_config'])
    for name in state['options']:
        a,b=state['options'][name]
        if not a<=c[name]<=b:raise ValueError('Experiment options exceed campaign bounds')
        expected[name]=c[name]
    if c!=expected:raise ValueError('A locked campaign condition differs in the experiment')
    if any(np.linalg.norm(np.array(model.unit(c))-model.unit(e['config']))<1e-8 for e in state['experiments']):raise ValueError('Experiment already recorded')
    actual=currents(curve);prediction=model.predict(c)[0];iteration=len(state['experiments'])+1
    file=f'experiment_{iteration:03d}.json';write_json(path.parent/file,curve)
    state['experiments'].append({'iteration':iteration,'config':c,'curve_file':file,
        'objective_rms':objective(np.array(state['target']['current_A']),actual),
        'predicted_rms':objective(np.array(state['target']['current_A']),prediction),
        'model_discrepancy':errors(actual,prediction),'observed_current_A':actual.tolist(),'source':'imported simulator experiment'})
    state['pending_update']=True;write_json(path,state)
    return finish_update(state,model,path,progress)
