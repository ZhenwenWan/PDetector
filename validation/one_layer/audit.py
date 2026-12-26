"""Read-only evidence/hash/provenance audit; no training and no new solver labels."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]


def read(p):
    p=Path(p);b=p.read_bytes();return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)


def audit(out):
    out=Path(out);inventory=read(out/'inventory.json');ledger=read(out/'artifact_manifest.json')
    for name,entry in ledger['files'].items():
        b=(out/name).read_bytes();assert len(b)==entry['bytes'] and hashlib.sha256(b).hexdigest()==entry['sha256'],name
    for name,value in inventory['source_sha256'].items():
        assert hashlib.sha256((ROOT/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()==value,name
    model=ROOT/'pdetector/results/one_layer/model/model.zip';dataset=ROOT/'pdetector/results/one_layer/dataset/dataset.json'
    assert hashlib.sha256(model.read_bytes()).hexdigest()==inventory['model_sha256']
    assert hashlib.sha256(dataset.read_bytes()).hexdigest()==inventory['dataset_sha256']
    from pdetector.pinn import load
    from pdetector.dataset import assert_disjoint
    m=load(model);assert_disjoint(read(dataset));reserved=np.concatenate([m.arrays[k] for k in ('train_x','val_x','test_x')])
    configs=read(out/'surrogate/final_test_configs.json');assert len(configs)>=24
    for c in configs:assert np.min(np.max(abs(reserved-m.unit(c)),axis=1))>1e-8
    access=read(out/'surrogate/final_test_access.json')
    assert access['model_sha256']==inventory['model_sha256']
    assert access['configs_sha256']==hashlib.sha256((out/'surrogate/final_test_configs.json').read_bytes()).hexdigest()
    physics=read(out/'simulator/metrics.json');assert len(physics)>=30
    strict=read(out/'simulator/conservation_strict.json')
    assert strict['maximum']<=strict['threshold']==1e-5 and not strict['failed_points']
    assert [r['id'] for r in physics if r['failures']]==['S33']
    for row in physics:
        curve=read(out/f"simulator/raw/{row['id']}.json.gz")
        for point,profile in zip(curve['points'],curve['profiles']):
            if point['status']=='converged':
                assert point['maximum_residual']<=1e-8
                assert np.isfinite(point['current_A']) and np.all(np.asarray(profile['electron_m3'])>0) and np.all(np.asarray(profile['hole_m3'])>0)
            else:assert point['current_A'] is None and profile is None
    scenarios=read(out/'fabrication/factory_protocol.json')['scenarios'];count=0
    for scenario in scenarios:
        first=None
        for strategy in ('feedback','no_feedback','random'):
            directory=out/'fabrication'/scenario['id']/strategy;state=read(directory/'campaign.json')
            assert len(state['experiments'])==len(state['history'])==state['budget']==6
            names=list(m.meta['domain']);values=[state['experiments'][0]['proposal']['nominal_config'][k] for k in names]
            if first is None:first=values
            else:np.testing.assert_allclose(values,first,rtol=1e-12,atol=0)
            best=float('inf')
            for entry,h in zip(state['experiments'],state['history']):
                r=entry['round'];truth=read(directory/f'round_{r:02d}_hidden_truth.json.gz')
                observation=entry['measurement'];proposal=entry['proposal']
                assert set(observation)<= {'proposal_id','experiment_id','provenance','voltages_V','current_A','sigma_A','conditions','material_measurements'}
                assert observation['provenance']['kind']=='synthetic_measurement'
                assert proposal['proposal_id']==observation['proposal_id']
                actual=np.array(m.unit(truth['realized_config']));nominal=np.array(m.unit(proposal['nominal_config']))
                deviation=np.array(scenario['bias_unit'])+(r-1)*np.array(scenario['drift_unit'])+np.array(truth['random_draws']['process'])*scenario['scatter_unit']
                np.testing.assert_allclose(actual-nominal,deviation,atol=1e-12,rtol=1e-12)
                clean=np.array([p['current_A'] for p in truth['clean_curve']['points']]);sigma=np.maximum(abs(clean)*scenario['noise'],1e-10)
                np.testing.assert_allclose(observation['sigma_A'],sigma,rtol=1e-13,atol=0)
                np.testing.assert_allclose(observation['current_A'],clean+np.array(truth['random_draws']['noise'])*sigma,rtol=1e-13,atol=1e-20)
                target=np.array(state['target']['current_A']);error=float(np.sqrt(np.mean((np.array(observation['current_A'])-target)**2))/np.sqrt(np.mean(target*target)))
                assert abs(error-entry['objective_nrmse'])<1e-13;best=min(best,error);assert abs(best-h['best_nrmse'])<1e-13
                if not entry['update_accepted']:
                    assert entry['bias_before_unit']==entry['bias_after_unit'] and entry['covariance_before_unit']==entry['covariance_after_unit'] and entry['rollback_reason']
                fit=read(directory/proposal['proposal_id']/'calibration/fit.json')
                for k,v in entry['inferred_properties'].items():assert fit['parameters'][k]['value']==v
                count+=1
    result={'artifact_files':len(ledger['files']),'source_files':len(inventory['source_sha256']),
        'unseen_devices':len(configs),'simulator_configs':len(physics),'audited_fabrication_observations':count,
        'strict_continuity_maximum':strict['maximum'],
        'status':'passed','scope':'Hash, split, saved native outputs and provenance accounting; not independent real-wafer validation'}
    print(json.dumps(result,indent=2));return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path('validation/one_layer/evidence'));audit(p.parse_args().output)
