"""Held-out virtual factory. This module is never imported by the optimizer."""
from copy import deepcopy
from pathlib import Path
import numpy as np
from pdetector import fabrication
from pdetector.pinn import load
from pdetector.workspaces import solve_curve, currents
from .run import MODEL, write, read


def run(out):
    out=Path(out);model=load(MODEL);base=model.meta['base_config'];summary=[]
    scenarios=[{'id':'principal','target_values':[1.023e14,1.017],'noise':.005,'material_measurement':True,
                'bias_unit':[.10,.17],'drift_unit':[.004,-.003],'scatter_unit':[.012,.015]},
               {'id':'opposite_drift','target_values':[.981e14,1.032],'noise':.01,'material_measurement':True,
                'bias_unit':[-.09,.12],'drift_unit':[-.003,.004],'scatter_unit':[.015,.018]},
               {'id':'iv_only_ambiguous','target_values':[1.011e14,.993],'noise':.01,'material_measurement':False,
                'bias_unit':[.11,-.13],'drift_unit':[.003,.004],'scatter_unit':[.015,.015]}]
    write(out/'factory_protocol.json',{'seed':261228,'budget':6,'scenarios':scenarios,
        'transform':'unit_realized = unit_nominal + systematic_bias + (round-1)*drift + independent Gaussian scatter',
        'measurement':'clean native current + independent Gaussian(max(abs(clean)*relative_noise,1e-10 A)); independent mobility measurement sigma 0.002',
        'fairness':'same initial design, bounds, budget, simulator, per-round exogenous process/noise/material random draws for all strategies; no oracle inputs'})
    for si,scenario in enumerate(scenarios):
        target_config=dict(base,doping_cm3=scenario['target_values'][0],mobility_scale=scenario['target_values'][1])
        target_curve=solve_curve(target_config,progress=lambda _:None);target=currents(target_curve)
        write(out/scenario['id']/'target_hidden_truth.json.gz',target_curve)
        spec={'config':base,'target':{'voltages_V':base['voltages_V'],'current_A':target.tolist(),'nrmse_tolerance':.02},
            'options':{'doping_cm3':[.92e14,1.08e14],'mobility_scale':[.92,1.08]},'budget':6}
        write(out/scenario['id']/'observable_spec.json',spec)
        # Exogenous draws are paired across methods; random candidate RNG is separate.
        rng=np.random.default_rng(261228+si);draws=[]
        for r in range(6):draws.append({'process':rng.normal(size=2),'noise':rng.normal(size=6),'mobility':rng.normal()})
        first=None
        for strategy in ('feedback','no_feedback','random'):
            directory=out/scenario['id']/strategy;path=directory/'campaign.json'
            state=fabrication.create(spec,MODEL,directory)
            random=np.random.default_rng(261300+si)
            for r in range(6):
                print('Fabrication',scenario['id'],strategy,r+1,flush=True)
                explicit=None
                if strategy!='feedback':
                    explicit=deepcopy(first) if r==0 or strategy=='no_feedback' else {'doping_cm3':float(random.uniform(.92e14,1.08e14)),'mobility_scale':float(random.uniform(.92,1.08))}
                state=fabrication.propose(path,design=explicit,use_feedback=strategy=='feedback')
                proposal=state['pending'];nominal=proposal['nominal_config']
                if strategy=='feedback' and r==0:first={k:nominal[k] for k in model.meta['domain']}
                u=np.array(model.unit(nominal));d=draws[r]
                realized=u+np.array(scenario['bias_unit'])+r*np.array(scenario['drift_unit'])+d['process']*scenario['scatter_unit']
                actual=dict(base,**{n:float(a+x*(b-a)) for (n,(a,b)),x in zip(model.meta['domain'].items(),realized)})
                # Held-out factory may leave trained surrogate domain; native solver remains authority.
                clean_curve=solve_curve(actual,progress=lambda _:None);clean=currents(clean_curve)
                sigma=np.maximum(abs(clean)*scenario['noise'],1e-10);observed=clean+d['noise']*sigma
                measurement={'proposal_id':proposal['proposal_id'],'experiment_id':f"{scenario['id']}-{strategy}-{r+1}",
                    'provenance':{'kind':'synthetic_measurement','source_id':f'held-out-factory-261228-s{si}-r{r+1}'},
                    'voltages_V':base['voltages_V'],'current_A':observed.tolist(),'sigma_A':sigma.tolist(),
                    'conditions':{'ambient_K':base['ambient_K'],'wavelength_nm':base['wavelength_nm']}}
                if scenario['material_measurement']:
                    measurement['material_measurements']={'mobility_scale':{'value':float(actual['mobility_scale']+d['mobility']*.002),'sigma':.002}}
                write(directory/f'round_{r+1:02d}_hidden_truth.json.gz',{'realized_config':actual,'clean_curve':clean_curve,
                    'process_deviation_unit':(realized-u).tolist(),'measurement_noise_A':(observed-clean).tolist(),
                    'random_draws':{k:v.tolist() if isinstance(v,np.ndarray) else float(v) for k,v in d.items()}})
                # The only objects passed to the production feedback boundary are observable.
                state=fabrication.ingest(path,measurement)
            history=state['history'];errors=[h['current_nrmse'] for h in history]
            summary.append({'scenario':scenario['id'],'strategy':strategy,'errors':errors,
                'best':[h['best_nrmse'] for h in history],'first_success_round':state['first_success_round'],
                'accepted_updates':sum(h['update_accepted'] for h in history),
                'nonmonotone_steps':sum(b>a for a,b in zip(errors,errors[1:])),
                'budget':len(history),'initial_nrmse':errors[0],'final_best_nrmse':min(errors)})
            write(out/'metrics.json',summary)
            # Preserve compact complete profiles; human-readable campaign and fit remain.
            for p in directory.rglob('*.json'):
                if p.name.startswith('physics_recheck') or p.name=='physics_verification.json':
                    write(p.with_suffix('.json.gz'),read(p));p.unlink()
    return {'scenarios':3,'strategies':3,'experiments':54,'metrics':summary,
        'scope':'Matched synthetic comparison only; finite runs do not establish universal efficiency or real manufacturing gains'}
