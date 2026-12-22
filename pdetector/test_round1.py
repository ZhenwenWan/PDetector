"""Round-one leakage, update, measurement and final-access regression contracts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from simulator.export import write_json
from .config import DEFAULT,case_at
from .dataset import assert_disjoint,read,read_split,generate
from .physics import fingerprint
from .pinn import Model,load,prepare,update,fit_arrays,verify_case
from .calibrator import read_csv,fit
from .inverse import create,step,ingest,portable,resolve_model
from .evaluation import evaluate,sha

ROOT=Path(__file__).resolve().parent
MODEL=ROOT/'results/pinn/model.zip'


class RoundOneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=load(MODEL)
        cls.curve=json.loads((ROOT/'results/dataset/train/0012.json').read_text())
        cls.measurement=json.loads((ROOT/'results/validation/measurement.json').read_text())

    def manifest(self):
        return {'format':2,'complete':True,'excluded':[],'solver_fingerprint':fingerprint(),
                'domain':self.model.meta['domain'],'base_config':DEFAULT,'split':'whole device',
                'train':[{'id':0,'features':[0.,0.],'file':'train.json'}],
                'val':[{'id':0,'features':[.3,.3],'file':'val.json'}],
                'test':[{'id':0,'features':[.9,.9],'file':'test.json'}]}

    def reserved_model(self):
        arrays={k:v.copy() for k,v in self.model.arrays.items()}
        arrays['test_x']=np.array([[.241,.631]])
        arrays['val_x']=arrays['heldout_x'].copy()
        return Model(deepcopy(self.model.meta),arrays)

    def test_three_way_disjoint_and_tolerance(self):
        m=self.manifest();assert_disjoint(m)
        m['test'][0]['features']=[.3+1e-9,.3]
        with self.assertRaisesRegex(ValueError,'overlap'):assert_disjoint(m)

    def test_new_dataset_features_are_three_way_disjoint(self):
        m=json.loads((ROOT/'results/dataset_v2/dataset.json').read_text())
        assert_disjoint(m)
        self.assertEqual([len(m[s]) for s in ('train','val','test')],[25,10,14])
        self.assertLess(m['test'][0]['features'][0],.02)
        self.assertGreater(m['test'][0]['features'][1],.98)

    def test_training_reader_never_opens_test_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);write_json(out/'dataset.json',self.manifest())
            write_json(out/'train.json',self.curve);write_json(out/'val.json',self.curve)
            # Test file deliberately does not exist: only the identity is visible.
            m,training,val=read(out)
            self.assertEqual((len(training),len(val)),(1,1))

    def test_frozen_curve_hash_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);m=self.manifest();m['val'][0]['sha256']='bad'
            write_json(out/'dataset.json',m);write_json(out/'val.json',self.curve)
            with self.assertRaisesRegex(ValueError,'SHA'):read_split(out,'val')

    def test_legacy_manifest_reader_stays_compatible(self):
        m,tr,val=read(ROOT/'results/dataset')
        self.assertEqual((len(tr),len(val)),(25,8))
        self.assertNotIn('test',m)

    def test_update_rejects_val_and_test_inclusive_tolerance(self):
        model=self.reserved_model()
        for u in (model.arrays['val_x'][0],model.arrays['test_x'][0]+[1e-9,0.]):
            curve=deepcopy(self.curve);curve['config']=case_at(model.meta['base_config'],model.meta['domain'],u)
            with tempfile.TemporaryDirectory() as out,self.assertRaisesRegex(ValueError,'validation or frozen test'):
                update(model,[curve],out)

    def test_inverse_step_rejects_test_before_solving(self):
        model=self.reserved_model();spec=json.loads((ROOT/'examples/target.json').read_text())
        c=case_at(model.meta['base_config'],model.meta['domain'],model.arrays['test_x'][0])
        with tempfile.TemporaryDirectory() as out:
            state=create(spec,MODEL,out,pool_size=64)
            with patch('pdetector.inverse.load',return_value=model),patch('pdetector.inverse.solve_curve') as solve:
                with self.assertRaisesRegex(ValueError,'frozen test'):step(Path(out)/'campaign.json',proposed_design={k:c[k] for k in model.meta['domain']})
                solve.assert_not_called()

    def test_inverse_ingest_rejects_validation_before_persisting(self):
        model=self.reserved_model();spec=json.loads((ROOT/'examples/target.json').read_text())
        curve=deepcopy(self.curve);curve['config']=case_at(model.meta['base_config'],model.meta['domain'],model.arrays['val_x'][0])
        with tempfile.TemporaryDirectory() as out:
            create(spec,MODEL,out,pool_size=64)
            with patch('pdetector.inverse.load',return_value=model),self.assertRaisesRegex(ValueError,'validation'):
                ingest(Path(out)/'campaign.json',curve)
            self.assertEqual(json.loads((Path(out)/'campaign.json').read_text())['experiments'],[])

    def test_trials_increase_after_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);write_json(out/'rejected/metadata.json',{'version':3,'trial_id':3})
            with patch('pdetector.pinn.fit_arrays',side_effect=lambda meta,*a,**k:meta):
                result=update(self.model,[],out/'next')
            self.assertEqual(result['version'],4)
            self.assertEqual(result['trial_id'],4)

    def test_warm_update_freezes_trend_and_pure_data_never_calls_native(self):
        with tempfile.TemporaryDirectory() as out,patch('pdetector.pinn.device_for',side_effect=AssertionError('pure data used PDE')):
            model=fit_arrays(self.model.meta,{k:v.copy() for k,v in self.model.arrays.items()},out,
                {'adam_epochs':50,'lbfgs_steps':10,'physics_steps':0,'physics_weight':0.,'ensemble':1},progress=lambda _:None,warm=self.model)
        np.testing.assert_array_equal(model.arrays['trend'],self.model.arrays['trend'])
        self.assertIsNone(model.meta['physics_training'][0]['physics_loss_before'])

    def test_negative_physics_settings_rejected(self):
        for settings in ({'physics_steps':-1},{'physics_weight':-.01}):
            with tempfile.TemporaryDirectory() as out,self.assertRaises(ValueError):
                fit_arrays(self.model.meta,self.model.arrays,out,settings)

    def test_wall_control_uses_data_polish_without_native_constraints(self):
        with tempfile.TemporaryDirectory() as out,patch('pdetector.pinn.device_for',side_effect=AssertionError('data-only')),patch('pdetector.pinn.time') as clock:
            clock.perf_counter.side_effect=[0.,.1,.5,.5]
            model=fit_arrays(self.model.meta,{k:v.copy() for k,v in self.model.arrays.items()},out,
                {'adam_epochs':50,'lbfgs_steps':10,'physics_steps':0,'physics_weight':0.,
                 'ensemble':1,'data_budget_seconds':.4},progress=lambda _:None)
        self.assertGreater(model.meta['physics_training'][0]['budget_polish_closures'],0)

    def test_direct_array_fit_cannot_bypass_reserved_features(self):
        arrays={k:v.copy() for k,v in self.model.arrays.items()}
        arrays['test_x']=arrays['train_x'][:1].copy()
        with tempfile.TemporaryDirectory() as out,self.assertRaisesRegex(ValueError,'overlap'):
            fit_arrays(self.model.meta,arrays,out)

    def test_final_report_completes_sha_ledger_and_keeps_val_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);m=self.manifest();m['test'][0]['sha256']='synthetic';write_json(out/'dataset.json',m)
            model=deepcopy(self.model);model.meta['dataset_manifest_sha256']=sha(out/'dataset.json')
            rows=[({'id':0,'features':[.3,.3]},self.curve)]
            with patch('pdetector.evaluation.load',return_value=model),patch('pdetector.evaluation.read_split',return_value=rows):
                result=evaluate(out,[MODEL],out/'final',fields=False)
            self.assertEqual(set(result['models'][0]['splits']),{'val','test'})
            record=json.loads((out/'final_test_access.json').read_text())
            self.assertEqual(record['status'],'complete')
            self.assertEqual(record['report_sha256'],sha(out/'final/evaluation.json'))

    def test_csv_strict_empty_nan_missing_and_nonpositive(self):
        for row in ('0,,1e-9','0,NaN,1e-9','0,1e-8,0','0,1e-8'):
            with self.subTest(row=row),tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'lab.csv';path.write_text('voltage_V,current_A,sigma_A\n'+row+'\n')
                write_json(path.with_suffix('.json'),self.measurement)
                with self.assertRaises(ValueError):read_csv(path)

    def test_csv_signed_current_and_sigma_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'lab.csv';path.write_text('voltage_V,current_A,sigma_A\n0,-1e-8,1e-9\n')
            write_json(path.with_suffix('.json'),self.measurement)
            spec=read_csv(path)
        self.assertEqual(spec['current_A'],[-1e-8]);self.assertEqual(spec['sigma_A'],[1e-9])

    def test_raw_chi_squared_uses_supplied_sigma_only(self):
        spec=deepcopy(self.measurement)
        with tempfile.TemporaryDirectory() as out,patch('pdetector.calibrator.solve_curve',return_value=self.curve):
            result=fit(spec,MODEL,out,starts=2,progress=lambda _:None)
        raw=np.asarray(result['residual_A'])/result['sigma_A']
        self.assertAlmostEqual(result['chi2_raw'],float(raw@raw))
        self.assertLessEqual(result['chi2_effective'],result['chi2_raw'])

    def test_prior_improves_two_parameter_conditioning(self):
        from .calibrator import measurement_from_curve
        spec=measurement_from_curve(self.curve,self.model,['n_layer_um','ionization_scale'])
        with tempfile.TemporaryDirectory() as tmp,patch('pdetector.calibrator.solve_curve',return_value=self.curve):
            single=fit(spec,MODEL,Path(tmp)/'single',starts=2,progress=lambda _:None)
            spec['priors']={'n_layer_um':{'mean':1.2,'sigma':.002}}
            prior=fit(spec,MODEL,Path(tmp)/'prior',starts=2,progress=lambda _:None)
        self.assertLess(prior['condition_number'],single['condition_number'])
        self.assertLess(prior['confidence_region_area95'],single['confidence_region_area95'])
        self.assertEqual(np.shape(prior['parameter_correlation']),(2,2))

    def test_shared_multi_condition_fit_reports_every_condition(self):
        spec=deepcopy(self.measurement)
        joint={'measurements':[spec,deepcopy(spec)],'unknowns':spec['unknowns']}
        with tempfile.TemporaryDirectory() as out,patch('pdetector.calibrator.solve_curve',return_value=self.curve):
            result=fit(joint,MODEL,out,starts=2,loss='huber',progress=lambda _:None)
        self.assertEqual(len(result['condition_results']),2)
        self.assertEqual(result['degrees_of_freedom'],2*len(spec['current_A'])-len(spec['unknowns']))
        self.assertEqual(result['loss'],'huber')

    def test_invalid_prior_and_loss_rejected(self):
        spec=deepcopy(self.measurement);spec['priors']={'n_layer_um':{'mean':1.2,'sigma':0}}
        with tempfile.TemporaryDirectory() as out:
            with self.assertRaises(ValueError):fit(spec,MODEL,out,starts=2)
            with self.assertRaises(ValueError):fit(self.measurement,MODEL,out,loss='bogus')

    def test_model_paths_are_portable_from_other_cwd(self):
        path=portable(MODEL)
        self.assertFalse(Path(path).is_absolute());self.assertNotIn('\\',path)
        self.assertEqual(resolve_model(path),MODEL)

    def test_verification_scope_preserves_missing_model_physics_fallback(self):
        with patch('pdetector.pinn.solve_curve',return_value=self.curve):
            result=verify_case(DEFAULT,'missing_round1_model.zip')
        self.assertEqual(result['sample_scope'],'physics-fallback')
        self.assertEqual(result['prediction_engine'],'physics')

    def test_final_test_ledger_created_before_any_label_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);m=self.manifest();m['test'][0]['sha256']='placeholder';write_json(out/'dataset.json',m)
            model=deepcopy(self.model);model.meta['dataset_manifest_sha256']=sha(out/'dataset.json')
            def no_read(*args):
                self.assertTrue((out/'final_test_access.json').exists())
                raise RuntimeError('stop before synthetic label read')
            with patch('pdetector.evaluation.load',return_value=model),patch('pdetector.evaluation.read_split',side_effect=no_read):
                with self.assertRaisesRegex(RuntimeError,'synthetic'):evaluate(out,[MODEL],out/'final',fields=False)
                with self.assertRaisesRegex(ValueError,'already accessed'):evaluate(out,[MODEL],out/'final',fields=False)

    def test_final_evaluation_rejects_unbound_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);write_json(out/'dataset.json',self.manifest())
            with self.assertRaisesRegex(ValueError,'bound'):evaluate(out,[MODEL],out/'final')
            self.assertFalse((out/'final_test_access.json').exists())

    def test_full_test_inventory_includes_original_48(self):
        from .testing import suite
        self.assertGreaterEqual(suite().countTestCases(),68)


if __name__=='__main__':unittest.main()
