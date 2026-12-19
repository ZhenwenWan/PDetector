"""Public input contract. Lengths in um, concentrations in cm^-3, otherwise SI."""
from copy import deepcopy
import json
from pathlib import Path
import numpy as np

DEFAULT = {
    'layers': [
        {'name': 'anode', 'material': 'InP', 'thickness_um': .8, 'doping_cm3': -1e16},
        {'name': 'multiplication', 'material': 'InP', 'thickness_um': 1.28, 'doping_cm3': 1e15},
        {'name': 'substrate', 'material': 'InP', 'thickness_um': 10., 'doping_cm3': 1e17}],
    'voltages_V': [0., 10., 20., 40., 60., 70., 75., 80., 85.],
    'ambient_K': 300., 'optical_power_W': 1e-5, 'wavelength_nm': 800.,
    'diameter_um': 30., 'reflectance': .3, 'absorption_m_inv': 1e6,
    'ionization_scale': 1., 'avalanche': True, 'isothermal': False,
    'nodes_per_layer': 64, 'smoothing_um': .015,
}
RANGES = {
    'ambient_K': (298., 448.), 'optical_power_W': (0., 5e-5),
    'wavelength_nm': (400., 850.), 'diameter_um': (5., 100.),
    'reflectance': (0., .95), 'absorption_m_inv': (1e4, 1e7),
    'ionization_scale': (0., 2.), 'smoothing_um': (.001, .1),
    'nodes_per_layer': (24, 256),
}


def validate(raw):
    if not isinstance(raw, dict):
        raise ValueError('Configuration must be a JSON object')
    if set(raw) - set(DEFAULT):
        raise ValueError('Unknown configuration keys: '+', '.join(sorted(set(raw)-set(DEFAULT))))
    c = deepcopy(DEFAULT)
    c.update(deepcopy(raw))
    for key, (lo, hi) in RANGES.items():
        value = c[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value) or not lo <= value <= hi:
            raise ValueError(f'{key} must be finite and in [{lo}, {hi}]')
    if type(c['nodes_per_layer']) is not int:
        raise ValueError('nodes_per_layer must be an integer')
    for key in ('avalanche', 'isothermal'):
        if type(c[key]) is not bool:
            raise ValueError(key+' must be true or false')
    layers = c['layers']
    if not isinstance(layers, list) or not 3 <= len(layers) <= 8:
        raise ValueError('Provide 3 to 8 ordered layers, from anode to cathode')
    for layer in layers:
        if not isinstance(layer, dict) or set(layer) != {'name', 'material', 'thickness_um', 'doping_cm3'}:
            raise ValueError('Each layer needs name, material, thickness_um and doping_cm3')
        if not isinstance(layer['name'], str) or not layer['name'].strip():
            raise ValueError('Layer names must be nonempty strings')
        if layer['material'] != 'InP':
            raise ValueError('Only InP is supported; heterojunction band offsets are not implemented')
        for key, lo, hi in [('thickness_um', .05, 150.), ('doping_cm3', -1e18, 1e18)]:
            v = layer[key]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v) or not lo <= v <= hi:
                raise ValueError(f'Layer {key} must be in [{lo}, {hi}]')
        if layer['thickness_um'] < 4*c['smoothing_um']:
            raise ValueError('Each layer must be at least four smoothing lengths thick')
    if layers[0]['doping_cm3'] >= 0 or layers[-1]['doping_cm3'] <= 0:
        raise ValueError('Reverse-bias convention requires p anode first and n cathode last')
    v = np.asarray(c['voltages_V'], dtype=float)
    if v.ndim != 1 or not 1 <= len(v) <= 301 or not np.isfinite(v).all() or np.any(v < 0) or np.any(v > 100) or np.any(np.diff(v) <= 0):
        raise ValueError('voltages_V must be 1..301 strictly increasing values in [0, 100] V')
    c['voltages_V'] = v.tolist()
    return c


def load(path):
    return validate(json.loads(Path(path).read_text(encoding='utf-8')))


def get_parameter(c, name):
    if name.startswith('layers.'):
        _, index, key = name.split('.')
        if key not in ('thickness_um', 'doping_cm3'):
            raise ValueError('Unsupported layer parameter')
        return c['layers'][int(index)][key]
    if name not in RANGES or name in ('nodes_per_layer', 'smoothing_um'):
        raise ValueError('Unsupported fit/training parameter: '+name)
    return c[name]


def set_parameter(c, name, value):
    get_parameter(c, name)
    if name.startswith('layers.'):
        _, i, key = name.split('.')
        c['layers'][int(i)][key] = float(value)
    else:
        c[name] = float(value)


def parameter_bounds(c, name):
    get_parameter(c, name)
    if name.startswith('layers.'):
        if name.endswith('thickness_um'):
            return max(.05, 4*c['smoothing_um']), 150.
        return -1e18, 1e18
    return RANGES[name]
