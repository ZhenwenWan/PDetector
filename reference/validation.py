"""Multiple independent verification and operating-option checks for Reference."""
from dataclasses import replace, asdict
from pathlib import Path
import csv
import json
import time
import numpy as np
from scipy.integrate import cumulative_trapezoid, solve_bvp
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares
from .model import ReferenceConfig, APDDevice, solve_path, export_case, doping, ionization_coefficients, Q, EPS0


def depleted_reference(config):
    """Independent continuous depletion approximation with two free edges.

    Numerically integrate the prescribed doping on a much finer, separate grid;
    solve charge neutrality and voltage drop without carrier/SG/heat equations.
    """
    d = APDDevice(config)
    stop = config.layer_ends_um[3]+.8
    x = np.linspace(0, stop*1e-6, 30001)
    nd, na = doping(x, config)
    integral = cumulative_trapezoid(nd-na, x, initial=0.)
    moment = cumulative_trapezoid(x*(nd-na), x, initial=0.)
    charge = PchipInterpolator(x, integral)
    first = PchipInterpolator(x, moment)
    junction = (config.layer_ends_um[1]+config.transition_um*.8)*1e-6
    eps = d.material.epsilon_r*EPS0
    drop = d.right.potential-d.left.potential

    def fun(ab):
        a, b = ab*1e-6
        q = float(charge(b)-charge(a))
        # Integral E = q/eps * [b*(C(b)-C(a)) - (M(b)-M(a))].
        potential = -Q/eps*(b*q-float(first(b)-first(a)))
        return [q/1e16, (potential-drop)/max(drop, 1.)]

    fit = least_squares(fun, [max(.02, config.p_contact_um*.5), config.layer_ends_um[3]+.1],
        bounds=([0., junction*1e6+1e-4], [junction*1e6-1e-4, stop]), xtol=1e-13, ftol=1e-13, gtol=1e-13)
    a, b = fit.x*1e-6
    field = np.zeros_like(x)
    inside = (x >= a) & (x <= b)
    field[inside] = Q/eps*(charge(x[inside])-charge(a))
    return dict(x=x, field=field, edges_m=[float(a), float(b)], peak_field_V_m=float(np.max(abs(field))),
                residual=float(np.max(np.abs(fun(fit.x)))), converged=bool(fit.success))


def analytic_uniform_avalanche(alpha, beta, length, generation):
    d = alpha-beta
    a = np.expm1(d*length)/d if abs(d*length) > 1e-10 else length*(1+d*length/2)
    return generation*a/(1-beta*a)


def uniform_avalanche_bvp(alpha, beta, length, generation):
    """Independent drift-only two-flux BVP with distributed seed generation.

    This verifies the local avalanche feedback/sign convention in an exact
    limiting model; it does not pretend to validate the complete DD device.
    """
    def rhs(s, y):
        rate = generation+alpha*y[0]+beta*y[1]
        return length*np.vstack((rate, -rate))

    def bc(a, b):
        return np.array([a[0], b[1]])

    s = np.linspace(0, 1, 21)
    sol = solve_bvp(rhs, bc, s, np.vstack((generation*length*s, generation*length*(1-s))), tol=1e-9)
    return float(sol.y[:, 0].sum()), sol


def run(output='reference/results', quick=False):
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    checks, options, traces = [], {}, {}

    def gate(name, value, limit, unit='', interpretation=''):
        row = dict(name=name, value=float(value), limit=float(limit), unit=unit,
                   passed=bool(np.isfinite(value) and value <= limit), interpretation=interpretation)
        checks.append(row)
        return row

    def log(text):
        print(text, flush=True)

    config = ReferenceConfig()
    (out/'reference_config.json').write_text(json.dumps(asdict(config), indent=2)+'\n')
    (out/'layers.json').write_text(json.dumps(config.layers, indent=2)+'\n')

    # Exact tabulated coefficient and zero-field limits in SI.
    an, ap = ionization_coefficients(np.array([0., 4e7]), np.array([298., 298.]))
    gate('Ionization SI table mismatch', max(abs(an[1]/(9.2e8*np.exp(-3.44e8/4e7))-1),
        abs(ap[1]/(4.3e8*np.exp(-2.72e8/4e7))-1)), 1e-12)
    gate('Zero-field avalanche coefficient', max(an[0], ap[0]), 0., 'm^-1')
    uniform = []
    for alpha, beta in [(0., 0.), (2e5, 5e5), (5e5, 5e5), (1e5, 8e5)]:
        analytic = analytic_uniform_avalanche(alpha, beta, 1e-6, 1.)
        actual, sol = uniform_avalanche_bvp(alpha, beta, 1e-6, 1.)
        error = abs(actual/analytic-1)
        uniform.append(dict(alpha_m_inv=alpha, beta_m_inv=beta, gain=analytic/1e-6,
                            relative_error=error, converged=sol.success))
    gate('Uniform-field independent avalanche BVP', max(r['relative_error'] for r in uniform), 1e-7)
    options['uniform_avalanche'] = uniform

    log('Reference: solving dark and illuminated voltage sweeps')
    biases = np.r_[np.arange(0., config.reverse_bias_V, 2.), config.reverse_bias_V]
    dark = solve_path(replace(config, optical_power_W=0.), voltages=biases, output=out/'dark')
    lit = solve_path(config, voltages=biases, output=out/'illuminated')
    noav = solve_path(replace(config, avalanche=False), voltages=biases, output=out/'avalanche_off')
    for name, runs in [('dark', dark), ('illuminated', lit), ('avalanche_off', noav)]:
        options[name] = [dict(**r['report']) for d, r in runs]
    d, nominal = lit[-1]
    export_case(nominal, d.config, out/'nominal')
    darkfinal = dark[-1][1]
    offinal = noav[-1][1]
    gain = (nominal['report']['current_A']-darkfinal['report']['current_A'])/(
        offinal['report']['current_A']-darkfinal['report']['current_A'])
    options['nominal_multiplication'] = float(gain)
    gate('Illuminated current relative spread', max(r['report']['current_relative_spread'] for d, r in lit), 1e-4)
    gate('Illuminated species balance', max(abs(np.array(nominal['report']['carrier_balance_A_m2'])))*config.area, 1e-10, 'A')
    gate('Illuminated lattice balance', nominal['report']['lattice_balance_relative'], 2e-6)
    gate('Nominal residual', nominal['report']['maximum_residual'], 1e-11)
    gate('Positive n and p', float(not nominal['report']['positive_carriers']), 0.)
    gate('Avalanche multiplication below unity', max(0., 1.-gain), 0.)
    gate('Avalanche gain less than 1.05', max(0., 1.05-gain), 0.)
    eq = dark[0][1]
    gate('Equilibrium absolute terminal face current', np.max(abs(eq['fluxes'][:, 1]+eq['fluxes'][:, 2]))*config.area, 1e-11, 'A',
         'Use an absolute floor near equilibrium; sub-floor dark-current digits are unresolved')
    gate('Equilibrium lattice deviation', np.max(abs(eq['fields'][:, 3]-config.ambient_K)), 1e-7, 'K')

    # Absorption quadrature and rate/heat signs independently audit all half CVs.
    photon = config.optical_power_W*(1-config.reflectance)/(config.area*(6.62607015e-34*299792458/(config.wavelength_nm*1e-9)))
    expected_absorbed = photon*(1-np.exp(-config.absorption_m_inv*d.x[-1]))
    gate('Beer-Lambert photon budget', abs(np.dot(d.volume, d.generation)/expected_absorbed-1), 1e-12)
    y = nominal['unknowns']
    flux, heat = d.fluxes_and_heat(y)
    f = nominal['fields']
    an, ap = ionization_coefficients(-np.diff(f[:, 0])/d.dx, (f[:-1, 3]+f[1:, 3])/2)
    independently_integrated = np.sum(d.dx*(an*abs(flux[:, 1])+ap*abs(flux[:, 2]))/Q)
    gate('Avalanche conservative projection', abs(np.dot(d.volume, heat['avalanche'])/independently_integrated-1), 1e-12)
    gate('Avalanche energy has wrong sign', max(0., float(heat['avalanche_heat'].max())), 0., 'W/m3')

    dep = depleted_reference(config)
    np.savez_compressed(out/'depletion_reference.npz', x=dep.pop('x'), field=dep.pop('field'))
    options['depletion'] = dep
    gate('Independent depletion solve residual', dep['residual'], 1e-5)
    gate('Depletion peak-field disagreement', abs(nominal['report']['peak_field_V_m']/dep['peak_field_V_m']-1), .08,
         interpretation='Approximate physical cross-check; neglects mobile carriers and optical space charge')

    log('Reference: checking mesh, temperature, thermal boundary and ionization options')
    refinement = []
    for factor in ([1, 2] if quick else [1, 2, 4]):
        if factor == 1:
            rr, dd = nominal, d
        else:
            cc = replace(config, mesh_factor=factor)
            dd = APDDevice(cc)
            initial = np.column_stack((np.interp(dd.x, d.x, f[:, 0]),
                np.exp(np.interp(dd.x, d.x, np.log(f[:, 1]))), np.exp(np.interp(dd.x, d.x, np.log(f[:, 2]))),
                np.interp(dd.x, d.x, f[:, 3])))
            rr = dd.solve(initial, tolerance=1e-11)
            export_case(rr, cc, out/f'mesh_{factor}')
        refinement.append(dict(factor=factor, **rr['report']))
        if factor == 2:
            mid = rr
        last_fine, last_device = rr, dd
    if not quick:
        gate('Finest mesh current change', abs(refinement[-1]['current_A']/refinement[-2]['current_A']-1), .015)
        gate('Finest mesh field change', abs(refinement[-1]['peak_field_V_m']/refinement[-2]['peak_field_V_m']-1), .01)
        gate('Finest mesh temperature change', abs(refinement[-1]['temperature_range_K'][1]-refinement[-2]['temperature_range_K'][1]), .10, 'K')
    options['refinement'] = refinement

    # Use accepted nominal fields as initial state for nearby physical options.
    definitions = [('isothermal', dict(isothermal=True)), ('both_fixed', dict(thermal_option='both_fixed')),
                   ('robin_package', dict(thermal_option='robin_package')),
                   ('frozen_ionization', dict(ionization_law='quay_298K_frozen')),
                   ('ambient_320K', dict(ambient_K=320.)),
                   ('ionization_minus10pct', dict(ionization_scale=.9)),
                   ('ionization_plus10pct', dict(ionization_scale=1.1))]
    for name, changes in definitions:
        cc = replace(config, **changes)
        dd = APDDevice(cc)
        initial = f.copy()
        if 'ambient_K' in changes:
            initial[:, 3] += changes['ambient_K']-config.ambient_K
        if cc.isothermal:
            initial[:, 3] = cc.ambient_K
        rr = dd.solve(initial=initial, tolerance=1e-11)
        export_case(rr, cc, out/name)
        options[name] = rr['report']
        gate(name+' current conservation', rr['report']['current_relative_spread'], 1e-4)
        if not cc.isothermal:
            gate(name+' heat balance', rr['report']['lattice_balance_relative'], 2e-6)

    # Power continuation at fixed bias provides a second animation sweep, all
    # states independently re-equilibrated. Do not prescribe a fictitious tau.
    log('Reference: solving optical-power sweep for the virtual animation')
    powers = np.r_[np.linspace(1., 10., 10), np.linspace(12., 50., 20)]*1e-6
    previous = nominal
    previous_off = offinal
    power_runs = []
    power_off_runs = []
    for index, power in enumerate(powers):
        cc = replace(config, optical_power_W=float(power))
        dd = APDDevice(cc)
        rr = dd.solve(previous['fields'], tolerance=1e-11)
        export_case(rr, cc, out/'power'/f'{index:03d}')
        power_runs.append((dd, rr))
        previous = rr
        offconfig = replace(cc, avalanche=False)
        offdevice = APDDevice(offconfig)
        offresult = offdevice.solve(previous_off['fields'], tolerance=1e-11)
        export_case(offresult, offconfig, out/'power_off'/f'{index:03d}')
        power_off_runs.append((offdevice, offresult))
        previous_off = offresult
    options['power'] = [rr['report'] for dd, rr in power_runs]
    options['power_off'] = [rr['report'] for dd, rr in power_off_runs]
    gate('Power sweep current conservation', max(rr['report']['current_relative_spread'] for dd, rr in power_runs), 1e-4)
    gate('Power sweep heat balance', max(rr['report']['lattice_balance_relative'] for dd, rr in power_runs), 2e-6)
    gate('Power controls current conservation', max(rr['report']['current_relative_spread'] for dd, rr in power_off_runs), 1e-4)
    gate('Thermal power response absent', max(0., 1e-3-(power_runs[-1][1]['fields'][:, 3].max()-power_runs[0][1]['fields'][:, 3].max())), 0., 'K')

    payload = dict(subtask='Reference', date='2026-12-18', status='passed' if all(t['passed'] for t in checks) else 'failed',
        experimental_validation=False, transient_simulation=False, config=asdict(config), layers=config.layers,
        checks=checks, options=options, elapsed_s=time.perf_counter()-started,
        numerical_floor_A=1e-11, note='Dark currents below the stated absolute screen are numerically unresolved; they are not fitted leakage predictions')
    (out/'validation.json').write_text(json.dumps(payload, indent=2, allow_nan=False)+'\n')
    with (out/'checks.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['name', 'value', 'limit', 'unit', 'passed', 'interpretation'])
        writer.writeheader()
        writer.writerows(checks)
    with (out/'sweep.csv').open('w', newline='') as stream:
        cols = ['bias_V', 'dark_A', 'illuminated_A', 'avalanche_off_A', 'multiplication', 'peak_T_K', 'peak_field_V_m']
        writer = csv.DictWriter(stream, fieldnames=cols)
        writer.writeheader()
        for (_, dr), (_, lr), (_, nr) in zip(dark, lit, noav):
            a, b, cc = dr['report'], lr['report'], nr['report']
            den = cc['current_A']-a['current_A']
            writer.writerow(dict(bias_V=b['reverse_bias_V'], dark_A=a['current_A'], illuminated_A=b['current_A'],
                avalanche_off_A=cc['current_A'], multiplication=(b['current_A']-a['current_A'])/den,
                peak_T_K=b['temperature_range_K'][1], peak_field_V_m=b['peak_field_V_m']))
    print(f"Reference: {sum(g['passed'] for g in checks)}/{len(checks)} gates passed", flush=True)
    return payload
