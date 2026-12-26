"""Round-2 correctness regressions using fixed observations and real model guards."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from . import calibrator,fabrication
from .pinn import load
from .workspaces import solve_curve,currents

ROOT=Path(__file__).resolve().parents[1]
MODEL=ROOT/'pdetector/results/one_layer/model/model.zip'
R1=ROOT/'validation/one_layer/evidence/calibrator'


class CalibrationR2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.directory=Path(cls.temp.name)
        cls.model=load(MODEL);cls.results={}
        for sid in ('C01','C03','C14'):
            spec=json.loads((R1/sid/'measurement.json').read_text())
            cls.results[sid]=calibrator.fit(spec,MODEL,cls.directory/sid,starts=4,progress=lambda _:None)

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_weights_do_not_depend_on_initial_guess(self):
        spec=json.loads((R1/'C01/measurement.json').read_text())
        for unknown in spec['unknowns']:
            a,b=unknown['bounds'];unknown['initial']=a+.85*(b-a)
        repeated=calibrator.fit(spec,MODEL,self.directory/'repeat',starts=4,progress=lambda _:None)
        original=self.results['C01']
        np.testing.assert_array_equal(original['effective_sigma_A'],repeated['effective_sigma_A'])
        self.assertEqual(original['uncertainty_budget'],repeated['uncertainty_budget'])
        self.assertLess(max(abs(np.array(original['fitted_current_A'])-repeated['fitted_current_A'])),1e-10)

    def test_validation_budget_preserves_zero_current_floor(self):
        budget=calibrator.emulator_error_budget(self.model,[0]*6,self.model.meta['base_config']['voltages_V'])
        np.testing.assert_allclose(budget['relative_component_A'],np.array(budget['validation_relative_rms'])*1e-10,rtol=1e-14)
        self.assertGreater(budget['relative_component_A'][0],0)
        expected=np.hypot(np.maximum(budget['validation_absolute_rms_A'],budget['relative_component_A']),budget['validation_ensemble_rms_A'])
        np.testing.assert_allclose(budget['emulator_sigma_A'],expected,rtol=1e-14)

    def test_correlation_warning_does_not_replace_identifiability(self):
        result=self.results['C03']
        self.assertTrue(result['high_correlation']);self.assertTrue(result['ill_conditioned'])
        self.assertEqual(result['scaled_jacobian_rank'],2)
        self.assertFalse(result['non_unique'])
        self.assertEqual(result['status'],'identified')
        self.assertTrue(result['identifiability_warnings'])

    def test_boundary_and_nonunique_flags_coexist(self):
        result=self.results['C14']
        self.assertTrue(result['bound_limited']);self.assertTrue(result['non_unique'])
        self.assertEqual(result['status'],'non_unique')


class FabricationR2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=load(MODEL);cls.base=cls.model.meta['base_config']
        cls.target=currents(solve_curve(dict(cls.base,doping_cm3=1.023e14,mobility_scale=1.017)))

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.directory=Path(self.temp.name)
        self.spec={'config':self.base,'target':{'voltages_V':self.base['voltages_V'],'current_A':self.target.tolist()},
            'budget':2,'measurement_plan':{'relative_sigma':.01,'absolute_floor_A':1e-10}}
        self.path=self.directory/'campaign.json'
        fabrication.create(self.spec,MODEL,self.directory)

    def tearDown(self):self.temp.cleanup()

    def test_latent_and_planned_observation_uncertainty_are_distinct(self):
        state=fabrication.propose(self.path);p=state['pending']
        expected=fabrication.forecast_covariance(state,1)+np.diag(np.array(state['process_scatter_unit'])**2)
        np.testing.assert_allclose(p['predictive_covariance_unit'],expected)
        instrument=np.maximum(abs(np.array(p['predicted_current_A']))*.01,1e-10)
        np.testing.assert_allclose(p['planned_instrument_sigma_A'],instrument)
        np.testing.assert_allclose(p['observation_predictive_sigma_A'],np.hypot(p['latent_predictive_sigma_A'],instrument))
        self.assertEqual(p['predictive_sigma_A'],p['latent_predictive_sigma_A'])
        self.assertEqual(p['predictive_sigma_kind'],'latent_device')

    def test_accepted_baseline_calibration_is_not_an_applied_update(self):
        state=fabrication.propose(self.path,use_feedback=False);p=state['pending']
        actual=dict(p['nominal_config'],mobility_scale=p['nominal_config']['mobility_scale']+.02)
        clean=currents(solve_curve(actual));sigma=np.maximum(abs(clean)*.01,1e-10)
        m={'proposal_id':p['proposal_id'],'experiment_id':'baseline-audit',
            'provenance':{'kind':'synthetic_measurement','source_id':'R2-regression'},
            'voltages_V':self.base['voltages_V'],'current_A':clean.tolist(),'sigma_A':sigma.tolist(),
            'conditions':{'ambient_K':300,'wavelength_nm':650},
            'material_measurements':{'mobility_scale':{'value':actual['mobility_scale'],'sigma':.002}}}
        result=fabrication.ingest(self.path,m);entry=result['experiments'][0]
        self.assertTrue(entry['calibration_accepted']);self.assertFalse(entry['feedback_update_applied'])
        self.assertFalse(entry['update_accepted']);self.assertEqual(result['feedback_update_applied_count'],0)
        self.assertEqual(result['calibration_accepted_count'],1)
        self.assertEqual(result['bias_mean_unit'],state['bias_mean_unit'])
        self.assertEqual(result['bias_covariance_unit'],state['bias_covariance_unit'])
        np.testing.assert_allclose(entry['conditional_observation_sigma_A'],np.hypot(p['latent_predictive_sigma_A'],sigma))

    def test_elapsed_drift_forecast_grows_without_mutating_rejected_prior(self):
        state=fabrication.read(self.path);prior=deepcopy(state['bias_covariance_unit'])
        first=fabrication.forecast_covariance(state,1);third=fabrication.forecast_covariance(state,3)
        np.testing.assert_allclose(third-first,2*np.diag(np.array(state['process_drift_unit'])**2))
        self.assertEqual(state['bias_covariance_unit'],prior)

    def test_invalid_assumptions_and_expected_outside_domain_are_rejected(self):
        for mutation in ({'process_drift_unit':[-.1,.01]},{'process_scatter_unit':[.1]},
            {'measurement_plan':{'relative_sigma':.01,'absolute_floor_A':0}}):
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                fabrication.create(dict(self.spec,**mutation),MODEL,self.directory/'bad')
        state=fabrication.read(self.path);state['bias_mean_unit']=[2.,2.];fabrication.save(self.path,state)
        before=self.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'outside frozen surrogate domain'):
            fabrication.propose(self.path,design={k:self.base[k] for k in self.model.meta['domain']})
        self.assertEqual(self.path.read_bytes(),before)


if __name__=='__main__':unittest.main()
