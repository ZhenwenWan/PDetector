"""Reproducible frozen ablation and noisy calibration experiments."""
from copy import deepcopy
import json
from pathlib import Path
import time
import numpy as np
from simulator.export import write_json
from .dataset import read
from .pinn import prepare,fit_arrays,load
from .evaluation import sha,evaluate


def ablate(dataset,output,seeds=(814,815,816),final=False):
    out=Path(output);plan_file=out/'plan.json'
    if final:
        plan=json.loads(plan_file.read_text())
        if plan['dataset_sha256']!=sha(Path(dataset)/'dataset.json'):raise ValueError('Dataset changed since arm freeze')
        for r in plan['runs']:
            if sha(r['model'])!=r['sha256']:raise ValueError('Frozen arm changed')
        accepted=[r for r in plan['runs'] if r['validated'] and r['regime']=='full']
        plan['selected_by_val']=min(accepted,key=lambda r:load(r['model']).meta['worst_curve_rms_relative'])['model'] if accepted else None
        write_json(plan_file,plan)
        report=evaluate(dataset,[r['model'] for r in plan['runs']],out/'final',fields=True)
        return ablation_report(plan,report,out)
    if plan_file.exists():raise ValueError('Ablation is frozen; use --final or a new output directory')
    if len(seeds)<3 or len(set(seeds))!=len(seeds):raise ValueError('Use at least three distinct seeds')
    manifest,training,val=read(dataset)
    path=Path(dataset);path=path/'dataset.json' if path.is_dir() else path
    manifest['_sha256']=sha(path)
    # Full and deliberately sparse 3x3 regimes use identical validation/test identities.
    sparse=[r for r in training if np.all(np.isclose(np.asarray(r[0]['features'])*2,np.round(np.asarray(r[0]['features'])*2)))]
    if len(sparse)!=9:raise ValueError('Low-data benchmark requires a 5x5 two-feature training grid')
    arms={'A0':{'physics_steps':0,'physics_weight':0.,'data_steps':80},
          'A1':{'physics_steps':80,'physics_weight':.03},
          'A2':{'physics_steps':80,'physics_weight':.03,'balanced':True,'broad_collocation':True}}
    runs=[]
    for regime,rows in [('full',training),('low9',sparse)]:
        for seed in seeds:
            for arm,settings in arms.items():
                target=out/regime/f'seed_{seed}'/arm
                print(f'Ablation {regime} / seed {seed} / {arm}',flush=True)
                meta,arrays=prepare(manifest,rows,val)
                meta.update(ablation_arm=arm,ablation_regime=regime,ablation_seed=seed)
                model=fit_arrays(meta,arrays,target,dict(settings,seed=seed))
                runs.append({'regime':regime,'seed':seed,'arm':arm,'model':(target/'model.zip').as_posix(),
                             'sha256':sha(target/'model.zip'),'validated':model.meta['validated'],
                             'training_seconds':model.meta['training_seconds']})
    plan={'dataset_sha256':manifest['_sha256'],'seeds':list(seeds),'runs':runs,'arms':arms,
          'budget':'Same Adam 1600 + L-BFGS 350 per member, three members, plus 80 Adam continuation steps per arm. A0 continuation is data-only. Residual gradients cost more wall time; measured wall times are reported, not asserted equal.',
          'selection':'All arms and seeds predeclared; no test-based tuning. Acceptance uses validation only.',
          'diagnostics':'Final residual evaluation uses the same full 25+10+14 device/bias set, including all 25 train devices even in low9.'}
    write_json(plan_file,plan)
    return plan


def ablation_report(plan,report,out):
    records=[]
    for run,result in zip(plan['runs'],report['models']):
        flat={k:run[k] for k in ('regime','seed','arm','validated','training_seconds')}
        for split in ('val','test'):
            score=result['splits'][split]
            for name in ('worst_rms_relative','median_rms_relative','maximum_relative'):flat[f'{split}_{name}']=score[name]
            for field,value in score['field_relative_l2_mean'].items():flat[f'{split}_field_{field}']=value
        flat['mean_FVM_residual_norm']=result['comprehensive_mean_FVM_residual_norm']
        records.append(flat)
    summary=[]
    for regime in ('full','low9'):
        for arm in dict.fromkeys(r['arm'] for r in records):
            rows=[r for r in records if r['regime']==regime and r['arm']==arm]
            metrics={k:{'mean':float(np.mean([r[k] for r in rows])),
                        'std':float(np.std([r[k] for r in rows],ddof=1))} for k in rows[0] if k not in ('regime','seed','arm','validated')}
            summary.append({'regime':regime,'arm':arm,'n':len(rows),'metrics':metrics})
    verdicts=[]
    for regime in ('full','low9'):
        for baseline_name in ('A0','A0_wall'):
            candidates=[r['metrics'] for r in summary if r['regime']==regime and r['arm']==baseline_name]
            if not candidates:continue
            baseline=candidates[0]
            for r in [r for r in summary if r['regime']==regime and r['arm'] in ('A1','A2')]:
                keys=['test_worst_rms_relative','test_field_potential','test_field_n','test_field_p','test_field_T','mean_FVM_residual_norm']
                verdicts.append({'regime':regime,'arm':r['arm'],'baseline':baseline_name,'lower_mean_than_A0':{k:r['metrics'][k]['mean']<baseline[k]['mean'] for k in keys}})
    result={'plan':plan,'per_run':records,'summary':summary,'verdicts':verdicts,
            'limits':'Three seeds give descriptive variation, not a significance claim. Step counts match; wall time differs by physics work. No test tuning or proven experimental benefit.'}
    write_json(out/'comparison.json',result)
    lines=['# Physics fine-tuning ablation','',plan['budget'],'',result['limits'],'',
           '| Regime | Arm | Metric | Mean ± sample std (3 seeds) |','|---|---|---|---:|']
    for r in summary:
        for key,v in r['metrics'].items():
            lines.append(f"| {r['regime']} | {r['arm']} | {key} | {v['mean']:.6g} ± {v['std']:.3g} |")
    lines += ['','## Verdict versus A0','','| Regime | Arm | Metric | Lower mean than A0? |','|---|---|---|---|']
    for r in verdicts:
        for key,value in r['lower_mean_than_A0'].items():lines.append(f"| {r['regime']} | {r['arm']} versus {r['baseline']} | {key} | {'yes' if value else 'no'} |")
    (out/'COMPARISON.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return result


def wall_baseline(dataset,output):
    """Give pure-data controls the paired physics runs' measured wall allowance."""
    out=Path(output);plan=json.loads((out/'plan.json').read_text())
    if (Path(dataset)/'final_test_access.json').exists():raise ValueError('Cannot add arms after final test access')
    if any(r['arm']=='A0_wall' for r in plan['runs']):raise ValueError('Wall controls already frozen')
    manifest,training,val=read(dataset);manifest['_sha256']=sha(Path(dataset)/'dataset.json')
    if manifest['_sha256']!=plan['dataset_sha256']:raise ValueError('Dataset changed')
    for regime in ('full','low9'):
        rows=training if regime=='full' else [r for r in training if np.all(np.isclose(np.asarray(r[0]['features'])*2,np.round(np.asarray(r[0]['features'])*2)))]
        for seed in plan['seeds']:
            budget=max(r['training_seconds'] for r in plan['runs'] if r['regime']==regime and r['seed']==seed and r['arm'] in ('A1','A2'))
            target=out/regime/f'seed_{seed}'/'A0_wall'
            print(f'Wall-budget data control {regime} / {seed}: {budget:.3f}s',flush=True)
            meta,arrays=prepare(manifest,rows,val)
            meta.update(ablation_arm='A0_wall',ablation_regime=regime,ablation_seed=seed)
            model=fit_arrays(meta,arrays,target,{'seed':seed,'physics_steps':0,'physics_weight':0.,'data_steps':80,'data_budget_seconds':budget})
            plan['runs'].append({'regime':regime,'seed':seed,'arm':'A0_wall','model':(target/'model.zip').as_posix(),
                'sha256':sha(target/'model.zip'),'validated':model.meta['validated'],
                'training_seconds':model.meta['training_seconds'],'wall_allowance_seconds':budget})
    plan['budget']+=' A0_wall additionally receives the larger measured A1/A2 wall allowance for its paired regime/seed, spending the remainder on data-only L-BFGS. Scheduling and final-closure overshoot are recorded. No test labels used to allocate budgets.'
    write_json(out/'plan.json',plan)
    return plan


def calibration_stress(model_path,truth_path,output,repeats=3):
    from .calibrator import measurement_from_curve,fit,read_csv
    from .physics import currents
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError('repeats must be 1..20')
    out=Path(output);model=load(model_path);truth=json.loads(Path(truth_path).read_text());y=currents(truth)
    rng=np.random.default_rng(20261222);rows=[]
    scenarios=[(f'gaussian_{rel}_{floor}',rel,floor,False,False) for rel in (.005,.01,.02) for floor in (1e-10,1e-8)]
    scenarios += [('heteroscedastic',.01,1e-9,True,False),('outlier',.01,1e-9,False,True)]
    for scenario,relative,floor,hetero,outlier in scenarios:
        for repeat in range(repeats):
            target=out/scenario/f'repeat_{repeat}'
            spec=measurement_from_curve(truth,model,['ionization_scale'],relative)
            factor=1+3*(np.asarray(spec['voltages_V'])/85)**6 if hetero else np.ones(len(y))
            sigma=np.hypot(abs(y)*relative*factor,floor)
            observed=y+rng.normal(size=len(y))*sigma
            if outlier:observed[-2]+=.10*abs(y[-2])
            spec.update(current_A=observed.tolist(),sigma_A=sigma.tolist())
            target.mkdir(parents=True,exist_ok=True)
            write_json(target/'measurement.json',spec)
            np.savetxt(target/'measurement.csv',np.column_stack((spec['voltages_V'],observed,sigma)),delimiter=',',header='voltage_V,current_A,sigma_A',comments='')
            ingested=read_csv(target/'measurement.csv')
            for loss in (('linear','soft_l1') if outlier else ('linear',)):
                print(f'Calibration stress {scenario} / {repeat} / {loss}',flush=True)
                r=fit(ingested,model_path,target/loss,loss=loss,progress=lambda _:None)
                p=r['parameters']['ionization_scale'];actual=truth['config']['ionization_scale'];ci=p['ci95']
                rows.append({'scenario':scenario,'repeat':repeat,'loss':loss,'truth':actual,'estimate':p['value'],
                    'bias':p['value']-actual,'ci95':ci,'covered95':bool(ci and ci[0]<=actual<=ci[1]),
                    **{k:r[k] for k in ('chi2_raw','chi2_effective','reduced_chi2_raw','reduced_chi2_effective','status')},
                    'physics_recheck_rms':r['physics_vs_measurement']['rms_relative']})
    # Same noiseless experiment, two unknowns: independent geometric information
    # is the predeclared route for breaking the I-V ambiguity in this benchmark.
    joint=measurement_from_curve(truth,model,['n_layer_um','ionization_scale'],.01)
    fits={}
    for kind in ('single','geometry_prior'):
        spec=deepcopy(joint)
        if kind=='geometry_prior':spec['priors']={'n_layer_um':{'mean':truth['config']['n_layer_um'],'sigma':.002}}
        fits[kind]=fit(spec,model_path,out/'identifiability'/kind,profile=True,progress=lambda _:None)
    single=fits['single'];constrained=fits['geometry_prior']
    area0=single['confidence_region_area95'];area1=constrained['confidence_region_area95']
    summary={'seed':20261222,'repeats':repeats,'rows':rows,'identifiability':{
        k:{name:r[name] for name in ('parameters','singular_values','condition_number','parameter_correlation','confidence_region_area95','status')} for k,r in fits.items()},
        'prior_area_ratio':area1/area0 if area0 and area1 else None,
        'coverage_scope':'Empirical fraction over the listed noise draws; small-repeat demonstration, not calibrated frequentist coverage.',
        'identifiability_scope':'Prior is independent synthetic SEM/C-V-like geometry information (sigma=0.002 um). No claim that two I-V conditions alone resolve ambiguity.'}
    write_json(out/'stress.json',summary)
    lines=['# Measurement stress and identifiability','',summary['coverage_scope'],'',summary['identifiability_scope'],'',
        '| Scenario | Repeat | Loss | Bias | 95% covers truth | Raw chi2 | Effective chi2 | Physics recheck RMS % |','|---|---:|---|---:|---|---:|---:|---:|']
    for r in rows:lines.append(f"| {r['scenario']} | {r['repeat']} | {r['loss']} | {r['bias']:.6g} | {r['covered95']} | {r['chi2_raw']:.4g} | {r['chi2_effective']:.4g} | {100*r['physics_recheck_rms']:.4f} |")
    lines += ['','| Fit | Condition number | Parameter correlation | 95% local area |','|---|---:|---:|---:|']
    for kind,r in fits.items():lines.append(f"| {kind} | {r['condition_number']:.5g} | {r['parameter_correlation'][0][1]:.6f} | {r['confidence_region_area95']} |")
    lines += ['',f'Prior / unconstrained confidence area ratio: {summary["prior_area_ratio"]}',
              '', 'See identifiability/*/likelihood_surface.csv and identifiability.png for joint objective contours.']
    (out/'STRESS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return stress_coverage_report(out)


def stress_coverage_report(output):
    out=Path(output);summary=json.loads((out/'stress.json').read_text());groups=[]
    for scenario,loss in dict.fromkeys((r['scenario'],r['loss']) for r in summary['rows']):
        rows=[r for r in summary['rows'] if r['scenario']==scenario and r['loss']==loss]
        groups.append({'scenario':scenario,'loss':loss,'n':len(rows),
            'mean_bias':float(np.mean([r['bias'] for r in rows])),
            'bias_std':float(np.std([r['bias'] for r in rows],ddof=1)) if len(rows)>1 else None,
            'coverage95':float(np.mean([r['covered95'] for r in rows]))})
    summary['scenario_summary']=groups;write_json(out/'stress.json',summary)
    path=out/'STRESS.md';text=path.read_text(encoding='utf-8').split('\n## Coverage across draws')[0]
    lines=['','## Coverage across draws','','| Scenario | Loss | Draws | Mean bias | 95% coverage fraction |','|---|---|---:|---:|---:|']
    for r in groups:lines.append(f"| {r['scenario']} | {r['loss']} | {r['n']} | {r['mean_bias']:.6g} | {r['coverage95']:.3f} |")
    path.write_text(text+'\n'.join(lines)+'\n',encoding='utf-8')
    return summary
