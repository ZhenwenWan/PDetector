"""Reusable browser/download artifacts for all PDetector components."""
import csv
import html
import json
from pathlib import Path
import numpy as np
from simulator.export import export_curve as old_export,svg_figure,write_json


def export_curve(curve,out):
    page=old_export(curve,out)
    text=page.read_text(encoding='utf-8').replace('APD simulation results','PDetector simulation results').replace('<title>APD results','<title>PDetector results')
    if curve['config'].get('workspace')=='one_layer':
        text=text.replace('Layered APD / steady local avalanche','Uniform InP photoconductor').replace('Reverse bias (V)','Applied bias (V)').replace('All-InP, steady linear mode.','Uniform InP slab with two ohmic contacts. Ideal 1D material; no fabrication-yield validation.')
    if curve['engine']=='PINN':text=text.replace('Failed points are unavailable.','Neural predictions are estimates. Run verification to compare with the simulator.')
    page.write_text(text,encoding='utf-8');return page


def report(kind,result,out):
    import matplotlib.pyplot as plt
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    plots=''
    if kind=='calibration':
        v=result['voltage_V'];fig,ax=plt.subplots(2,1,figsize=(9,7),sharex=True)
        ax[0].errorbar(v,np.array(result['measured_current_A'])*1e6,yerr=np.array(result['sigma_A'])*1e6,fmt='o',label='measured')
        ax[0].plot(v,np.array(result['fitted_current_A'])*1e6,label='PINN fit')
        ax[0].plot(v,np.array(result['physics_current_A'])*1e6,'--',label='physics recheck');ax[0].legend();ax[0].set_ylabel('Signed current (uA)')
        ax[1].plot(v,result['weighted_residual'],'o-');ax[1].set(xlabel='Reverse bias (V)',ylabel='Residual / effective sigma')
        fig.tight_layout();plots=svg_figure(fig)
    elif kind=='verification':
        ref=result['reference'];pred=result['prediction'];v=ref['config']['voltages_V']
        fig,ax=plt.subplots(figsize=(9,4));ax.plot(v,[abs(p['current_A'])*1e6 for p in ref['points']],'o-',label='physics')
        ax.plot(v,[abs(p['current_A'])*1e6 for p in pred['points']],'x--',label=pred['engine']);ax.legend();ax.set(xlabel='Reverse bias (V)',ylabel='|Current| (uA)');plots=svg_figure(fig)
    elif kind=='campaign':
        fig,ax=plt.subplots(1,2,figsize=(10,4));h=result['history']
        if h:
            ax[0].plot([r['iteration'] for r in h],[100*r['best_observed_rms'] for r in h],'o-')
            ax[1].plot([r['iteration'] for r in h],[r['retained_count'] for r in h],'o-')
        ax[0].set(xlabel='Simulator experiment',ylabel='Best verified target RMS (%)')
        ax[1].set(xlabel='Simulator experiment',ylabel='Retained candidate options (heuristic)');fig.tight_layout();plots=svg_figure(fig)
    page='<!doctype html><meta charset="utf-8"><title>PDetector '+kind+'</title><style>body{font:15px system-ui;max-width:1100px;margin:40px auto;padding:0 20px;color:#183346}svg{max-width:100%;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>'
    page+='<h1>PDetector / '+kind+'</h1>'+plots+'<pre>'+html.escape(json.dumps(result,indent=2))+'</pre>'
    (out/'report.html').write_text(page,encoding='utf-8')
    if kind=='campaign':
        with (out/'history.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['iteration','best_observed_rms','tested_rms','retained_count','model_version','update_accepted'])
            w.writerows([[r[k] for k in ['iteration','best_observed_rms','tested_rms','retained_count','model_version','updated_model_accepted']] for r in result['history']])
    return out/'report.html'
