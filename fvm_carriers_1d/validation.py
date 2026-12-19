"""Independent numerical checks and an explicitly qualified 1D/2D comparison."""
import json
from pathlib import Path
import time
import sys
import importlib.metadata

import numpy as np

from .solver import Model,Boundary,ohmic,KB,Q,EPS0,bernoulli
from .reference import TASK,save,load_reference,sample,doping,make_model,sha


def store(folder,result):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(folder/'solution.npz',**{k:v for k,v in result.items() if k!='report'})
    save(folder/'convergence.json',result['report'])
    np.savetxt(folder/'fields.csv',np.column_stack((result['z_cm'],result['fields'],result['donor_cm3'],result['acceptor_cm3'])),
        delimiter=',',header='s_cm,potential_V,electrons_cm3,holes_cm3,donors_cm3,acceptors_cm3',comments='')


def comparison(z,predicted,reference):
    # Trapezoidal quadrature in physical distance; endpoints have half weight.
    h=np.diff(z);w=np.r_[h[0]/2,(h[:-1]+h[1:])/2,h[-1]/2];w/=w.sum()
    diff=predicted-reference;logs=np.log10(predicted[:,1:])-np.log10(reference[:,1:])
    rmse=np.sqrt(np.sum(w[:,None]*diff**2,axis=0))
    relative=rmse/np.sqrt(np.sum(w[:,None]*reference**2,axis=0))
    logrmse=np.sqrt(np.sum(w[:,None]*logs**2,axis=0))
    return dict(potential_RMSE_V=float(rmse[0]),potential_max_error_V=float(abs(diff[:,0]).max()),
        field_relative_L2=relative.tolist(),carrier_log10_RMSE_decades=logrmse.tolist(),
        carrier_max_log10_error_decades=abs(logs).max(0).tolist(),
        agreement_gate=dict(potential_RMSE_le_0_01V=bool(rmse[0]<=.01),
            electron_log_RMSE_le_0_1dec=bool(logrmse[0]<=.1),hole_log_RMSE_le_0_1dec=bool(logrmse[1]<=.1)),
        agreement_passed=bool(rmse[0]<=.01 and max(logrmse)<=.1))


def manufactured(nodes):
    L=1e-4;z=np.linspace(0,L,nodes);k=np.pi/L;s=np.sin(k*z);c=np.cos(k*z);ni=1.05494e10
    u=1.2*s;n=ni*np.exp(.3*s);p=ni*np.exp(-.2*s)
    up=1.2*k*c;upp=-1.2*k*k*s
    np1=n*.3*k*c;npp=n*((.3*k*c)**2-.3*k*k*s)
    pp1=p*(-.2)*k*c;ppp=p*((-.2*k*c)**2+.2*k*k*s)
    vt=KB*300/Q;epsq=12*EPS0/Q;dn=1471*vt;dp=470.5*vt
    forcing=np.column_stack((epsq*vt*upp-n+p,dn*(npp-np1*up-n*upp),dp*(ppp+pp1*up+p*upp)))
    boundary=Boundary('dirichlet',0.,ni,ni)
    model=Model(z,0.,0.,boundary,boundary,source=forcing)
    result=model.solve(tolerance=1e-11)
    exact=np.column_stack((u*vt,n,p));error=comparison(z,result['fields'],exact)
    return result,error


def numerical_checks(output):
    z=np.linspace(0,1e-4,101);ni=1.05494e10;b=ohmic(1e16,ni)
    model=Model(z,1e16,0.,b,b);uniform=model.solve()
    uniform_error=float(np.max(abs(uniform['fields']-np.array([b.potential_V,b.electron_cm3,b.hole_cm3]))/
                                np.array([1.,b.electron_cm3,b.hole_cm3])))
    vt=KB*300/Q;voltage=.02
    left=Boundary('dirichlet',0.,ni,ni);right=Boundary('dirichlet',voltage,ni,ni)
    biased_model=Model(z,0.,0.,left,right)
    initial=np.column_stack((voltage*z/z[-1],np.full(len(z),ni),np.full(len(z),ni)))
    biased=biased_model.solve(initial)
    expected_current=-Q*(1471+470.5)*ni*voltage/z[-1]
    actual=Q*(biased['face_fluxes'][:,1]-biased['face_fluxes'][:,2])
    biased_error=float(np.max(abs(biased['fields']-initial)/np.array([1.,ni,ni])))
    current_error=float(np.max(abs(actual-expected_current))/abs(expected_current))
    mms=[]
    for nodes in (41,81,161):
        result,error=manufactured(nodes);store(output/f'manufactured_{nodes}',result)
        mms.append(dict(nodes=nodes,errors=error,maximum_residual=max(result['report']['maximum_normalized_residual'])))
    errors=np.array([r['errors']['field_relative_L2'] for r in mms])
    rates=np.log2(errors[:-1]/errors[1:])
    # Finite differences check the independently coded sparse analytic Jacobian,
    # including the true SRH reaction derivatives and natural top boundary.
    small_z=np.linspace(0,1e-4,7);contact=Boundary('dirichlet',0.,ni,ni)
    derivative_model=Model(small_z,1e11,0.,contact,Boundary(),recombination='srh')
    x=np.column_stack((np.linspace(0,.3,7),np.linspace(.1,.4,7),np.linspace(-.2,.2,7)))
    r,jac=derivative_model.assemble(x);direction=np.random.default_rng(42).normal(size=x.shape);step=1e-6
    fd=(derivative_model.assemble(x+step*direction,False)-derivative_model.assemble(x-step*direction,False))/(2*step)
    jv=(jac@direction.ravel()).reshape(x.shape)
    derivative_error=float(np.linalg.norm(jv-fd)/np.linalg.norm(fd))
    g=np.array([-.01000001,-.00999999,0.,.00999999,.01000001]);be,_=bernoulli(g);bn,_=bernoulli(-g)
    sg_identity=float(abs(be-bn+g).max())
    # Non-equilibrium physical control: genuine SRH recombination is recomputed
    # at each iterate, and total conventional current must be conserved.
    pn_z=np.linspace(0,1e-4,201);donor=5e15*(1-np.tanh((pn_z-5e-5)/8e-6));acceptor=1e16-donor
    pn=Model(pn_z,donor,acceptor,ohmic(donor[0]-acceptor[0],ni),
             ohmic(donor[-1]-acceptor[-1],ni,applied_V=.05),recombination='srh')
    pn_result=pn.solve(tolerance=1e-12);pn_current=Q*(pn_result['face_fluxes'][:,1]-pn_result['face_fluxes'][:,2])
    current_spread=float(np.ptp(pn_current)/np.max(abs(pn_current)))
    reaction,_,_=pn.reaction(pn_result['fields'][:,1],pn_result['fields'][:,2])
    store(output/'biased_srh_control',pn_result)
    report=dict(uniform_relative_error=uniform_error,biased_linear_field_error=biased_error,
        analytic_current_A_cm2=float(expected_current),analytic_current_relative_error=current_error,
        manufactured_cases=mms,manufactured_orders=rates.tolist(),analytic_jacobian_directional_error=derivative_error,
        bernoulli_identity_max_error=sg_identity,
        biased_srh_control=dict(convergence=pn_result['report'],total_current_relative_spread=current_spread,
            maximum_recombination_cm3_s=float(reaction.max())),
        passed=bool(uniform_error<1e-10 and biased_error<1e-10 and current_error<1e-10 and
                    np.all(rates>1.8) and derivative_error<1e-7 and sg_identity<1e-14 and
                    pn_result['report']['positive_carriers'] and current_spread<1e-3 and reaction.max()>1e16))
    store(output/'uniform',uniform);store(output/'biased_analytic',biased)
    save(output/'numerical_checks.json',report)
    return report


def run(output=TASK/'results',config_path=TASK/'examples/centerline.json'):
    output=Path(output);output.mkdir(parents=True,exist_ok=True);start=time.perf_counter()
    config=json.loads(Path(config_path).read_text());ref,manifest=load_reference()
    save(output/'config.json',config)
    numerical=numerical_checks(output)
    cases=[]
    for nodes in (201,401,801,1601):
        model=make_model(config,nodes);result=model.solve();store(output/f'zero_flux_{nodes}',result)
        ref_f=sample(ref,result['z_cm']);ref_log=sample(ref,result['z_cm'],log_interpolation=True)
        case=dict(nodes=nodes,convergence=result['report'],reference_comparison=comparison(result['z_cm'],result['fields'],ref_f),
            interpolation_sensitivity=comparison(result['z_cm'],ref_log,ref_f))
        cases.append(case)
    finest=np.load(output/'zero_flux_1601/solution.npz');common_z=finest['z_cm'];ref_f=sample(ref,common_z)
    np.savetxt(output/'reference_centerline.csv',np.column_stack((common_z,ref_f)),delimiter=',',
               header='s_cm,potential_V,electrons_cm3,holes_cm3',comments='')
    np.savetxt(output/'reference_plot_x0_left_edge.csv',np.column_stack((common_z,sample(ref,common_z,x_cm=-6.25e-5))),
               delimiter=',',header='s_cm,potential_V,electrons_cm3,holes_cm3',comments='')
    mesh=[]
    for coarse,fine in ((201,401),(401,801),(801,1601)):
        with np.load(output/f'zero_flux_{coarse}/solution.npz') as a,np.load(output/f'zero_flux_{fine}/solution.npz') as b:
            # Interpolate potential and log carriers for a meaningful exponential
            # profile mesh comparison; the 2D comparison uses raw P1 fields.
            interpolated=np.column_stack((np.interp(b['z_cm'],a['z_cm'],a['fields'][:,0]),
                np.exp(np.column_stack([np.interp(b['z_cm'],a['z_cm'],np.log(a['fields'][:,k])) for k in (1,2)]))))
            metric=comparison(b['z_cm'],interpolated,b['fields']);mesh.append(dict(coarse=coarse,fine=fine,**metric))
    # Diagnostic only: a virtual top reservoir from the 2D slice is not the
    # actual insulating top BC. No lateral source is fitted or inferred.
    top=Boundary('dirichlet',*ref_f[-1]);conditioned_model=make_model(config,801,top=top)
    conditioned=conditioned_model.solve();store(output/'reference_top_conditioned',conditioned)
    conditioned_metrics=comparison(conditioned['z_cm'],conditioned['fields'],sample(ref,conditioned['z_cm']))
    physical_srh=make_model(config,401,recombination='srh').solve()
    store(output/'physical_srh_control',physical_srh)
    with np.load(output/'zero_flux_401/solution.npz') as baseline:
        srh_difference=comparison(physical_srh['z_cm'],physical_srh['fields'],baseline['fields'])
    # Separate attempt to match the historical, unphysical affine R implementation.
    # An attempted failure is evidence, not silently replaced by physical SRH.
    legacy=dict(mode='reference_affine',converged=False)
    try:
        model=make_model(config,401,recombination='reference_affine');result=model.solve(max_iterations=60)
        store(output/'legacy_affine',result);legacy.update(converged=True,convergence=result['report'],
            comparison=comparison(result['z_cm'],result['fields'],sample(ref,result['z_cm'])))
    except RuntimeError as error:legacy['reason']=str(error)
    f=finest['fields'];vt=KB*300/Q
    eta_ref=np.column_stack((ref_f[:,0]-vt*np.log(ref_f[:,1]/config['intrinsic_cm3']),
                            ref_f[:,0]+vt*np.log(ref_f[:,2]/config['intrinsic_cm3'])))
    eta_1d=np.column_stack((f[:,0]-vt*np.log(f[:,1]/config['intrinsic_cm3']),
                           f[:,0]+vt*np.log(f[:,2]/config['intrinsic_cm3'])))
    summary=dict(subtask='Independent 1D Poisson/SG FVM',numerical_verification=numerical,mesh_cases=cases,
        successive_mesh_comparisons=mesh,primary_reference_agreement=cases[-1]['reference_comparison'],
        self_refinement_passed=bool(max(mesh[-1]['field_relative_L2'])<=.01 and max(mesh[-1]['carrier_log10_RMSE_decades'])<=.01),
        reference_top_conditioned=dict(convergence=conditioned['report'],comparison=conditioned_metrics,
            interpretation='Uses 2D endpoint data as a virtual reservoir; not the real top BC and not independent validation'),
        legacy_affine_attempt=legacy,reference_manifest=manifest,
        physical_srh_control=dict(convergence=physical_srh['report'],difference_from_R0=srh_difference),
        case_config=config,
        environment=dict(python=sys.version.split()[0],dependencies={name:importlib.metadata.version(name)
            for name in ('numpy','scipy','matplotlib','reportlab','pypdf')}),
        source_sha256={p.name:sha(p) for p in TASK.glob('*.py')},
        primary_model_recombination='none; a true equilibrium physical SRH control gives the same state',
        coordinate='raw mesh x=0 cm, s=y+5e-5 cm; screenshot x=0.625 um',
        reference_quasi_fermi_endpoints_V=eta_ref[[0,-1]].tolist(),
        one_dimensional_quasi_fermi_endpoints_V=eta_1d[[0,-1]].tolist(),
        seconds=time.perf_counter()-start,
        limitations=['2D reference has lateral contact injection and is not x-invariant',
                     'Confirmed 2D reference uses historical frozen affine recombination',
                     'Shared 2D reference mesh is not mesh independent or experimentally calibrated',
                     'No agreement claim is made when the explicit comparison gates fail'])
    # Validation does not conflate a working solver with cross-dimensional agreement.
    save(output/'validation.json',summary)
    print('Independent numerical verification:',numerical['passed'],flush=True)
    print('Unforced 1D vs 2D agreement:',summary['primary_reference_agreement'],flush=True)
    return summary
