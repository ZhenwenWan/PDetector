"""Strict five-layer Reference/APD1DSolver input contract."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import numpy as np
from reference.model import ReferenceConfig

DEFAULT = asdict(ReferenceConfig())
DEFAULT.pop('reverse_bias_V')
DEFAULT['voltages_V'] = [0., 20., 40., 60., 70., 75., 80., 85.]
DEFAULT['material'] = {}
DOMAIN = {'n_layer_um': [1.1, 1.3], 'ionization_scale': [.9, 1.1]}
LAYERS = [
    ('p-contact', 'p_contact_um', 'p_contact_cm3', 'acceptors'),
    ('p-doping', 'p_layer_um', 'p_layer_cm3', 'acceptors'),
    ('graded transition', 'transition_um', None, 'p to n'),
    ('n-multiplication', 'n_layer_um', 'n_layer_cm3', 'donors'),
    ('n-substrate', 'substrate_um', 'substrate_cm3', 'donors')]
RANGES = {
    'p_contact_um': [.1, 1.], 'p_layer_um': [.2, 2.], 'transition_um': [.04, .3],
    'n_layer_um': [.5, 3.], 'substrate_um': [10., 150.],
    'p_contact_cm3': [1e16, 1e18], 'p_layer_cm3': [1e14, 1e17],
    'n_layer_cm3': [1e13, 1e17], 'substrate_cm3': [1e16, 1e18],
    'interface_smoothing_um': [.002, .05], 'diameter_um': [5., 100.],
    'wavelength_nm': [400., 850.], 'absorption_m_inv': [1e4, 1e7],
    'reflectance': [0., .95], 'optical_power_W': [0., 5e-5], 'ambient_K': [298., 448.],
    'ionization_scale': [0., 2.], 'heat_transfer_W_m2K': [1e3, 1e7],
    'electron_vsat_m_s': [1e4, 2e5], 'hole_vsat_m_s': [1e4, 2e5], 'mesh_factor': [1, 4]}
CONTINUOUS = set(RANGES)-{'mesh_factor', 'interface_smoothing_um'}


def validate(raw):
    if not isinstance(raw, dict) or set(raw)-set(DEFAULT):
        raise ValueError('Use the PDetector five-layer configuration keys')
    c = deepcopy(DEFAULT); c.update(deepcopy(raw))
    if c['material'] != {}:
        raise ValueError('This prototype supports the fixed all-InP material model only')
    for key, (lo, hi) in RANGES.items():
        v = c[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v) or not lo <= v <= hi:
            raise ValueError(f'{key}: expected a finite value in [{lo}, {hi}]')
    if type(c['mesh_factor']) is not int:
        raise ValueError('mesh_factor must be an integer')
    for key in ('avalanche', 'saturation', 'isothermal'):
        if type(c[key]) is not bool:
            raise ValueError(key+' must be boolean')
    if min(c[k] for _,k,_,_ in LAYERS) < 2*c['interface_smoothing_um']:
        raise ValueError('Layers must be at least twice the smoothing length')
    v = np.asarray(c['voltages_V'], dtype=float)
    if v.ndim != 1 or not 1 <= len(v) <= 101 or not np.isfinite(v).all() or np.any(np.diff(v) <= 0) or np.any((v<0)|(v>100)):
        raise ValueError('voltages_V: 1..101 strictly increasing values in [0,100] V')
    c['voltages_V'] = v.tolist()
    reference(c, 0.)
    return c


def reference(c, voltage):
    return ReferenceConfig(**{k:v for k,v in c.items() if k != 'voltages_V'}, reverse_bias_V=float(voltage))


def validate_domain(base, domain):
    if not isinstance(domain, dict) or not 1 <= len(domain) <= 4:
        raise ValueError('Choose 1..4 continuous design/operating parameters')
    for name, bounds in domain.items():
        if name not in CONTINUOUS or not isinstance(bounds, list) or len(bounds)!=2 or not np.isfinite(bounds).all():
            raise ValueError('Unsupported domain parameter or bounds: '+str(name))
        lo,hi = RANGES[name]
        if not lo <= bounds[0] < bounds[1] <= hi:
            raise ValueError('Bounds outside supported physical interval: '+name)
        for value in bounds:
            validate(dict(base, **{name:value}))
    return deepcopy(domain)


def case_at(base, domain, unit):
    return validate(dict(base, **{k:float(a+u*(b-a)) for (k,(a,b)),u in zip(domain.items(),unit)}))


def load(path):
    return validate(json.loads(Path(path).read_text(encoding='utf-8')))
