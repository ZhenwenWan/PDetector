"""Multi-output kernel regression on whole physics-generated I-V curves.

Only the named features may vary. Every other input is frozen and checked.
The saved artifact contains numeric arrays/JSON, never executable pickle data.
"""
from copy import deepcopy
import json
from pathlib import Path
import time
import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.stats import qmc
from .config import DEFAULT, validate, get_parameter, set_parameter, parameter_bounds
from .physics import solve_curve, currents, fingerprint, ConvergenceError
from .export import write_json

DEFAULT_DOMAIN = {
    'layers.1.thickness_um': [1.18, 1.38],
    'ionization_scale': [.9, 1.1],
}
FLOOR_A = 1e-10
ACCEPTANCE = {'rms_relative': .02, 'maximum_relative': .05, 'current_floor_A': FLOOR_A}


def configured(base, domain, unit):
    c = deepcopy(base)
    for (name, (lo, hi)), u in zip(domain.items(), unit):
        set_parameter(c, name, lo+float(u)*(hi-lo))
    return validate(c)


def curve_errors(reference, predicted):
    errors = abs(np.asarray(predicted)-reference)/np.maximum(abs(np.asarray(reference)), FLOOR_A)
    return {'rms_relative': float(np.sqrt(np.mean(errors**2))), 'maximum_relative': float(errors.max())}


def fit_kernel(x, y):
    return RBFInterpolator(np.asarray(x), np.arcsinh(np.asarray(y)/FLOOR_A), kernel='cubic', degree=1, smoothing=1e-10)


def train(output, base=None, domain=None, grid_size=6, holdout_count=12):
    started = time.perf_counter()
    base = validate(DEFAULT if base is None else base)
    domain = DEFAULT_DOMAIN if domain is None else domain
    if not isinstance(domain, dict) or not 1 <= len(domain) <= 3:
        raise ValueError('Provide one to three surrogate features')
    if not 3 <= grid_size <= 12 or not 4 <= holdout_count <= 100:
        raise ValueError('grid_size must be 3..12; holdout_count must be 4..100')
    for name, bounds in domain.items():
        lo, hi = parameter_bounds(base, name)
        if len(bounds) != 2 or not np.isfinite(bounds).all() or not lo <= bounds[0] < bounds[1] <= hi:
            raise ValueError('Invalid domain for '+name)
    frozen = fingerprint()
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    axes = [np.linspace(0, 1, grid_size)]*len(domain)
    train_x = np.array(np.meshgrid(*axes)).reshape(len(domain), -1).T
    hold_x = qmc.LatinHypercube(len(domain), seed=4719).random(holdout_count)
    y, training, excluded = [], [], []
    for i, u in enumerate(train_x):
        c = configured(base, domain, u)
        curve = solve_curve(c)
        write_json(out/'training'/f'{i:04d}.json', curve)
        try:
            y.append(currents(curve).tolist())
            training.append(u.tolist())
        except ConvergenceError:
            excluded.append({'split': 'training', 'index': i, 'config': c})
        print(f'Surrogate training {i+1}/{len(train_x)}', flush=True)
    if len(training) < max(4, len(domain)+2):
        raise ValueError('Too few fully converged training configurations')
    model = fit_kernel(training, y)
    held, reference_y, physics_times, prediction_times = [], [], [], []
    for i, u in enumerate(hold_x):
        c = configured(base, domain, u)
        start = time.perf_counter()
        reference = solve_curve(c)
        physics_times.append(time.perf_counter()-start)
        write_json(out/'heldout'/f'{i:04d}.json', reference)
        try:
            ref = currents(reference)
        except ConvergenceError:
            excluded.append({'split': 'heldout', 'index': i, 'config': c})
            continue
        prediction = FLOOR_A*np.sinh(model(np.asarray([u]))[0])
        held.append({'configuration_id': i, 'unit_features': u.tolist(), **curve_errors(ref, prediction)})
        reference_y.append(ref.tolist())
        print(f'Surrogate held-out {i+1}/{holdout_count}', flush=True)
    complete = not excluded and len(held) == holdout_count
    rms = max((r['rms_relative'] for r in held), default=float('inf'))
    maximum = max((r['maximum_relative'] for r in held), default=float('inf'))
    artifact = {'format': 1, 'algorithm': 'cubic RBF regression of signed asinh current curves',
        'solver_fingerprint': frozen, 'base_config': base, 'domain': domain,
        'training_features': training, 'training_currents_A': y,
        'acceptance': ACCEPTANCE, 'acceptance_agreed': True,
        'acceptance_basis': 'User selected 2% RMS and 5% maximum held-out error in this development session',
        'validated': bool(complete and rms <= .02 and maximum <= .05),
        'heldout': held, 'excluded': excluded,
        'worst_curve_rms_relative': rms if held else None,
        'maximum_relative': maximum if held else None,
        'near_breakdown': 'Includes 70-85 V high-field endpoints; no breakdown threshold or Geiger solution is certified.'}
    if fingerprint() != frozen:
        raise RuntimeError('Physics sources changed during dataset generation')
    write_json(out/'model.json', artifact)
    # End-to-end benchmark loads/reconstructs the saved model and applies the
    # public guard for every held-out configuration, identical voltage workload.
    if artifact['validated']:
        for u in hold_x:
            start = time.perf_counter()
            prediction = predict(configured(base, domain, u), out/'model.json')
            prediction_times.append(time.perf_counter()-start)
            if prediction['engine'] != 'surrogate':
                raise RuntimeError('Benchmark unexpectedly fell back to physics')
    else:
        # Experimental raw latency is kept separate from substitution speedup.
        for u in hold_x:
            start = time.perf_counter()
            FLOOR_A*np.sinh(fit_kernel(training, y)([u])[0])
            prediction_times.append(time.perf_counter()-start)
    timing = {'workload': f'{holdout_count} entire configurations x {len(base["voltages_V"])} voltage points',
        'physics_seconds': float(sum(physics_times)), 'prediction_seconds': float(sum(prediction_times)),
        'end_to_end_speedup': float(sum(physics_times)/sum(prediction_times)) if artifact['validated'] else None,
        'experimental_kernel_speedup': float(sum(physics_times)/sum(prediction_times)),
        'includes_model_load_and_guard': artifact['validated'], 'includes_csv_html_export': False}
    report = {k: v for k, v in artifact.items() if not k.startswith('training_')}
    report.update(timing=timing, training_configurations=len(training), heldout_configurations=len(held),
        total_generation_seconds=time.perf_counter()-started,
        split='Entire device configurations held out; all voltages of a configuration remain in one split')
    write_json(out/'validation.json', report)
    export_validation(out)
    return report


def guard(c, artifact):
    if artifact.get('format') != 1 or not artifact.get('validated') or not artifact.get('acceptance_agreed'):
        return 'Model has not passed the agreed held-out error limits'
    if artifact.get('solver_fingerprint') != fingerprint():
        return 'Physics source fingerprint changed; retrain the surrogate'
    base = deepcopy(artifact['base_config'])
    candidate = deepcopy(c)
    v = np.asarray(c['voltages_V'])
    grid = np.asarray(base['voltages_V'])
    # Only the tested voltage grid is certified; interpolation is intentionally
    # not substituted at untested voltages between rapidly rising endpoints.
    if any(not np.any(np.isclose(voltage, grid, rtol=0, atol=1e-10)) for voltage in v):
        return 'Voltage grid is outside the tested workload'
    candidate['voltages_V'] = base['voltages_V']
    for name, (lo, hi) in artifact['domain'].items():
        value = get_parameter(candidate, name)
        if not lo <= value <= hi:
            return name+' is outside the tested domain'
        set_parameter(candidate, name, get_parameter(base, name))
    if candidate != base:
        return 'A fixed material, geometry or operating input differs from training'
    return None


def predict(raw, model_path):
    c = validate(raw)
    try:
        artifact = json.loads(Path(model_path).read_text(encoding='utf-8'))
        reason = guard(c, artifact)
    except (OSError, ValueError, KeyError, TypeError) as error:
        reason = 'Model unavailable: '+str(error)
    if reason:
        curve = solve_curve(c)
        curve['fallback_reason'] = reason
        return curve
    try:
        u = [(get_parameter(c, name)-lo)/(hi-lo) for name, (lo, hi) in artifact['domain'].items()]
        y = FLOOR_A*np.sinh(fit_kernel(artifact['training_features'], artifact['training_currents_A'])([u])[0])
        if not np.isfinite(y).all():
            raise ValueError('Nonfinite surrogate output')
        grid = np.asarray(artifact['base_config']['voltages_V'])
        y = np.array([y[np.argmin(abs(grid-v))] for v in c['voltages_V']])
    except (ValueError, KeyError, TypeError, np.linalg.LinAlgError) as error:
        curve = solve_curve(c)
        curve['fallback_reason'] = 'Model reconstruction failed: '+str(error)
        return curve
    return {'config': c, 'engine': 'surrogate', 'solver_fingerprint': artifact['solver_fingerprint'],
        'points': [{'voltage_V': v, 'current_A': float(i), 'status': 'predicted'} for v, i in zip(c['voltages_V'], y)],
        'profiles': [], 'validation': {'worst_curve_rms_relative': artifact['worst_curve_rms_relative'],
                                     'maximum_relative': artifact['maximum_relative']}}


def export_validation(output):
    """Overlay held-out references and predictions and show per-voltage errors."""
    from .export import svg_figure
    import html
    import matplotlib.pyplot as plt
    out = Path(output)
    artifact = json.loads((out/'model.json').read_text())
    report = json.loads((out/'validation.json').read_text())
    model = fit_kernel(artifact['training_features'], artifact['training_currents_A'])
    v = artifact['base_config']['voltages_V']
    fig, axes = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    for i, row in enumerate(artifact['heldout']):
        curve = json.loads((out/'heldout'/f'{row["configuration_id"]:04d}.json').read_text())
        reference = currents(curve)
        predicted = FLOOR_A*np.sinh(model([row['unit_features']])[0])
        axes[0].plot(v, abs(reference)*1e6, '-', color='#007c83', alpha=.45, label='physics reference' if i == 0 else None)
        axes[0].plot(v, abs(predicted)*1e6, 'x', color='#e8a34c', alpha=.65, label='held-out prediction' if i == 0 else None)
        axes[1].plot(v, 100*abs(predicted-reference)/np.maximum(abs(reference), FLOOR_A), alpha=.55)
    axes[0].legend()
    axes[0].set_ylabel('|Terminal current| (uA)')
    axes[1].axhline(5., color='crimson', linestyle='--', label='5% maximum limit')
    axes[1].set(xlabel='Reverse bias (V)', ylabel='Absolute relative error (%)')
    axes[1].legend()
    fig.suptitle('Entire held-out device configurations')
    fig.tight_layout()
    page = '<!doctype html><meta charset="utf-8"><title>Surrogate validation</title><style>body{font:16px system-ui;max-width:1000px;margin:40px auto;padding:0 20px}svg{max-width:100%;height:auto}pre{white-space:pre-wrap}</style><h1>Surrogate validation</h1>'
    page += '<p>Both agreed limits must pass for every held-out curve: 2% RMS and 5% maximum point error. Uncertified inputs use physics.</p>'+svg_figure(fig)+'<pre>'+html.escape(json.dumps(report, indent=2))+'</pre>'
    (out/'report.html').write_text(page, encoding='utf-8')
    return out/'report.html'
