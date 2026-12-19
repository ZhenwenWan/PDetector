"""Layer adapter; fluxes, sources, Newton solve and diagnostics remain upstream."""
from dataclasses import replace
from pathlib import Path
import hashlib
import numpy as np
from apd1dsolver.solver import Device, Material, Contact, ThermalBoundary, Q, ConvergenceError
from reference.model import APDDevice, ReferenceConfig, HC
from .config import validate


def fingerprint():
    root = Path(__file__).resolve().parents[1]
    files = ['fvm_carriers_1d/solver.py', 'apd1dsolver/solver.py', 'reference/model.py',
             'simulator/config.py', 'simulator/physics.py']
    return hashlib.sha256(b''.join((root/f).read_bytes() for f in files)).hexdigest()


class LayeredDevice(APDDevice):
    def __init__(self, raw, voltage):
        c = self.input_config = validate(raw)
        self.config = ReferenceConfig(reverse_bias_V=float(voltage), ambient_K=c['ambient_K'],
            optical_power_W=c['optical_power_W'], wavelength_nm=c['wavelength_nm'],
            diameter_um=c['diameter_um'], reflectance=c['reflectance'],
            absorption_m_inv=c['absorption_m_inv'], avalanche=c['avalanche'],
            ionization_scale=c['ionization_scale'], isothermal=c['isothermal'])
        m = Material(name='InP / frozen Reference physics', kappa_exponent=1., temperature_min=298., temperature_max=448.)
        if HC/(c['wavelength_nm']*1e-9) <= Q*m.eg(298.) and c['optical_power_W'] > 0:
            raise ValueError('Above-bandgap illumination is required')
        ends = np.cumsum([l['thickness_um'] for l in c['layers']])
        pieces = [np.array([0.])]
        start = 0.
        for end in ends:
            # Cluster near both interfaces, including on a thick substrate.
            s = np.linspace(-1, 1, c['nodes_per_layer']+1)
            z = .5*(1+np.tanh(3*s)/np.tanh(3))
            pieces.append(start+(end-start)*z[1:])
            start = end
        x = np.concatenate(pieces)*1e-6
        net = np.full_like(x, c['layers'][0]['doping_cm3'])
        for i, end in enumerate(ends[:-1]):
            step = .5*(1+np.tanh((x*1e6-end)/c['smoothing_um']))
            net += (c['layers'][i+1]['doping_cm3']-c['layers'][i]['doping_cm3'])*step
        nd, na = np.maximum(net, 0.)*1e6, np.maximum(-net, 0.)*1e6
        self.anode_voltage_V, self.cathode_voltage_V = 0., float(voltage)
        left = Contact.ohmic(net[0]*1e6, m, voltage=0., temperature=c['ambient_K'])
        right = Contact.ohmic(net[-1]*1e6, m, voltage=voltage, temperature=c['ambient_K'])
        boundaries = np.r_[x[0], (x[:-1]+x[1:])/2, x[-1]]
        photon_flux = c['optical_power_W']*(1-c['reflectance'])/(self.config.area*HC/(c['wavelength_nm']*1e-9))
        g = photon_flux*(np.exp(-c['absorption_m_inv']*boundaries[:-1])-np.exp(-c['absorption_m_inv']*boundaries[1:]))/np.diff(boundaries)
        Device.__init__(self, x, nd, na, left, right, material=m, generation=g,
            thermal_left=ThermalBoundary('insulated', c['ambient_K']),
            thermal_right=ThermalBoundary('fixed', c['ambient_K']), isothermal=c['isothermal'])

    def initial(self):
        if self.config.reverse_bias_V != 0:
            raise ValueError('Initialize at zero bias')
        from fvm_carriers_1d.solver import Model, Boundary
        c = self.input_config
        old = Model(self.x*100, self.nd/1e6, self.na/1e6,
            Boundary('dirichlet', self.left.potential, self.left.electron/1e6, self.left.hole/1e6),
            Boundary('dirichlet', self.right.potential, self.right.electron/1e6, self.right.hole/1e6),
            temperature_K=c['ambient_K'], intrinsic_cm3=float(self.material.ni(c['ambient_K']))/1e6,
            epsilon_relative=self.material.epsilon_r)
        f = old.fields(old.initial())
        flux = c['optical_power_W']*(1-c['reflectance'])/(self.config.area*HC/(c['wavelength_nm']*1e-9))
        shape = (1-np.exp(-self.x/4e-8))*(1-np.exp(-(self.x[-1]-self.x)/4e-8))
        active = sum(l['thickness_um'] for l in c['layers'][:-1])*1e-6
        f[:, 1:] += flux/5e4*shape[:, None]*np.exp(-np.maximum(self.x-active, 0.)[:, None]/2e-6)/1e6
        return self.unknowns(np.column_stack((f[:, 0], f[:, 1:]*1e6, np.full(self.N, c['ambient_K']))))


def solve_curve(raw, max_step_V=5.):
    c = validate(raw)
    points, profiles, trace = [], [], []
    previous, last = None, 0.

    def advance(target, depth=0):
        nonlocal previous, last
        d = LayeredDevice(c, target)
        initial = None
        if previous is not None:
            initial = previous['fields'].copy()
            phi = initial[:, 0]
            ramp = np.clip((phi-phi[0])/(phi[-1]-phi[0]), 0., 1.)
            initial[:, 0] += (target-last)*ramp
        try:
            r = d.solve(initial=initial, tolerance=1e-10, max_iterations=120)
        except ConvergenceError as error:
            trace.append({'voltage_V': float(target), 'status': 'failed_attempt', 'reason': str(error)})
            if previous is None or depth >= 7 or target-last < .01:
                raise
            advance((target+last)/2, depth+1)
            return advance(target, depth+1)
        previous, last = r, float(target)
        trace.append({'voltage_V': last, 'status': 'converged'})
        return d, r

    for voltage in c['voltages_V']:
        try:
            if previous is None:
                advance(0.)
            while voltage-last > max_step_V+1e-12:
                advance(last+max_step_V)
            d, r = advance(voltage) if abs(last-voltage) > 1e-12 else (LayeredDevice(c, voltage), previous)
            report = r['report']
            if not np.isfinite(report['current_A']):
                raise ConvergenceError('Nonfinite terminal current')
            points.append({'voltage_V': voltage, 'current_A': report['current_A'], 'status': 'converged',
                'maximum_residual': report['maximum_residual'], 'peak_temperature_K': float(r['fields'][:, 3].max())})
            f = r['fields']
            profiles.append({'voltage_V': voltage, 'x_m': d.x.tolist(), 'potential_V': f[:, 0].tolist(),
                'electron_m3': f[:, 1].tolist(), 'hole_m3': f[:, 2].tolist(), 'temperature_K': f[:, 3].tolist(),
                'field_x_m': ((d.x[1:]+d.x[:-1])/2).tolist(), 'electric_field_V_m': (-np.diff(f[:, 0])/d.dx).tolist()})
        except ConvergenceError as error:
            points.append({'voltage_V': voltage, 'current_A': None, 'status': 'nonconverged', 'reason': str(error)})
            profiles.append(None)
    return {'config': c, 'solver_fingerprint': fingerprint(), 'engine': 'physics',
            'points': points, 'profiles': profiles, 'continuation': trace}


def currents(curve):
    if any(p['status'] != 'converged' for p in curve['points']):
        raise ConvergenceError('Curve contains nonconverged points')
    return np.array([p['current_A'] for p in curve['points']])
