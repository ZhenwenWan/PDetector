"""Frozen synthetic scientific audit. Run from repository root; see PLAN.md."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time
import numpy as np
from scipy.special import exprel
from pdetector.workspaces import validate, solve_curve, currents, device, fingerprint, case_at
from pdetector.pinn import load, errors, curve as predict_curve
from pdetector.calibrator import fit, measurement_from_curve
from pdetector.dataset import assert_disjoint
from apd1dsolver.solver import Q, KB, NREF

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT/'pdetector/results/one_layer/model/model.zip'
DATA = ROOT/'pdetector/results/one_layer/dataset/dataset.json'
HC = 6.62607015e-34*299792458


def write(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, indent=2, allow_nan=False).encode()
    if path.suffix == '.gz':
        path.write_bytes(gzip.compress(data, mtime=0))
    else: path.write_bytes(data+b'\n')


def read(path):
    p = Path(path)
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix == '.gz' else p.read_bytes())


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reference(c):
    """Independent closed form, without invoking Material or Contact helpers."""
    t = c['ambient_K']; eg = lambda T: 1.421-4.9e-4*T*T/(T+327)
    ni = 1.3e13*(t/300)**1.5*np.exp(-Q*eg(t)/(2*KB*t)+Q*eg(300)/(2*KB*300))
    net = c['doping_cm3']*1e6*(1 if c['doping_type']=='n' else -1)
    majority = .5*(abs(net)+np.sqrt(net*net+4*ni*ni))
    n,p = (majority,ni*ni/majority) if net>0 else (ni*ni/majority,majority)
    mu_n = .5*c['mobility_scale']*(t/300)**-1
    mu_p = .015*c['mobility_scale']*(t/300)**-2.2
    v = np.asarray(c['voltages_V']); e = v/(c['thickness_um']*1e-6)
    if c['saturation']:
        mu_n = mu_n/np.sqrt(1+(mu_n*e/c['electron_vsat_m_s'])**2)
        mu_p = mu_p/np.sqrt(1+(mu_p*e/c['hole_vsat_m_s'])**2)
    area = np.pi*(c['diameter_um']*1e-6/2)**2
    return -Q*area*(mu_n*n+mu_p*p)*e, n,p, KB*t/Q*np.log(n/ni)


def profile_array(p):
    return np.column_stack([p[k] for k in ('potential_V','electron_m3','hole_m3','temperature_K')])


def field_error(a,b):
    return {'potential_max_V':float(np.max(abs(a[...,0]-b[...,0]))),
        'carrier_log10_rms':float(np.sqrt(np.mean(np.log10(a[...,1:3]/b[...,1:3])**2))),
        'temperature_max_K':float(np.max(abs(a[...,3]-b[...,3])))}


def balance(c,p):
    """Reconstruct SG fluxes from exported fields independently of flux routine."""
    f = profile_array(p); phi,n,h,t = f.T
    x = np.asarray(p['x_m']); dx=np.diff(x); tf=(t[:-1]+t[1:])/2
    e=-np.diff(phi)/dx; vt=KB*tf/Q; g=np.diff(phi)/vt
    mn=.5*c['mobility_scale']*(tf/300)**-1
    mp=.015*c['mobility_scale']*(tf/300)**-2.2
    if c['saturation']:
        mn=mn/np.sqrt(1+(mn*e/c['electron_vsat_m_s'])**2)
        mp=mp/np.sqrt(1+(mp*e/c['hole_vsat_m_s'])**2)
    # Ordinary Scharfetter-Gummel, independently evaluated via exprel.
    jn=Q*mn*vt/dx*(n[1:]/exprel(g)-n[:-1]/exprel(-g))
    jp=Q*mp*vt/dx*(h[:-1]/exprel(g)-h[1:]/exprel(-g))
    d=device(c,p['voltage_V']); y=d.unknowns(f)
    edge,heat=d.fluxes_and_heat(y)
    area=np.pi*(c['diameter_um']*1e-6/2)**2
    # SRH reference with mass-action cancellation managed independently.
    eg=lambda T:1.421-4.9e-4*T*T/(T+327)
    ni=1.3e13*(t/300)**1.5*np.exp(-Q*eg(t)/(2*KB*t)+Q*eg(300)/(2*KB*300))
    srh=ni*ni*np.expm1(np.log(n/ni)+np.log(h/ni))/(2e-8*c['lifetime_scale']*(n+h+2*ni))
    pair=Q*np.dot(d.volume[1:-1],(srh-d.generation)[1:-1])
    defect=max(abs(jn[-1]-jn[0]-pair),abs(jp[-1]-jp[0]+pair))*area
    scale=max(abs(pair)*area,np.max(abs(jn))*area,np.max(abs(jp))*area,1e-10)
    diag=d.diagnostics(y,edge,heat)
    # Independent lattice heat reconstruction (no native heat-source values).
    work=(jn+jp)*e;integrated=np.zeros(len(x))
    integrated[:-1]+=.5*dx*work;integrated[1:]+=.5*dx*work
    volumetric=integrated/d.volume+(Q*eg(t)+3*KB*t)*srh+d.generation*(HC/(c['wavelength_nm']*1e-9)-Q*eg(t))
    k=68*(t/300)**-1;kface=2*k[:-1]*k[1:]/(k[:-1]+k[1:]);heatflux=-kface*np.diff(t)/dx
    source=float(np.dot(d.volume,volumetric))*area
    left=(-heatflux[0]+d.volume[0]*volumetric[0])*area if c['thermal_option']=='both_fixed' else 0.
    right=(heatflux[-1]+d.volume[-1]*volumetric[-1])*area if c['thermal_option']!='robin_package' else c['heat_transfer_W_m2K']*(t[-1]-c['ambient_K'])*area
    thermal_defect=abs(left+right-source)
    photons=c['optical_power_W']*(1-c['reflectance'])/(HC/(c['wavelength_nm']*1e-9))*(1-np.exp(-c['absorption_m_inv']*x[-1]))
    absorbed=float(np.dot(d.volume,d.generation)*area)
    return {'continuity_relative':float(defect/scale), 'continuity_absolute_A':float(defect),
        'continuity_particle_relative':float(defect/max(abs(pair)*area,np.max(abs(jn))*area,np.max(abs(jp))*area,Q)),
        'current_spread_floor_relative':float(np.ptp(jn+jp)*area/max(np.max(abs(jn+jp))*area,1e-10)),
        'sg_vs_native_max_A':float(np.max(abs(np.column_stack([jn,jp])-edge[:,1:3]))*area),
        'photons_absorbed_s':absorbed,'photons_reference_s':float(photons),
        'photon_relative':float(abs(absorbed-photons)/max(photons,1)),
        'thermal_absolute_W':float(thermal_defect),
        'thermal_relative':float(thermal_defect/max(abs(source),abs(left)+abs(right),1e-12)),
        'independent_heat_source_W':source,'independent_heat_outflow_W':[float(left),float(right)],
        'thermal_enforced':not c['isothermal'], 'native_reconstructed_diagnostics':diag}


def recheck_conservation(out):
    """Retain the protocol's one-particle/s normalization as well as current-floor diagnostics."""
    out=Path(out);rows=[]
    for row in read(out/'matrix.json'):
        curve=read(out/'raw'/(row['id']+'.json.gz'))
        for p in curve['profiles']:
            if p is None:continue
            b=balance(curve['config'],p)
            rows.append({'id':row['id'],'voltage_V':p['voltage_V'],
                'absolute_A':b['continuity_absolute_A'],'current_floor_relative':b['continuity_relative'],
                'particle_floor_relative':b['continuity_particle_relative']})
    result={'definition':'absolute continuity defect / max(integrated pair current, individual carrier transport currents, q*1 particle/s)',
        'threshold':1e-5,'maximum':max(r['particle_floor_relative'] for r in rows),
        'failed_points':[r for r in rows if r['particle_floor_relative']>1e-5],
        'scope':'Independent exported-profile SG/SRH reconstruction; failed solver points remain unavailable',
        'points':rows}
    write(out/'conservation_strict.json',result);return result


def matrix():
    base=validate({'workspace':'one_layer'}); rows=[]
    def add(kind,**kw): rows.append({'id':f'S{len(rows)+1:02d}','kind':kind,'config':validate(dict(base,**kw))})
    # 16 analytical configurations, with independently varied boundaries/mixed cases.
    for sign in ('n','p'):
        for sat in (False,True):
            for j in range(4):
                add('dark_analytic',doping_type=sign,saturation=sat,optical_power_W=0,
                    thickness_um=[2,10,50,7][j],doping_cm3=[1e12,1e14,1e16,3.7e13][j],
                    mobility_scale=[.5,1,1.5,.83][j],ambient_K=[298,300,448,373][j],
                    diameter_um=[5,20,100,33][j],voltages_V=[0,.01,.1,.5,1,2])
    for j in range(12):
        add('illuminated',doping_type='n' if j%2==0 else 'p',
            thickness_um=[2,10,50][j%3],doping_cm3=[1e12,1e14,1e16][(j//2)%3],
            mobility_scale=[.5,1,1.5][(j//3)%3],ambient_K=[298,373,448][j%3],
            optical_power_W=[1e-10,1e-8,1e-7][j%3],wavelength_nm=[400,650,850][j%3],
            absorption_m_inv=[1e4,1e6,1e7][(j//2)%3],reflectance=[0,.3,.95][(j//4)%3],
            lifetime_scale=[.2,1,5][j%3],voltages_V=[0,.1,.5,1,2])
    for mode in ('both_fixed','right_fixed','robin_package'):
        for j in range(2):
            add('thermal',isothermal=False,thermal_option=mode,ambient_K=300 if j==0 else 373,
                optical_power_W=1e-8 if j==0 else 1e-7,heat_transfer_W_m2K=1e3 if j==0 else 1e7,
                doping_cm3=1e14 if j==0 else 1e15,voltages_V=[0,.1,.5,1])
    # Added after S33 exposed the thermal ceiling; original failure is retained.
    add('thermal',isothermal=False,thermal_option='robin_package',ambient_K=300,
        optical_power_W=1e-8,heat_transfer_W_m2K=1e3,doping_cm3=1e14,voltages_V=[0,.1,.3,.5])
    return rows


def simulator(out):
    rows=matrix();write(out/'matrix.json',rows);metrics=[]; curves={}
    for row in rows:
        print('Simulator',row['id'],flush=True);start=time.perf_counter();c=row['config']
        r=solve_curve(c,progress=lambda _:None);write(out/'raw'/f"{row['id']}.json.gz",r);curves[row['id']]=r
        m={'id':row['id'],'kind':row['kind'],'seconds':time.perf_counter()-start,'config':c,'failures':[]}
        if any(p['status']!='converged' for p in r['points']):m['failures'].append('nonconvergence')
        m['points']=r['points'];y=np.array([p['current_A'] for p in r['points'] if p['status']=='converged'])
        m['maximum_residual']=max(p['maximum_residual'] for p in r['points'] if p['status']=='converged')
        m['balances']=[balance(c,p) for p in r['profiles'] if p is not None]
        if m['maximum_residual']>1e-8:m['failures'].append('residual')
        if max(b['continuity_relative'] for b in m['balances'])>1e-5:m['failures'].append('continuity')
        if max(b['continuity_particle_relative'] for b in m['balances'])>1e-5:m['failures'].append('particle_continuity')
        if max(b['current_spread_floor_relative'] for b in m['balances'])>1e-5:m['failures'].append('current_spread')
        if max(b['photon_relative'] for b in m['balances'])>1e-11:m['failures'].append('photon')
        if not c['isothermal'] and max(b['thermal_relative'] for b in m['balances'])>1e-4:m['failures'].append('heat_balance')
        if row['kind']=='dark_analytic':
            ref,n,p,offset=reference(c);m['analytic_current_A']=ref.tolist();m['current_error']=errors(ref,y)
            m['absolute_max_A']=float(max(abs(ref-y)));z=abs(ref)<=1e-10
            m['zero_floor_absolute_A']=float(max(abs(ref[z]-y[z])))
            fields=np.array([profile_array(pf) for pf in r['profiles']]);expected=fields.copy()
            expected[:,:,0]=offset+np.asarray(c['voltages_V'])[:,None]*np.linspace(0,1,fields.shape[1])
            expected[:,:,1]=n;expected[:,:,2]=p;expected[:,:,3]=c['ambient_K'];m['field_error']=field_error(expected,fields)
            if np.any(abs(y[~z]-ref[~z])/abs(ref[~z])>1e-6) or m['zero_floor_absolute_A']>1e-12:m['failures'].append('analytic_current')
            if m['field_error']['potential_max_V']>1e-6 or np.max(abs(fields[:,:,1:3]/expected[:,:,1:3]-1))>1e-5 or m['field_error']['temperature_max_K']>1e-8:m['failures'].append('analytic_fields')
        metrics.append(m);write(out/'metrics.json',metrics)
    meshes=[]
    for sid in ('S18','S21','S29','S33','S35'):
        original=curves[sid]; seq=[original]
        for mesh in (2,4):
            c=dict(original['config'],mesh_factor=mesh);r=solve_curve(c,progress=lambda _:None)
            write(out/'raw'/f'{sid}_mesh{mesh}.json.gz',r);seq.append(r)
        comparisons=[]
        for a,b in zip(seq,seq[1:]):
            try:
                err=errors(currents(b),currents(a));aa=[];bb=[]
                for pa,pb in zip(a['profiles'],b['profiles']):
                    fa=profile_array(pa);fb=profile_array(pb);x=np.array(pa['x_m'])
                    aa.append(fa);bb.append(np.column_stack([np.interp(x,pb['x_m'],fb[:,j]) for j in range(4)]))
                f=field_error(np.array(aa),np.array(bb));comparisons.append({'meshes':[a['config']['mesh_factor'],b['config']['mesh_factor']],'current':err,'fields':f})
            except RuntimeError as e:comparisons.append({'failure':str(e)})
        last=comparisons[-1];gate='failure' not in last and last['current']['rms_relative']<=.01 and last['fields']['potential_max_V']<=.01 and last['fields']['carrier_log10_rms']<=.05 and last['fields']['temperature_max_K']<=.1
        meshes.append({'id':sid,'comparisons':comparisons,'passed':bool(gate)})
    write(out/'meshes.json',meshes)
    recheck_conservation(out)
    return {'configurations':len(rows),'biases':sum(len(r['config']['voltages_V']) for r in rows),'failed_cases':[m['id'] for m in metrics if m['failures']],'mesh_failed':[m['id'] for m in meshes if not m['passed']]}


def surrogate(out):
    t=time.perf_counter();model=load(MODEL);cold=time.perf_counter()-t
    manifest=read(DATA);assert_disjoint(manifest)
    reserved=np.concatenate([model.arrays[k] for k in ('train_x','val_x','test_x')])
    rng=np.random.default_rng(261226);units=rng.uniform(0,1,(32,2))
    # Exact domain edges at intermediate, never-trained combinations.
    units[:8]=[[0,.137],[0,.873],[1,.219],[1,.731],[.173,0],[.839,0],[.297,1],[.913,1]]
    assert all(np.min(np.max(abs(reserved-u),axis=1))>1e-8 for u in units)
    configs=[case_at(model.meta['base_config'],model.meta['domain'],u) for u in units]
    write(out/'final_test_configs.json',configs)
    write(out/'final_test_access.json',{'model_sha256':sha(MODEL),'configs_sha256':sha(out/'final_test_configs.json'),
        'frozen_model_version':model.meta['version'],'disjoint_from':['train_x','val_x','test_x'],
        'purpose':'final evaluation only; no tuning, training or campaign assimilation',
        'labels_opened_after_this_record':True})
    metrics=[];overlay=[]
    for i,c in enumerate(configs):
        print('Surrogate',i+1,flush=True);start=time.perf_counter();r=solve_curve(c,progress=lambda _:None);physical_s=time.perf_counter()-start
        y=currents(r);model.predict(c);start=time.perf_counter()
        for _ in range(50):pred,std=model.predict(c)
        warm_s=(time.perf_counter()-start)/50
        norm=model.fields(model.unit(c));decoded=norm.copy();decoded[:,:,0]*=model.meta['phi_scale']
        decoded[:,:,1:3]=NREF*np.exp(decoded[:,:,1:3]*30);decoded[:,:,3]=decoded[:,:,3]*10+c['ambient_K']
        f=field_error(np.array([profile_array(p) for p in r['profiles']]),decoded)
        er=errors(y,pred);residuals=[];spread=[]
        for j,fields in enumerate(decoded):
            d=device(c,c['voltages_V'][j]);unknown=d.unknowns(fields)
            residuals.append(float(np.max(abs(d.residual(unknown)))))
            edge,_=d.fluxes_and_heat(unknown);spread.append(float(np.ptp(edge[:,1]+edge[:,2])*d.config.area/max(abs(y[j]),1e-10)))
        m={'id':f'U{i+1:02d}','config':c,**er,'absolute_max_A':float(max(abs(pred-y))),
           'zero_bias_absolute_A':float(abs(pred[0]-y[0])),'global_nrmse':float(np.sqrt(np.mean((pred-y)**2))/np.sqrt(np.mean(y*y))),
           'fields':f,'positive_carriers':bool(np.all(decoded[:,:,1:3]>0)),
           'reconstructed_native_max_residual':max(residuals),'field_current_spread_floor_max':max(spread),
           'ensemble_2sigma_coverage_fraction':float(np.mean(abs(pred-y)<=2*std)),
           'warm_inference_seconds':warm_s,'fresh_solver_seconds':physical_s,'warm_speedup':physical_s/warm_s,
           'current_passed':bool(er['rms_relative']<=.02 and er['maximum_relative']<=.05),
           'fields_passed':bool(f['potential_max_V']<=.01 and f['carrier_log10_rms']<=.05 and f['temperature_max_K']<=.1)}
        metrics.append(m);write(out/'raw'/f'U{i+1:02d}.json.gz',{'reference':r,'prediction_A':pred.tolist(),'ensemble_sigma_A':std.tolist(),'decoded_fields':decoded.tolist()})
        overlay.append({'id':m['id'],'voltage_V':c['voltages_V'],'reference_A':y.tolist(),'predicted_A':pred.tolist()})
        write(out/'metrics.json',metrics)
    guards=[]
    for change in ({'doping_cm3':8.9e13},{'mobility_scale':1.101},{'ambient_K':301},{'doping_type':'p'},{'thickness_um':11},{'optical_power_W':0},{'voltages_V':[0,.15]}):
        c=dict(model.meta['base_config'],**change);reason=model.guard(c);assert reason
        r=predict_curve(c,MODEL);assert r['engine']=='physics' and r.get('fallback_reason')
        guards.append({'change':change,'reason':reason,'fallback_engine':r['engine']})
    write(out/'guards.json',guards);write(out/'overlays.json',overlay)
    return {'devices':len(metrics),'current_failed':[m['id'] for m in metrics if not m['current_passed']],
        'fields_failed':[m['id'] for m in metrics if not m['fields_passed']],
        'worst_rms':max(m['rms_relative'] for m in metrics),'median_rms':float(np.median([m['rms_relative'] for m in metrics])),
        'worst_maximum':max(m['maximum_relative'] for m in metrics),'cold_load_seconds':cold,
        'median_warm_speedup':float(np.median([m['warm_speedup'] for m in metrics])),
        'ensemble_coverage_fraction':float(np.mean([m['ensemble_2sigma_coverage_fraction'] for m in metrics])),
        'guards':len(guards),'train_val_test_sizes':{s:len(manifest[s]) for s in ('train','val','test')}}


def calibrator(out):
    model=load(MODEL);rows=[];cases=[]
    for j,noise in enumerate((0,.005,.01)):
        for name in ('doping_cm3','mobility_scale'):
            cases.append({'unknowns':[name],'noise':noise,'initial_fraction':.25,'prior':False})
        for initial in (.12,.88):cases.append({'unknowns':list(model.meta['domain']),'noise':noise,'initial_fraction':initial,'prior':False})
        cases.append({'unknowns':list(model.meta['domain']),'noise':noise,'initial_fraction':.65,'prior':True})
    rng=np.random.default_rng(261227)
    for i,case in enumerate(cases):
        print('Calibration',i+1,flush=True);sid=f'C{i+1:02d}';c=case_at(model.meta['base_config'],model.meta['domain'],rng.uniform(.2,.8,2))
        truth=solve_curve(c,progress=lambda _:None);clean=currents(truth)
        spec=measurement_from_curve(truth,model,case['unknowns'],case['noise']);sigma=np.array(spec['sigma_A'])
        # 0% means exact synthetic measurement, but the declared instrument floor remains.
        obs=clean+(rng.normal(size=len(clean))*sigma if case['noise'] else 0)
        spec['current_A']=obs.tolist()
        for unknown in spec['unknowns']:
            a,b=unknown['bounds'];unknown['initial']=a+case['initial_fraction']*(b-a)
        if case['prior']:
            spec['priors']={'mobility_scale':{'mean':float(c['mobility_scale']+rng.normal()* .002),'sigma':.002}}
        write(out/sid/'hidden_truth.json.gz',{'config':c,'curve':truth,'noise_A':(obs-clean).tolist(),'seed_stream':261227})
        result=fit(spec,MODEL,out/sid,starts=4,progress=lambda _:None,profile=i in (3,4))
        recovered={n:p['value'] for n,p in result['parameters'].items()}
        residual=np.array(result['physics_current_A'])-obs
        row={'id':sid,**case,'truth':{n:c[n] for n in case['unknowns']},'recovered':recovered,
            'relative_parameter_errors':{n:float((v-c[n])/c[n]) for n,v in recovered.items()},
            'status':result['status'],'non_unique':result['non_unique'],'rank':result['scaled_jacobian_rank'],
            'correlation':result['parameter_correlation'],'chi2_raw':result['chi2_raw'],'chi2_effective':result['chi2_effective'],
            'zero_bias_absolute_A':float(abs(residual[0])),'zero_bias_instrument_sigma':float(residual[0]/sigma[0]),
            'zero_bias_effective_sigma':float(residual[0]/result['effective_sigma_A'][0]),
            'absolute_rms_A':float(np.sqrt(np.mean(residual**2))),
            'global_nrmse':float(np.sqrt(np.mean(residual**2))/np.sqrt(np.mean(obs**2))),
            'legacy_point_relative':result['physics_vs_measurement'], 'seconds':result['seconds'],
            'model_vs_physics':result['model_vs_physics']}
        rows.append(row);write(out/'metrics.json',rows)
        # Compress full independent solver profiles, retaining readable fit/measurement artifacts.
        for p in (out/sid).glob('physics_recheck*.json'):
            write(p.with_suffix('.json.gz'),read(p));p.unlink()
    guards=[];spec=measurement_from_curve(truth,model,['doping_cm3'])
    for name,value in [('ambient_K',301),('wavelength_nm',651)]:
        wrong=deepcopy(spec);wrong['conditions'][name]=value
        try:fit(wrong,MODEL,out/'unexpected',starts=2,progress=lambda _:None)
        except ValueError as e:guards.append({'change':name,'rejected':str(e)})
        else:raise AssertionError('Incompatible calibration accepted')
    wrong=deepcopy(spec);wrong['unknowns']=[{'name':'thickness_um','bounds':[9,11],'initial':10}]
    try:fit(wrong,MODEL,out/'unexpected',starts=2,progress=lambda _:None)
    except ValueError as e:guards.append({'change':'untrained thickness','rejected':str(e)})
    else:raise AssertionError('Untrained unknown accepted')
    write(out/'guards.json',guards)
    repeats=calibration_repeats(out)
    return {'cases':len(rows),'same_measurement_repeats':repeats,'statuses':{s:sum(r['status']==s for r in rows) for s in sorted(set(r['status'] for r in rows))},
        'guards':len(guards),'noiseless_single_failed':[r['id'] for r in rows if not r['noise'] and len(r['unknowns'])==1 and (r['non_unique'] or max(abs(v) for v in r['relative_parameter_errors'].values())>.02)]}


def calibration_repeats(out):
    """Change the initial guess while holding the actual observed data fixed."""
    rows=[]
    for sid,fraction in (('C01',.85),('C13',.88),('C15',.12)):
        spec=read(out/sid/'measurement.json');original=read(out/sid/'fit.json')
        for u in spec['unknowns']:
            a,b=u['bounds'];u['initial']=a+fraction*(b-a)
        result=fit(spec,MODEL,out/(sid+'_repeat'),starts=4,progress=lambda _:None)
        rows.append({'source':sid,'initial_fraction':fraction,'status_before':original['status'],'status_after':result['status'],
            'parameters_before':original['parameters'],'parameters_after':result['parameters'],
            'fitted_curve_change_absolute_A':float(max(abs(np.array(original['fitted_current_A'])-result['fitted_current_A']))),
            'chi2_effective_before':original['chi2_effective'],'chi2_effective_after':result['chi2_effective']})
        for p in (out/(sid+'_repeat')).glob('physics_recheck*.json'):
            write(p.with_suffix('.json.gz'),read(p));p.unlink()
    write(out/'initial_guess_repeats.json',rows);return len(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=Path('validation/one_layer/evidence'))
    p.add_argument('--chapter',choices=['simulator','surrogate','calibrator','fabrication','inventory','all'],default='all');args=p.parse_args()
    out=args.output;out.mkdir(parents=True,exist_ok=True)
    inventory={'python':platform.python_version(),'platform':platform.platform(),'numpy':np.__version__,
        'baseline_commit':'431a89d7c37bc56fe4a8e350aa656628b86569a2','model_sha256':sha(MODEL),'dataset_sha256':sha(DATA),
        'protocol_sha256':sha(Path(__file__).with_name('PLAN.md')),'solver_fingerprint':fingerprint(load(MODEL).meta['base_config']),
        'seeds':{'surrogate':261226,'calibration':261227,'fabrication':261228},'scope':'Synthetic ideal homogeneous InP only; no real wafer validation'}
    import scipy,torch,matplotlib
    inventory['dependencies']={'scipy':scipy.__version__,'torch':torch.__version__,'matplotlib':matplotlib.__version__}
    inventory['source_hash_convention']='SHA256 after CRLF-to-LF normalization; physics fingerprint separately binds native source bytes'
    inventory['source_sha256']={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest() for folder in ('apd1dsolver','reference','pdetector','validation/one_layer')
        for p in (ROOT/folder).glob('*') if p.is_file() and p.name!='REPORT.md' and p.suffix in ('.py','.js','.cjs','.html','.md')}
    write(out/'inventory.json',inventory)
    summary=read(out/'summary.json') if (out/'summary.json').exists() else {}
    for name in ('simulator','surrogate','calibrator','fabrication'):
        if args.chapter not in ('all',name):continue
        start=time.perf_counter()
        if name=='fabrication':
            from .manufacturing import run
            result=run(out/name)
        else:result=globals()[name](out/name)
        result['wall_seconds']=time.perf_counter()-start
        summary=read(out/'summary.json') if (out/'summary.json').exists() else {}
        summary[name]=result;write(out/'summary.json',summary);print(name,result,flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
