"""Uniform-slab physics, workflow compatibility, and workspace API isolation."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import numpy as np
from apd1dsolver.solver import Q,ConvergenceError
from .workspaces import (ONE_DEFAULT,ONE_DOMAIN,DEFAULT,validate,validate_domain,
                         device,solve_curve,currents,fingerprint,schema)
from .store import Store,ROOT


class UniformPhysicsTests(unittest.TestCase):
    def test_strict_schema_and_no_hidden_layers(self):
        c=validate(ONE_DEFAULT);d=device(c,0)
        self.assertEqual(len(schema('one_layer')['layers']),1)
        self.assertTrue(np.all(d.nd==c['doping_cm3']*1e6))
        self.assertTrue(np.all(d.na==0))
        self.assertAlmostEqual(d.x[-1],c['thickness_um']*1e-6)
        for change in [{'workspace':'unknown'},{'p_layer_um':.5},{'thickness_um':0},
                       {'doping_cm3':True},{'doping_type':'pn'},{'voltages_V':[0,85]},
                       {'voltages_V':[.2,.1]},{'mesh_factor':1.5},{'avalanche':1},
                       {'material':{'name':'GaAs'}},{'mobility_scale':float('nan')}]:
            with self.subTest(change=change),self.assertRaises(ValueError):validate(dict(c,**change))

    def test_domains_are_workspace_specific(self):
        self.assertEqual(validate_domain(ONE_DEFAULT,ONE_DOMAIN),ONE_DOMAIN)
        for domain in [{'n_layer_um':[1,2]},{'doping_cm3':[1e10,1e14]},{'mesh_factor':[1,2]}]:
            with self.assertRaises(ValueError):validate_domain(ONE_DEFAULT,domain)

    def test_dark_ohmic_current_matches_analytic_for_both_polarities(self):
        for kind in ('n','p'):
            c=dict(ONE_DEFAULT,doping_type=kind,optical_power_W=0.,saturation=False,voltages_V=[0.,.1])
            r=solve_curve(c);d=device(c,.1)
            conductivity=Q*(d.material.mu_n*d.left.electron+d.material.mu_p*d.left.hole)
            expected=-conductivity*.1/d.x[-1]*d.config.area
            self.assertLess(abs(currents(r)[0]),1e-12)
            self.assertAlmostEqual(currents(r)[1]/expected,1.,places=7)
            self.assertLess(r['points'][1]['current_relative_spread'],1e-7)

    def test_default_optical_curve_and_mesh_refinement(self):
        c=dict(ONE_DEFAULT,voltages_V=[0.,.2])
        a=solve_curve(c);b=solve_curve(dict(c,mesh_factor=2))
        self.assertTrue(all(p['maximum_residual']<1e-10 for p in a['points']))
        self.assertTrue(all(min(p['electron_m3'])>0 and min(p['hole_m3'])>0 for p in a['profiles']))
        np.testing.assert_allclose(currents(a)[1:],currents(b)[1:],rtol=2e-4)
        d=device(c,0)
        from reference.model import HC
        expected=c['optical_power_W']*(1-c['reflectance'])/(HC/(c['wavelength_nm']*1e-9))*(1-np.exp(-c['absorption_m_inv']*d.x[-1]))
        self.assertAlmostEqual(float(np.dot(d.volume,d.generation)*d.config.area)/expected,1.,places=12)

    def test_thermal_mode_and_native_constraint_route(self):
        c=dict(ONE_DEFAULT,isothermal=False,voltages_V=[0.,.1])
        r=solve_curve(c)
        self.assertEqual(len(r['profiles']),2);currents(r)
        self.assertGreaterEqual(r['points'][-1]['peak_temperature_K'],300.)
        from .constraints import fields_to_normalized,device_for
        f=fields_to_normalized(r['profiles'],2.1,300.)
        d=device_for(c,.1,f[-1],2.1)
        self.assertEqual(d.N,81);self.assertEqual(d.config.workspace,'one_layer')
        self.assertTrue(np.all(d.nd==1e20))

    def test_failed_points_remain_unavailable(self):
        with patch('pdetector.one_layer.UniformDevice.solve',side_effect=ConvergenceError('injected')):
            r=solve_curve(dict(ONE_DEFAULT,voltages_V=[0.]))
        self.assertIsNone(r['points'][0]['current_A']);self.assertIsNone(r['profiles'][0])
        with self.assertRaises(ConvergenceError):currents(r)

    def test_fingerprints_preserve_legacy_and_separate_uniform(self):
        from .physics import fingerprint as original
        self.assertEqual(fingerprint(DEFAULT),original())
        self.assertNotEqual(fingerprint(ONE_DEFAULT),fingerprint(DEFAULT))
        from .pinn import load
        legacy=load(ROOT/'results/pinn/model.zip')
        self.assertIsNone(legacy.guard(DEFAULT))
        self.assertIsNotNone(legacy.guard(ONE_DEFAULT))


class WorkspaceHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from .server import make_server
        (ROOT/'workspace').mkdir(exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'workspace')
        cls.server=make_server(0,Store(cls.temp.name));cls.url=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.server.executor.shutdown();cls.temp.cleanup()

    def get(self,path):
        with urlopen(self.url+path) as r:return json.load(r)

    def post(self,path,value):
        req=Request(self.url+path,json.dumps(value).encode(),{'Content-Type':'application/json'})
        with urlopen(req) as r:return json.load(r)

    def test_schema_and_catalog_isolation(self):
        self.assertEqual(len(self.get('/api/schema')['layers']),5)
        self.assertEqual(len(self.get('/api/schema?workspace=one_layer')['layers']),1)
        one=self.get('/api/catalog?workspace=one_layer');five=self.get('/api/catalog')
        self.assertIn('uniform',one['cases']);self.assertNotIn('reference',one['cases'])
        self.assertTrue(Path(one['campaigns']['one_layer']['path']).is_relative_to(self.server.store.root))
        copied=json.loads(Path(one['campaigns']['one_layer']['path']).read_text())
        from .inverse import resolve_model
        self.assertTrue(resolve_model(copied['model_path']).is_file())
        self.assertNotEqual(Path(one['campaigns']['one_layer']['path']),ROOT/'results/one_layer/campaign/campaign.json')
        self.assertIn('reference',five['cases']);self.assertNotIn('uniform',five['cases'])
        for group in one:
            self.assertFalse(set(one[group])&set(five[group]))
        with self.assertRaises(HTTPError):self.get('/api/schema?workspace=unknown')

    def test_save_reload_tags_the_workspace(self):
        key=self.post('/api/cases',{'name':'uniform saved','config':ONE_DEFAULT})['id']
        self.assertIn(key,self.get('/api/catalog?workspace=one_layer')['cases'])
        self.assertNotIn(key,self.get('/api/catalog')['cases'])
        restored=Store(self.temp.name)
        self.assertEqual(restored.get('cases',key)['config'],validate(ONE_DEFAULT))

    def test_cross_workspace_model_dataset_and_campaign_rejected_before_queue(self):
        for payload in [dict(action='solve',config=ONE_DEFAULT),
                        dict(action='predict',config=ONE_DEFAULT,workspace='one_layer',model_id='bundled'),
                        dict(action='train',workspace='one_layer',dataset_id='bundled'),
                        dict(action='campaign_step',workspace='one_layer',campaign_id='demonstration')]:
            with self.subTest(action=payload['action']),self.assertRaises(HTTPError) as caught:
                self.post('/api/jobs',payload)
            self.assertEqual(caught.exception.code,400)


class DeliveredWaferWorkflowTests(unittest.TestCase):
    def test_accepted_model_is_guarded_and_independently_verified(self):
        from .pinn import load
        path=ROOT/'results/one_layer';model=load(path/'model/model.zip')
        self.assertTrue(model.meta['validated']);self.assertIsNone(model.guard(ONE_DEFAULT))
        self.assertIsNotNone(model.guard(DEFAULT))
        verification=json.loads((path/'verification/verification.json').read_text())
        self.assertEqual(verification['prediction_engine'],'PINN')
        self.assertEqual(verification['sample_scope'],'out-of-sample')
        self.assertLess(verification['curve_error']['maximum_relative'],.05)

    def test_calibration_and_campaign_have_independent_physics_evidence(self):
        path=ROOT/'results/one_layer'
        fit=json.loads((path/'calibration/fit.json').read_text())
        self.assertLess(fit['physics_vs_measurement']['rms_relative'],.02)
        self.assertLess(abs(fit['parameters']['doping_cm3']['value']/1.035e14-1),.02)
        state=json.loads((path/'campaign/campaign.json').read_text())
        self.assertGreaterEqual(len(state['experiments']),2)
        self.assertEqual(len(state['history']),len(state['experiments']))
        self.assertTrue(all(e['config']['workspace']=='one_layer' for e in state['experiments']))
        self.assertLess(state['history'][-1]['best_observed_rms'],.02)
        for e in state['experiments']:
            curve=json.loads((path/'campaign'/e['curve_file']).read_text())
            self.assertEqual(curve['engine'],'physics');currents(curve)
