"""Audit delivered evidence and benchmark fresh independent physics solves."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path
import platform
import time
import numpy as np
import scipy
import torch
from simulator.export import write_json
from .dataset import read
from .physics import fingerprint, currents
from .pinn import load, verify_case, errors

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results/validation'


def run(fresh=False):
    OUT.mkdir(parents=True,exist_ok=True)
    manifest,training,held=read(ROOT/'results/dataset')
    model=load(ROOT/'results/pinn/model.zip')
    benchmark_file=OUT/'benchmark.json'
    if benchmark_file.exists() and not fresh:
        benchmark=json.loads(benchmark_file.read_text())
        if benchmark['solver_fingerprint']!=fingerprint():raise ValueError('Benchmark is stale')
    else:
        rows=[]
        for i,(_,curve) in enumerate(held):
            result=verify_case(curve['config'],ROOT/'results/pinn/model.zip',OUT/f'verify_{i:02d}')
            rows.append({'heldout_device':i,'physics_seconds':result['physics_seconds'],
                'prediction_seconds':result['prediction_seconds'],'speedup':result['speedup'],
                'engine':result['prediction_engine'],**result['curve_error']})
            print(f'Fresh verification {i+1}/{len(held)}: {result["speedup"]:.1f}x',flush=True)
        physics=sum(r['physics_seconds'] for r in rows);prediction=sum(r['prediction_seconds'] for r in rows)
        benchmark={'solver_fingerprint':fingerprint(),'devices':len(rows),'requested_bias_points':len(rows)*model.nv,
            'rows':rows,'physics_seconds':physics,'prediction_seconds':prediction,'speedup':physics/prediction,
            'scope':'Same eight held-out configurations and eight biases each; fresh continuation solves versus model load plus prediction. Excludes exports, training and dataset generation.'}
        write_json(benchmark_file,benchmark)
    predicted=model.predict_units(model.arrays['heldout_x'])[0]
    checks={}
    checks['dataset_complete_without_exclusions']=manifest['complete'] and not manifest['excluded']
    checks['source_fingerprint_current']=model.meta['solver_fingerprint']==fingerprint()
    baseline=json.loads((ROOT.parent/'simulator/results/baseline/reproduction.json').read_text())
    checks['original_three_solver_sources_preserved']=all(hashlib.sha256((ROOT.parent/Path(name)).read_bytes()).hexdigest()==baseline['source_sha256'][name.replace('/',chr(92))]
        for name in ['fvm_carriers_1d/solver.py','apd1dsolver/solver.py','reference/model.py'])
    checks['whole_configuration_disjoint_split']=all(not np.any(np.max(abs(model.arrays['train_x']-u),axis=1)<1e-8) for u in model.arrays['heldout_x'])
    curve_errors=[errors(currents(c),p) for (_,c),p in zip(held,predicted)]
    checks['heldout_rms_at_most_2_percent']=max(e['rms_relative'] for e in curve_errors)<=.02
    checks['heldout_max_at_most_5_percent']=max(e['maximum_relative'] for e in curve_errors)<=.05
    checks['all_reported_reference_currents_above_floor']=bool(all(np.all(abs(currents(c))>1e-10) for _,c in held))
    checks['fresh_verification_used_PINN']=all(r['engine']=='PINN' for r in benchmark['rows'])
    if fresh:
        import unittest
        from .testing import suite
        with (ROOT/'results/tests_round1.log').open('w',encoding='utf-8') as log:
            live=unittest.TextTestRunner(stream=log,verbosity=2).run(suite())
        checks['all_48_regression_tests_passed']=live.wasSuccessful() and live.testsRun>=48
    else:
        checks['all_48_regression_tests_passed']='Ran 48 tests' in (ROOT/'results/tests.log').read_text() and (ROOT/'results/tests.log').read_text().rstrip().endswith('OK')
    fit=json.loads((OUT/'calibration/fit.json').read_text())
    checks['calibration_used_trained_model_and_physics_recheck']=fit['engine']=='trained_PINN_calibration' and fit['physics_rechecked'] and fit['status']=='identified'
    campaign_file=OUT/'campaign/campaign.json';campaign=json.loads(campaign_file.read_text())
    if 'initial_summary' not in campaign:
        from .inverse import analyze
        initial=deepcopy(campaign);initial['experiments']=[];initial['history']=[]
        initial['pool']=initial['pool'][:768]
        campaign['initial_summary']=analyze(initial,load(campaign['initial_model_path']))[0]
        write_json(campaign_file,campaign)
    accepted=load(campaign['model_path'])
    checks['three_independent_simulator_experiments']=len(campaign['experiments'])==3 and all(
        json.loads((campaign_file.parent/e['curve_file']).read_text())['engine']=='physics' for e in campaign['experiments'])
    checks['solver_verified_target_met']=campaign['best_experiment']['objective_rms']<=campaign['target']['rms_tolerance']
    checks['accepted_feedback_model_validated']=accepted.meta['validated'] and not campaign['pending_update']
    checks['rejected_trial_models_preserve_prior_accepted_model']=campaign['history'][0]['updated_model_accepted'] and all(not h['updated_model_accepted'] for h in campaign['history'][1:]) and accepted.meta['version']==2
    checks['heldout_configurations_not_assimilated']=all(not np.any(np.max(abs(accepted.arrays['train_x']-u),axis=1)<1e-8) for u in accepted.arrays['heldout_x'])
    imported=OUT/('ingested_fresh/campaign.json' if fresh else 'ingested/campaign.json')
    if fresh and imported.exists():
        imported=OUT/f'ingested_fresh_{time.time_ns()}/campaign.json'
    if not imported.exists():
        from .inverse import create,ingest
        spec=json.loads((ROOT/'examples/target.json').read_text())
        create(spec,ROOT/'results/pinn/model.zip',imported.parent)
        ingest(imported,json.loads((OUT/'hidden_device/result.json').read_text()))
    imported_state=json.loads(imported.read_text())
    checks['existing_simulator_experiment_imported']=len(imported_state['experiments'])==1 and imported_state['experiments'][0].get('source')=='imported simulator experiment' and not imported_state['pending_update']
    result={'framework':'PDetector','created_utc':datetime.now(timezone.utc).isoformat(),'passed':all(checks.values()),
        'checks':checks,'solver_fingerprint':fingerprint(),'heldout_errors':curve_errors,'benchmark':benchmark,
        'environment':{'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'torch':torch.__version__,
            'platform':platform.platform(),'processor':platform.processor(),'torch_threads':torch.get_num_threads()},
        'limitations':['Five-layer 1D all-InP prototype only; no experimental-device validation.',
            'Discrete finite-volume physics-informed field decoder, not a continuous-coordinate PINN.',
            'Delivered model covers two trained options and eight discrete voltages only.',
            'This audit covers the archived eight-holdout model; Round 1 dataset_v2 has separate validation and frozen final test splits.',
            'Candidate envelopes and ensemble spread are heuristic; no global uniqueness or optimum proof.',
            'Physics fine tuning has no demonstrated ablation benefit.']}
    write_json(OUT/'acceptance.json',result)
    lines=['# PDetector acceptance evidence','',f'Overall audit: {"PASS" if result["passed"] else "FAIL"}','']
    lines += [f'- {"PASS" if value else "FAIL"}: {key}' for key,value in checks.items()]
    lines += ['',f'Fresh benchmark: {benchmark["speedup"]:.1f}x, {benchmark["physics_seconds"]:.3f}s physics / {benchmark["prediction_seconds"]:.3f}s model load plus inference.','',*['- '+v for v in result['limitations']]]
    (ROOT/'results/ACCEPTANCE.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    from .exports import report
    report('campaign',campaign,campaign_file.parent)
    return result
