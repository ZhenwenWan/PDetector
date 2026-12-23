"""Reproduce the uniform-wafer demonstration without consulting frozen test labels.

python -m pdetector.wafer_demo --output pdetector/results/one_layer
Use a new output directory for an independent reproduction.
"""
import argparse
import json
from pathlib import Path
from simulator.export import write_json
from .workspaces import ONE_DEFAULT,ONE_DOMAIN,solve_curve,currents
from .dataset import generate,manifest_at
from .pinn import train,load,verify_case
from .calibrator import measurement_from_curve,fit
from .inverse import create,step,resolve_model
from .exports import export_curve,report

SETTINGS={'adam_epochs':800,'lbfgs_steps':200,'physics_steps':20,
          'physics_weight':.001,'ensemble':3,'width':32,'seed':814}


def run(output):
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    write_json(out/'training_settings.json',SETTINGS)
    if not (out/'dataset/dataset.json').exists():
        generate(out/'dataset',ONE_DEFAULT,ONE_DOMAIN,5,6,val_count=6,test_count=6)
    _,manifest=manifest_at(out/'dataset')
    if (out/'model/model.zip').exists():model=load(out/'model/model.zip')
    else:model=train(out/'dataset',out/'model',SETTINGS)
    if not model.meta['validated']:raise RuntimeError('Uniform-wafer model failed unchanged validation gate')
    truth=dict(ONE_DEFAULT,doping_cm3=1.035e14)
    curve=solve_curve(truth,print);export_curve(curve,out/'hidden_wafer')
    measurement=measurement_from_curve(curve,model,['doping_cm3'])
    write_json(out/'measurement.json',measurement)
    result=fit(measurement,out/'model/model.zip',out/'calibration',starts=3)
    report('calibration',result,out/'calibration')
    verification=verify_case(truth,out/'model/model.zip',out/'verification')
    report('verification',verification,out/'verification')
    target={'config':ONE_DEFAULT,'options':ONE_DOMAIN,'target':{
        'voltages_V':truth['voltages_V'],'current_A':currents(curve).tolist(),'rms_tolerance':.02}}
    write_json(out/'target.json',target)
    campaign=out/'campaign/campaign.json'
    if not campaign.exists():create(target,out/'model/model.zip',campaign.parent,pool_size=256)
    state=json.loads(campaign.read_text())
    while len(state['history'])<2:state=step(campaign)
    report('campaign',state,campaign.parent)
    # Freeze all demonstration choices and feedback updates before final access.
    from .evaluation import evaluate
    final_report=out/'final/evaluation.json'
    if not (out/'dataset/final_test_access.json').exists():
        paths=list(dict.fromkeys([str((out/'model/model.zip').resolve()),str(resolve_model(state['model_path']).resolve())]))
        final=evaluate(out/'dataset',paths,out/'final','test')
    else:
        final=json.loads((out/'final/evaluation.json').read_text())
    summary={'scope':'Ideal uniform InP slab; simulator-generated evidence; no measured fabrication-yield claim',
        'dataset':{'train':len(manifest['train']),'validation':len(manifest['val']),'frozen_test':len(manifest['test']),
                   'biases':len(ONE_DEFAULT['voltages_V']),'excluded':len(manifest['excluded'])},
        'validation_rms':model.meta['worst_curve_rms_relative'],'validation_maximum':model.meta['maximum_relative'],
        'calibration_truth_doping_cm3':truth['doping_cm3'],'calibration_parameters':result['parameters'],
        'calibration_physics_rms':result['physics_vs_measurement']['rms_relative'],
        'verification':{k:verification[k] for k in ['curve_error','physics_seconds','prediction_seconds','speedup','sample_scope']},
        'campaign':{'experiments':len(state['experiments']),'best_rms':state['history'][-1]['best_observed_rms'],
                    'accepted_updates':sum(r['updated_model_accepted'] for r in state['history']),
                    'initial_retained':state['initial_summary']['retained_count'],
                    'retained':[r['retained_count'] for r in state['history']]},
        'final':final}
    write_json(out/'acceptance.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k!='final'},indent=2))
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='pdetector/results/one_layer')
    run(parser.parse_args().output)
