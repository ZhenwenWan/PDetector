"""Reproducible numerical evidence for the Chinese immersive wafer film.

No production model, frozen release artifact, or application source is changed.
Noisy observations are explicitly separate from their clean Simulator solutions.
"""
from pathlib import Path
import sys, json, hashlib, copy, math
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from simulator.export import write_json
from pdetector.workspaces import ONE_DEFAULT,solve_curve,currents,case_at,fingerprint
from pdetector.dataset import generate,read,read_split
from pdetector.pinn import train,load,prepare,fit_arrays,errors
from pdetector.constraints import fields_to_normalized
from pdetector.calibrator import fit,measurement_from_curve
from scipy.optimize import least_squares,minimize

HERE=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'pdetector/workspace/wafer-video-cn'
OUT=HERE/'evidence'
BASE=dict(ONE_DEFAULT,isothermal=False,optical_power_W=1e-7,
          voltages_V=[0.,.05,.1,.2,.4,.7,1.,1.4,2.])
DOMAIN={'doping_cm3':[.6e14,1.4e14],'mobility_scale':[.7,1.3]}
SEED=20261223

def compact(curve):
    p=curve['profiles'][-1]
    return {'config':curve['config'],'v':curve['config']['voltages_V'],
        'iv':currents(curve).tolist(),'x':p['x_m'],
        'phi':p['potential_V'],'n':p['electron_m3'],'p':p['hole_m3'],
        'T':p['temperature_K'],'peakT':max(p['temperature_K']),
        'max_residual':max(x['maximum_residual'] for x in curve['points'])}

def simulated(c,file):
    if file.exists():r=json.loads(file.read_text(encoding='utf-8'))
    else:r=solve_curve(c);currents(r);write_json(file,r)
    assert r['config']==c and r['solver_fingerprint']==fingerprint(c)
    currents(r);return r

def objective(ref,pred):
    # Near-zero current carries negligible information about the design target.
    return float(np.sqrt(np.mean(((np.asarray(pred)[1:]-np.asarray(ref)[1:])/np.maximum(abs(np.asarray(ref)[1:]),1e-9))**2)))

def stages():
    OUT.mkdir(parents=True,exist_ok=True)
    scans=[('thickness_um',[6.,8.,10.,12.,14.],'厚度','µm'),
           ('doping_cm3',[.6e14,.8e14,1e14,1.2e14,1.4e14],'均匀掺杂','cm⁻³'),
           ('doping_type',['n','p'],'掺杂类型',''),
           ('mobility_scale',[.7,.85,1.,1.15,1.3],'迁移率比例',''),
           ('electron_vsat_m_s',[4e4,5.4e4,6.8e4,1e5,1.5e5],'电子饱和速度','m/s'),
           ('lifetime_scale',[.3,.7,1.,2.5,5.],'复合寿命比例',''),
           ('absorption_m_inv',[2e5,5e5,1e6,2e6,5e6],'吸收系数','m⁻¹'),
           ('reflectance',[.1,.2,.3,.5,.7],'表面反射率','')]
    factors=[]
    for key,values,label,unit in scans:
        curves=[]
        for i,value in enumerate(values):
            c=dict(BASE,voltages_V=[0.,2.],**{key:value})
            curves.append(compact(simulated(c,OUT/'scans'/key/f'{i}.json')))
        factors.append({'key':key,'values':values,'label':label,'unit':unit,'curves':curves})
        print('Factor evidence:',key,flush=True)
    datafile=OUT/'dataset/dataset.json'
    if not datafile.exists():generate(OUT/'dataset',BASE,DOMAIN,5,6,val_count=6,test_count=6)
    settings=[{'adam_epochs':50,'lbfgs_steps':10,'physics_steps':0,'physics_weight':0.,'ensemble':3,'width':40,'seed':814},
              {'adam_epochs':250,'lbfgs_steps':100,'physics_steps':0,'physics_weight':0.,'ensemble':3,'width':40,'seed':814},
              {'adam_epochs':1000,'lbfgs_steps':250,'physics_steps':20,'physics_weight':.0001,'ensemble':3,'width':40,'seed':814}]
    models=[]
    for i,setting in enumerate(settings):
        path=OUT/f'stage_{i}/model.zip'
        m=load(path) if path.exists() else train(OUT/'dataset',path.parent,setting)
        models.append(m);print('Learning stage',i,m.meta['worst_curve_rms_relative'],m.meta['maximum_relative'],flush=True)
    model=models[-1]
    if not model.meta['validated']:raise RuntimeError('Final demonstration model failed the unchanged acceptance gate')
    selected=read_split(OUT/'dataset','val')[2][1];unit=model.unit(selected['config'])
    predictions=[]
    for m in models:
        fields=m.fields(unit)[-1]
        predictions.append({'iv':m.predict_units([unit])[0][0].tolist(),
            'phi':(fields[:,0]*m.meta['phi_scale']).tolist(),
            'n':(1e21*np.exp(np.clip(fields[:,1]*30,-150,150))).tolist(),
            'p':(1e21*np.exp(np.clip(fields[:,2]*30,-150,150))).tolist(),
            'T':(fields[:,3]*10+BASE['ambient_K']).tolist(),
            'rms':m.meta['worst_curve_rms_relative'],'max':m.meta['maximum_relative'],
            'validated':m.meta['validated']})
    # Exactly two unknowns in a single, noisy I-V measurement.
    truth=dict(BASE,doping_cm3=1.18e14,mobility_scale=.83)
    truthcurve=simulated(truth,OUT/'calibration/truth.json');clean=currents(truthcurve)
    sigma=.008*np.maximum(abs(clean),1e-11)
    observed=clean+np.random.default_rng(SEED).normal(0,sigma)
    spec=measurement_from_curve(truthcurve,model,['doping_cm3','mobility_scale'])
    spec.update(current_A=observed.tolist(),sigma_A=sigma.tolist(),
        provenance='Simulator solution + seeded 0.8% Gaussian current noise; exactly two unknowns; all other inputs fixed')
    resultfile=OUT/'calibration/fit.json'
    if resultfile.exists():cal=json.loads(resultfile.read_text())
    else:cal=fit(spec,OUT/'stage_2/model.zip',OUT/'calibration',starts=8)
    if cal['scaled_jacobian_rank']!=2:raise RuntimeError('Two-unknown example is not locally identified')
    # Trace the same bounded residual; only objective-improving iterates are shown.
    lo=np.array([v[0] for v in DOMAIN.values()]);span=np.array([v[1]-v[0] for v in DOMAIN.values()])
    effective=np.asarray(cal['effective_sigma_A']);path=[];best=[float('inf')]
    def residual(u):
        y=model.predict_units([u])[0][0];r=(y-observed)/effective;cost=float(r@r)
        if cost<best[0]-1e-8:best[0]=cost;path.append({'u':np.asarray(u).tolist(),'chi2':cost,'iv':y.tolist()})
        return r
    least_squares(residual,model.unit(BASE),bounds=(np.zeros(2),np.ones(2)),diff_step=1e-4,
        max_nfev=160,ftol=1e-10,xtol=1e-9,gtol=1e-8)
    axis=np.linspace(0,1,121);xx,yy=np.meshgrid(axis,axis)
    units=np.column_stack((xx.ravel(),yy.ravel()));yp=model.predict_units(units)[0]
    likelihood=[]
    for take in [3,6,9]:
        chi=np.sum(((yp[:,:take]-observed[:take])/effective[:take])**2,axis=1).reshape(xx.shape)
        delta=chi-chi.min();likelihood.append({'bias_count':take,'delta':np.minimum(delta,100).tolist(),
            'retained_fraction':float(np.mean(delta<=5.991))})
    fitted={k:v['value'] for k,v in cal['parameters'].items()}
    calibration={'measurement':observed.tolist(),'sigma':sigma.tolist(),'truth':truth,
        'clean':clean.tolist(),'fit':fitted,'fit_iv':cal['fitted_current_A'],
        'physics_iv':cal['physics_current_A'],'rank':cal['scaled_jacobian_rank'],
        'parameters':cal['parameters'],'path':path,'likelihood':likelihood,
        'physics_rms':cal['physics_vs_measurement']['rms_relative']}
    # Offline noisy-feedback experiment. Clean fields and noisy terminal currents
    # are kept separate; observations are never mislabeled as converged physics.
    campaignfile=OUT/'noisy_campaign/campaign.json'
    targetconfig=dict(BASE,doping_cm3=1.27e14,mobility_scale=.78)
    targetcurve=simulated(targetconfig,OUT/'noisy_campaign/target_clean.json');target=currents(targetcurve)
    basecurve=simulated(BASE,OUT/'noisy_campaign/baseline_clean.json')
    if campaignfile.exists():campaign=json.loads(campaignfile.read_text())
    else:
        center=np.array(model.unit(BASE));best_error=objective(target,currents(basecurve));accepted=model
        campaign={'target_config':targetconfig,'target':target.tolist(),'initial':compact(basecurve),'trials':[],
            'noise_relative_sigma':.008,'noise_seed':SEED+100,'trust_box_half_width':.11,
            'protocol':'Sequential bounded surrogate optimization; preserve all noisy pairs; validation-only promotion; no use of clean test labels'}
        rng=np.random.default_rng(SEED+100)
        all_arrays={k:v.copy() for k,v in model.arrays.items()}
        for i in range(8):
            lower=np.maximum(0,center-.11);upper=np.minimum(1,center+.11)
            def cost(u):return objective(target,accepted.predict_units([u])[0][0])
            seeds=[center,(lower+upper)/2,np.clip(center+[.08,-.08],lower,upper)]
            fits=[minimize(cost,u,bounds=list(zip(lower,upper)),method='L-BFGS-B') for u in seeds]
            u=np.array(min(fits,key=lambda r:r.fun).x)
            # A nearby independent replicate checks the noisy optimum late in the campaign.
            if i>=5:u=np.clip(u+rng.normal(0,.008,2),0,1)
            c=case_at(BASE,DOMAIN,u);accepted.reject_reserved(c)
            r=simulated(c,OUT/f'noisy_campaign/experiment_{i+1:02d}_clean.json');y=currents(r)
            sig=.008*np.maximum(abs(y),1e-11);yn=y+rng.normal(0,sig)
            measurement={'engine':'synthetic_measurement','config':c,'clean_source':f'experiment_{i+1:02d}_clean.json',
                'current_A':yn.tolist(),'sigma_A':sig.tolist(),'noise_model':'independent zero-mean Gaussian','seed_stream':SEED+100}
            write_json(OUT/f'noisy_campaign/observation_{i+1:02d}.json',measurement)
            fields=fields_to_normalized(r['profiles'],model.meta['phi_scale'],BASE['ambient_K'])
            flat=fields.ravel();coeff=(flat-all_arrays['field_mean'])@all_arrays['basis'].T/all_arrays['coeff_std']
            all_arrays['train_x']=np.vstack((all_arrays['train_x'],u))
            all_arrays['train_current']=np.vstack((all_arrays['train_current'],yn))
            all_arrays['train_coeff']=np.vstack((all_arrays['train_coeff'],coeff))
            all_arrays['train_fields']=np.concatenate((all_arrays['train_fields'],fields[None]),axis=0)
            meta=copy.deepcopy(accepted.meta);meta.update(version=i+2,observation_model='Simulator + 0.8% Gaussian noise; clean fields retained separately')
            trial=fit_arrays(meta,{k:v.copy() for k,v in all_arrays.items()},OUT/f'noisy_campaign/model_{i+1:02d}',
                {'adam_epochs':120,'lbfgs_steps':60,'physics_steps':5,'physics_weight':.0001,'ensemble':3,'width':40,'seed':814+i},warm=accepted)
            promoted=trial.meta['validated']
            if promoted:accepted=trial
            measured_error=objective(target,yn);improved=measured_error<best_error
            if improved:center=u;best_error=measured_error
            campaign['trials'].append({'iteration':i+1,'u':u.tolist(),'config':c,'clean':y.tolist(),'observed':yn.tolist(),'sigma':sig.tolist(),
                'predicted_before':(trial if promoted else accepted).predict_units([u])[0][0].tolist(),
                'measured_rms':measured_error,'clean_rms':objective(target,y),'best_measured_rms':best_error,
                'best_u':center.tolist(),'promoted':promoted,'validation_rms':trial.meta['worst_curve_rms_relative'],
                'pairs':len(all_arrays['train_x']),'best_iv':accepted.predict_units([center])[0][0].tolist(),
                'profile':compact(r)})
            print('Noisy feedback',i+1,'best RMS',best_error,'promoted',promoted,flush=True)
        write_json(campaignfile,campaign)
    # Final testing is performed once, after every training/feedback choice froze.
    from pdetector.evaluation import evaluate
    if not (OUT/'dataset/final_test_access.json').exists():
        evaluate(OUT/'dataset',[str(OUT/'stage_2/model.zip')],OUT/'final','test')
    output={'framework':'PDetector','scope':'1D uniform InP, coupled steady electrothermal fields',
        'source_fingerprint':fingerprint(BASE),'base':BASE,'domain':DOMAIN,
        'factors':factors,'baseline':compact(basecurve),'surrogate':{'truth':compact(selected),'stages':predictions},
        'calibration':calibration,'campaign':campaign,
        'notes':['Animation interpolates independently converged steady states, not a transient device solution.',
                 'Noisy feedback is an explicit offline demonstration using the existing neural model and native solver.',
                 'Particle counts and motion are schematic; numerical curves retain their physical units.',
                 'No experimental fabrication-yield improvement is claimed.']}
    write_json(OUT/'film_data.json',output)
    (HERE/'assets').mkdir(exist_ok=True)
    (HERE/'assets/film-data.js').write_text('window.WAFER_FILM_DATA='+json.dumps(output,separators=(',',':'),ensure_ascii=False)+';\n',encoding='utf-8')
    print(json.dumps({'model_validated':model.meta['validated'],'calibration_rank':calibration['rank'],
        'calibration_fit':fitted,'confidence_area_fractions':[r['retained_fraction'] for r in likelihood],
        'best_design_errors':[r['best_measured_rms'] for r in campaign['trials']]},indent=2),flush=True)

if __name__=='__main__':stages()
