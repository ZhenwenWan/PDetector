"""Bounded weighted least squares, multistart and local identifiability diagnostics."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import time
import numpy as np
from scipy.optimize import least_squares
from .config import validate, get_parameter, set_parameter, parameter_bounds
from .physics import solve_curve, currents, ConvergenceError, fingerprint
from .export import write_json, svg_figure


def label_inputs(report):
    """Keep selected unknowns out of the known/locked input record."""
    initial = report.get('initial_config', report['locked_inputs'])
    known = deepcopy(initial)
    for name in report['parameters']:
        if name.startswith('layers.'):
            _, index, key = name.split('.')
            known['layers'][int(index)].pop(key, None)
        else:
            known.pop(name, None)
    report['initial_config'] = initial
    report['locked_inputs'] = known
    report['selected_unknowns'] = list(report['parameters'])
    return report


def read_measurement(path, csv_path=None):
    m = json.loads(Path(path).read_text(encoding='utf-8'))
    if csv_path:
        with Path(csv_path).open(newline='', encoding='utf-8-sig') as f:
            rows = list(csv.DictReader(f))
        for key in ('voltage_V', 'current_A', 'sigma_A'):
            m['voltages_V' if key == 'voltage_V' else key] = [float(r[key]) for r in rows]
    return m


def prepare(m):
    if not isinstance(m, dict) or not {'config', 'conditions', 'voltages_V', 'current_A', 'sigma_A', 'unknowns'} <= set(m):
        raise ValueError('Measurement needs config, conditions, voltages_V, current_A, sigma_A and unknowns')
    if not isinstance(m['conditions'], dict) or not {'ambient_K', 'wavelength_nm'} <= set(m['conditions']):
        raise ValueError('Supply measured ambient_K and wavelength_nm in conditions')
    c = deepcopy(m['config'])
    for key, value in m['conditions'].items():
        if key not in ('ambient_K', 'wavelength_nm', 'optical_power_W', 'reflectance', 'diameter_um'):
            raise ValueError('Unsupported measurement condition: '+key)
        c[key] = value
    c['voltages_V'] = m['voltages_V']
    c = validate(c)
    v, y, sigma = (np.asarray(m[k], dtype=float) for k in ('voltages_V', 'current_A', 'sigma_A'))
    if y.shape != v.shape or sigma.shape != v.shape or not np.isfinite(y).all() or not np.isfinite(sigma).all() or np.any(sigma <= 0):
        raise ValueError('One finite signed current and positive absolute 1-sigma uncertainty (A) per voltage required')
    specs = m['unknowns']
    if not isinstance(specs, list) or len(specs) not in (2, 3) or len(v) <= len(specs):
        raise ValueError('Fit exactly two or three unknowns, with more measurements than unknowns')
    names = [s['name'] for s in specs]
    if len(set(names)) != len(names):
        raise ValueError('Unknown names must be distinct')
    lo, hi, initial = [], [], []
    for s in specs:
        name = s['name']
        if name in m['conditions']:
            raise ValueError('Cannot fit a locked measurement condition: '+name)
        lower, upper = parameter_bounds(c, name)
        bounds = s.get('bounds', [])
        if len(bounds) != 2 or not np.isfinite(bounds).all() or not lower <= bounds[0] < bounds[1] <= upper:
            raise ValueError('Provide physical bounds within supported ranges for '+name)
        value = s.get('initial', get_parameter(c, name))
        if not np.isfinite(value) or not bounds[0] <= value <= bounds[1]:
            raise ValueError('Initial value outside bounds: '+name)
        lo.append(bounds[0]); hi.append(bounds[1]); initial.append(value)
    return c, y, sigma, names, np.array(lo), np.array(hi), np.array(initial)


def fit(m, output, starts=3, max_nfev=30):
    if type(starts) is not int or not 2 <= starts <= 8 or not 2 <= max_nfev <= 100:
        raise ValueError('Use 2..8 starts and 2..100 maximum evaluations per start')
    started = time.perf_counter()
    base, observed, sigma, names, lo, hi, initial = prepare(m)
    span = hi-lo
    cache, failures = {}, []

    def configuration(u):
        c = deepcopy(base)
        for name, value in zip(names, lo+span*u):
            set_parameter(c, name, value)
        return validate(c)

    def residual(u):
        key = tuple(u)
        if key not in cache:
            try:
                curve = solve_curve(configuration(u))
                cache[key] = (currents(curve)-observed)/sigma
            except (ConvergenceError, ValueError) as error:
                failures.append({'unit_parameters': list(u), 'reason': str(error)})
                # This region cannot supply a valid least-squares residual.
                # Abort this start, never convert a failed solver into a fit.
                raise ConvergenceError(str(error)) from error
        return cache[key]

    rng = np.random.default_rng(814)
    seeds = [(initial-lo)/span]+[rng.uniform(.15, .85, len(names)) for _ in range(starts-1)]
    solutions = []
    for i, seed in enumerate(seeds):
        print(f'Calibration start {i+1}/{starts}', flush=True)
        try:
            result = least_squares(residual, seed, bounds=(np.zeros(len(names)), np.ones(len(names))),
                jac='2-point', diff_step=1e-3, ftol=1e-7, xtol=2e-6, gtol=1e-5, max_nfev=max_nfev)
            solutions.append(result)
        except ConvergenceError:
            continue
    successful = [s for s in solutions if s.success and np.isfinite(s.fun).all()]
    if not successful:
        raise ConvergenceError('No multistart fit converged with valid physics curves')
    best = min(successful, key=lambda s: np.dot(s.fun, s.fun))
    # Independent rerun from zero bias, with no optimizer cache or surrogate.
    fitted_config = configuration(best.x)
    recheck = solve_curve(fitted_config)
    predicted = currents(recheck)
    weighted = (predicted-observed)/sigma
    chi2 = float(weighted@weighted)
    # Central finite differences on dimensionless bound-scaled parameters.
    jac = np.empty((len(observed), len(names)))
    for j in range(len(names)):
        plus, minus = best.x.copy(), best.x.copy()
        plus[j], minus[j] = min(1., best.x[j]+.001), max(0., best.x[j]-.001)
        jac[:, j] = (residual(plus)-residual(minus))/(plus[j]-minus[j])
    _, s, vt = np.linalg.svd(jac, full_matrices=False)
    rank = int(np.sum(s > max(s[0]*1e-4, 1e-6)))
    condition = float(s[0]/s[-1]) if s[-1] > 1e-15 else None
    covariance = np.linalg.pinv(jac.T@jac, rcond=1e-8)
    uncertainty = np.sqrt(np.maximum(np.diag(covariance), 0.))
    distinct = [r for r in successful if float(r.fun@r.fun) <= chi2+max(1., .01*chi2)
                and np.linalg.norm(r.x-best.x) > .05]
    near_bound = bool(np.any((best.x < .005) | (best.x > .995)))
    nonunique = bool(rank < len(names) or distinct or np.any(1.96*uncertainty > .5))
    status = 'non_unique' if nonunique else ('bound_limited' if near_bound else 'identified')
    if chi2/max(1, len(observed)-len(names)) > 9.:
        status = 'poor_fit' if not nonunique else 'non_unique_and_poor_fit'
    recommendation = None
    if nonunique:
        if {'optical_power_W', 'reflectance'} <= set(names):
            recommendation = 'Measure incident power with a calibrated power meter, or independently measure reflectance. I-V at another unknown power cannot separate the product P*(1-R).'
        else:
            recommendation = 'Repeat I-V at a second independently known optical power and ambient temperature; jointly fit shared device parameters. A C-V depth/doping measurement can constrain geometry. Additional data must be checked for rank again.'
    report = {
        'status': status, 'non_unique': nonunique,
        'parameters': {name: {'value': float(value), 'bounds': [float(a), float(b)],
            'local_1sigma': float(std*scale) if rank == len(names) else None}
            for name, value, a, b, std, scale in zip(names, lo+span*best.x, lo, hi, uncertainty, span)},
        'candidate_only': nonunique, 'locked_inputs': base, 'conditions': m['conditions'],
        'objective': 'sum(((signed fitted current - signed measured current)/sigma_A)^2)',
        'chi_squared': chi2, 'degrees_of_freedom': len(observed)-len(names),
        'weighted_jacobian_singular_values': s.tolist(), 'scaled_jacobian_rank': rank,
        'scaled_jacobian_condition': condition, 'near_bound': near_bound,
        'global_uniqueness_proven': False,
        'identifiability_scope': 'Local bound-scaled sensitivity plus reproducible multistart; not a global uniqueness proof. 1-sigma uses supplied absolute measurement uncertainty.',
        'alternatives': [{'values': dict(zip(names, (lo+span*r.x).tolist())), 'chi_squared': float(r.fun@r.fun), 'optimizer_success': bool(r.success)} for r in solutions],
        'failed_physics_evaluations': failures, 'second_measurement': recommendation,
        'physics_rechecked': True, 'solver_fingerprint': fingerprint(),
        'voltage_V': base['voltages_V'], 'measured_current_A': observed.tolist(),
        'fitted_current_A': predicted.tolist(), 'sigma_A': sigma.tolist(),
        'residual_A': (predicted-observed).tolist(), 'weighted_residual': weighted.tolist(),
        'seconds': time.perf_counter()-started, 'physics_evaluations': len(cache)+1,
    }
    out = Path(output)
    label_inputs(report)
    write_json(out/'fit.json', report)
    write_json(out/'fitted_config.json', fitted_config)
    write_json(out/'physics_recheck.json', recheck)
    write_json(out/'measurement.json', m)
    with (out/'residuals.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['voltage_V', 'measured_current_A', 'fitted_current_A', 'sigma_A', 'residual_A', 'weighted_residual'])
        writer.writerows(zip(base['voltages_V'], observed, predicted, sigma, predicted-observed, weighted))
    export_report(report, out)
    return report


def export_report(report, output):
    """Rebuild the self-contained fit plot from numeric results, without a refit."""
    out = Path(output)
    label_inputs(report)
    write_json(out/'fit.json', report)
    observed = np.asarray(report['measured_current_A'])
    predicted = np.asarray(report['fitted_current_A'])
    sigma = np.asarray(report['sigma_A'])
    weighted = np.asarray(report['weighted_residual'])
    voltage = report['voltage_V']
    status = report['status']
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    axes[0].errorbar(voltage, observed*1e6, yerr=sigma*1e6, fmt='o', label='measured +/- 1 sigma')
    axes[0].plot(voltage, predicted*1e6, label='physics recheck')
    axes[0].set_ylabel('Signed current (uA)')
    axes[0].legend()
    axes[1].plot(voltage, weighted, 'o-')
    axes[1].axhline(0, color='gray', linewidth=1)
    axes[1].set(xlabel='Reverse bias (V)', ylabel='Residual / sigma')
    fig.suptitle('I-V calibration: '+status)
    fig.tight_layout(rect=(0, 0, 1, .97))
    import html
    (out/'report.html').write_text('<!doctype html><meta charset="utf-8"><title>I-V calibration</title><style>body{font:16px system-ui;max-width:1000px;margin:40px auto}svg{max-width:100%;height:auto}pre{white-space:pre-wrap}</style><h1>I-V calibration: '+status+'</h1>'+svg_figure(fig)+'<pre>'+html.escape(json.dumps(report, indent=2))+'</pre>', encoding='utf-8')
    return out/'report.html'


def synthetic(output):
    """Noise-free hidden truth with explicit, finite measurement uncertainties."""
    from .config import DEFAULT
    c = deepcopy(DEFAULT)
    c['nodes_per_layer'] = 32
    c['voltages_V'] = [0., 20., 40., 65., 75., 85.]
    c['optical_power_W'] = 1.24e-5
    c['ionization_scale'] = 1.06
    curve = solve_curve(c)
    measured = currents(curve)
    start = deepcopy(c)
    start['optical_power_W'], start['ionization_scale'] = 1e-5, .95
    m = {'config': start, 'conditions': {'ambient_K': 300., 'wavelength_nm': 800.},
        'voltages_V': c['voltages_V'], 'current_A': measured.tolist(),
        'sigma_A': np.maximum(abs(measured)*.005, 1e-10).tolist(),
        'unknowns': [{'name': 'optical_power_W', 'bounds': [6e-6, 1.8e-5], 'initial': 1e-5},
                     {'name': 'ionization_scale', 'bounds': [.8, 1.2], 'initial': .95}],
        'provenance': 'Synthetic noise-free physics; 0.5% assigned absolute 1-sigma uncertainties'}
    write_json(Path(output)/'synthetic_measurement.json', m)
    write_json(Path(output)/'hidden_truth.json', {'optical_power_W': c['optical_power_W'], 'ionization_scale': c['ionization_scale']})
    return m
