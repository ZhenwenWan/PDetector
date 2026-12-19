"""Independent limiting cases and parameter validity for the Reference subtask."""
import unittest
from dataclasses import replace
import numpy as np
from .model import ReferenceConfig, APDDevice, mesh, doping, ionization_coefficients, solve_path
from .validation import analytic_uniform_avalanche, uniform_avalanche_bvp, depleted_reference


class ReferenceTests(unittest.TestCase):
    def test_reverse_bias_is_cathode_high_with_builtin_offset(self):
        from apd1dsolver.solver import KB, Q
        for temperature in [300.,320.]:
            builtin=None
            for voltage in [0.,1.,85.]:
                with self.subTest(temperature=temperature,voltage=voltage):
                    d=APDDevice(ReferenceConfig(ambient_K=temperature,reverse_bias_V=voltage))
                    vt=KB*temperature/Q;ni=d.material.ni(temperature)
                    anode=d.left.potential-vt*np.log(d.left.electron/ni)
                    cathode=d.right.potential-vt*np.log(d.right.electron/ni)
                    self.assertGreater(d.left.hole,d.left.electron)
                    self.assertGreater(d.right.electron,d.right.hole)
                    self.assertAlmostEqual(anode,0.,places=12)
                    self.assertAlmostEqual(cathode,voltage,places=12)
                    drop=d.right.potential-d.left.potential
                    if voltage==0.:builtin=drop
                    self.assertGreater(builtin,0.)
                    self.assertAlmostEqual(drop,builtin+voltage,places=12)

    def test_tabulated_ionization_and_temperature_direction(self):
        an,ap=ionization_coefficients(np.array([0.,4e7,4e7]),np.array([298.,298.,373.]))
        self.assertEqual(an[0],0.);self.assertEqual(ap[0],0.)
        self.assertAlmostEqual(an[1]/(9.2e8*np.exp(-3.44e8/4e7)),1.,places=12)
        self.assertAlmostEqual(ap[1]/(4.3e8*np.exp(-2.72e8/4e7)),1.,places=12)
        self.assertLess(an[2],an[1]);self.assertLess(ap[2],ap[1])

    def test_independent_avalanche_limit_including_equal_coefficients(self):
        for a,b in [(0.,0.),(2e5,5e5),(5e5,5e5),(1e5,8e5)]:
            actual,sol=uniform_avalanche_bvp(a,b,1e-6,1.)
            self.assertTrue(sol.success)
            self.assertAlmostEqual(actual/analytic_uniform_avalanche(a,b,1e-6,1.),1.,places=6)
        self.assertAlmostEqual(analytic_uniform_avalanche(5e5,5e5,1e-6,1.)/1e-6,2.,places=12)

    def test_five_layers_and_nested_mesh(self):
        c=ReferenceConfig();coarse=mesh(c);fine=mesh(replace(c,mesh_factor=2))
        self.assertEqual(len(c.layers),5)
        self.assertAlmostEqual(c.layers[2]['thickness_um'],.08)
        np.testing.assert_allclose(fine[::2],coarse,rtol=1e-13,atol=1e-18)
        nd,na=doping(np.array([0.,.4e-6,1.4e-6,100e-6]),c)
        self.assertLess(nd[0]-na[0],0);self.assertGreater(nd[-1]-na[-1],0)
        self.assertTrue(np.all(nd>=0) and np.all(na>=0))

    def test_photon_budget_matches_analytic_absorption(self):
        from .model import HC
        c=ReferenceConfig();d=APDDevice(c)
        photons=c.optical_power_W*(1-c.reflectance)/(c.area*HC/(c.wavelength_nm*1e-9))
        exact=photons*(1-np.exp(-c.absorption_m_inv*d.x[-1]))
        self.assertAlmostEqual(np.dot(d.volume,d.generation)/exact,1.,places=12)

    def test_depletion_independent_equations_close(self):
        r=depleted_reference(ReferenceConfig())
        self.assertTrue(r['converged']);self.assertLess(r['residual'],1e-5)
        self.assertGreater(r['peak_field_V_m'],3e7)

    def test_saturated_drift_speed_has_expected_bound(self):
        c=ReferenceConfig();d=APDDevice(c)
        field=np.array([0.,1e5,1e9]);t=np.full(3,300.)
        mn,mp=d.transport_mobilities(t,field)
        self.assertTrue(np.all(mn*field<c.electron_vsat_m_s))
        self.assertTrue(np.all(mp*field<c.hole_vsat_m_s))
        self.assertAlmostEqual(mn[0],.5)

    def test_invalid_reference_parameters_are_rejected(self):
        for p in [dict(transition_um=0),dict(optical_power_W=-1),dict(reflectance=1),dict(mesh_factor=1.5),dict(ambient_K=200)]:
            with self.assertRaises(ValueError):ReferenceConfig(**p)
        with self.assertRaises(ValueError):APDDevice(ReferenceConfig(reverse_bias_V=1)).initial()
        with self.assertRaises(ValueError):APDDevice(ReferenceConfig(wavelength_nm=1550))
        with self.assertRaises(ValueError):APDDevice(ReferenceConfig(material=dict(temperature_min=250)))


if __name__=='__main__':unittest.main()
