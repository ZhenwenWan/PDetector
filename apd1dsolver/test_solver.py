"""Physical/continuum regression tests, independent of stored result files."""
import unittest
import numpy as np
from .solver import Material, Device, Contact, ThermalBoundary, Q, ConvergenceError
from .validation import exact_resistor, manufactured
from .cases import build, sweep


class CoupledSolverTests(unittest.TestCase):
    def test_exact_self_heating_and_current(self):
        for robin, nonuniform in ((False, False), (True, False), (True, True)):
            with self.subTest(robin=robin, nonuniform=nonuniform):
                _, r, exact, current = exact_resistor(41, robin, nonuniform)
                np.testing.assert_allclose(r['fields'][:, 3], exact[:, 3], atol=2e-7, rtol=0)
                np.testing.assert_allclose(r['fluxes'][:, 1]+r['fluxes'][:, 2], current, rtol=1e-9)
                self.assertLess(r['report']['lattice_balance_relative'], 1e-7)

    def test_continuum_four_field_second_order(self):
        errors = np.array([manufactured(n)[3] for n in (21, 41, 81)])
        self.assertTrue(np.all(np.log2(errors[:-1]/errors[1:]) > 1.85))

    def test_zero_bias_built_in_equilibrium(self):
        d = build(dict(nodes=81, length_m=2e-6, junction=dict(doping_m3=1e21, width_m=1e-7)))
        r = d.solve(tolerance=1e-12)
        self.assertGreater(np.ptp(r['fields'][:, 0]), .8)
        self.assertLess(np.max(abs(r['fluxes'][:, 1:3])), 1e-4)
        np.testing.assert_allclose(r['fields'][:, 1]*r['fields'][:, 2], d.material.ni(300.)**2, rtol=1e-8)

    def test_junction_pair_balance_and_current(self):
        d, r, _ = sweep(dict(nodes=81, length_m=2e-6, junction=dict(doping_m3=1e21, width_m=1e-7)), np.linspace(0, .8, 9))[-1]
        self.assertLess(r['report']['current_relative_spread'], 1e-4)
        self.assertGreater(r['heat']['srh'].max(), 1e20)
        self.assertLess(max(abs(np.array(r['report']['carrier_balance_A_m2']))), 1e-4)

    def test_insulated_end_exact_heat_solution(self):
        d, _, exact, current = exact_resistor(41)
        dd = Device(d.x, d.nd, d.na, d.left, d.right, material=d.material, thermal_right=ThermalBoundary('insulated'))
        length = d.x[-1]
        heat = -current/length
        expected = 300+heat*(2*length*d.x-d.x**2)/(2*d.material.kappa)
        r = dd.solve(exact, tolerance=1e-12)
        np.testing.assert_allclose(r['fields'][:, 3], expected, atol=1e-6, rtol=0)
        self.assertEqual(r['report']['heat_outflow_W_m2'][1], 0.)
        self.assertLess(r['report']['lattice_balance_relative'], 1e-7)

    def test_external_pair_generation_sign_and_charge_conservation(self):
        m = Material(srh=False)
        contact = Contact.ohmic(0., m)
        x = np.linspace(0, 1e-6, 51)
        d = Device(x, 0., 0., contact, contact, material=m, generation=1e21)
        r = d.solve(tolerance=1e-12)
        jn, jp = r['fluxes'][:, 1], r['fluxes'][:, 2]
        expected = -Q*1e21*np.sum(d.volume[1:-1])
        self.assertAlmostEqual((jn[-1]-jn[0])/expected, 1., places=6)
        self.assertAlmostEqual((jp[-1]-jp[0])/expected, -1., places=6)
        self.assertLess(np.ptp(jn+jp), 1e-7)

    def test_temperature_feedback_reduces_resistor_current(self):
        config = dict(nodes=41, length_m=1e-4, donors_m3=2e22)
        hot = sweep(config, np.linspace(0, 2.5, 6))[-1][1]
        cold = sweep(dict(config, isothermal=True), np.linspace(0, 2.5, 6))[-1][1]
        self.assertGreater(hot['fields'][:, 3].max(), 310.)
        self.assertLess(abs(hot['report']['current_mean_A_m2']/cold['report']['current_mean_A_m2']), .99)
        self.assertFalse(cold['report']['lattice_balance_enforced'])

    def test_independent_jacobian_direction(self):
        d, r, _, _ = manufactured(11)
        y = r['unknowns']
        v = np.random.default_rng(42).normal(size=y.shape)
        step = 2e-7
        fd = (d.residual(y+step*v)-d.residual(y-step*v))/(2*step)
        jv = (d.jacobian(y)@v.ravel()).reshape(y.shape)
        self.assertLess(np.linalg.norm(jv-fd)/np.linalg.norm(fd), 2e-6)

    def test_invalid_inputs_and_thermal_gauge(self):
        for bad in (dict(mu_n=0.), dict(kappa=-1.), dict(ni_300=float('nan'))):
            with self.assertRaises(ValueError):
                Material(**bad)
        with self.assertRaises(ValueError):
            Contact(0., -1., 1.)
        with self.assertRaises(ValueError):
            build(dict(nodes=3, thermal_left=dict(kind='insulated'), thermal_right=dict(kind='insulated')))
        with self.assertRaises(ValueError):
            build(dict(nodes=3, donor_m3=1e21))
        with self.assertRaises(ValueError):
            build(dict(mesh_m=[0., 1e-6, 1e-6]))

    def test_nonconvergence_is_explicit(self):
        d, _, exact, _ = manufactured(11)
        exact[:, 0] += .02
        with self.assertRaises(ConvergenceError):
            d.solve(exact, max_iterations=0)


if __name__ == '__main__':
    unittest.main()
