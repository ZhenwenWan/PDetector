"""Nested-grid self-refinement for the documented three-layer device."""
from copy import deepcopy
from pathlib import Path
import numpy as np
from .config import DEFAULT
from .physics import solve_curve, currents, fingerprint, LayeredDevice
from .export import write_json


def summarize(runs, output):
    fine = runs[-1]
    fine_i = currents(fine)
    rows = []
    for curve in runs:
        factor = fine['config']['nodes_per_layer']//curve['config']['nodes_per_layer']
        current_error = float(np.max(abs(currents(curve)/fine_i-1)))
        field_error, density_error, temperature_error, spread = [], [], [], []
        for p, q in zip(curve['profiles'], fine['profiles']):
            np.testing.assert_allclose(p['x_m'], np.asarray(q['x_m'])[::factor], rtol=1e-12, atol=1e-18)
            peak = np.max(abs(np.asarray(p['electric_field_V_m'])))
            reference = np.max(abs(np.asarray(q['electric_field_V_m'])))
            field_error.append(abs(peak/reference-1))
            for name in ('electron_m3', 'hole_m3'):
                density_error.append(np.sqrt(np.mean(np.log10(np.asarray(p[name])/np.asarray(q[name])[::factor])**2)))
            temperature_error.append(abs(max(p['temperature_K'])-max(q['temperature_K'])))
            d = LayeredDevice(curve['config'], p['voltage_V'])
            y = d.unknowns(np.column_stack([p[k] for k in ('potential_V', 'electron_m3', 'hole_m3', 'temperature_K')]))
            edge, heat = d.fluxes_and_heat(y)
            spread.append(d.diagnostics(y, edge, heat)['current_relative_spread'])
        rows.append({'nodes_per_layer': curve['config']['nodes_per_layer'],
            'maximum_current_relative_error_to_finest': current_error,
            'maximum_peak_field_relative_error_to_finest': float(max(field_error)),
            'maximum_carrier_log10_rms_to_finest': float(max(density_error)),
            'maximum_peak_temperature_difference_K': float(max(temperature_error)),
            'maximum_current_relative_spread': float(max(spread))})
    default = next(r for r in rows if r['nodes_per_layer'] == DEFAULT['nodes_per_layer'])
    limits = {'maximum_current_relative_error_to_finest': .01,
        'maximum_peak_field_relative_error_to_finest': .01,
        'maximum_carrier_log10_rms_to_finest': .02,
        'maximum_peak_temperature_difference_K': .01,
        'maximum_current_relative_spread': 1e-4}
    checks = [{'name': k, 'value': default[k], 'limit': limit, 'passed': bool(default[k] <= limit)} for k, limit in limits.items()]
    report = {'passed': all(c['passed'] for c in checks),
        'iv_field_heat_passed': all(c['passed'] for c in checks if c['name'] != 'maximum_carrier_log10_rms_to_finest'),
        'carrier_profile_passed': default['maximum_carrier_log10_rms_to_finest'] <= limits['maximum_carrier_log10_rms_to_finest'],
        'profile_recommendation': 'Use at least 128 nodes per layer for carrier profiles when requiring 0.02-decade RMS refinement; a mesh change deliberately falls back to physics.',
        'checks': checks, 'rows': rows,
        'voltages_V': fine['config']['voltages_V'], 'solver_fingerprint': fingerprint(),
        'scope': 'Self-refinement at 0,40,85 V for the default three-layer configuration only; not full-domain or experimental validation.'}
    write_json(Path(output)/'refinement.json', report)
    return report


def run(output):
    runs = []
    for nodes in [32, 64, 128, 256]:
        c = dict(deepcopy(DEFAULT), nodes_per_layer=nodes, voltages_V=[0., 40., 85.])
        curve = solve_curve(c)
        write_json(Path(output)/f'nodes_{nodes}.json', curve)
        runs.append(curve)
    return summarize(runs, output)
