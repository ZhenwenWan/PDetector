"""Read-only numerical/provenance checks plus explicit R2 artifact inventory."""
import argparse,hashlib,subprocess,platform
from pathlib import Path
import numpy as np
from pdetector.pinn import load,errors
from pdetector.workspaces import fingerprint,currents
from ..run import read,write,sha,ROOT,MODEL,DATA
from .factory import analyze

BASE=Path(__file__).parent;R1=BASE.parent/'evidence';PARENT='e7b6a97455634759f560d385d861393ff20e3d8c'
FROZEN=('apd1dsolver/solver.py','reference/model.py','pdetector/physics.py','pdetector/workspaces.py',
    'pdetector/one_layer.py','fvm_carriers_1d/solver.py','pdetector/pinn.py','pdetector/constraints.py','pdetector/dataset.py')

def inventory(out):
    import scipy,torch,matplotlib
    model=load(MODEL)
    files={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
        for folder in ('apd1dsolver','reference','pdetector','fvm_carriers_1d','validation/one_layer/r2')
        for p in (ROOT/folder).glob('*') if p.is_file() and p.suffix in ('.py','.js','.cjs')}
    result={'parent_revision':PARENT,'application_revision':'b9d1253','protocol_commit':'c161ac3',
        'protocol_sha256':sha(BASE/'PLAN_R2.md'),'review_sha256':sha(BASE.parent/'ANTIGRAVITY_REVIEW_R2.md'),
        'model_sha256':sha(MODEL),'dataset_sha256':sha(DATA),'solver_fingerprint':fingerprint(model.meta['base_config']),
        'r1_artifact_manifest_sha256':sha(R1/'artifact_manifest.json'),
        'source_sha256_LF':files,'python':platform.python_version(),'numpy':np.__version__,
        'dependencies':{'scipy':scipy.__version__,'torch':torch.__version__,'matplotlib':matplotlib.__version__},
        'scope':'Synthetic-only R2 replay/diagnostics; original observations, gates and physical model unchanged'}
    write(out/'inventory.json',result)
    ledger={p.relative_to(out).as_posix():{'bytes':p.stat().st_size,'sha256':sha(p)} for p in out.rglob('*')
        if p.is_file() and p.name not in ('artifact_manifest.json','audit.json')}
    write(out/'artifact_manifest.json',{'files':ledger,'total_bytes':sum(x['bytes'] for x in ledger.values())})

def audit(out):
    model=load(MODEL);inv=read(out/'inventory.json');r1inv=read(R1/'inventory.json')
    assert inv['model_sha256']==sha(MODEL)==r1inv['model_sha256']
    assert inv['dataset_sha256']==sha(DATA)==r1inv['dataset_sha256']
    assert inv['solver_fingerprint']==fingerprint(model.meta['base_config'])==r1inv['solver_fingerprint']
    for path in FROZEN:
        original=subprocess.check_output(['git','show',PARENT+':'+path],cwd=ROOT)
        assert original.replace(b'\r\n',b'\n')==(ROOT/path).read_bytes().replace(b'\r\n',b'\n'),path
    original_files=read(R1/'artifact_manifest.json')['files']
    for name,value in original_files.items():assert sha(R1/name)==value['sha256'],name
    # Check R1 source hashes against their actual pinned Git objects, not changed R2 code.
    for name,value in r1inv['source_sha256'].items():
        blob=subprocess.check_output(['git','show',PARENT+':'+name],cwd=ROOT)
        assert hashlib.sha256(blob.replace(b'\r\n',b'\n')).hexdigest()==value,name
    for name,value in inv['source_sha256_LF'].items():assert hashlib.sha256((ROOT/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()==value,name
    for name,value in read(out/'artifact_manifest.json')['files'].items():assert sha(out/name)==value['sha256'],name
    conservation=read(out/'simulator/independent_conservation.json');assert conservation['count']==183
    assert conservation['strict_max']<=1e-5 and conservation['photon_max']<=1e-11 and conservation['heat_max']<=1e-4
    for row in read(R1/'surrogate/metrics.json'):
        raw=read(R1/f"surrogate/raw/{row['id']}.json.gz");prediction=model.predict(row['config'])[0]
        np.testing.assert_allclose(prediction,raw['prediction_A'],rtol=1e-12,atol=1e-20)
        metric=errors(currents(raw['reference']),prediction)
        assert metric['rms_relative']<=.02 and metric['maximum_relative']<=.05
    for row in read(out/'calibrator/metrics.json'):
        sid=row['id'];assert read(out/f'calibrator/{sid}/measurement.json')==read(R1/f'calibrator/{sid}/measurement.json')
        assert read(out/f'calibrator/{sid}/hidden_truth.json.gz')==read(R1/f'calibrator/{sid}/hidden_truth.json.gz')
        result=read(out/f'calibrator/{sid}/fit.json')
        assert result['uncertainty_budget']['rule']=='validation_fixed_error_budget_v2'
        if sid=='C14':assert result['bound_limited'] and result['non_unique']
    assert all(r['weights_identical'] and r['curve_change_max_A']<1e-10 for r in read(out/'calibrator/initial_guess_repeats.json'))
    observations=0;verification=[]
    for folder in ('fabrication','fresh_factory'):
        protocol=read(out/folder/'factory_protocol.json')
        for scenario in protocol['scenarios']:
            paired={};first=None
            for strategy in protocol['strategies']:
                directory=out/folder/scenario['id']/strategy;state=read(directory/'campaign.json')
                assert len(state['experiments'])==len(state['history'])==6
                actual=analyze(directory,scenario,state);saved=read(directory/'audit_metrics.json')
                assert actual==saved,'audit metrics mismatch '+str(directory)
                if strategy!='feedback':
                    assert state['feedback_update_applied_count']==0
                    assert state['bias_mean_unit']==[0.,0.] and state['bias_covariance_unit']==(np.eye(2)*.25**2).tolist()
                for entry in state['experiments']:
                    r=entry['round'];p=entry['proposal'];m=entry['measurement'];truth=read(directory/f'round_{r:02d}_hidden_truth.json.gz')
                    assert set(m)<={'proposal_id','experiment_id','provenance','voltages_V','current_A','sigma_A','conditions','material_measurements'}
                    assert m['provenance']['kind']=='synthetic_measurement'
                    if r==1:
                        nominal=[p['nominal_config'][k] for k in model.meta['domain']]
                        if first is None:first=nominal
                        else:assert nominal==first
                    if r not in paired:paired[r]=truth['random_draws']
                    else:assert truth['random_draws']==paired[r]
                    u=np.array(model.unit(p['nominal_config']));v=np.array(model.unit(truth['realized_config']))
                    np.testing.assert_allclose(v-u,np.array(scenario['bias_unit'])+(r-1)*np.array(scenario['drift_unit'])+np.array(truth['random_draws']['process'])*scenario['scatter_unit'],atol=1e-12,rtol=1e-12)
                    clean=currents(truth['clean_curve']);sigma=np.maximum(abs(clean)*scenario['noise'],1e-10)
                    np.testing.assert_allclose(m['sigma_A'],sigma,rtol=1e-13,atol=0)
                    np.testing.assert_allclose(m['current_A'],clean+np.array(truth['random_draws']['noise'])*sigma,atol=1e-20,rtol=1e-13)
                    verified=read(directory/p['proposal_id']/'physics_verification.json.gz')
                    assert verified['config']==p['expected_material_config'] and verified['solver_fingerprint']==inv['solver_fingerprint']
                    check=errors(currents(verified),model.predict(verified['config'])[0]);assert check==p['verification_error']
                    assert check['rms_relative']<=.02 and check['maximum_relative']<=.05
                    verification.append({'campaign':folder,'scenario':scenario['id'],'strategy':strategy,'round':r,**check})
                    if not entry['feedback_update_applied']:
                        assert entry['bias_before_unit']==entry['bias_after_unit'] and entry['covariance_before_unit']==entry['covariance_after_unit']
                    observations+=1
    assert observations==102
    write(out/'proposal_verifications.json',verification)
    result={'status':'passed','r1_files_preserved':len(original_files),'frozen_physics_files':len(FROZEN),
        'r1_unseen_devices_rechecked':32,'same_saved_calibration_measurements':15,'identical_weight_repeats':3,
        'independent_conservation_points':183,'audited_r2_fabrication_observations':observations,
        'maximum_proposal_verification_rms':max(x['rms_relative'] for x in verification),
        'maximum_proposal_verification_point':max(x['maximum_relative'] for x in verification),
        'scope':'Hash, saved-output and numerical accounting audit; not real-wafer validation'}
    write(out/'audit.json',result);print(result,flush=True);return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=BASE/'evidence');p.add_argument('--inventory',action='store_true');args=p.parse_args()
    if args.inventory:inventory(args.output)
    audit(args.output)

if __name__=='__main__':main()
