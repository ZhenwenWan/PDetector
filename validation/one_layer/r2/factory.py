"""Held-out virtual factory and audit-only oracle; never imported by the app."""
from copy import deepcopy
from pathlib import Path
import numpy as np
from pdetector import fabrication
from pdetector.pinn import load
from pdetector.workspaces import solve_curve,currents
from ..run import read,write,MODEL,ROOT
from .run import compact

R1=ROOT/'validation/one_layer/evidence'

def analyze(directory,scenario,state,legacy=False):
    model=load(MODEL);rows=[];names=list(model.meta['domain'])
    target=state['target']['current_A'];target_unit=model.unit(dict(state['base_config'],**dict(zip(names,scenario['target_values']))))
    for entry in state['experiments']:
        r=entry['round'];p=entry['proposal'];m=entry['measurement']
        truth=read(directory/f'round_{r:02d}_hidden_truth.json.gz')
        clean=currents(truth['clean_curve']);observed=np.array(m['current_A']);center=np.array(p['predicted_current_A'])
        latent=np.array(p.get('latent_predictive_sigma_A',p['predictive_sigma_A']))
        conditional=np.hypot(latent,m['sigma_A']);planned=p.get('observation_predictive_sigma_A')
        nominal=np.array(model.unit(p['nominal_config']));actual=np.array(model.unit(truth['realized_config']))
        inferred=np.array(model.unit(dict(state['base_config'],**entry['inferred_properties'])))
        true_bias=np.array(scenario['bias_unit'])+(r-1)*np.array(scenario['drift_unit'])
        calibrated=entry.get('calibration_accepted',entry['update_accepted'])
        applied=entry.get('feedback_update_applied',bool(entry['update_accepted'] and p['feedback_used']))
        record={'round':r,'observed_nrmse':entry['objective_nrmse'],'clean_nrmse':fabrication.objective(target,clean),
            'nominal_unit':nominal.tolist(),'realized_unit_audit_only':actual.tolist(),'inferred_unit':inferred.tolist(),
            'true_mean_bias_unit_audit_only':true_bias.tolist(),'estimated_bias_after_unit':entry['bias_after_unit'],
            'bias_rmse_unit_audit_only':float(np.sqrt(np.mean((np.array(entry['bias_after_unit'])-true_bias)**2))),
            'inferred_property_rmse_unit_audit_only':float(np.sqrt(np.mean((inferred-actual)**2))),
            'realized_distance_to_chosen_target_unit_audit_only':float(np.sqrt(np.mean((actual-target_unit)**2))),
            'calibration_accepted':bool(calibrated),'feedback_update_applied':bool(applied),
            'proposal_feedback_enabled':p['feedback_used'],'calibration_status':entry['calibration_status'],
            'latent_clean_hits':(abs(clean-center)<=2*latent).tolist(),
            'legacy_latent_measured_hits':(abs(observed-center)<=2*latent).tolist(),
            'conditional_observation_hits':(abs(observed-center)<=2*conditional).tolist(),
            'prospective_observation_hits':(abs(observed-center)<=2*np.array(planned)).tolist() if planned is not None else None,
            'conditional_standardized_residual':((observed-center)/conditional).tolist(),
            'latent_sigma_A':latent.tolist(),'conditional_observation_sigma_A':conditional.tolist(),
            'verification_error':p['verification_error'],
            'realized_outside_trained_domain':bool(np.any((actual<0)|(actual>1))),
            'expected_material_unit':model.unit(p['expected_material_config'])}
        rows.append(record)
    def coverage(key,tail=False):
        selected=rows[1:] if tail else rows
        values=[x[key] for x in selected if x[key] is not None]
        return {'hits':int(np.sum(values)),'points':int(np.size(values)),'fraction':float(np.mean(values))} if values else None
    return {'rows':rows,'coverage':{key+suffix:coverage(key,tail) for key in ('latent_clean_hits','legacy_latent_measured_hits','conditional_observation_hits','prospective_observation_hits') for suffix,tail in [('_all',False),('_rounds2_6',True)]},
        'bias_rmse_last':rows[-1]['bias_rmse_unit_audit_only'],
        'observed_best':min(x['observed_nrmse'] for x in rows),'clean_best':min(x['clean_nrmse'] for x in rows),
        'observed_last':rows[-1]['observed_nrmse'],'clean_last':rows[-1]['clean_nrmse'],
        'calibration_accepted':sum(x['calibration_accepted'] for x in rows),
        'feedback_updates_applied':sum(x['feedback_update_applied'] for x in rows),
        'later_proposals_using_applied_updates':sum(x['proposal_feedback_enabled'] and any(y['feedback_update_applied'] for y in rows[:i]) for i,x in enumerate(rows)),
        'verification_max_rms':max(x['verification_error']['rms_relative'] for x in rows),
        'verification_max_point':max(x['verification_error']['maximum_relative'] for x in rows),
        'scope':'Hidden clean responses/material/bias are audit-only; parameter distance is to one chosen target realization, not a unique I-V optimum',
        'coverage_center':'Saved surrogate predicted_current_A; conditional observation band uses supplied instrument sigma after observation',
        'legacy':legacy}

def audit_r1(out):
    rows=[]
    for scenario in read(R1/'fabrication/factory_protocol.json')['scenarios']:
        for strategy in ('feedback','no_feedback','random'):
            directory=R1/'fabrication'/scenario['id']/strategy;state=read(directory/'campaign.json')
            result=analyze(directory,scenario,state,legacy=True)
            write(out/scenario['id']/(strategy+'.json'),result)
            rows.append({'scenario':scenario['id'],'strategy':strategy,**{k:v for k,v in result.items() if k!='rows'}})
    write(out/'summary.json',rows);return rows

def run(out,fresh=False):
    out=Path(out);model=load(MODEL);base=model.meta['base_config'];summary=[]
    scenarios=deepcopy(read(R1/'fabrication/factory_protocol.json')['scenarios'])
    if fresh:
        scenarios=[{'id':f'noncanceling_{seed}','seed':seed,'target_values':[1.023e14,1.017],
            'noise':.005,'material_measurement':True,'bias_unit':[-.12,-.14],
            'drift_unit':[-.003,-.002],'scatter_unit':[.012,.015]} for seed in (261328,261329)]
    else:
        for si,s in enumerate(scenarios):s['seed']=261228+si
    strategies=('feedback','no_feedback','random','oracle_bias') if fresh else ('feedback','no_feedback','random')
    write(out/'factory_protocol.json',{'scenarios':scenarios,'strategies':strategies,'budget':6,
        'random_design_seed':'factory seed + 72','matching':'same first design and exogenous per-round draws',
        'measurement_plan':'Known declared relative noise and 1e-10 A floor; not hidden realized material',
        'oracle_scope':'Validation-only mean-bias oracle after the common first design; no scatter/noise foreknowledge; privileged benchmark, not an available app policy'})
    for si,scenario in enumerate(scenarios):
        target_config=dict(base,**dict(zip(model.meta['domain'],scenario['target_values'])))
        target_curve=solve_curve(target_config);target=currents(target_curve)
        write(out/scenario['id']/'target_hidden_truth.json.gz',target_curve)
        spec={'config':base,'target':{'voltages_V':base['voltages_V'],'current_A':target.tolist(),'nrmse_tolerance':.02},
            'options':{'doping_cm3':[.92e14,1.08e14],'mobility_scale':[.92,1.08]},'budget':6,
            'measurement_plan':{'relative_sigma':scenario['noise'],'absolute_floor_A':1e-10}}
        write(out/scenario['id']/'observable_spec.json',spec)
        rng=np.random.default_rng(scenario['seed'])
        draws=[{'process':rng.normal(size=2),'noise':rng.normal(size=6),'mobility':rng.normal()} for _ in range(6)]
        first=None
        for strategy in strategies:
            directory=out/scenario['id']/strategy;path=directory/'campaign.json'
            state=fabrication.create(spec,MODEL,directory);random=np.random.default_rng(scenario['seed']+72)
            for r in range(6):
                print('R2 factory',scenario['id'],strategy,r+1,flush=True)
                explicit=None
                if strategy!='feedback':
                    explicit=deepcopy(first)
                    if r>0 and strategy=='random':explicit={n:float(random.uniform(*b)) for n,b in spec['options'].items()}
                    if r>0 and strategy=='oracle_bias':
                        # Privileged reference policy remains exclusively in this
                        # validation module; never passed to production inference.
                        known_bias=np.array(scenario['bias_unit'])+r*np.array(scenario['drift_unit'])
                        ideal=np.array(model.unit(target_config))-known_bias
                        explicit={n:float(a+u*(b-a)) for (n,(a,b)),u in zip(model.meta['domain'].items(),ideal)}
                        expected=dict(base,**{n:float(explicit[n]+known_bias[j]*(b-a)) for j,(n,(a,b)) in enumerate(model.meta['domain'].items())})
                        write(directory/f'round_{r+1:02d}_oracle_audit_only.json.gz',{'known_mean_bias_unit':known_bias.tolist(),
                            'oracle_expected_config':expected,'independent_verification':solve_curve(expected)})
                state=fabrication.propose(path,design=explicit,use_feedback=strategy=='feedback')
                proposal=state['pending'];nominal=proposal['nominal_config']
                if strategy=='feedback' and r==0:first={k:nominal[k] for k in model.meta['domain']}
                u=np.array(model.unit(nominal));d=draws[r]
                realized=u+np.array(scenario['bias_unit'])+r*np.array(scenario['drift_unit'])+d['process']*scenario['scatter_unit']
                actual=dict(base,**{n:float(a+x*(b-a)) for (n,(a,b)),x in zip(model.meta['domain'].items(),realized)})
                clean_curve=solve_curve(actual);clean=currents(clean_curve)
                sigma=np.maximum(abs(clean)*scenario['noise'],1e-10);observed=clean+d['noise']*sigma
                measurement={'proposal_id':proposal['proposal_id'],'experiment_id':f"{scenario['id']}-{strategy}-{r+1}",
                    'provenance':{'kind':'synthetic_measurement','source_id':f"held-out-factory-{scenario['seed']}-r{r+1}"},
                    'voltages_V':base['voltages_V'],'current_A':observed.tolist(),'sigma_A':sigma.tolist(),
                    'conditions':{'ambient_K':base['ambient_K'],'wavelength_nm':base['wavelength_nm']}}
                if scenario['material_measurement']:
                    measurement['material_measurements']={'mobility_scale':{'value':float(actual['mobility_scale']+d['mobility']*.002),'sigma':.002}}
                write(directory/f'round_{r+1:02d}_hidden_truth.json.gz',{'realized_config':actual,'clean_curve':clean_curve,
                    'process_deviation_unit':(realized-u).tolist(),'measurement_noise_A':(observed-clean).tolist(),
                    'random_draws':{k:v.tolist() if isinstance(v,np.ndarray) else float(v) for k,v in d.items()}})
                state=fabrication.ingest(path,measurement)
            result=analyze(directory,scenario,state)
            write(directory/'audit_metrics.json',result)
            summary.append({'scenario':scenario['id'],'strategy':strategy,**{k:v for k,v in result.items() if k!='rows'}})
            write(out/'metrics.json',summary);compact(directory)
    if not fresh:audit_r1(out/'r1_audit_only')
    return {'scenario_count':len(scenarios),'strategy_count':len(strategies),'experiments':6*len(scenarios)*len(strategies),
        'scope':'Fixed seeded diagnostics; not a powered comparison or real-wafer validation',
        'maximum_verification_rms':max(x['verification_max_rms'] for x in summary),
        'maximum_verification_point':max(x['verification_max_point'] for x in summary)}
