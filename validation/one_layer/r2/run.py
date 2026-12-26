"""Versioned R2 replay and preregistered diagnostics; never overwrites R1."""
import argparse
from copy import deepcopy
from pathlib import Path
import json,hashlib,time,platform
import numpy as np
from pdetector.calibrator import fit,measurement_from_curve,read_csv
from pdetector.pinn import load,errors,fit_arrays,polynomial,FLOOR
from pdetector.workspaces import solve_curve,currents,validate,case_at,fingerprint,device
from ..run import read,write,sha,ROOT,MODEL,DATA,profile_array,field_error,reference
from .science import R1,independent_balance,audit_profiles,trace_s33

BASE=Path(__file__).parent

def compact(folder):
    for p in Path(folder).rglob('*.json'):
        if p.name.startswith('physics_recheck') or p.name=='physics_verification.json':
            write(p.with_suffix('.json.gz'),read(p));p.unlink()

def calibration_row(sid,spec,truth,result):
    params={}
    for n,p in result['parameters'].items():
        value=truth['config'][n];ci=p['ci95']
        params[n]={**p,'truth':value,'relative_error':p['value']/value-1,
            'truth_in_local95':bool(ci[0]<=value<=ci[1]) if ci else None,
            'normalized_half_width95':(ci[1]-ci[0])/(2*(p['bounds'][1]-p['bounds'][0])) if ci else None}
    return {'id':sid,'unknowns':result['selected_unknowns'],'parameters':params,
        **{k:result[k] for k in ('status','non_unique','bound_limited','high_correlation','ill_conditioned',
            'scaled_jacobian_rank','condition_number','parameter_correlation','chi2_raw','chi2_effective',
            'reduced_chi2_effective','degrees_of_freedom','model_vs_physics','seconds')},
        'measurement_diagnostics':result['measurement_diagnostics'],
        'legacy_rms':result['physics_vs_measurement']['rms_relative'],
        'noise':next(x['noise'] for x in read(R1/'calibrator/metrics.json') if x['id']==sid),
        'priors':result['priors'],'effective_sigma_A':result['effective_sigma_A']}

def calibrator(out):
    rows=[]
    for sid in [f'C{i:02d}' for i in range(1,16)]:
        print('R2 calibration',sid,flush=True)
        spec=read(R1/f'calibrator/{sid}/measurement.json');truth=read(R1/f'calibrator/{sid}/hidden_truth.json.gz')
        write(out/sid/'hidden_truth.json.gz',truth)
        result=fit(spec,MODEL,out/sid,starts=4,progress=lambda _:None)
        row=calibration_row(sid,spec,truth,result);rows.append(row);write(out/'metrics.json',rows)
        assert read(out/sid/'measurement.json')==spec
        if len(result['selected_unknowns'])==1 and not row['noise']:
            assert max(abs(p['relative_error']) for p in row['parameters'].values())<=.02
        compact(out/sid)
    repeats=[]
    for sid,fraction in [('C01',.85),('C13',.88),('C15',.12)]:
        spec=read(out/sid/'measurement.json');original=read(out/sid/'fit.json')
        for u in spec['unknowns']:
            a,b=u['bounds'];u['initial']=a+fraction*(b-a)
        result=fit(spec,MODEL,out/(sid+'_repeat'),starts=4,progress=lambda _:None)
        difference=float(max(abs(np.array(original['fitted_current_A'])-result['fitted_current_A'])))
        repeats.append({'source':sid,'new_initial_fraction':fraction,
            'weights_identical':original['effective_sigma_A']==result['effective_sigma_A'],
            'status_before':original['status'],'status_after':result['status'],
            'curve_change_max_A':difference,'chi2_before':original['chi2_effective'],'chi2_after':result['chi2_effective'],
            'covariance_before':original['covariance_physical'],'covariance_after':result['covariance_physical']})
        assert repeats[-1]['weights_identical'] and difference<1e-10
        compact(out/(sid+'_repeat'))
    write(out/'initial_guess_repeats.json',repeats)
    guards=[];spec=read(out/'C01/measurement.json')
    for key,value in [('ambient_K',301),('wavelength_nm',651),('unknown','thickness_um')]:
        wrong=deepcopy(spec)
        if key=='unknown':wrong['unknowns']=[{'name':value,'bounds':[9,11],'initial':10}]
        else:wrong['conditions'][key]=value
        try:fit(wrong,MODEL,out/'unexpected',starts=2,progress=lambda _:None)
        except ValueError as error:guards.append({'input':key,'value':value,'reason':str(error),'rejected':True})
        else:raise AssertionError('Guard accepted incompatible measurement')
    write(out/'guards.json',guards)
    return {'cases':15,'repeats':3,'guards':3,'status_counts':{s:sum(r['status']==s for r in rows) for s in sorted({r['status'] for r in rows})}}

def simulator(out):
    conservation=audit_profiles(out);trace=trace_s33(out)
    base=validate({'workspace':'one_layer'})
    cases=[('T36',dict(doping_type='p',thickness_um=5,doping_cm3=1e15,isothermal=False,thermal_option='robin_package',heat_transfer_W_m2K=1000,voltages_V=[0,.1,.3,.5])),
        ('T37',dict(thickness_um=20,doping_cm3=1e14,isothermal=False,thermal_option='robin_package',heat_transfer_W_m2K=1000,voltages_V=[0,.1,.3,.5])),
        ('T38',dict(thickness_um=50,doping_cm3=1e16,isothermal=False,thermal_option='right_fixed',voltages_V=[0,.1,.5,1,2])),
        ('T39',dict(thickness_um=7,diameter_um=33,doping_cm3=3.7e13,mobility_scale=.83,saturation=False,voltages_V=[0,.1,.5,1,2]))]
    rows=[];meshes=[]
    for sid,change in cases:
        seq=[]
        for mesh in ((1,2,4) if sid in ('T36','T37','T39') else (1,)):
            c=validate(dict(base,**change,mesh_factor=mesh));start=time.perf_counter()
            raw=solve_curve(c);write(out/f'raw/{sid}_mesh{mesh}.json.gz',raw);seq.append(raw)
            balances=[independent_balance(c,p) for p in raw['profiles'] if p is not None]
            row={'id':sid,'mesh_factor':mesh,'config':c,'seconds':time.perf_counter()-start,
                'points':raw['points'],'balances':balances,'failed_biases_V':[p['voltage_V'] for p in raw['points'] if p['status']!='converged']}
            row['conservation_passed']=all(x['particle_floor_relative']<=1e-5 and x['photon_relative']<=1e-11 and (x['heat_relative'] is None or x['heat_relative']<=1e-4) for x in balances)
            rows.append(row);write(out/'supplementary_cases.json',rows)
            print('R2 supplementary physics',sid,mesh,row['failed_biases_V'],flush=True)
        for a,b in zip(seq,seq[1:]):
            record={'id':sid,'meshes':[a['config']['mesh_factor'],b['config']['mesh_factor']]}
            try:
                record['current']=errors(currents(b),currents(a));aa=[];bb=[]
                for pa,pb in zip(a['profiles'],b['profiles']):
                    fa=profile_array(pa);fb=profile_array(pb);x=np.array(pa['x_m'])
                    aa.append(fa);bb.append(np.column_stack([np.interp(x,pb['x_m'],fb[:,j]) for j in range(4)]))
                record['fields']=field_error(np.array(aa),np.array(bb))
            except RuntimeError as error:record['failure']=str(error)
            meshes.append(record)
    dark=[];c=read(R1/'simulator/raw/S06.json.gz')['config']
    for mesh in (2,4):
        cfg=dict(c,mesh_factor=mesh);raw=solve_curve(cfg);write(out/f'raw/D_S06_mesh{mesh}.json.gz',raw)
        reference_A=reference(cfg)[0];metric=errors(reference_A,currents(raw));assert metric['maximum_relative']<=1e-6
        dark.append({'source':'S06','mesh_factor':mesh,'config':cfg,**metric})
    write(out/'dark_refinements.json',dark);write(out/'supplementary_meshes.json',meshes)
    return {'independent_profile_points':183,'strict_max':conservation['strict_max'],'S33_trace_meshes':len(trace),
        'supplementary_configs':4,'supplementary_mesh_runs':len(rows),'supplementary_failures':[{'id':r['id'],'mesh':r['mesh_factor'],'biases':r['failed_biases_V']} for r in rows if r['failed_biases_V']],
        'dark_refinements':len(dark)}

def surrogate(out):
    model=load(MODEL);reserved=np.r_[model.arrays['train_x'],model.arrays['val_x'],model.arrays['test_x'],
        [model.unit(c) for c in read(R1/'surrogate/final_test_configs.json')]]
    rng=np.random.default_rng(261327);units=[]
    while len(units)<24:
        u=rng.uniform(.02,.98,2)
        if np.min(np.max(abs(reserved-u),axis=1))>1e-8:units.append(u)
    configs=[case_at(model.meta['base_config'],model.meta['domain'],u) for u in units]
    write(out/'fresh_configs.json',configs)
    write(out/'final_access.json',{'seed':261327,'registered_protocol_sha256':sha(BASE/'PLAN_R2.md'),
        'model_sha256':sha(MODEL),'configs_sha256':sha(out/'fresh_configs.json'),'role':'Diagnostic only; no production selection/tuning'})
    settings=deepcopy(model.meta['training_settings']);settings['physics_steps']=0
    arrays={k:v.copy() for k,v in model.arrays.items()}
    pure=fit_arrays(deepcopy(model.meta),arrays,out/'pure_data_model',settings,progress=lambda x:print(x,flush=True))
    rows=[]
    for i,c in enumerate(configs):
        sid=f'V{i+1:02d}';start=time.perf_counter();raw=solve_curve(c);ref=currents(raw)
        u=np.array(model.unit(c))*2-1
        trend=np.r_[1,u,u[0]**2,u[0]*u[1],u[1]**2]@model.arrays['trend']
        poly=FLOOR*np.sinh(trend[:model.nv]*model.arrays['current_std']+model.arrays['current_mean'])
        predictions={'released':model.predict(c)[0],'polynomial_only':poly,'pure_data':pure.predict(c)[0]}
        metrics={name:{**errors(ref,p),'absolute_max_A':float(max(abs(ref-p))),
            'global_nrmse':float(np.linalg.norm(p-ref)/np.linalg.norm(ref))} for name,p in predictions.items()}
        row={'id':sid,'config':c,'unit':model.unit(c),'metrics':metrics,'seconds':time.perf_counter()-start};rows.append(row)
        write(out/f'raw/{sid}.json.gz',{'reference':raw,'predictions_A':{k:v.tolist() for k,v in predictions.items()}})
        write(out/'metrics.json',rows);print('R2 diagnostic surrogate',sid,flush=True)
    return {'fresh_devices':24,'seed':261327,'models':{n:{'worst_rms':max(r['metrics'][n]['rms_relative'] for r in rows),
        'worst_point':max(r['metrics'][n]['maximum_relative'] for r in rows)} for n in predictions},
        'scope':'Preregistered diagnostic; original production model/dataset/thresholds unchanged'}

def interfaces(out):
    model=load(MODEL);truth=solve_curve(dict(model.meta['base_config'],doping_cm3=1.013e14,mobility_scale=1.021))
    spec=measurement_from_curve(truth,model,['doping_cm3'],.005);rng=np.random.default_rng(261330)
    spec['current_A']=(currents(truth)+rng.normal(size=6)*spec['sigma_A']).tolist()
    write(out/'hidden_truth.json.gz',truth)
    out.mkdir(parents=True,exist_ok=True)
    csv=out/'measurement.csv';csv.write_text('voltage_V,current_A,sigma_A\n'+''.join(f'{v},{y},{s}\n' for v,y,s in zip(spec['voltages_V'],spec['current_A'],spec['sigma_A'])),encoding='utf-8')
    write(csv.with_suffix('.json'),spec);parsed=read_csv(csv)
    assert parsed==spec
    records=[]
    for mode in ('linear','huber','soft_l1'):
        changed=deepcopy(spec);changed['current_A'][3]+=20*changed['sigma_A'][3]
        result=fit(changed,MODEL,out/mode,starts=4,loss=mode,progress=lambda _:None)
        records.append({'case':'outlier','loss':mode,'status':result['status'],'recovered_N':result['parameters']['doping_cm3']['value'],
            'truth_N':truth['config']['doping_cm3'],'relative_parameter_error':result['parameters']['doping_cm3']['value']/truth['config']['doping_cm3']-1,
            'chi2_effective':result['chi2_effective']})
    joint={'measurements':[deepcopy(parsed),deepcopy(parsed)],'unknowns':parsed['unknowns']}
    result=fit(joint,MODEL,out/'replicated_api',starts=4,progress=lambda _:None)
    assert len(result['condition_results'])==2 and result['degrees_of_freedom']==11
    bad=deepcopy(spec);bad['current_A'][0]=1e-6
    poor=fit(bad,MODEL,out/'poor_fit',starts=4,progress=lambda _:None)
    assert 'poor_fit' in poor['status']
    summary={'seed':261330,'csv_roundtrip':True,'robust_outlier_results':records,'replicated_conditions':2,
        'duplicate_observation_scope':'API concatenation only; duplicate observations do not constitute independent information or new operating conditions',
        'poor_fit_status':poor['status'],'poor_fit_reduced_chi2':poor['reduced_chi2_effective']}
    compact(out);write(out/'summary.json',summary);return summary

def derived(out):
    """Additional read-only diagnostics on saved curves; no model selection."""
    model=load(MODEL);pure=load(out.parent/'surrogate/pure_data_model/model.zip');rows=[]
    for row in read(out.parent/'surrogate/metrics.json'):
        sid=row['id'];c=row['config'];raw=read(out.parent/f'surrogate/raw/{sid}.json.gz')['reference']
        u=np.array(model.unit(c))*2-1
        trend=np.r_[1,u,u[0]**2,u[0]*u[1],u[1]**2]@model.arrays['trend']
        poly=(model.arrays['field_mean']+(trend[model.nv:]*model.arrays['coeff_std'])@model.arrays['basis']).reshape(model.nv,-1,4)
        results={}
        for label,normal in [('released',model.fields(model.unit(c))),('pure_data',pure.fields(pure.unit(c))),('polynomial_only',poly)]:
            fields=normal.copy();fields[:,:,0]*=model.meta['phi_scale']
            fields[:,:,1:3]=1e21*np.exp(fields[:,:,1:3]*30);fields[:,:,3]=fields[:,:,3]*10+c['ambient_K']
            residual=[]
            for v,f in zip(c['voltages_V'],fields):
                d=device(c,v);residual.append(float(np.max(abs(d.residual(d.unknowns(f))))))
            results[label]={'fields':field_error(np.array([profile_array(p) for p in raw['profiles']]),fields),
                'native_unrescaled_max_residual':max(residual)}
        rows.append({'id':sid,'models':results})
    write(out/'surrogate_field_diagnostics.json',rows)
    gains=[]
    for m in read(R1/'simulator/metrics.json'):
        if m['kind']!='illuminated':continue
        c=m['config'];raw=read(R1/f"simulator/raw/{m['id']}.json.gz");dark=reference(c)[0];light=currents(raw)
        photons=independent_balance(c,raw['profiles'][-1])['reference_photons_s'];v=c['voltages_V'][-1]
        t=c['ambient_K'];length=c['thickness_um']*1e-6;field=v/length
        mn=.5*c['mobility_scale']*(t/300)**-1;mp=.015*c['mobility_scale']*(t/300)**-2.2
        if c['saturation']:
            mn/=np.sqrt(1+(mn*field/c['electron_vsat_m_s'])**2);mp/=np.sqrt(1+(mp*field/c['hole_vsat_m_s'])**2)
        gains.append({'id':m['id'],'bias_V':v,'absorbed_photons_s':photons,
            'terminal_ratio_abs':float(abs(light[-1])/(1.602176634e-19*photons)),
            'incremental_photo_gain_abs':float(abs(light[-1]-dark[-1])/(1.602176634e-19*photons)),
            'lifetime_transit_scale':float((mn+mp)*2e-8*c['lifetime_scale']*v/length**2),
            'scope':'Terminal ratio includes dark conduction and is not quantum efficiency. Incremental response subtracts the independent dark analytic reference; lifetime/transit expression is a heuristic scale, not a gate.'})
    write(out/'photo_gain_diagnostics.json',gains)
    comparisons=[]
    for label,folder in [('R1',R1/'fabrication'),('R2',out.parent/'fabrication')]:
        fb=read(folder/'iv_only_ambiguous/feedback/campaign.json')['experiments'];nf=read(folder/'iv_only_ambiguous/no_feedback/campaign.json')['experiments']
        comparisons.append({'version':label,'all_updates_rejected':all(not e['update_accepted'] for e in fb),
            'max_measured_current_difference_A':float(max(np.max(abs(np.array(a['measurement']['current_A'])-b['measurement']['current_A'])) for a,b in zip(fb,nf))),
            'byte_identical_observations':all(a['measurement']['current_A']==b['measurement']['current_A'] for a,b in zip(fb,nf)),
            'scope':'No learned bias updates; small optimizer-start floating-point differences need not be byte-identical.'})
    write(out/'ambiguous_strategy_equivalence.json',comparisons)
    return {'fresh_field_devices':len(rows),'photo_gain_cases':len(gains),'ambiguous_checks':comparisons}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=BASE/'evidence')
    p.add_argument('--chapter',choices=['simulator','surrogate','calibrator','interfaces','fabrication','fresh_factory','derived','all'],default='all')
    args=p.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=True)
    assert sha(MODEL)=='a717fd538dda0bc01d7e45d38709a51141d87eeced11c87102094249d3e799f2'
    assert sha(DATA)=='54c4bf0dbfab5181a47ec2a03a2c45b31be819593531293df9d2ae7632c92daf'
    assert fingerprint(load(MODEL).meta['base_config'])=='03d28779b1bd4cb81a24e2e00319b0c2201fa7edd6dceaf2f284aeab0d3e8846'
    for name in ['simulator','surrogate','calibrator','interfaces','fabrication','fresh_factory','derived']:
        if args.chapter not in ('all',name):continue
        start=time.perf_counter()
        if name in ('fabrication','fresh_factory'):
            from .factory import run
            result=run(out/name,fresh=name=='fresh_factory')
        else:result=globals()[name](out/name)
        summary=read(out/'summary.json') if (out/'summary.json').exists() else {}
        summary[name]=dict(result,wall_seconds=time.perf_counter()-start)
        write(out/'summary.json',summary);print(name,summary[name],flush=True)

if __name__=='__main__':main()
