"""Inverse identification with the trained PINN and a simulator recheck."""
from copy import deepcopy
from pathlib import Path
import time
import numpy as np
from scipy.optimize import least_squares
from simulator.export import write_json
from .config import validate
from .pinn import load,errors
from .physics import solve_curve,currents


def measurement_from_curve(curve,model,unknowns=None,relative_sigma=.005):
    y=currents(curve);c=deepcopy(curve['config'])
    names=list(model.meta['domain']) if unknowns is None else unknowns
    specs=[]
    for name in names:
        a,b=model.meta['domain'][name]
        c[name]=model.meta['base_config'][name]
        specs.append({'name':name,'bounds':[a,b],'initial':c[name]})
    return {'config':c,'conditions':{'ambient_K':c['ambient_K'],'wavelength_nm':c['wavelength_nm']},
        'voltages_V':curve['config']['voltages_V'],'current_A':y.tolist(),
        'sigma_A':np.maximum(abs(y)*relative_sigma,1e-10).tolist(),'unknowns':specs,
        'provenance':'Simulator-generated experiment; truth options are not supplied to the optimizer'}


def prepare(spec,model):
    if not isinstance(spec,dict) or not {'config','conditions','voltages_V','current_A','sigma_A','unknowns'}<=set(spec):
        raise ValueError('Measurement needs config, conditions, voltages_V, current_A, sigma_A and unknowns')
    c=deepcopy(spec['config'])
    if not {'ambient_K','wavelength_nm'}<=set(spec['conditions']):raise ValueError('Supply measured temperature and wavelength')
    c.update(spec['conditions']);c['voltages_V']=spec['voltages_V'];c=validate(c)
    reason=model.guard(c)
    if reason:raise ValueError('Calibration needs a compatible validated model: '+reason)
    v=np.asarray(spec['voltages_V']);y=np.asarray(spec['current_A'],dtype=float);sigma=np.asarray(spec['sigma_A'],dtype=float)
    if y.shape!=v.shape or sigma.shape!=v.shape or not np.isfinite(y).all() or not np.isfinite(sigma).all() or np.any(sigma<=0):
        raise ValueError('One signed current and positive absolute sigma per bias is required')
    selected=spec['unknowns']
    if not isinstance(selected,list) or not 1<=len(selected)<=3 or len(v)<=len(selected):raise ValueError('Select 1..3 unknowns and more measured biases than unknowns')
    names=[s['name'] for s in selected]
    if len(set(names))!=len(names):raise ValueError('Duplicate unknowns')
    lower=[];upper=[];initial=[]
    for s in selected:
        name=s['name']
        if name not in model.meta['domain']:raise ValueError('Unknown is outside the trained model feature set: '+name)
        if name in spec['conditions']:raise ValueError('Cannot fit a locked measurement condition: '+name)
        a,b=model.meta['domain'][name];bounds=s.get('bounds',[a,b])
        if len(bounds)!=2 or not a<=bounds[0]<bounds[1]<=b:raise ValueError('Bounds must stay within the trained domain for '+name)
        value=s.get('initial',c[name])
        if not bounds[0]<=value<=bounds[1]:raise ValueError('Initial value outside bounds')
        lower.append(bounds[0]);upper.append(bounds[1]);initial.append(value)
    return c,y,sigma,names,np.array(lower),np.array(upper),np.array(initial)


def fit(spec,model_path,output,starts=5,progress=print):
    if type(starts) is not int or not 2<=starts<=12:raise ValueError('Use 2..12 calibration starting points')
    started=time.perf_counter();model=load(model_path)
    c,observed,sigma,names,lo,hi,initial=prepare(spec,model);span=hi-lo
    # Account for measured uncertainty and the observed held-out emulator error.
    emulator_sigma=abs(observed)*model.meta['worst_curve_rms_relative']
    effective=np.sqrt(sigma*sigma+emulator_sigma*emulator_sigma)
    def configured(u):return validate(dict(c,**dict(zip(names,(lo+span*u).tolist()))))
    def residual(u):return (model.predict(configured(u))[0]-observed)/effective
    rng=np.random.default_rng(814)
    seeds=[(initial-lo)/span]+[rng.uniform(.05,.95,len(names)) for _ in range(starts-1)]
    solutions=[]
    for index,seed in enumerate(seeds):
        result=least_squares(residual,seed,bounds=(np.zeros(len(names)),np.ones(len(names))),diff_step=1e-4,
            max_nfev=160,ftol=1e-10,xtol=1e-9,gtol=1e-8)
        if result.success and np.isfinite(result.fun).all():solutions.append(result)
        progress(f'PINN calibration start {index+1}/{starts}')
    if not solutions:raise RuntimeError('No model-based calibration start converged')
    best=min(solutions,key=lambda s:float(s.fun@s.fun));predicted,ensemble=model.predict(configured(best.x))
    _,singular,_=np.linalg.svd(best.jac,full_matrices=False)
    rank=int(np.sum(singular>max(singular[0]*1e-4,1e-7)))
    covariance=np.linalg.pinv(best.jac.T@best.jac,rcond=1e-8)
    std=np.sqrt(np.maximum(np.diag(covariance),0.))
    chi2=float(best.fun@best.fun)
    alternatives=[s for s in solutions if float(s.fun@s.fun)<=chi2+max(1.,.01*chi2) and np.linalg.norm(s.x-best.x)>.05]
    nonunique=bool(rank<len(names) or alternatives or np.any(1.96*std>.5))
    bound=bool(np.any((best.x<.005)|(best.x>.995)))
    status='non_unique' if nonunique else ('bound_limited' if bound else 'identified')
    progress('Rechecking fitted options with APD1DSolver physics')
    recheck=solve_curve(configured(best.x),progress=progress);physical=currents(recheck)
    discrepancy=errors(physical,predicted)
    physical_error=errors(observed,physical)
    if discrepancy['rms_relative']>.02 or discrepancy['maximum_relative']>.05:status='model_reference_mismatch'
    if chi2/max(1,len(observed)-len(names))>9:status='poor_fit' if not nonunique else 'non_unique_and_poor_fit'
    locked=deepcopy(c)
    for name in names:locked.pop(name)
    result={'framework':'PDetector','engine':'trained_PINN_calibration','status':status,'non_unique':nonunique,
        'candidate_only':bool(nonunique or status!='identified'),
        'parameters':{name:{'value':float(value),'bounds':[float(a),float(b)],
            'local_1sigma':float(s*scale) if rank==len(names) else None} for name,value,a,b,s,scale in zip(names,lo+span*best.x,lo,hi,std,span)},
        'locked_inputs':locked,'selected_unknowns':names,'conditions':spec['conditions'],
        'voltage_V':c['voltages_V'],'measured_current_A':observed.tolist(),'sigma_A':sigma.tolist(),
        'effective_sigma_A':effective.tolist(),'fitted_current_A':predicted.tolist(),
        'physics_current_A':physical.tolist(),'residual_A':(predicted-observed).tolist(),
        'weighted_residual':((predicted-observed)/effective).tolist(),'chi_squared':chi2,
        'degrees_of_freedom':len(observed)-len(names),'scaled_jacobian_rank':rank,
        'singular_values':singular.tolist(),'condition_number':float(singular[0]/max(singular[-1],1e-30)),
        'alternatives':[{'values':dict(zip(names,(lo+span*s.x).tolist())),'chi_squared':float(s.fun@s.fun)} for s in solutions],
        'physics_rechecked':True,'model_vs_physics':discrepancy,'physics_vs_measurement':physical_error,
        'model_version':model.meta['version'],'solver_fingerprint':model.meta['solver_fingerprint'],
        'second_measurement':('Use independently known illumination/temperature or C-V geometry/doping data and check rank again. This app fits one condition at a time.' if nonunique else None),
        'uncertainty_scope':'Local weighted sensitivity; includes supplied sigma and held-out emulator RMS. No global uniqueness or experimental validation claim.',
        'seconds':time.perf_counter()-started}
    out=Path(output);write_json(out/'fit.json',result);write_json(out/'physics_recheck.json',recheck)
    write_json(out/'fitted_config.json',configured(best.x));write_json(out/'measurement.json',spec)
    np.savetxt(out/'residuals.csv',np.column_stack((c['voltages_V'],observed,predicted,physical,sigma,predicted-observed)),delimiter=',',
        header='voltage_V,measured_current_A,PINN_current_A,physics_current_A,sigma_A,residual_A',comments='')
    return result
