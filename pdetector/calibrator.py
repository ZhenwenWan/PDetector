"""Inverse identification with the trained PINN and a simulator recheck."""
from copy import deepcopy
from pathlib import Path
import time
import numpy as np
from scipy.optimize import least_squares
from simulator.export import write_json
from .workspaces import validate
from .pinn import load,errors
from .workspaces import solve_curve,currents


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


def read_csv(path, sidecar=None):
    """Strict lab CSV plus JSON metadata, with no silent empty-to-zero coercion."""
    import csv
    import json
    path=Path(path)
    metadata=Path(sidecar) if sidecar else path.with_suffix('.json')
    spec=json.loads(metadata.read_text(encoding='utf-8-sig'))
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        keys=('voltage_V','current_A','sigma_A')
        if reader.fieldnames is None or not set(keys)<=set(reader.fieldnames):
            raise ValueError('CSV needs voltage_V,current_A,sigma_A')
        rows=[]
        for row in reader:
            if any(row[k] is None or not row[k].strip() for k in keys):raise ValueError('Empty CSV cell')
            try:values=[float(row[k]) for k in keys]
            except (ValueError,TypeError):raise ValueError('CSV cells must be numeric') from None
            if not np.isfinite(values).all() or values[2]<=0:raise ValueError('CSV needs finite values and positive sigma')
            rows.append(values)
    if not rows:raise ValueError('CSV contains no measurements')
    v,y,sigma=np.array(rows).T
    spec.update(voltages_V=v.tolist(),current_A=y.tolist(),sigma_A=sigma.tolist())
    return spec


def emulator_error_budget(model, observed, voltages):
    """Fixed validation-only error budget; independent of calibration starts.

    The larger absolute/relative validation RMS is a discrepancy estimate, not
    calibrated Gaussian coverage. Validation-RMS ensemble spread is a separate
    conservative component. Neither final-test labels nor fitted truth enter.
    """
    observed=np.asarray(observed,dtype=float)
    prediction,ensemble=model.predict_units(model.arrays['heldout_x'])
    references=model.arrays['heldout_current']
    error=prediction-references
    absolute=np.sqrt(np.mean(error**2,axis=0))
    relative=np.sqrt(np.mean((error/np.maximum(abs(references),1e-10))**2,axis=0))
    spread=np.sqrt(np.mean(ensemble**2,axis=0))
    grid=np.asarray(model.meta['base_config']['voltages_V'])
    ids=[int(np.argmin(abs(grid-v))) for v in voltages]
    relative_component=np.maximum(abs(observed),1e-10)*relative[ids]
    discrepancy=np.maximum(absolute[ids],relative_component)
    return {'rule':'validation_fixed_error_budget_v2','current_floor_A':1e-10,
        'validation_absolute_rms_A':absolute[ids].tolist(),
        'validation_relative_rms':relative[ids].tolist(),
        'relative_component_A':relative_component.tolist(),
        'discrepancy_sigma_A':discrepancy.tolist(),
        'validation_ensemble_rms_A':spread[ids].tolist(),
        'emulator_sigma_A':np.hypot(discrepancy,spread[ids]).tolist(),
        'scope':'Fixed empirical validation error budget; not calibrated coverage or an exact Gaussian likelihood'}


def fit(spec,model_path,output,starts=5,progress=print,loss=None,profile=False):
    """Shared physical parameters across compatible condition-specific models and priors."""
    if type(starts) is not int or not 2<=starts<=12:raise ValueError('Use 2..12 calibration starting points')
    started=time.perf_counter();loss=loss or spec.get('loss','linear')
    if loss not in ('linear','soft_l1','huber'):raise ValueError('loss must be linear, soft_l1 or huber')
    specs=deepcopy(spec.get('measurements',[spec]))
    if not isinstance(specs,list) or not specs:raise ValueError('Supply at least one measurement condition')
    if 'measurements' in spec:
        for item in specs:item['unknowns']=deepcopy(spec['unknowns'])
    models=[load(item.get('model_path',model_path)) for item in specs]
    prepared=[prepare(item,model) for item,model in zip(specs,models)]
    c,_,_,names,lo,hi,initial=prepared[0];span=hi-lo
    for data in prepared[1:]:
        if data[3]!=names or not np.array_equal(data[4],lo) or not np.array_equal(data[5],hi):
            raise ValueError('Shared unknown names and bounds must match across conditions')
    priors=spec.get('priors',{})
    for name,p in priors.items():
        if name not in names or not isinstance(p,dict) or not np.isfinite([p.get('mean',np.nan),p.get('sigma',np.nan)]).all() or p['sigma']<=0:
            raise ValueError('Prior needs a shared parameter, finite mean and positive sigma')
    def configured(u,index=0):
        return validate(dict(prepared[index][0],**dict(zip(names,(lo+span*u).tolist()))))
    effective=[];emulator=[];budgets=[]
    for index,(model,data) in enumerate(zip(models,prepared)):
        observed,sigma=data[1:3]
        budget=emulator_error_budget(model,observed,data[0]['voltages_V'])
        uncertainty=np.asarray(budget['emulator_sigma_A']);budgets.append(budget)
        emulator.append(uncertainty);effective.append(np.hypot(sigma,uncertainty))
    def residual(u,raw=False):
        parts=[(model.predict(configured(u,i))[0]-data[1])/(data[2] if raw else effective[i])
               for i,(model,data) in enumerate(zip(models,prepared))]
        if priors and not raw:
            values=dict(zip(names,lo+span*u))
            parts.append(np.array([(values[n]-p['mean'])/p['sigma'] for n,p in priors.items()]))
        return np.concatenate(parts)
    rng=np.random.default_rng(814)
    seeds=[(initial-lo)/span]+[rng.uniform(.05,.95,len(names)) for _ in range(starts-1)]
    solutions=[]
    for index,seed in enumerate(seeds):
        result=least_squares(residual,seed,bounds=(np.zeros(len(names)),np.ones(len(names))),diff_step=1e-4,
            max_nfev=160,ftol=1e-10,xtol=1e-9,gtol=1e-8,loss=loss)
        if result.success and np.isfinite(result.fun).all():solutions.append(result)
        progress(f'PINN calibration start {index+1}/{starts}')
    if not solutions:raise RuntimeError('No model-based calibration start converged')
    best=min(solutions,key=lambda s:s.cost)
    # Finite-difference the unmodified residual for sensitivity, independently of
    # scipy's robust-loss Jacobian rescaling; local Gaussian intervals are approximate.
    step=1e-5
    jac=np.column_stack([(residual(best.x+np.eye(len(names))[i]*step)-residual(best.x-np.eye(len(names))[i]*step))/(2*step)
                         if step<best.x[i]<1-step else best.jac[:,i] for i in range(len(names))])
    singular=np.linalg.svd(jac,compute_uv=False)
    rank=int(np.sum(singular>max(singular[0]*1e-4,1e-7)))
    covariance=np.linalg.pinv(jac.T@jac,rcond=1e-12)
    std=np.sqrt(np.maximum(np.diag(covariance),0.))
    correlation=covariance/np.maximum(np.outer(std,std),1e-30)
    chi2_total=float(residual(best.x)@residual(best.x))
    chi2_raw=float(residual(best.x,True)@residual(best.x,True))
    npoints=sum(len(d[1]) for d in prepared)
    chi2_prior=float(sum(((dict(zip(names,lo+span*best.x))[n]-p['mean'])/p['sigma'])**2 for n,p in priors.items()))
    chi2=chi2_total-chi2_prior
    alternatives=[s for s in solutions if 2*s.cost<=2*best.cost+1 and np.linalg.norm(s.x-best.x)>.05]
    nonunique=bool(rank<len(names) or alternatives or np.any(1.96*std>.5))
    bound=bool(np.any((best.x<.005)|(best.x>.995)))
    condition_number=float(singular[0]/max(singular[-1],1e-30))
    high_correlation=bool(len(names)>1 and np.any(abs(correlation-np.diag(np.diag(correlation)))>.95))
    ill_conditioned=condition_number>20
    status='non_unique' if nonunique else ('bound_limited' if bound else 'identified')
    conditions=[];rechecks=[]
    for i,(model,data,item) in enumerate(zip(models,prepared,specs)):
        predicted,ensemble=model.predict(configured(best.x,i))
        progress(f'Rechecking fitted options with physics: condition {i+1}')
        recheck=solve_curve(configured(best.x,i),progress=progress);physical=currents(recheck);rechecks.append(recheck)
        conditions.append({'conditions':item['conditions'],'voltage_V':data[0]['voltages_V'],
            'measured_current_A':data[1].tolist(),'sigma_A':data[2].tolist(),'effective_sigma_A':effective[i].tolist(),
            'uncertainty_budget':budgets[i],
            'emulator_sigma_A':emulator[i].tolist(),'fitted_current_A':predicted.tolist(),
            'physics_current_A':physical.tolist(),'residual_A':(predicted-data[1]).tolist(),
            'weighted_residual':((predicted-data[1])/effective[i]).tolist(),
            'model_vs_physics':errors(physical,predicted),'physics_vs_measurement':errors(data[1],physical),
            'measurement_diagnostics':{
                'absolute_rms_A':float(np.sqrt(np.mean((physical-data[1])**2))),
                'global_nrmse':float(np.sqrt(np.mean((physical-data[1])**2))/max(np.sqrt(np.mean(data[1]**2)),1e-10)),
                'zero_bias':[{'voltage_V':float(v),'residual_A':float(physical[j]-data[1][j]),
                    'instrument_sigma_residual':float((physical[j]-data[1][j])/data[2][j]),
                    'effective_sigma_residual':float((physical[j]-data[1][j])/effective[i][j])}
                    for j,v in enumerate(data[0]['voltages_V']) if abs(v)<1e-12],
                'point_relative_scope':'Legacy floored point-relative metric can be dominated by noisy zero current; use absolute and uncertainty-normalized residuals for measurement fit assessment'}})
    if any(r['model_vs_physics']['rms_relative']>.02 or r['model_vs_physics']['maximum_relative']>.05 for r in conditions):status='model_reference_mismatch'
    dof=npoints-len(names)
    if chi2/max(1,dof)>9:status='non_unique_and_poor_fit' if nonunique else 'poor_fit'
    locked=deepcopy(c)
    for name in names:locked.pop(name)
    result={'framework':'PDetector','engine':'trained_PINN_calibration','status':status,'non_unique':nonunique,
        'bound_limited':bound,'high_correlation':high_correlation,'ill_conditioned':ill_conditioned,
        'identifiability_warnings':(['Strong parameter correlation; local full rank does not establish global uniqueness'] if high_correlation else [])+
            (['Scaled sensitivity condition number exceeds 20'] if ill_conditioned else [])+
            (['Fit is limited by selected parameter bounds'] if bound else []),
        'candidate_only':bool(nonunique or status!='identified'),'loss':loss,
        'parameters':{name:{'value':float(value),'bounds':[float(a),float(b)],
            'local_1sigma':float(s*scale) if rank==len(names) else None,
            'ci95':[float(value-1.96*s*scale),float(value+1.96*s*scale)] if rank==len(names) else None}
             for name,value,a,b,s,scale in zip(names,lo+span*best.x,lo,hi,std,span)},
        'locked_inputs':locked,'selected_unknowns':names,'conditions':specs[0]['conditions'],
        **{k:v for k,v in conditions[0].items() if k!='conditions'},'condition_results':conditions,
        'chi_squared':chi2,'chi2_raw':chi2_raw,'chi2_effective':chi2,'chi2_prior':chi2_prior,
        'reduced_chi2_raw':chi2_raw/max(1,dof),'reduced_chi2_effective':chi2/max(1,dof),
        'degrees_of_freedom':dof,'scaled_jacobian_rank':rank,'singular_values':singular.tolist(),
        'condition_number':condition_number,
        'parameter_correlation':correlation.tolist(),'covariance_physical':(covariance*np.outer(span,span)).tolist(),
        'confidence_region_area95':float(np.pi*5.991*np.sqrt(max(0,np.linalg.det(covariance*np.outer(span,span))))) if len(names)==2 and rank==2 else None,
        'alternatives':[{'values':dict(zip(names,(lo+span*s.x).tolist())),'cost':float(s.cost)} for s in solutions],
        'physics_rechecked':True,'model_version':models[0].meta['version'],'solver_fingerprint':models[0].meta['solver_fingerprint'],
        'priors':priors,'second_measurement':'Use independently measured C-V/SEM geometry or a separately trained condition model and repeat the sensitivity audit.' if nonunique else None,
        'uncertainty_scope':'Local fixed-weight Gaussian sensitivity using a validation-only empirical discrepancy/ensemble budget; coverage uncalibrated; robust-loss intervals approximate; correlation/bounds are separate co-flags, not automatic proof of nonuniqueness.',
        'seconds':time.perf_counter()-started}
    out=Path(output);write_json(out/'fit.json',result)
    for i,r in enumerate(rechecks):write_json(out/('physics_recheck.json' if i==0 else f'physics_recheck_{i}.json'),r)
    write_json(out/'fitted_config.json',configured(best.x));write_json(out/'measurement.json',spec)
    first=conditions[0]
    np.savetxt(out/'residuals.csv',np.column_stack([first[k] for k in ('voltage_V','measured_current_A','fitted_current_A','physics_current_A','sigma_A','residual_A')]),delimiter=',',
        header='voltage_V,measured_current_A,PINN_current_A,physics_current_A,sigma_A,residual_A',comments='')
    if profile and len(names)==2:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        # Zoom to the sensitivity region while retaining a substantial fraction of
        # the domain, to expose curved valleys as well as Gaussian ellipses.
        extent=np.minimum(1,np.maximum(.15,4*std))
        axes=[np.linspace(max(0,best.x[j]-extent[j]),min(1,best.x[j]+extent[j]),61) for j in range(2)]
        xx,yy=np.meshgrid(*axes)
        zz=np.array([residual(u)@residual(u) for u in zip(xx.ravel(),yy.ravel())]).reshape(xx.shape)
        delta=zz-chi2_total
        np.savetxt(out/'likelihood_surface.csv',np.column_stack((lo[0]+span[0]*xx.ravel(),lo[1]+span[1]*yy.ravel(),delta.ravel())),delimiter=',',header=','.join(names)+',delta_chi2',comments='')
        fig,ax=plt.subplots(figsize=(6,5))
        contour=ax.contour(lo[0]+span[0]*xx,lo[1]+span[1]*yy,delta,levels=[2.30,5.991,9.21])
        ax.clabel(contour);ax.plot(*(lo+span*best.x),'rx');ax.set(xlabel=names[0],ylabel=names[1],title='Diagnostic objective contours; coverage uncalibrated')
        fig.tight_layout();fig.savefig(out/'identifiability.png',dpi=180);plt.close(fig)
    return result
