"""Five-layer all-InP APD: four-field steady DD/Poisson/heat with local avalanche.

SI internally. Layer dimensions/doping are an illustrative design, not a copied
commercial device. No dead-space, Geiger-mode, tunneling or transient claims.
"""
from dataclasses import dataclass, asdict, field, replace
from pathlib import Path
import json
import numpy as np
from apd1dsolver.solver import Device, Material, Contact, ThermalBoundary, Q, KB, EPS0, VREF, ConvergenceError, save_result

HC = 6.62607015e-34*299792458.


@dataclass(frozen=True)
class ReferenceConfig:
    p_contact_um: float = .20
    p_layer_um: float = .60
    transition_um: float = .08
    n_layer_um: float = 1.20
    substrate_um: float = 100.
    p_contact_cm3: float = 2e17
    p_layer_cm3: float = 1e16
    n_layer_cm3: float = 1e15
    substrate_cm3: float = 1e17
    interface_smoothing_um: float = .015
    diameter_um: float = 30.
    wavelength_nm: float = 800.
    absorption_m_inv: float = 1e6
    reflectance: float = .30
    optical_power_W: float = 1e-5
    reverse_bias_V: float = 85.
    ambient_K: float = 300.
    mesh_factor: int = 1
    avalanche: bool = True
    ionization_law: str = 'quay_temperature_table'
    ionization_scale: float = 1.
    saturation: bool = True
    electron_vsat_m_s: float = 6.8e4
    hole_vsat_m_s: float = 7.0e4
    thermal_option: str = 'substrate_sink'
    heat_transfer_W_m2K: float = 2e5
    isothermal: bool = False
    material: dict = field(default_factory=dict)

    def __post_init__(self):
        positive = [self.p_contact_um, self.p_layer_um, self.transition_um, self.n_layer_um, self.substrate_um,
            self.p_contact_cm3, self.p_layer_cm3, self.n_layer_cm3, self.substrate_cm3,
            self.interface_smoothing_um, self.diameter_um, self.wavelength_nm, self.absorption_m_inv,
            self.electron_vsat_m_s, self.hole_vsat_m_s]
        if not np.isfinite(positive).all() or min(positive) <= 0:
            raise ValueError('Positive finite geometry, doping and transport scales required')
        if not isinstance(self.mesh_factor, int) or self.mesh_factor < 1:
            raise ValueError('mesh_factor must be a positive integer')
        if not np.isfinite([self.optical_power_W, self.reverse_bias_V, self.ambient_K, self.reflectance,
                            self.ionization_scale, self.heat_transfer_W_m2K]).all():
            raise ValueError('Finite operating parameters required')
        if min(self.optical_power_W, self.reverse_bias_V, self.ionization_scale, self.heat_transfer_W_m2K) < 0 or not 0 <= self.reflectance < 1:
            raise ValueError('Invalid operating parameters')
        if self.ionization_law not in ('quay_temperature_table', 'quay_298K_frozen'):
            raise ValueError('Unknown ionization law')
        if self.thermal_option not in ('substrate_sink', 'both_fixed', 'robin_package'):
            raise ValueError('Unknown thermal option')
        if not 298. <= self.ambient_K <= 448.:
            raise ValueError('Reference ionization table supports 298-448 K')

    @property
    def area(self):
        return np.pi*(self.diameter_um*1e-6)**2/4

    @property
    def layer_ends_um(self):
        return np.cumsum([self.p_contact_um, self.p_layer_um, self.transition_um, self.n_layer_um, self.substrate_um])

    @property
    def layers(self):
        names = ['p-contact', 'p-doping', 'transition', 'n-doping', 'InP substrate']
        kinds = ['p+', 'p', 'p to n', 'n-', 'n+']
        values = [self.p_contact_cm3, self.p_layer_cm3, None, self.n_layer_cm3, self.substrate_cm3]
        starts = np.r_[0., self.layer_ends_um[:-1]]
        return [dict(name=name, type=kind, start_um=float(a), end_um=float(b), thickness_um=float(b-a), doping_cm3=value, material='InP')
                for name, kind, a, b, value in zip(names, kinds, starts, self.layer_ends_um, values)]


def mesh(config):
    f = config.mesh_factor
    ends = config.layer_ends_um
    counts = [32, 80, 32, 144]
    pieces, start = [np.array([0.])], 0.
    for end, count in zip(ends[:4], counts):
        pieces.append(np.linspace(start, end, count*f+1)[1:])
        start = end
    # Resolve the n-/n+ junction and extend through a thinned substrate.  The
    # exponential map is nested under mesh_factor doubling, including the origin.
    s = np.linspace(0, 1, 128*f+1)
    substrate = config.substrate_um*np.expm1(7*s)/np.expm1(7.)
    pieces.append(start+substrate[1:])
    return np.concatenate(pieces)*1e-6


def doping(x, c):
    z = np.asarray(x)*1e6
    e = c.layer_ends_um
    smooth = c.interface_smoothing_um
    wcontact = .5*(1-np.tanh((z-e[0])/smooth))
    wsubstrate = .5*(1+np.tanh((z-e[3])/smooth))
    fraction = np.clip((z-e[1])/c.transition_um, 0., 1.)
    # Smoothstep makes the thin doping transition C1, while preserving five
    # geometrically explicit regions. No heterojunction band offset is assumed.
    fraction = fraction*fraction*(3-2*fraction)
    na = (c.p_layer_cm3+(c.p_contact_cm3-c.p_layer_cm3)*wcontact)*(1-fraction)
    nd = (c.n_layer_cm3+(c.substrate_cm3-c.n_layer_cm3)*wsubstrate)*fraction
    return nd*1e6, na*1e6


def ionization_coefficients(electric_field, temperature, law='quay_temperature_table', scale=1.):
    """Chynoweth coefficients, SI, from Quay Table 3.29 (Takeuchi et al.).

    Interpolate log A and critical B between measured temperatures; do not
    substitute nonlocal enabled-carrier coefficients for these local fits.
    """
    e, t = np.broadcast_arrays(abs(np.asarray(electric_field)), np.asarray(temperature))
    if law not in ('quay_temperature_table', 'quay_298K_frozen'):
        raise ValueError('Unknown ionization law')
    if law == 'quay_298K_frozen':
        t = np.full_like(t, 298.)
    knots = [298., 373., 398., 448.]
    an = np.exp(np.interp(t, knots, np.log([9.2e8, 1.22e9, 1.026e9, 1.04e9])))
    ap = np.exp(np.interp(t, knots, np.log([4.3e8, 1.06e9, 1.39e9, 1.06e9])))
    bn = np.interp(t, knots, [3.44e8, 3.73e8, 3.78e8, 3.89e8])
    bp = np.interp(t, knots, [2.72e8, 3.36e8, 3.63e8, 3.56e8])
    inv = np.divide(1., e, out=np.full_like(e, np.inf, dtype=float), where=e > 0)
    return scale*an*np.exp(-bn*inv), scale*ap*np.exp(-bp*inv)


class APDDevice(Device):
    def __init__(self, config, **kwargs):
        self.config = config
        c = config
        x = mesh(c)
        nd, na = doping(x, c)
        material = Material(**dict(dict(name='InP Reference / local avalanche', kappa_exponent=1.,
            temperature_min=298., temperature_max=448.), **c.material))
        if material.temperature_min < 298. or material.temperature_max > 448.:
            raise ValueError('Reference temperature bounds must stay inside the 298-448 K ionization table')
        if c.optical_power_W > 0 and HC/(c.wavelength_nm*1e-9) <= Q*material.eg(material.temperature_min):
            raise ValueError('This all-InP Beer-Lambert reference requires above-bandgap illumination')
        # Reverse bias: p-side anode is low, n-side cathode is high.
        # Contact.ohmic adds the equilibrium carrier-density potential offset;
        # its electrostatic potential is not the metal terminal voltage alone.
        self.anode_voltage_V, self.cathode_voltage_V = 0., c.reverse_bias_V
        left = Contact.ohmic(nd[0]-na[0], material, voltage=self.anode_voltage_V, temperature=c.ambient_K)
        right = Contact.ohmic(nd[-1]-na[-1], material, voltage=self.cathode_voltage_V, temperature=c.ambient_K)
        if c.thermal_option == 'both_fixed':
            tl = tr = ThermalBoundary('fixed', c.ambient_K)
        elif c.thermal_option == 'robin_package':
            tl, tr = ThermalBoundary('insulated', c.ambient_K), ThermalBoundary('robin', c.ambient_K, c.heat_transfer_W_m2K)
        else:
            tl, tr = ThermalBoundary('insulated', c.ambient_K), ThermalBoundary('fixed', c.ambient_K)
        photon_flux = c.optical_power_W*(1-c.reflectance)/(c.area*HC/(c.wavelength_nm*1e-9))
        # CV-averaged Beer-Lambert absorption: integrate analytically over each
        # cell so total incident photon accounting is mesh independent.
        boundaries = np.r_[x[0], (x[:-1]+x[1:])/2, x[-1]]
        g = photon_flux*(np.exp(-c.absorption_m_inv*boundaries[:-1])-np.exp(-c.absorption_m_inv*boundaries[1:]))/np.diff(boundaries)
        super().__init__(x, nd, na, left, right, material=material, thermal_left=tl, thermal_right=tr,
                         generation=g, isothermal=c.isothermal, **kwargs)

    def transport_mobilities(self, temperature, electric_field):
        n, p = self.material.mobilities(temperature)
        if self.config.saturation:
            n = n/np.sqrt(1+(n*electric_field/self.config.electron_vsat_m_s)**2)
            p = p/np.sqrt(1+(p*electric_field/self.config.hole_vsat_m_s)**2)
        return n, p

    def fluxes_and_heat(self, y):
        edge, heat = super().fluxes_and_heat(y)
        f = self.fields(y)
        t = f[:, 3]
        e = -np.diff(f[:, 0])/self.dx
        alpha, beta = ionization_coefficients(e, (t[:-1]+t[1:])/2,
            self.config.ionization_law, self.config.ionization_scale if self.config.avalanche else 0.)
        # Both conventional currents follow E in the reverse depleted region.
        # The local |J| model does not resolve carrier energy history/dead space.
        face_generation = (alpha*abs(edge[:, 1])+beta*abs(edge[:, 2]))/Q
        integrated = np.zeros(self.N)
        integrated[:-1] += .5*self.dx*face_generation
        integrated[1:] += .5*self.dx*face_generation
        avalanche = integrated/self.volume
        avalanche_heat = -(Q*self.material.eg(t)+3*KB*t)*avalanche
        photon_energy = HC/(self.config.wavelength_nm*1e-9)
        optical_heat = self.generation*(photon_energy-Q*self.material.eg(t))
        heat['net_pair_rate'] = heat['srh']-avalanche
        heat['avalanche'] = avalanche
        heat['avalanche_heat'] = avalanche_heat
        heat['optical_heat'] = optical_heat
        heat['total'] += avalanche_heat+optical_heat
        return edge, heat

    def initial(self):
        if self.config.reverse_bias_V != 0:
            raise ValueError('Start at zero bias and use voltage continuation')
        # Initialize at the actual contact temperature, then solve the complete
        # four-field problem. This seed is independent of every reference case.
        from fvm_carriers_1d.solver import Model, Boundary
        ni = float(self.material.ni(self.config.ambient_K))
        old = Model(self.x*100, self.nd/1e6, self.na/1e6,
            Boundary('dirichlet', self.left.potential, self.left.electron/1e6, self.left.hole/1e6),
            Boundary('dirichlet', self.right.potential, self.right.electron/1e6, self.right.hole/1e6),
            temperature_K=self.config.ambient_K, intrinsic_cm3=ni/1e6, epsilon_relative=self.material.epsilon_r)
        guess = old.fields(old.initial())
        if self.config.optical_power_W > 0:
            # A bounded photocarrier seed prevents a many-decade injection jump
            # from an equilibrium minority density. This is only an initial
            # guess; every carrier and thermal equation is solved afterwards.
            c = self.config
            flux = c.optical_power_W*(1-c.reflectance)/(c.area*HC/(c.wavelength_nm*1e-9))
            core = c.layer_ends_um[3]*1e-6
            shape = (1-np.exp(-self.x/4e-8))*(1-np.exp(-(self.x[-1]-self.x)/4e-8))
            excess = flux/5e4*shape*np.exp(-np.maximum(self.x-core, 0.)/2e-6)
            guess[:, 1:] += excess[:, None]/1e6
        return self.unknowns(np.column_stack((guess[:, 0], guess[:, 1]*1e6, guess[:, 2]*1e6,
            np.full(self.N, self.config.ambient_K))))

    def diagnostics(self, y, edge, heat):
        r = super().diagnostics(y, edge, heat)
        c = self.config
        j = r['current_mean_A_m2']
        f = self.fields(y)
        r.update(reverse_bias_V=c.reverse_bias_V, optical_power_W=c.optical_power_W,
            current_A=float(j*c.area), terminal_input_W=float(-j*c.reverse_bias_V*c.area),
            peak_field_V_m=float(np.max(abs(np.diff(f[:, 0])/self.dx))),
            avalanche_pairs_per_s=float(np.dot(self.volume, heat['avalanche'])*c.area),
            absorbed_pairs_per_s=float(np.dot(self.volume, self.generation)*c.area),
            optical_excess_heat_W=float(np.dot(self.volume, heat['optical_heat'])*c.area),
            avalanche_pair_energy_W=float(np.dot(self.volume, heat['avalanche_heat'])*c.area),
            closure='steady reduced JE + (Eg + 3kBT)(R_SRH - G_avalanche) + (h nu - Eg)G_opt',
            semiconductor='all InP, complete ionization, Boltzmann; local-field avalanche; no nonlocal, tunneling or transient response')
        return r


def solve_path(config, voltages=None, output=None, tolerance=1e-11, initial_results=None):
    """Adaptive voltage continuation. Failure is logged and propagated, never filled."""
    c = config
    voltages = np.linspace(0, c.reverse_bias_V, int(np.ceil(c.reverse_bias_V/1.))+1) if voltages is None else np.asarray(voltages)
    accepted = []
    previous = initial_results
    if previous is not None:
        last_bias = previous['report']['reverse_bias_V']
    else:
        last_bias = 0.
    trace = []

    def advance(target, depth=0):
        nonlocal previous, last_bias
        d = APDDevice(replace(c, reverse_bias_V=float(target)))
        initial = None
        if previous is not None:
            initial = previous['fields'].copy()
            # Preserve the old positive carriers while updating the potential
            # seed across the active stack, not across the thick neutral substrate.
            potential = previous['fields'][:, 0]
            ramp = np.clip((potential-potential[0])/(potential[-1]-potential[0]), 0., 1.)
            initial[:, 0] += (target-last_bias)*ramp
        try:
            r = d.solve(initial=initial, tolerance=tolerance, max_iterations=120)
        except ConvergenceError as error:
            trace.append(dict(bias=float(target), status='failed_attempt', error=str(error), depth=depth))
            if previous is None or depth >= 8 or abs(target-last_bias) < .005:
                if output:
                    Path(output).mkdir(parents=True, exist_ok=True)
                    (Path(output)/'failure.json').write_text(json.dumps(trace, indent=2))
                raise
            advance((target+last_bias)/2, depth+1)
            return advance(target, depth+1)
        previous, last_bias = r, float(target)
        trace.append(dict(bias=float(target), status='converged', iterations=r['report']['iterations']))
        return d, r

    for target in voltages:
        d, r = advance(float(target))
        accepted.append((d, r))
        if output:
            save_result(r, Path(output)/f'V_{target:06.2f}', asdict(d.config))
    if output:
        (Path(output)/'continuation.json').write_text(json.dumps(trace, indent=2))
    return accepted


def export_case(result, config, path):
    save_result(result, path, asdict(config))
    np.savetxt(Path(path)/'sources.csv', np.column_stack((result['x'], result['heat']['srh'],
        result['heat']['avalanche'], result['heat']['joule'], result['heat']['recombination'],
        result['heat']['avalanche_heat'], result['heat']['optical_heat'], result['heat']['total'])), delimiter=',',
        header='x_m,Rsrh_m-3_s-1,Gavalanche_m-3_s-1,Qjoule_W_m-3,Qsrh_W_m-3,Qavalanche_W_m-3,Qopt_W_m-3,Qtotal_W_m-3', comments='')
