"""Reproducible configurations; all dimensional input values use SI."""
from dataclasses import asdict
import numpy as np
from .solver import Material, Contact, ThermalBoundary, Device


def build(config):
    allowed = {'nodes', 'length_m', 'mesh_m', 'donors_m3', 'acceptors_m3', 'junction', 'voltage_V',
               'material', 'thermal_left', 'thermal_right', 'generation_m3_s', 'external_heat_W_m3', 'isothermal'}
    unknown = set(config)-allowed
    if unknown:
        raise ValueError('Unknown configuration keys: '+', '.join(sorted(unknown)))
    m = Material(**config.get('material', {}))
    x = np.asarray(config['mesh_m']) if 'mesh_m' in config else np.linspace(0, config.get('length_m', 1e-5), config.get('nodes', 161))
    nd, na = config.get('donors_m3', 1e21), config.get('acceptors_m3', 0.)
    if 'junction' in config:
        j = config['junction']
        nd = j['doping_m3']*(1-np.tanh((x-j.get('center_m', (x[0]+x[-1])/2))/j['width_m']))/2
        na = j['doping_m3']-nd
    nd, na = np.broadcast_to(nd, x.shape), np.broadcast_to(na, x.shape)
    tl, tr = ThermalBoundary(**config.get('thermal_left', {})), ThermalBoundary(**config.get('thermal_right', {}))
    # Electrical reservoirs are defined at stated contact reference temperatures.
    return Device(x, nd, na, Contact.ohmic(nd[0]-na[0], m, temperature=tl.temperature),
                  Contact.ohmic(nd[-1]-na[-1], m, voltage=config.get('voltage_V', 0.), temperature=tr.temperature),
                  material=m, thermal_left=tl, thermal_right=tr,
                  generation=config.get('generation_m3_s', 0.), external_heat=config.get('external_heat_W_m3', 0.),
                  isothermal=config.get('isothermal', False))


def sweep(config, voltages, tolerance=1e-11):
    """Voltage continuation; failures are explicit, never filled by interpolation."""
    results = []
    previous = None
    for v in voltages:
        c = dict(config, voltage_V=float(v))
        d = build(c)
        if previous is not None:
            initial = previous['fields'].copy()
            # Smoothly update the electrostatic guess; Newton enforces reservoirs.
            initial[:, 0] += (float(v)-last_voltage)*(d.x-d.x[0])/(d.x[-1]-d.x[0])
        else:
            initial = None
        r = d.solve(initial=initial, tolerance=tolerance)
        results.append((d, r, c))
        previous, last_voltage = r, float(v)
    return results
