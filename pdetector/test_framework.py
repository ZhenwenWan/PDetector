"""Numerical, model, workflow, persistence and HTTP contract tests."""
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import zipfile
import numpy as np
import torch
from simulator.export import write_json
from .config import DEFAULT,reference,validate
from .physics import fingerprint,solve_curve,currents
from .constraints import fields_to_normalized,normalized_to_unknowns,device_for,NativeConstraints
from .pinn import load,save,update,curve
from .calibrator import prepare
from .inverse import create,step
from .store import Store,ROOT

MODEL=ROOT/'results/pinn/model.zip'


class FrameworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=load(MODEL)
        cls.sample=json.loads((ROOT/'results/dataset/train/0012.json').read_text())
        cls.measurement=json.loads((ROOT/'results/validation/measurement.json').read_text())

    def test_strict_five_layer_config_and_units(self):
        self.assertEqual(len(reference(validate(DEFAULT),0).layers),5)
        d=reference(DEFAULT,0)
        self.assertAlmostEqual(d.layers[2]['thickness_um'],.08)
        for change in [{'mesh_factor':1.5},{'ambient_K':200},{'material':{'name':'GaAs'}},{'voltages_V':[20,10]},{'layer_count':3}]:
            with self.subTest(change=change),self.assertRaises(ValueError):validate(dict(DEFAULT,**change))

    def test_default_parity_with_archived_five_layer_reference(self):
        old=json.loads((ROOT.parent/'reference/results/nominal/convergence.json').read_text())
        np.testing.assert_allclose(self.sample['points'][-1]['current_A'],old['current_A'],rtol=2e-6,atol=1e-11)
        self.assertEqual(self.sample['layers'][-1]['material'],'InP')

    def test_new_adapter_real_zero_bias_solve(self):
        c=dict(deepcopy(DEFAULT),voltages_V=[0.])
        r=solve_curve(c)
        self.assertEqual(r['points'][0]['status'],'converged')
        self.assertLess(r['points'][0]['maximum_residual'],1e-10)
        self.assertLess(r['points'][0]['current_relative_spread'],1e-4)

    def test_explicit_nonconvergence_does_not_become_a_zero_current(self):
        from apd1dsolver.solver import ConvergenceError
        with patch('pdetector.physics.APDDevice.solve',side_effect=ConvergenceError('injected')):
            r=solve_curve(dict(DEFAULT,voltages_V=[0.,1.]))
        self.assertTrue(all(p['current_A'] is None for p in r['points']))
        with self.assertRaises(ConvergenceError):currents(r)

    def native_setup(self):
        c=self.sample['config'];normal=fields_to_normalized(self.sample['profiles'],87.,300.)[3]
        d=device_for(c,c['voltages_V'][3],normal,87.)
        y=normalized_to_unknowns(torch.tensor(normal,dtype=torch.float64),87.,300.)
        log=np.arcsinh(self.sample['points'][3]['current_A']/1e-10)
        return d,y,log,abs(self.sample['points'][3]['current_A'])

    def test_PINN_constraints_are_the_actual_native_residual(self):
        d,y,log,scale=self.native_setup()
        result=NativeConstraints.apply(y,torch.tensor(log),d,scale).numpy()
        np.testing.assert_allclose(result[:-1],np.arcsinh(d.residual(y.numpy())).ravel(),rtol=1e-11,atol=1e-12)

    def test_PINN_custom_adjoint_directional_gradient(self):
        d,y,log,scale=self.native_setup();rng=np.random.default_rng(814)
        y=(y+.0002*torch.tensor(rng.normal(size=y.shape))).requires_grad_()
        log=torch.tensor(log,dtype=torch.float64,requires_grad=True)
        direction=torch.tensor(rng.normal(size=y.shape),dtype=torch.float64);direction/=direction.norm()
        values=NativeConstraints.apply(y,log,d,scale);loss=values.square().sum();loss.backward()
        epsilon=2e-6
        with torch.no_grad():
            a=NativeConstraints.apply(y+epsilon*direction,log,d,scale).square().sum()
            b=NativeConstraints.apply(y-epsilon*direction,log,d,scale).square().sum()
        fd=float((a-b)/(2*epsilon));ad=float((y.grad*direction).sum())
        self.assertTrue(np.isfinite(ad));self.assertGreater(abs(ad),1e-9)
        self.assertLess(abs(fd-ad)/max(abs(fd),1),.01)

    def test_model_roundtrip_is_numeric_only_and_preserves_predictions(self):
        with tempfile.TemporaryDirectory() as out:
            path=save(self.model,out);again=load(path)
            a=self.model.predict_units([[.31,.63]])[0];b=again.predict_units([[.31,.63]])[0]
            np.testing.assert_array_equal(a,b)
            with zipfile.ZipFile(path) as archive:self.assertEqual(set(archive.namelist()),{'metadata.json','arrays.npz'})

    def test_domain_guards_and_stale_physics(self):
        self.assertIsNone(self.model.guard(DEFAULT))
        for update in [{'optical_power_W':1.2e-5},{'n_layer_um':1.5},{'voltages_V':[13.]}]:
            self.assertIsNotNone(self.model.guard(dict(DEFAULT,**update)))
        with patch('pdetector.pinn.fingerprint',return_value='stale'):
            self.assertIn('fingerprint',self.model.guard(DEFAULT))

    def test_missing_model_predictor_falls_back_to_physics(self):
        with patch('pdetector.pinn.solve_curve',return_value={'engine':'physics'}) as physics:
            result=curve(DEFAULT,'nonexistent_pdetector_model.zip')
        self.assertEqual(result['engine'],'physics');self.assertIn('unavailable',result['fallback_reason']);physics.assert_called_once()

    def test_whole_configuration_holdout_and_assimilation_exclusion(self):
        a=self.model.arrays
        self.assertTrue(all(not np.any(np.max(abs(a['train_x']-h),axis=1)<1e-8) for h in a['heldout_x']))
        held=json.loads((ROOT/'results/dataset/heldout/0000.json').read_text())
        with tempfile.TemporaryDirectory() as out,self.assertRaisesRegex(ValueError,'held-out'):
            update(self.model,[held],out)

    def test_calibrator_locks_known_conditions_and_rejects_bad_sigma(self):
        spec=deepcopy(self.measurement)
        spec['conditions']['ionization_scale']=1.
        with self.assertRaisesRegex(ValueError,'locked'):prepare(spec,self.model)
        spec=deepcopy(self.measurement);spec['sigma_A'][0]=0
        with self.assertRaises(ValueError):prepare(spec,self.model)
        spec=deepcopy(self.measurement);spec['config']['optical_power_W']=2e-5
        with self.assertRaisesRegex(ValueError,'compatible'):prepare(spec,self.model)

    def test_inverse_target_contract(self):
        spec=json.loads((ROOT/'examples/target.json').read_text())
        spec['target']['voltages_V']=spec['target']['voltages_V'][:-1]
        with tempfile.TemporaryDirectory() as out,self.assertRaisesRegex(ValueError,'complete verified'):
            create(spec,MODEL,out)

    def test_inverse_pending_update_resumes_without_another_experiment(self):
        with tempfile.TemporaryDirectory() as out:
            path=Path(out)/'campaign.json';write_json(path,{'pending_update':True,'model_path':str(MODEL),'solver_fingerprint':fingerprint()})
            with patch('pdetector.inverse.finish_update',return_value={'resumed':True}),patch('pdetector.inverse.solve_curve') as solve:
                result=step(path)
            self.assertTrue(result['resumed']);solve.assert_not_called()

    def test_catalog_persistence_and_interrupted_job_status(self):
        with tempfile.TemporaryDirectory() as out:
            first=Store(out);key=first.add('cases',{'config':DEFAULT,'name':'saved'})
            job=first.add('jobs',{'status':'running'})
            second=Store(out)
            self.assertEqual(second.get('cases',key)['name'],'saved')
            self.assertEqual(second.get('jobs',job)['status'],'interrupted')
            original=Path.replace;attempts=[]
            def transient_replace(path,target):
                attempts.append(1)
                if len(attempts)==1:raise PermissionError('simulated Windows sync lock')
                return original(path,target)
            with patch.object(Path,'replace',transient_replace):
                second.add('cases',{'config':DEFAULT,'name':'retry succeeded'},'retry')
            self.assertEqual(len(attempts),2)
            self.assertEqual(Store(out).get('cases','retry')['name'],'retry succeeded')

    def test_browser_HTTP_schema_case_save_and_artifact_scope(self):
        from .server import make_server
        (ROOT/'workspace').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/'workspace') as out:
            server=make_server(0,Store(out));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            url=f'http://127.0.0.1:{server.server_port}'
            try:
                with urlopen(url+'/api/schema',timeout=10) as r:body=json.load(r)
                self.assertEqual(body['framework'],'PDetector');self.assertEqual(len(body['layers']),5)
                req=Request(url+'/api/cases',data=json.dumps({'name':'test case','config':DEFAULT}).encode(),headers={'Content-Type':'application/json'})
                with urlopen(req,timeout=10) as r:self.assertEqual(r.status,201)
                with self.assertRaises(HTTPError):urlopen(url+'/files/../../README.md',timeout=10)
            finally:server.shutdown();server.server_close();server.executor.shutdown(wait=True);thread.join(timeout=3)


if __name__=='__main__':unittest.main()
