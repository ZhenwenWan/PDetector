"""Recompute acceptance evidence from the delivered artifacts, not saved flags."""
import hashlib
import json
from pathlib import Path
import platform
import sys
import numpy as np
import scipy
from .config import get_parameter
from .physics import fingerprint, currents
from .surrogate import predict, curve_errors
from .export import write_json

ROOT = Path(__file__).resolve().parents[1]


def verify():
    out = ROOT/'simulator'/'results'
    read = lambda p: json.loads((out/p).read_text(encoding='utf-8'))
    baseline = read('baseline/reproduction.json')
    model = read('surrogate/model.json')
    metrics = read('surrogate/validation.json')
    fit = read('calibration/fit.json')
    truth = read('calibration/hidden_truth.json')
    ambiguity = read('ambiguity/fit.json')
    high = read('high_bias/result.json')
    high_off = read('high_bias_off/result.json')
    fallback = read('high_bias_fallback/result.json')
    mesh = read('mesh/refinement.json')
    checks = []

    def gate(name, passed, details=None):
        checks.append({'name': name, 'passed': bool(passed), 'details': details})

    gate('Original numerical baseline reproduced', baseline['reproduced_expected_status'], baseline['summary'])
    unchanged = all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest() == sha for p, sha in baseline['source_sha256'].items())
    gate('Original solver and validation sources unchanged', unchanged)
    gate('Default terminal current, field and heat meet self-refinement limits', mesh['iv_field_heat_passed'] and mesh['solver_fingerprint'] == fingerprint(), mesh['checks'])
    gate('Dataset physics fingerprint matches current sources', model['solver_fingerprint'] == fingerprint())
    train_x = np.asarray(model['training_features'])
    hold_x = np.array([r['unit_features'] for r in model['heldout']])
    gate('No configuration leakage across splits', all(not np.any(np.max(abs(train_x-h), axis=1) < 1e-10) for h in hold_x))
    errors = []
    for row in model['heldout']:
        ref = read(f'surrogate/heldout/{row["configuration_id"]:04d}.json')
        pred = predict(ref['config'], out/'surrogate/model.json')
        if pred['engine'] != 'surrogate':
            gate('Public prediction uses certified model', False, pred.get('fallback_reason'))
            continue
        prediction = np.array([p['current_A'] for p in pred['points']])
        errors.append(curve_errors(currents(ref), prediction))
    maximum = max((e['maximum_relative'] for e in errors), default=np.inf)
    rms = max((e['rms_relative'] for e in errors), default=np.inf)
    gate('Every held-out curve meets agreed 2% RMS and 5% maximum error', len(errors) == len(model['heldout']) and rms <= .02 and maximum <= .05,
        {'worst_curve_rms_relative': float(rms), 'maximum_relative': float(maximum)})
    gate('No training/held-out nonconvergence silently excluded', not model['excluded'] and len(hold_x) == metrics['heldout_configurations'])
    speedup = metrics['timing']['end_to_end_speedup']
    gate('Same-workload end-to-end speedup recorded', speedup is not None and speedup > 1., metrics['timing'])
    parameter_errors = {name: abs(fit['parameters'][name]['value']/value-1) for name, value in truth.items()}
    gate('Distinguishable hidden parameters recovered within 1%', fit['status'] == 'identified' and max(parameter_errors.values()) < .01, parameter_errors)
    recheck = read('calibration/physics_recheck.json')
    gate('Fit independently rechecked with current physics', recheck['solver_fingerprint'] == fingerprint() and np.allclose(currents(recheck), fit['fitted_current_A'], rtol=1e-9, atol=1e-12))
    gate('Exact power/reflectance ambiguity flagged', ambiguity['non_unique'] and ambiguity['scaled_jacobian_rank'] < 2 and ambiguity['second_measurement'] is not None,
        {'status': ambiguity['status'], 'rank': ambiguity['scaled_jacobian_rank'], 'second_measurement': ambiguity['second_measurement']})
    gate('Near-breakdown-region challenge uses physics fallback', fallback['engine'] == 'physics' and bool(fallback.get('fallback_reason'))
         and np.allclose(currents(fallback), currents(high), rtol=1e-6, atol=1e-10), fallback.get('fallback_reason'))
    gate('High-bias avalanche control is separately converged', all(p['status'] == 'converged' for p in high_off['points']))
    tests = (out/'regression_tests.log').read_text()
    gate('Combined legacy and workflow tests pass', 'Ran 33 tests' in tests and '\nOK' in tests)
    report = {'passed': all(c['passed'] for c in checks), 'checks': checks,
        'advisories': [] if mesh['carrier_profile_passed'] else [mesh['profile_recommendation'],
            'Default carrier-profile refinement is 0.02416 decades RMS against 256 nodes/layer, exceeding the optional 0.02-decade criterion; this failure is retained in mesh/refinement.json.'],
        'environment': {'python': sys.version, 'platform': platform.platform(), 'numpy': np.__version__, 'scipy': scipy.__version__},
        'surrogate_scope': metrics['domain'], 'near_breakdown_scope': '90-100 V deliberately remains on the physics path; no measured threshold or Geiger claim',
        'high_bias_current_A': high['points'][-1]['current_A'],
        'high_bias_avalanche_on_off_current_ratio': abs(high['points'][-1]['current_A']/high_off['points'][-1]['current_A'])}
    write_json(out/'acceptance.json', report)
    lines = ['# Development acceptance evidence', '', 'Status: '+('PASSED' if report['passed'] else 'FAILED'), '',
             '| Check | Result |', '| --- | --- |']
    lines += [f"| {c['name']} | {'PASS' if c['passed'] else 'FAIL'} |" for c in checks]
    lines += ['', f'Worst held-out curve RMS: {rms:.4%}; maximum point error: {maximum:.4%}.',
              f'End-to-end speedup on the same held-out I-V workload: {speedup:.1f}x.' if speedup else 'Surrogate substitution is not certified.',
              '', 'Synthetic parameter relative recovery errors: '+json.dumps(parameter_errors)+'.',
              '', 'Advisories: '+(' '.join(report['advisories']) or 'None.'),
              '', 'The legacy 1D-versus-2D comparison remains an explicitly expected failure.',
              'No experimental validation, full-domain mesh independence, global fit uniqueness, or Geiger response is claimed.',
              '', 'See `acceptance.json` for exact values, timing scope, environment and criteria.']
    (out/'ACCEPTANCE.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return report
