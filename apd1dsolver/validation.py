"""Independent exact and continuum-forced verification of the coupled solver."""
from dataclasses import replace
from pathlib import Path
import json
import platform
import sys
import numpy as np
import scipy

from .solver import Material, Contact, ThermalBoundary, Device, Q, KB, EPS0, save_result, ConvergenceError
from .cases import build, sweep


def exact_resistor(nodes=81, robin=False, nonuniform=False):
    m = Material(srh=False, mu_n_exponent=0., mu_p_exponent=0.)
    s = np.linspace(0, 1, nodes)
    if nonuniform:
        s = s+.12*np.sin(2*np.pi*s)/(2*np.pi)
    length, voltage, doping = 1e-4, 1., 1e21
    x = length*s
    left = Contact.ohmic(doping, m)
    right = Contact(left.potential+voltage, left.electron, left.hole)
    h = 2e6
    tb = ThermalBoundary('robin', 300., h) if robin else ThermalBoundary()
    d = Device(x, doping, 0., left, right, material=m, thermal_left=tb, thermal_right=tb)
    sigma = Q*(m.mu_n*left.electron+m.mu_p*left.hole)
    current = -sigma*voltage/length
    heat = sigma*(voltage/length)**2
    exact = np.column_stack((left.potential+voltage*s, np.full(nodes, left.electron), np.full(nodes, left.hole),
        300.+(heat*length/(2*h) if robin else 0)+heat*x*(length-x)/(2*m.kappa)))
    initial = exact.copy()
    initial[:, 3] = 300.
    result = d.solve(initial, tolerance=2e-13)
    return d, result, exact, current


def manufactured(nodes=81, nonuniform=False):
    """Analytically differentiate the continuum PDE, not the numerical stencil."""
    m = Material(ni_300=1e19, kappa_exponent=.8)
    s = np.linspace(0, 1, nodes)
    if nonuniform:
        s += .16*np.sin(2*np.pi*s)/(2*np.pi)
    length = 2e-6
    x = s*length
    pi = np.pi
    phi = .02*np.sin(pi*s)+.01*s
    phix = (.02*pi*np.cos(pi*s)+.01)/length
    phixx = -.02*pi*pi*np.sin(pi*s)/length**2
    ln = .15*np.sin(pi*s)+.12*s
    lnx = (.15*pi*np.cos(pi*s)+.12)/length
    lnxx = -.15*pi*pi*np.sin(pi*s)/length**2
    lp = .10*np.cos(pi*s)-.08*s
    lpx = (-.10*pi*np.sin(pi*s)-.08)/length
    lpxx = -.10*pi*pi*np.cos(pi*s)/length**2
    n, p = 1e20*np.exp(ln), 2e19*np.exp(lp)
    nx, px = n*lnx, p*lpx
    nxx, pxx = n*(lnxx+lnx**2), p*(lpxx+lpx**2)
    t = 300+8*np.sin(pi*s)+2*s
    tx = (8*pi*np.cos(pi*s)+2)/length
    txx = -8*pi*pi*np.sin(pi*s)/length**2
    mun, mup = m.mobilities(t)
    munx, mupx = -m.mu_n_exponent*mun*tx/t, -m.mu_p_exponent*mup*tx/t
    vt, vtx = KB*t/Q, KB*tx/Q
    jn = Q*mun*(-n*phix+vt*nx)
    jp = Q*mup*(-p*phix-vt*px)
    jnx = Q*(munx*(-n*phix+vt*nx)+mun*(-nx*phix-n*phixx+vtx*nx+vt*nxx))
    jpx = Q*(mupx*(-p*phix-vt*px)+mup*(-px*phix-p*phixx-vtx*px-vt*pxx))
    ni = m.ni(t)
    reaction = (n*p-ni**2)/(m.tau_p*(n+ni)+m.tau_n*(p+ni))
    k = m.conductivity(t)
    heatflux_derivative = -k*txx+m.kappa_exponent*k*tx*tx/t
    totalheat = -(jn+jp)*phix+(m.eg(t)*Q+3*KB*t)*reaction
    forcing = np.column_stack((m.epsilon_r*EPS0*phixx+Q*(p-n+1e20), jnx-Q*reaction,
                               jpx+Q*reaction, heatflux_derivative-totalheat))
    exact = np.column_stack((phi, n, p, t))
    left, right = Contact(*exact[0, :3]), Contact(*exact[-1, :3])
    d = Device(x, 1e20, 0., left, right, material=m, thermal_left=ThermalBoundary('fixed', t[0]),
               thermal_right=ThermalBoundary('fixed', t[-1]), forcing=forcing)
    initial = exact.copy()
    initial[:, 0] += .001*np.sin(pi*s)
    initial[:, 1] *= np.exp(.01*np.sin(pi*s))
    initial[:, 3] += .2*np.sin(pi*s)
    r = d.solve(initial, tolerance=3e-13)
    e = r['fields']-exact
    relative = np.sqrt(np.sum(d.volume[:, None]*e**2, axis=0)/np.sum(d.volume[:, None]*exact**2, axis=0))
    return d, r, exact, relative


def run_validation(output='apd1dsolver/results'):
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    checks, details = [], {}

    def check(name, value, limit, unit='', notes=''):
        checks.append(dict(name=name, value=float(value), limit=float(limit), unit=unit,
                           passed=bool(np.isfinite(value) and value <= limit), notes=notes))

    m = Material()
    # Independent neutral equilibrium and built-in junction.
    config = dict(nodes=161, length_m=2e-6, junction=dict(doping_m3=1e21, width_m=1e-7), voltage_V=0.)
    d = build(config)
    eq = d.solve(tolerance=2e-13)
    save_result(eq, out/'junction_equilibrium', config)
    check('Equilibrium current', np.max(abs(eq['fluxes'][:, 1:3])), 1e-4, 'A/m2')
    check('Equilibrium lattice temperature', np.max(abs(eq['fields'][:, 3]-300)), 1e-7, 'K')
    check('Equilibrium mass action', np.max(abs(eq['fields'][:, 1]*eq['fields'][:, 2]/m.ni(300.)**2-1)), 1e-8)

    for name, robin, nonuniform in [('fixed', False, False), ('robin', True, False), ('stretched', True, True)]:
        d, r, exact, current = exact_resistor(robin=robin, nonuniform=nonuniform)
        save_result(r, out/('exact_'+name))
        check('Exact '+name+' current', np.max(abs((r['fluxes'][:, 1]+r['fluxes'][:, 2])/current-1)), 1e-8)
        check('Exact '+name+' temperature', np.max(abs(r['fields'][:, 3]-exact[:, 3])), 2e-6, 'K')
        check('Exact '+name+' heat balance', r['report']['lattice_balance_relative'], 1e-7)
        if name == 'fixed':
            details['exact'] = dict(current_A_m2=current, temperature_peak_K=float(exact[:, 3].max()))

    mesh_errors = []
    for nodes in (21, 41, 81, 161):
        d, r, exact, error = manufactured(nodes)
        save_result(r, out/f'mms_{nodes}')
        mesh_errors.append(error)
    mesh_errors = np.asarray(mesh_errors)
    orders = np.log2(mesh_errors[:-1]/mesh_errors[1:])
    details['manufactured'] = dict(nodes=[21, 41, 81, 161], relative_L2=mesh_errors.tolist(), orders=orders.tolist(),
                                   fields=['potential', 'electron', 'hole', 'temperature'])
    for i, name in enumerate(details['manufactured']['fields']):
        check('Manufactured '+name+' order deficit', max(0., 2-float(orders[-1, i])), .15, notes='Requires final order >= 1.85')
    d, r, _, error = manufactured(81, nonuniform=True)
    save_result(r, out/'mms_stretched')
    check('Stretched manufactured worst relative L2', np.max(error), 2e-3)

    # Independently perturb all fields; compare colored Jacobian to one J*v FD.
    d, r, _, _ = manufactured(11)
    y = r['unknowns']
    direction = np.random.default_rng(20261218).normal(size=y.shape)
    step = 2e-7
    difference = (d.residual(y+step*direction)-d.residual(y-step*direction))/(2*step)
    jv = (d.jacobian(y)@direction.ravel()).reshape(y.shape)
    check('Coupled Jacobian directional error', np.linalg.norm(difference-jv)/np.linalg.norm(difference), 2e-6)
    # Make the material feedback observable at fixed state.
    yt = y.copy()
    yt[:, 3] += .001
    feedback = np.linalg.norm((d.residual(yt)-d.residual(y))[:, :3])
    check('Temperature-to-electrical coupling absent', float(feedback < 1e-8), 0)

    junction_results = []
    for device, r, c in sweep(config, np.linspace(0, .8, 9), tolerance=1e-11):
        junction_results.append((device, r, c))
        save_result(r, out/('junction_V'+format(c['voltage_V'], '.2f')), c)
    r = junction_results[-1][1]
    check('Biased junction current conservation', r['report']['current_relative_spread'], 1e-4)
    check('Biased junction heat balance', r['report']['lattice_balance_relative'], 2e-5)
    check('Biased junction carriers positive', float(not r['report']['positive_carriers']), 0)
    details['junction'] = [dict(voltage_V=c['voltage_V'], **r['report']) for _, r, c in junction_results]
    jrefine = []
    fine_result = None
    for nodes in (41, 81, 161, 321):
        jd, jr, jc = sweep(dict(config, nodes=nodes), np.linspace(0, .8, 9))[-1]
        save_result(jr, out/f'junction_mesh_{nodes}', jc)
        jrefine.append(dict(nodes=nodes, current_A_m2=jr['report']['current_mean_A_m2'],
                           peak_field_V_m=float(np.max(abs(np.diff(jr['fields'][:, 0])/jd.dx)))))
        if nodes == 161:
            coarse_result = jr
        if nodes == 321:
            fine_result = jr
    log_errors = []
    for field in (1, 2):
        # Nested meshes: compare actual converged fields at common coordinates.
        log_errors.append(float(np.sqrt(np.mean(np.log10(coarse_result['fields'][:, field]/fine_result['fields'][::2, field])**2))))
    details['junction_refinement'] = jrefine
    details['junction_carrier_mesh_log10_RMS'] = log_errors
    check('Junction finest current mesh change', abs(jrefine[-1]['current_A_m2']/jrefine[-2]['current_A_m2']-1), 1e-3)
    check('Junction finest field mesh change', abs(jrefine[-1]['peak_field_V_m']/jrefine[-2]['peak_field_V_m']-1), 2e-3)
    check('Junction carrier mesh log10 RMS', max(log_errors), .01, 'decades')

    resistor_config = dict(nodes=161, length_m=1e-4, donors_m3=2e22, voltage_V=0.)
    voltages = np.linspace(0, 2.5, 11)
    hot = sweep(resistor_config, voltages, tolerance=2e-13)
    cold = sweep(dict(resistor_config, isothermal=True), voltages, tolerance=2e-13)
    for tag, runs in [('coupled', hot), ('isothermal', cold)]:
        for _, r, c in runs:
            save_result(r, out/(tag+'_V'+format(c['voltage_V'], '.2f')), c)
    details['feedback'] = dict(voltage_V=voltages.tolist(), coupled_current_A_m2=[r['report']['current_mean_A_m2'] for _, r, _ in hot],
        isothermal_current_A_m2=[r['report']['current_mean_A_m2'] for _, r, _ in cold],
        peak_temperature_K=[r['report']['temperature_range_K'][1] for _, r, _ in hot])
    rr = hot[-1][1]['report']
    check('Self-heated resistor current conservation', rr['current_relative_spread'], 1e-5)
    check('Self-heated resistor heat balance', rr['lattice_balance_relative'], 1e-7)
    reduction = 1-abs(rr['current_mean_A_m2']/cold[-1][1]['report']['current_mean_A_m2'])
    check('Self-heating effect below 1 percent', max(0., .01-reduction), 0)
    details['feedback']['current_reduction_fraction'] = reduction

    refinement = []
    # Full coupling at identical final bias; use continuation on every mesh.
    for nodes in (41, 81, 161, 321):
        runs = sweep(dict(resistor_config, nodes=nodes), np.linspace(0, 2.5, 6), tolerance=2e-13)
        r = runs[-1][1]
        save_result(r, out/f'refinement_{nodes}', runs[-1][2])
        refinement.append(dict(nodes=nodes, current_A_m2=r['report']['current_mean_A_m2'], peak_K=r['fields'][:, 3].max()))
    details['refinement'] = refinement
    check('Finest current mesh change', abs(refinement[-1]['current_A_m2']/refinement[-2]['current_A_m2']-1), 2e-4)
    check('Finest peak temperature mesh change', abs(refinement[-1]['peak_K']-refinement[-2]['peak_K']), .01, 'K')
    # Verify a failed run cannot be mistaken for an accepted output.
    try:
        manufactured_device, _, exact, _ = manufactured(11)
        bad = exact.copy()
        bad[:, 0] += .01
        manufactured_device.solve(bad, max_iterations=0)
    except ConvergenceError:
        failed_as_expected = True
    else:
        failed_as_expected = False
    check('Nonconverged solution accepted', float(not failed_as_expected), 0)
    details['environment'] = dict(python=sys.version, numpy=np.__version__, scipy=scipy.__version__, platform=platform.platform())
    data = dict(subtask='APD1DSolver', date='2026-12-18', status='passed' if all(c['passed'] for c in checks) else 'failed',
                experimental_validation=False, checks=checks, details=details)
    (out/'validation.json').write_text(json.dumps(data, indent=2, allow_nan=False)+'\n')
    # Flat summary to make all acceptance values independently inspectable.
    import csv
    with (out/'checks.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['name', 'value', 'limit', 'unit', 'passed', 'notes'])
        writer.writeheader()
        writer.writerows(checks)
    return data
