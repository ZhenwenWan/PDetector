"""Measured feedback regressions: observable boundary, rollback and browser jobs."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import numpy as np
from . import fabrication
from .pinn import load
from .workspaces import solve_curve,currents

ROOT=Path(__file__).resolve().parent
MODEL=ROOT/'results/one_layer/model/model.zip'


class FabricationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=load(MODEL);cls.base=cls.model.meta['base_config']
        cls.target=solve_curve(dict(cls.base,doping_cm3=1.023e14,mobility_scale=1.017),progress=lambda _:None)

    def setUp(self):
        (ROOT/'workspace').mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'workspace');self.directory=Path(self.temp.name)
        self.spec={'config':self.base,'target':{'voltages_V':self.base['voltages_V'],'current_A':currents(self.target).tolist()},
            'options':{'doping_cm3':[.92e14,1.08e14],'mobility_scale':[.92,1.08]},'budget':2}
        self.path=self.directory/'campaign.json';fabrication.create(self.spec,MODEL,self.directory)

    def tearDown(self):self.temp.cleanup()

    def observation(self,state,prior=True):
        p=state['pending'];c=dict(p['nominal_config']);c['doping_cm3']+=.02e14;c['mobility_scale']+=.025
        clean=currents(solve_curve(c,progress=lambda _:None));sigma=np.maximum(abs(clean)*.01,1e-10)
        m={'proposal_id':p['proposal_id'],'experiment_id':'independent-wafer-1',
            'provenance':{'kind':'synthetic_measurement','source_id':'regression-native-factory'},
            'voltages_V':c['voltages_V'],'current_A':clean.tolist(),'sigma_A':sigma.tolist(),
            'conditions':{'ambient_K':300,'wavelength_nm':650}}
        if prior:m['material_measurements']={'mobility_scale':{'value':c['mobility_scale'],'sigma':.002}}
        return m

    def test_strict_observable_schema_and_conditions_leave_state_unchanged(self):
        state=fabrication.propose(self.path);m=self.observation(state);before=self.path.read_bytes()
        for mutation in ({'realized_config':state['base_config']},{'profiles':[]},{'conditions':{'ambient_K':301,'wavelength_nm':650}},
                         {'proposal_id':'wrong'},{'sigma_A':[0]*6},{'current_A':[float('nan')]*6}):
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):fabrication.ingest(self.path,dict(m,**mutation))
            self.assertEqual(self.path.read_bytes(),before)

    def test_feedback_preserves_frozen_model_and_changes_next_proposal(self):
        before=MODEL.read_bytes();state=fabrication.propose(self.path);nominal=state['pending']['nominal_config']
        m=self.observation(state);result=fabrication.ingest(self.path,m)
        self.assertTrue(result['experiments'][0]['update_accepted']);self.assertIsNone(result['pending'])
        self.assertNotEqual(result['bias_mean_unit'],[0.,0.]);self.assertEqual(MODEL.read_bytes(),before)
        self.assertEqual(result['experiments'][0]['measurement'],m)
        reloaded=fabrication.propose(self.path);self.assertNotEqual(reloaded['pending']['nominal_config'],nominal)
        self.assertLess(reloaded['pending']['verification_error']['maximum_relative'],.05)
        self.assertEqual(fabrication.propose(self.path),reloaded) # resumable pending proposal
        before_state=self.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'unique experiment ID'):
            fabrication.ingest(self.path,self.observation(reloaded))
        self.assertEqual(self.path.read_bytes(),before_state)

    def test_ambiguous_measurement_is_retained_and_bias_update_rolled_back(self):
        state=fabrication.propose(self.path);m=self.observation(state,False)
        m['sigma_A']=(np.maximum(abs(np.array(m['current_A']))*.05,1e-10)).tolist()
        result=fabrication.ingest(self.path,m);e=result['experiments'][0]
        self.assertFalse(e['update_accepted']);self.assertTrue(e['calibration_non_unique'])
        self.assertEqual(e['bias_before_unit'],e['bias_after_unit'])
        self.assertEqual(e['covariance_before_unit'],e['covariance_after_unit'])
        self.assertEqual(result['history'][0]['current_nrmse'],e['objective_nrmse'])

    def test_global_objective_does_not_amplify_zero_bias_noise(self):
        y=np.array([0,1e-5,2e-5]);p=y+np.array([1e-10,0,0])
        self.assertLess(fabrication.objective(y,p),1e-5)
        with self.assertRaises(ValueError):fabrication.objective([0,0],[0,0])

    def test_windows_transient_reader_lock_keeps_atomic_campaign_save(self):
        state=fabrication.read(self.path);previous=self.path.read_bytes();state['status']='retry-tested'
        original=fabrication.os.replace;attempts=[]
        def busy_then_replace(source,destination):
            attempts.append(1)
            if len(attempts)==1:
                self.assertEqual(self.path.read_bytes(),previous)
                raise PermissionError('Transient Windows reader lock')
            original(source,destination)
        with patch.object(fabrication.os,'replace',side_effect=busy_then_replace),patch.object(fabrication.time,'sleep'):
            fabrication.save(self.path,state)
        self.assertEqual(fabrication.read(self.path),state)

    def test_modified_model_is_rejected_before_proposal_or_observation(self):
        copied=self.directory/'frozen-model.zip';copied.write_bytes(MODEL.read_bytes())
        state=fabrication.create(self.spec,copied,self.directory/'tamper')
        path=self.directory/'tamper/campaign.json';before=path.read_bytes()
        copied.write_bytes(copied.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError,'Frozen fabrication model changed'):fabrication.propose(path)
        self.assertEqual(path.read_bytes(),before)

    def test_browser_jobs_complete_a_measured_loop_and_guard_legacy_route(self):
        from .server import make_server
        from .store import Store
        server=make_server(0,Store(self.directory/'store'));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}'
        def post(body):
            with urlopen(Request(url+'/api/jobs',json.dumps(body).encode(),{'Content-Type':'application/json'})) as r:return json.load(r)
        def job(action,**kw):
            ident=post(dict(action=action,workspace='one_layer',**kw))['id'];deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                with urlopen(url+'/api/jobs/'+ident) as r:value=json.load(r)
                if value['status'] in ('complete','failed'):return value
                time.sleep(.1)
            self.fail('Browser job timeout')
        try:
            made=job('fabrication_create',model_id='one_layer',spec=self.spec);self.assertEqual(made['status'],'complete',made)
            ident=made['result']['campaign_id'];proposed=job('fabrication_propose',campaign_id=ident)
            self.assertEqual(proposed['status'],'complete',proposed)
            measured=job('fabrication_ingest',campaign_id=ident,measurement=self.observation(proposed['result']))
            self.assertEqual(measured['status'],'complete',measured);self.assertEqual(len(measured['result']['history']),1)
            legacy=job('campaign_step',campaign_id=ident);self.assertEqual(legacy['status'],'failed')
            self.assertIn('Measured campaigns',legacy['error'])
            next_one=job('fabrication_propose',campaign_id=ident);self.assertEqual(next_one['status'],'complete',next_one)
            with self.assertRaises(HTTPError):post({'action':'fabrication_create','workspace':'five_layer','model_id':'delivered','spec':self.spec})
        finally:server.shutdown();server.server_close();server.executor.shutdown();thread.join()


if __name__=='__main__':unittest.main()
