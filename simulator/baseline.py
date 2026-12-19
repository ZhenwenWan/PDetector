"""Reproduce the existing reported gates without replacing archived results."""
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from .export import write_json

ROOT = Path(__file__).resolve().parents[1]


def collect(source, output, regression_log, returncodes=None):
    source, out = Path(source), Path(output)
    out.mkdir(parents=True, exist_ok=True)
    reference = json.loads((source/'reference/validation.json').read_text())
    coupled = json.loads((source/'apd1dsolver/validation.json').read_text())
    fvm = json.loads((source/'fvm/validation.json').read_text())
    tests = Path(regression_log).read_text()
    tables = []
    for label, data in [('Reference', reference), ('APD1DSolver', coupled)]:
        for check in data['checks']:
            tables.append({'suite': label, **check})
    write_json(out/'gates.json', tables)
    for folder, data in [('reference', reference), ('apd1dsolver', coupled), ('fvm', fvm)]:
        # Retain exact validation records; large field arrays stay at source.
        write_json(out/(folder+'_validation.json'), data)
    shutil.copyfile(regression_log, out/'regression_tests.log')
    passed_tests = 'Ran 24 tests' in tests and '\nOK' in tests
    observed = (passed_tests and reference['status'] == 'passed' and coupled['status'] == 'passed'
                and fvm['numerical_verification']['passed'] and fvm['self_refinement_passed']
                and not fvm['primary_reference_agreement']['agreement_passed'])
    if returncodes is not None:
        observed = observed and returncodes == {'regression': 0, 'reference': 0, 'apd1dsolver': 0, 'fvm': 2}
    r = {
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'reproduced_expected_status': bool(observed), 'returncodes': returncodes,
        'summary': {'regression_tests': '24 passed' if passed_tests else 'unexpected result',
            'coupled_gates': f"{sum(c['passed'] for c in coupled['checks'])}/{len(coupled['checks'])}",
            'reference_gates': f"{sum(c['passed'] for c in reference['checks'])}/{len(reference['checks'])}",
            'legacy_numerical_verification': fvm['numerical_verification']['passed'],
            'legacy_self_refinement': fvm['self_refinement_passed'],
            'legacy_1d_vs_2d_agreement': fvm['primary_reference_agreement']['agreement_passed']},
        'cases_and_criteria': 'gates.json retains each case name, numerical value, acceptance limit, unit and pass status; exact per-suite validation JSON retains references and detailed cases.',
        'references': ['reference/sources.json', 'reference/validation.py (independent depletion and avalanche BVP)',
            'apd1dsolver/validation.py (manufactured solution, resistor limits and refinement)',
            'fvm_carriers_1d/validation.py (analytic limits, refinement and archived 2D central profile)'],
        'legacy_failed_criterion': fvm['primary_reference_agreement'],
        'untested': ['Experimental I-V validation', 'Heterojunction offsets/material interfaces',
            'Nonlocal avalanche, tunneling, Geiger/transient response', 'Mesh independence over the full configurable domain',
            'Absolute dark current below its numerical floor', 'Global calibration uniqueness',
            'Animation render/media verification was not part of this numerical reproduction'],
        'source_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for package in ('reference', 'apd1dsolver', 'fvm_carriers_1d') for p in (ROOT/package).glob('*.py')},
        'environment': {'python': sys.version, 'platform': platform.platform()},
    }
    write_json(out/'reproduction.json', r)
    return r


def run(output):
    out = Path(output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    commands = [('regression', ['-m', 'unittest', 'fvm_carriers_1d.test_solver', 'apd1dsolver.test_solver', 'reference.test_reference', '-v'])]
    commands += [(name, ['-m', package, 'validate', '--output', str(out/'raw'/name)])
                 for name, package in [('reference', 'reference'), ('apd1dsolver', 'apd1dsolver'), ('fvm', 'fvm_carriers_1d')]]
    codes = {}
    for label, args in commands:
        print('Reproducing '+label, flush=True)
        with (out/(label+'.log')).open('w', encoding='utf-8') as stream:
            codes[label] = subprocess.run([sys.executable]+args, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT).returncode
    return collect(out/'raw', out, out/'regression.log', codes)
