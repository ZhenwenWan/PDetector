"""Numerical integration checks and workflow failure/identifiability contracts."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from .config import DEFAULT, validate
from .physics import LayeredDevice, solve_curve, currents, fingerprint, ConvergenceError
from .export import write_json, export_curve
from .surrogate import predict, guard
from .calibrate import prepare, fit


class WorkflowTests(unittest.TestCase):
    def test_input_contract_rejects_unsupported_and_invalid_inputs(self):
        for update in [{'ambient_K': 250}, {'nodes_per_layer': 24.5}, {'avalanche': 1},
                       {'optical_power_W': -1}, {'voltages_V': [2, 1]}, {'voltages_V': [float('nan')]}, {'typo': 1}]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                validate(dict(deepcopy(DEFAULT), **update))
        c = deepcopy(DEFAULT); c['layers'][0]['material'] = 'InGaAs'
        with self.assertRaises(ValueError): validate(c)
        c = deepcopy(DEFAULT); c['layers'].reverse()
        with self.assertRaises(ValueError): validate(c)

    def test_layer_adapter_polarity_mesh_and_photon_budget(self):
        d = LayeredDevice(DEFAULT, 10.)
        from reference.model import HC
        from apd1dsolver.solver import KB, Q
        vt = KB*DEFAULT['ambient_K']/Q
        ni = d.material.ni(DEFAULT['ambient_K'])
        anode = d.left.potential-vt*np.log(d.left.electron/ni)
        cathode = d.right.potential-vt*np.log(d.right.electron/ni)
        self.assertAlmostEqual(cathode-anode, 10., places=10)
        self.assertEqual(len(d.x), 3*DEFAULT['nodes_per_layer']+1)
        # A steep doping interface needs smaller cells at layer ends than in
        # the layer interior; catch an accidentally inverted mesh map.
        self.assertLess(d.dx[0], d.dx[DEFAULT['nodes_per_layer']//2])
        fine_config = dict(deepcopy(DEFAULT), nodes_per_layer=128)
        fine = LayeredDevice(fine_config, 10.)
        np.testing.assert_allclose(fine.x[::2], d.x, rtol=1e-13, atol=1e-18)
        photons = DEFAULT['optical_power_W']*(1-DEFAULT['reflectance'])/(d.config.area*HC/(DEFAULT['wavelength_nm']*1e-9))
        self.assertAlmostEqual(np.dot(d.volume, d.generation)/(photons*(1-np.exp(-DEFAULT['absorption_m_inv']*d.x[-1]))), 1., places=12)

    def test_three_layer_real_solve_has_conservative_current(self):
        c = deepcopy(DEFAULT); c['nodes_per_layer'] = 32; c['voltages_V'] = [0., 10.]
        r = solve_curve(c)
        self.assertTrue(np.isfinite(currents(r)).all())
        self.assertTrue(all(p['maximum_residual'] <= 1e-10 for p in r['points']))
        self.assertEqual(len(r['profiles']), 2)
        for p in r['profiles']:
            self.assertTrue(np.all(np.asarray(p['electron_m3']) > 0))
            d = LayeredDevice(c, p['voltage_V'])
            y = d.unknowns(np.column_stack([p[k] for k in ('potential_V', 'electron_m3', 'hole_m3', 'temperature_K')]))
            edge, heat = d.fluxes_and_heat(y)
            self.assertLess(d.diagnostics(y, edge, heat)['current_relative_spread'], 1e-4)

    def test_nonconvergence_is_unavailable_in_json_csv_and_plot(self):
        c = deepcopy(DEFAULT); c['voltages_V'] = [0., 1.]
        with patch.object(LayeredDevice, 'solve', side_effect=ConvergenceError('injected failure')):
            r = solve_curve(c)
        self.assertEqual([p['current_A'] for p in r['points']], [None, None])
        with self.assertRaises(ConvergenceError): currents(r)
        with tempfile.TemporaryDirectory() as out:
            export_curve(r, out)
            self.assertIn('nonconverged', (Path(out)/'iv.csv').read_text())
            self.assertNotIn('NaN', (Path(out)/'result.json').read_text())

    def test_surrogate_guard_all_inputs_and_stale_sources(self):
        c = validate(DEFAULT)
        artifact = {'format': 1, 'validated': True, 'acceptance_agreed': True,
            'base_config': c, 'domain': {'ionization_scale': [.9, 1.1]}, 'solver_fingerprint': fingerprint()}
        self.assertIsNone(guard(c, artifact))
        for change in [{'ionization_scale': 1.2}, {'ambient_K': 310}, {'voltages_V': [12.]}]:
            self.assertIsNotNone(guard(dict(c, **change), artifact))
        artifact['solver_fingerprint'] = 'stale'
        self.assertIn('fingerprint', guard(c, artifact))
        artifact['validated'] = False
        self.assertIsNotNone(guard(c, artifact))

    def test_missing_model_falls_back_to_physics(self):
        with patch('simulator.surrogate.solve_curve', return_value={'engine': 'physics'}) as solver:
            r = predict(DEFAULT, 'does-not-exist.json')
        self.assertEqual(r['engine'], 'physics')
        self.assertIn('unavailable', r['fallback_reason'])
        solver.assert_called_once()

    def measurement(self, unknowns):
        return {'config': deepcopy(DEFAULT), 'conditions': {'ambient_K': 300., 'wavelength_nm': 800.},
            'voltages_V': [0., 10., 20., 40., 70., 85.], 'current_A': [0.]*6, 'sigma_A': [1e-8]*6, 'unknowns': unknowns}

    def test_calibration_rejects_locked_unknown_and_bad_uncertainty(self):
        m = self.measurement([{'name': 'ambient_K', 'bounds': [298., 330.]}, {'name': 'ionization_scale', 'bounds': [.8, 1.2]}])
        with self.assertRaises(ValueError): prepare(m)
        m['unknowns'][0] = {'name': 'optical_power_W', 'bounds': [0., 2e-5]}
        m['sigma_A'][1] = 0
        with self.assertRaises(ValueError): prepare(m)

    def test_calibration_flags_exact_power_reflectance_degeneracy(self):
        m = self.measurement([{'name': 'optical_power_W', 'bounds': [5e-6, 2e-5]}, {'name': 'reflectance', 'bounds': [.1, .6]}])
        def exact(c):
            v = np.asarray(c['voltages_V'])
            y = -c['optical_power_W']*(1-c['reflectance'])*(1+v/80)
            return {'points': [{'status': 'converged', 'current_A': float(i)} for i in y]}
        m['current_A'] = [p['current_A'] for p in exact(dict(m['config'], voltages_V=m['voltages_V']))['points']]
        with tempfile.TemporaryDirectory() as out, patch('simulator.calibrate.solve_curve', side_effect=exact):
            r = fit(m, out, starts=2, max_nfev=25)
        self.assertTrue(r['non_unique'])
        self.assertLess(r['scaled_jacobian_rank'], 2)
        self.assertIn('power meter', r['second_measurement'])
        self.assertTrue(r['physics_rechecked'])

    def test_calibration_recovers_identifiable_two_parameter_model(self):
        m = self.measurement([{'name': 'optical_power_W', 'bounds': [5e-6, 2e-5]}, {'name': 'ionization_scale', 'bounds': [.8, 1.2]}])
        def exact(c):
            v = np.asarray(c['voltages_V'])/85
            y = -c['optical_power_W']*(1+c['ionization_scale']*v**3)
            return {'points': [{'status': 'converged', 'current_A': float(i)} for i in y]}
        truth = dict(m['config'], voltages_V=m['voltages_V'], optical_power_W=1.3e-5, ionization_scale=1.08)
        m['current_A'] = [p['current_A'] for p in exact(truth)['points']]
        with tempfile.TemporaryDirectory() as out, patch('simulator.calibrate.solve_curve', side_effect=exact):
            r = fit(m, out, starts=2)
        self.assertEqual(r['status'], 'identified')
        self.assertAlmostEqual(r['parameters']['ionization_scale']['value'], 1.08, places=5)
        self.assertAlmostEqual(r['parameters']['optical_power_W']['value']/1.3e-5, 1., places=5)


if __name__ == '__main__':
    unittest.main()
