"""Five-layer UI adapter; original residual/flux/solver code is unchanged."""
from pathlib import Path
import hashlib
import numpy as np
from reference.model import APDDevice
from apd1dsolver.solver import ConvergenceError
from .config import validate, reference


def fingerprint():
    root = Path(__file__).resolve().parents[1]
    files = ['fvm_carriers_1d/solver.py','apd1dsolver/solver.py','reference/model.py',
             'pdetector/config.py','pdetector/physics.py']
    return hashlib.sha256(b''.join((root/p).read_bytes() for p in files)).hexdigest()


def solve_curve(raw, progress=None):
    c = validate(raw)
    previous, last = None, 0.
    points, profiles, trace = [], [], []

    def advance(target, depth=0):
        nonlocal previous, last
        d = APDDevice(reference(c,target))
        initial = None
        if previous is not None:
            initial = previous['fields'].copy()
            phi = initial[:,0]
            initial[:,0] += (target-last)*np.clip((phi-phi[0])/(phi[-1]-phi[0]),0,1)
        try:
            r = d.solve(initial=initial,tolerance=1e-10,max_iterations=120)
        except ConvergenceError as e:
            trace.append({'voltage_V':float(target),'status':'failed_attempt','reason':str(e)})
            if previous is None or depth>=8 or abs(target-last)<.01:
                raise
            advance((target+last)/2,depth+1)
            return advance(target,depth+1)
        previous,last=r,float(target)
        trace.append({'voltage_V':last,'status':'converged'})
        return d,r

    for voltage in c['voltages_V']:
        try:
            if previous is None:advance(0.)
            while voltage-last > 5.+1e-12:advance(last+5.)
            d,r=advance(voltage) if abs(voltage-last)>1e-12 else (APDDevice(reference(c,voltage)),previous)
            f=r['fields'];report=r['report']
            points.append({'voltage_V':voltage,'current_A':report['current_A'],'status':'converged',
                'maximum_residual':report['maximum_residual'],'peak_temperature_K':float(f[:,3].max()),
                'current_relative_spread':report['current_relative_spread']})
            profiles.append({'voltage_V':voltage,'x_m':d.x.tolist(),'potential_V':f[:,0].tolist(),
                'electron_m3':f[:,1].tolist(),'hole_m3':f[:,2].tolist(),'temperature_K':f[:,3].tolist(),
                'field_x_m':((d.x[:-1]+d.x[1:])/2).tolist(),
                'electric_field_V_m':(-np.diff(f[:,0])/d.dx).tolist()})
        except ConvergenceError as e:
            points.append({'voltage_V':voltage,'current_A':None,'status':'nonconverged','reason':str(e)})
            profiles.append(None)
        if progress:progress(f'Physics: {voltage:g} V / {points[-1]["status"]}')
    return {'config':c,'layers':reference(c,0).layers,'engine':'physics','points':points,
        'profiles':profiles,'continuation':trace,'solver_fingerprint':fingerprint(),
        'framework':'PDetector','model':'1D five-layer all-InP / APD1DSolver + Reference local avalanche'}


def currents(curve):
    if any(p['status']!='converged' for p in curve['points']):
        raise ConvergenceError('A curve with nonconverged points cannot be used as experimental truth')
    return np.array([p['current_A'] for p in curve['points']])
