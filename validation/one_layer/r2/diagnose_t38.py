"""Post-failure controls for the preregistered T38 numerical limitation."""
from pathlib import Path
import numpy as np
from scipy.sparse.csgraph import structural_rank
from pdetector.workspaces import device
from ..run import read,write

def main():
    out=Path(__file__).parent/'evidence/simulator'
    config=read(out/'raw/T38_mesh1.json.gz')['config'];rows=[]
    for label,change in [('registered',{}),('dark_control',{'optical_power_W':0}),
        ('lower_doping_control',{'doping_cm3':1e15}),('isothermal_control',{'isothermal':True})]:
        c=dict(config,**change);d=device(c,0);trace=[];y=d.initial()
        jac=d.jacobian(y).tocsr();r=d.residual(y)
        # Inspect actual finite-difference entries, without replacing the solver.
        hole_rows=np.arange(1,d.N-1)*4+2
        hole_columns=np.arange(d.N)*4+2
        hole_block=jac[hole_rows][:,hole_columns]
        diagnostic={'max_hole_residual':float(max(abs(r[1:-1,2]))),
            'zero_hole_equations_in_own_log_carrier_block':int(np.sum(np.asarray(abs(hole_block).sum(axis=1)).ravel()==0)),
            'hole_equations':len(hole_rows),'initial_structural_rank':int(structural_rank(jac)),'unknowns':4*d.N,
            'initial_minority_density_m3':float(d.fields(y)[:,2].min())}
        try:
            result=d.solve(tolerance=1e-10,max_iterations=120,progress=lambda row:trace.append(dict(row)))
            status='converged';detail={'peak_K':float(result['fields'][:,3].max()),'residual':result['report']['maximum_residual']}
        except Exception as error:status=type(error).__name__;detail={'reason':str(error)}
        rows.append({'control':label,'change_from_registered':change,'status':status,'details':detail,'initial_jacobian':diagnostic,'iterations':trace})
        print(label,status,detail,diagnostic,flush=True)
    write(out/'T38_root_cause_controls.json',{'scope':'Post-failure exploratory controls, not preregistered acceptance cases; frozen numerical source unchanged',
        'interpretation':'Large optical forcing and extremely small equilibrium minority carriers cause finite-difference sensitivity cancellation at initialization. Dark and lower-doping controls converge; isothermal control still fails. This is a numerical initialization/conditioning limitation, not evidence that no physical solution exists.',
        'disposition':'Retain failed T38; outside demonstrated applicability. Production recovery requires a separate fingerprinted solver/setup revision and requalification, beyond the frozen-core R2 scope.',
        'controls':rows})

if __name__=='__main__':main()
