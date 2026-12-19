"""Monolithic four-field finite-volume electrothermal solver; SI units throughout.

This implements the project's reduced local steady heat closure, not a complete
carrier-energy or transient thermodynamic model. No reference fields are loaded.
"""
from dataclasses import dataclass, asdict
import json
from pathlib import Path
import time

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve, MatrixRankWarning
import warnings

Q = 1.602176634e-19
KB = 1.380649e-23
EPS0 = 8.8541878128e-12
TREF = 300.
VREF = KB*TREF/Q
NREF = 1e21


class ConvergenceError(RuntimeError):
    """No accepted steady solution was found."""


def bernoulli(g):
    """Stable Bernoulli function, including large positive/negative arguments."""
    g = np.asarray(g, dtype=float)
    a = np.abs(g)
    d = -np.expm1(-a)
    pos = np.divide(a*np.exp(-a), d, out=np.ones_like(a), where=a > 0)
    return np.where(a < 1e-3, 1-g/2+g*g/12-g**4/720+g**6/30240,
                    np.where(g >= 0, pos, pos+a))


def neutral(net, ni):
    net, ni = np.broadcast_arrays(net, ni)
    majority = (np.abs(net)+np.hypot(net, 2*ni))/2
    return np.where(net >= 0, majority, ni*ni/majority), np.where(net >= 0, ni*ni/majority, majority)


@dataclass(frozen=True)
class Material:
    """Illustrative InP starting values; see README for provenance and limits.

    Mobility, kappa and ni exponents are explicit configurable model choices.
    kappa is constant by default: its temperature law is not presumed calibrated.
    """
    name: str = 'InP illustrative low-field'
    epsilon_r: float = 12.5
    mu_n: float = .50
    mu_p: float = .015
    mu_n_exponent: float = 1.
    mu_p_exponent: float = 2.2
    kappa: float = 68.
    kappa_exponent: float = 0.
    ni_300: float = 1.3e13
    eg0_eV: float = 1.421
    varshni_alpha: float = 4.9e-4
    varshni_beta: float = 327.
    tau_n: float = 2e-8
    tau_p: float = 2e-8
    srh: bool = True
    temperature_min: float = 250.
    temperature_max: float = 450.

    def __post_init__(self):
        vals = [v for k, v in asdict(self).items() if k != 'name']
        if not np.isfinite(vals).all():
            raise ValueError('Finite material parameters required')
        if min(self.epsilon_r, self.mu_n, self.mu_p, self.kappa, self.ni_300,
               self.eg0_eV, self.varshni_beta, self.tau_n, self.tau_p, self.temperature_min) <= 0:
            raise ValueError('Material scales must be positive')
        if self.varshni_alpha < 0 or self.temperature_max <= self.temperature_min:
            raise ValueError('Invalid bandgap or temperature bounds')

    def eg(self, temperature):
        t = np.asarray(temperature)
        return self.eg0_eV-self.varshni_alpha*t*t/(t+self.varshni_beta)

    def ni(self, temperature):
        t = np.asarray(temperature)
        # Normalize the effective-DOS/Varshni law to the stated 300 K ni.
        return self.ni_300*(t/TREF)**1.5*np.exp(
            -self.eg(t)*Q/(2*KB*t)+self.eg(TREF)*Q/(2*KB*TREF))

    def mobilities(self, temperature):
        t = np.asarray(temperature)/TREF
        return self.mu_n*t**(-self.mu_n_exponent), self.mu_p*t**(-self.mu_p_exponent)

    def conductivity(self, temperature):
        return self.kappa*(np.asarray(temperature)/TREF)**(-self.kappa_exponent)


@dataclass(frozen=True)
class Contact:
    potential: float
    electron: float
    hole: float

    def __post_init__(self):
        if not np.isfinite([self.potential, self.electron, self.hole]).all() or min(self.electron, self.hole) <= 0:
            raise ValueError('Finite potential and positive carrier reservoirs required')

    @classmethod
    def ohmic(cls, net_doping, material, voltage=0., temperature=TREF):
        n, p = neutral(net_doping, material.ni(temperature))
        return cls(float(voltage+KB*temperature/Q*np.log(n/material.ni(temperature))), float(n), float(p))


@dataclass(frozen=True)
class ThermalBoundary:
    kind: str = 'fixed'
    temperature: float = TREF
    h: float = 0.

    def __post_init__(self):
        if self.kind not in ('fixed', 'robin', 'insulated'):
            raise ValueError('Thermal boundary must be fixed, robin or insulated')
        if not np.isfinite([self.temperature, self.h]).all() or self.temperature <= 0 or self.h < 0:
            raise ValueError('Invalid thermal boundary parameters')


class Device:
    def __init__(self, x, donors, acceptors, left, right, material=None,
                 thermal_left=None, thermal_right=None, generation=0., external_heat=0., forcing=None,
                 isothermal=False):
        self.material = material or Material()
        m = self.material
        self.x = np.asarray(x, dtype=float)
        if self.x.ndim != 1 or len(self.x) < 3 or not np.isfinite(self.x).all() or np.any(np.diff(self.x) <= 0):
            raise ValueError('At least three strictly increasing finite grid nodes required')
        self.N = len(self.x)
        self.dx = np.diff(self.x)
        self.volume = np.r_[self.dx[0]/2, (self.dx[:-1]+self.dx[1:])/2, self.dx[-1]/2]
        self.nd = self._profile(donors, 'donors', nonnegative=True)
        self.na = self._profile(acceptors, 'acceptors', nonnegative=True)
        self.generation = self._profile(generation, 'generation', nonnegative=True)
        self.external_heat = self._profile(external_heat, 'external_heat')
        self.left, self.right = left, right
        self.tleft, self.tright = thermal_left or ThermalBoundary(), thermal_right or ThermalBoundary()
        self.isothermal = bool(isothermal)
        if not self.isothermal and not any(b.kind == 'fixed' or (b.kind == 'robin' and b.h > 0) for b in (self.tleft, self.tright)):
            raise ValueError('Steady heat problem requires at least one thermal sink')
        for b in (self.tleft, self.tright):
            if not m.temperature_min <= b.temperature <= m.temperature_max:
                raise ValueError('Boundary temperature outside material interval')
        if self.isothermal and self.tleft.temperature != self.tright.temperature:
            raise ValueError('Isothermal control needs one common temperature')
        self.forcing = np.zeros((self.N, 4)) if forcing is None else np.asarray(forcing, dtype=float)
        if self.forcing.shape != (self.N, 4) or not np.isfinite(self.forcing).all():
            raise ValueError('Forcing must be a finite N by 4 array')
        ni = m.ni(TREF)
        n0, p0 = neutral(self.nd-self.na, ni)
        c = np.r_[1/self.dx[0], 1/self.dx[:-1]+1/self.dx[1:], 1/self.dx[-1]]
        self.scales = np.column_stack((m.epsilon_r*EPS0*VREF*c+Q*self.volume*np.maximum(abs(self.nd-self.na), ni),
            Q*m.mu_n*VREF*c*np.maximum(n0, ni), Q*m.mu_p*VREF*c*np.maximum(p0, ni),
            m.kappa*TREF*c))
        # Dense 4x4 blocks at i-1, i, i+1. Twelve central-difference colors.
        self.rows = np.concatenate([np.repeat(np.arange(4*i, 4*i+4), 4*(min(self.N, i+2)-max(0, i-1))) for i in range(self.N)])
        self.cols = np.concatenate([np.tile(np.arange(4*max(0, i-1), 4*min(self.N, i+2)), 4) for i in range(self.N)])

    def _profile(self, value, name, nonnegative=False):
        a = np.broadcast_to(value, self.x.shape).astype(float).copy()
        if not np.isfinite(a).all() or (nonnegative and np.any(a < 0)):
            raise ValueError('Invalid '+name)
        return a

    @staticmethod
    def fields(y):
        y = np.asarray(y).reshape(-1, 4)
        return np.column_stack((VREF*y[:, 0], NREF*np.exp(y[:, 0]+y[:, 1]),
                                NREF*np.exp(-y[:, 0]+y[:, 2]), TREF*np.exp(y[:, 3])))

    @staticmethod
    def unknowns(fields):
        f = np.asarray(fields, dtype=float)
        if f.ndim != 2 or f.shape[1] != 4 or not np.isfinite(f).all() or np.any(f[:, 1:] <= 0):
            raise ValueError('Fields must be finite N by 4 with n, p, T positive')
        u = f[:, 0]/VREF
        return np.column_stack((u, np.log(f[:, 1]/NREF)-u, np.log(f[:, 2]/NREF)+u, np.log(f[:, 3]/TREF)))

    def rates(self, y):
        f = self.fields(y)
        n, p, t = f[:, 1:].T
        ni = self.material.ni(t)
        if not self.material.srh:
            return np.zeros(self.N)
        # Cancellation-free mass-action numerator near thermal equilibrium.
        exponent = y[:, 1]+y[:, 2]+2*np.log(NREF/ni)
        return ni*ni*np.expm1(exponent)/(self.material.tau_p*(n+ni)+self.material.tau_n*(p+ni))

    def fluxes_and_heat(self, y):
        f = self.fields(y)
        phi, n, p, t = f.T
        tf = (t[:-1]+t[1:])/2
        mun, mup = self.transport_mobilities(tf, -np.diff(phi)/self.dx)
        du = np.diff(y[:, 0])
        g = du*TREF/tf
        # Equivalent to ordinary SG, evaluated through log differences.
        en = np.diff(y[:, 1])+du*(1-TREF/tf)
        ep = np.diff(y[:, 2])-du*(1-TREF/tf)
        jn = Q*mun*(KB*tf/Q)/self.dx*n[:-1]*bernoulli(-g)*np.expm1(en)
        jp = -Q*mup*(KB*tf/Q)/self.dx*p[:-1]*bernoulli(g)*np.expm1(ep)
        k = self.material.conductivity(t)
        kf = 2*k[:-1]*k[1:]/(k[:-1]+k[1:])
        heatflux = -kf*np.diff(t)/self.dx
        edge = np.column_stack((self.material.epsilon_r*EPS0*np.diff(phi)/self.dx, jn, jp, heatflux))
        work = (jn+jp)*(-np.diff(phi)/self.dx)
        # Half of each face's electrical work goes to each adjacent CV.
        joule_integral = np.zeros(self.N)
        joule_integral[:-1] += .5*self.dx*work
        joule_integral[1:] += .5*self.dx*work
        srh = self.rates(y)
        recombination_heat = (self.material.eg(t)*Q+3*KB*t)*srh
        joule = joule_integral/self.volume
        total_heat = joule+recombination_heat+self.external_heat
        return edge, dict(joule=joule, recombination=recombination_heat, external=self.external_heat,
                          total=total_heat, srh=srh)

    def transport_mobilities(self, temperature, electric_field):
        """Extension point for explicitly configured high-field transport laws."""
        return self.material.mobilities(temperature)

    def residual(self, y):
        y = np.asarray(y).reshape(self.N, 4)
        f = self.fields(y)
        edge, heat = self.fluxes_and_heat(y)
        r = np.zeros_like(y)
        r[:-1] += edge
        r[1:] -= edge
        vol = self.volume
        r[:, 0] += Q*vol*(f[:, 2]-f[:, 1]+self.nd-self.na)
        pair_rate = heat.get('net_pair_rate', heat['srh'])-self.generation
        r[:, 1] -= Q*vol*pair_rate
        r[:, 2] += Q*vol*pair_rate
        r[:, 3] -= vol*heat['total']
        r -= vol[:, None]*self.forcing
        r /= self.scales
        for i, b, tb in ((0, self.left, self.tleft), (-1, self.right, self.tright)):
            target = np.array([b.potential/VREF, np.log(b.electron/NREF), np.log(b.hole/NREF)])
            r[i, :3] = [y[i, 0]-target[0], y[i, 0]+y[i, 1]-target[1], -y[i, 0]+y[i, 2]-target[2]]
            if tb.kind == 'fixed':
                r[i, 3] = y[i, 3]-np.log(tb.temperature/TREF)
            else:
                r[i, 3] += (tb.h*(f[i, 3]-tb.temperature) if tb.kind == 'robin' else 0.)/self.scales[i, 3]
        if self.isothermal:
            r[:, 3] = y[:, 3]-np.log(self.tleft.temperature/TREF)
        return r

    def jacobian(self, y):
        """Sparse central differences with disjoint three-node support coloring."""
        y = np.asarray(y).reshape(self.N, 4)
        flat = y.ravel()
        steps = 3e-6*np.maximum(1., abs(flat))
        values = np.zeros(len(self.rows))
        for color in range(12):
            # color = 4*(node mod 3) + field
            ids = np.arange(color, flat.size, 12)
            delta = np.zeros_like(flat)
            delta[ids] = steps[ids]
            difference = (self.residual((flat+delta).reshape(y.shape))-self.residual((flat-delta).reshape(y.shape))).ravel()/2
            mask = self.cols % 12 == color
            values[mask] = difference[self.rows[mask]]/steps[self.cols[mask]]
        return coo_matrix((values, (self.rows, self.cols)), shape=(flat.size, flat.size)).tocsr()

    def initial(self):
        """Equilibrium Poisson-Boltzmann initialization, independent of validation data."""
        from fvm_carriers_1d.solver import Model, Boundary
        # Existing isothermal solver is used only for a zero-bias Poisson guess.
        ni = float(self.material.ni(TREF))
        a = np.log(self.left.electron/ni)-self.left.potential/VREF
        nright = ni*np.exp(self.right.potential/VREF+a)
        pright = ni*np.exp(-self.right.potential/VREF-a)
        old = Model(self.x*100, self.nd/1e6, self.na/1e6,
                    Boundary('dirichlet', self.left.potential, self.left.electron/1e6, self.left.hole/1e6),
                    Boundary('dirichlet', self.right.potential, nright/1e6, pright/1e6),
                    temperature_K=TREF, epsilon_relative=self.material.epsilon_r, intrinsic_cm3=ni/1e6)
        guess = old.fields(old.initial())
        f = np.column_stack((guess[:, 0], guess[:, 1]*1e6, guess[:, 2]*1e6,
            np.linspace(self.tleft.temperature, self.tright.temperature, self.N)))
        for i, b in ((0, self.left), (-1, self.right)):
            f[i, :3] = [b.potential, b.electron, b.hole]
        return self.unknowns(f)

    def solve(self, initial=None, tolerance=1e-11, max_iterations=100, progress=None):
        if not np.isfinite(tolerance) or tolerance <= 0 or max_iterations < 0:
            raise ValueError('Positive tolerance and nonnegative iteration limit required')
        started = time.perf_counter()
        y = self.initial() if initial is None else self.unknowns(initial)
        if y.shape != (self.N, 4):
            raise ValueError('Initial field shape differs from device grid')
        if not self._admissible(y):
            raise ValueError('Initial state outside material temperature interval')
        # Freeze row equilibration for this Newton solve using the continuation
        # state. Equilibrium-only minority scales become ill-conditioned under
        # forward injection; the residual equations themselves are unchanged.
        initial_fields = self.fields(y)
        c = np.r_[1/self.dx[0], 1/self.dx[:-1]+1/self.dx[1:], 1/self.dx[-1]]
        for field, mobility in ((1, self.material.mu_n), (2, self.material.mu_p)):
            self.scales[:, field] = np.maximum(self.scales[:, field],
                Q*mobility*VREF*c*initial_fields[:, field])
        history = []
        for iteration in range(max_iterations+1):
            r = self.residual(y)
            maximum, merit = np.max(abs(r)), np.linalg.norm(r)
            history.append(dict(iteration=iteration, residual=float(maximum), l2=float(merit)))
            if progress is not None:
                progress(history[-1])
            if not np.isfinite(maximum):
                raise ConvergenceError('Nonfinite nonlinear residual')
            if maximum <= tolerance:
                break
            if iteration == max_iterations:
                raise ConvergenceError(f'Newton limit: residual {maximum:.4g}')
            with warnings.catch_warnings():
                warnings.simplefilter('error', MatrixRankWarning)
                try:
                    step = spsolve(self.jacobian(y), -r.ravel()).reshape(y.shape)
                except (MatrixRankWarning, RuntimeError) as error:
                    raise ConvergenceError('Singular coupled Jacobian') from error
            if not np.isfinite(step).all():
                raise ConvergenceError('Nonfinite Newton step')
            factor = min(1., 3/max(np.max(abs(step[:, :3])), 1e-30), .08/max(np.max(abs(step[:, 3])), 1e-30))
            for _ in range(45):
                trial = y+factor*step
                if self._admissible(trial) and np.linalg.norm(self.residual(trial)) <= (1-1e-4*factor)*merit:
                    y = trial
                    history[-1]['step'] = float(factor)
                    break
                factor *= .5
            else:
                raise ConvergenceError(f'Line search stalled at residual {maximum:.4g}')
        fields = self.fields(y)
        edge, heat = self.fluxes_and_heat(y)
        report = self.diagnostics(y, edge, heat)
        report.update(converged=True, iterations=iteration, tolerance=tolerance, history=history,
                      seconds=time.perf_counter()-started, nodes=self.N,
                      maximum_residual=float(np.max(abs(self.residual(y)))))
        return dict(x=self.x.copy(), fields=fields, unknowns=y, fluxes=edge, heat=heat, report=report,
                    donors=self.nd.copy(), acceptors=self.na.copy())

    def _admissible(self, y):
        m = self.material
        return (np.isfinite(y).all() and np.max(abs(y[:, 0]+y[:, 1])) < 180 and
                np.max(abs(-y[:, 0]+y[:, 2])) < 180 and
                np.min(y[:, 3]) >= np.log(m.temperature_min/TREF) and
                np.max(y[:, 3]) <= np.log(m.temperature_max/TREF))

    def diagnostics(self, y, edge, heat):
        f = self.fields(y)
        j = edge[:, 1]+edge[:, 2]
        # Reconstruct exterior heat fluxes including endpoint half CV sources.
        qfull = heat['total']+self.forcing[:, 3]
        outflow = []
        for i, tb in ((0, self.tleft), (-1, self.tright)):
            if tb.kind == 'fixed':
                outflow.append(float((-edge[0, 3] if i == 0 else edge[-1, 3])+self.volume[i]*qfull[i]))
            else:
                outflow.append(float(tb.h*(f[i, 3]-tb.temperature) if tb.kind == 'robin' else 0.))
        integrated = {k: float(np.dot(self.volume, heat[k])) for k in ('joule', 'recombination', 'external', 'total')}
        source = float(np.dot(self.volume, qfull))
        imbalance = sum(outflow)-source
        # Poisson balance over interior CVs; contacts carry the remaining charge.
        charge = Q*np.dot(self.volume[1:-1], f[1:-1, 2]-f[1:-1, 1]+self.nd[1:-1]-self.na[1:-1])
        gauss = edge[-1, 0]-edge[0, 0]+charge-np.dot(self.volume[1:-1], self.forcing[1:-1, 0])
        pair = Q*np.dot(self.volume[1:-1], heat.get('net_pair_rate', heat['srh'])[1:-1]-self.generation[1:-1])
        carrier_balance = [edge[-1, 1]-edge[0, 1]-pair-np.dot(self.volume[1:-1], self.forcing[1:-1, 1]),
                           edge[-1, 2]-edge[0, 2]+pair-np.dot(self.volume[1:-1], self.forcing[1:-1, 2])]
        return dict(positive_carriers=bool(np.all(f[:, 1:3] > 0)), temperature_range_K=[float(f[:, 3].min()), float(f[:, 3].max())],
            current_mean_A_m2=float(j.mean()), current_spread_A_m2=float(np.ptp(j)),
            current_relative_spread=float(np.ptp(j)/max(np.max(abs(j)), 1e-30)),
            heat_integrals_W_m2=integrated, heat_outflow_W_m2=outflow,
            lattice_balance_W_m2=float(imbalance), lattice_balance_relative=float(abs(imbalance)/max(abs(source), sum(abs(np.array(outflow))), 1e-30)),
            lattice_balance_enforced=not self.isothermal, gauss_balance_C_m2=float(gauss),
            carrier_balance_A_m2=[float(v) for v in carrier_balance],
            electrical_work_W_m2=float(np.sum((edge[:, 1]+edge[:, 2])*(-np.diff(f[:, 0])))),
            closure='steady reduced JE + (Eg + 3 kB T) R_SRH + Q_external; no avalanche, optical or carrier-energy model')


def save_result(result, directory, config=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(directory/'solution.npz', **{k: result[k] for k in ('x', 'fields', 'unknowns', 'fluxes', 'donors', 'acceptors')},
                        **{'heat_'+k: v for k, v in result['heat'].items()})
    np.savetxt(directory/'fields.csv', np.column_stack((result['x'], result['fields'], result['donors'], result['acceptors'],
        result['heat']['joule'], result['heat']['recombination'], result['heat']['external'], result['heat']['srh'])),
        delimiter=',', header='x_m,phi_V,n_m-3,p_m-3,T_K,ND_m-3,NA_m-3,Qjoule_W_m-3,Qsrh_W_m-3,Qexternal_W_m-3,Rsrh_m-3_s-1', comments='')
    np.savetxt(directory/'faces.csv', np.column_stack(((result['x'][:-1]+result['x'][1:])/2, result['fluxes'])),
        delimiter=',', header='x_m,epsilon_dphi_dx_C_m-2,Jn_A_m-2,Jp_A_m-2,heat_flux_W_m-2', comments='')
    (directory/'convergence.json').write_text(json.dumps(result['report'], indent=2, allow_nan=False)+'\n')
    if config is not None:
        (directory/'config.json').write_text(json.dumps(config, indent=2, allow_nan=False)+'\n')
