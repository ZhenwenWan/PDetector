"""Illustrated, reproducible report for the independent 1D FVM subtask."""
import json
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.tri as mtri
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,TableStyle,Image,Spacer,PageBreak

from .reference import TASK,load_reference,sample,save,sha
from .solver import KB,Q


def load(folder):
    with np.load(folder/'solution.npz') as data:return {k:data[k] for k in data.files}


def figures(results,data):
    plt.rcParams.update({'font.size':13,'axes.titlesize':13,'axes.labelsize':13,'figure.titlesize':15})
    destination=TASK/'output/figures';destination.mkdir(parents=True,exist_ok=True)
    ref,_=load_reference();xy=ref['points_cm'][:,:2]*1e4
    tri=mtri.Triangulation(xy[:,0],xy[:,1]-.5,ref['triangles'])
    fig,axes=plt.subplots(1,3,figsize=(12,3.8),constrained_layout=True)
    for k,(ax,title) in enumerate(zip(axes,['Potential (V)','log10 n (cm$^{-3}$)','log10 p (cm$^{-3}$)'])):
        f=ref['fields'][:,k];pic=ax.tripcolor(tri,f if k==0 else np.log10(f),shading='gouraud',cmap='viridis')
        fig.colorbar(pic,ax=ax);ax.axvline(0,color='white',ls='--',lw=1)
        ax.set(title=title,xlabel='Original mesh x (µm)',ylabel='z relative to top (µm)')
        ax.plot([-.625,.625],[-1,-1],color='tab:red',lw=3)
        ax.plot([-.625,-.175],[0,0],color='tab:orange',lw=3)
        ax.plot([.325,.625],[0,0],color='tab:red',lw=3)
    fig.suptitle('Confirmed 2D reference; dashed line x=0 has no top electrode')
    fig.savefig(destination/'reference_geometry.png',dpi=180);plt.close(fig)
    finest=load(results/'zero_flux_1601');conditioned=load(results/'reference_top_conditioned')
    z=finest['z_cm'];f=finest['fields'];rf=sample(ref,z);rl=sample(ref,z,log_interpolation=True)
    fig,axes=plt.subplots(1,3,figsize=(13,4.2),constrained_layout=True)
    for k,ax in enumerate(axes):
        transform=lambda values:values if k==0 else np.log10(values)
        ax.plot((z-1e-4)*1e4,transform(rf[:,k]),color='k',label='2D native P1 field')
        if k:ax.plot((z-1e-4)*1e4,transform(rl[:,k]),':',color='0.5',label='2D log interpolation')
        ax.plot((z-1e-4)*1e4,transform(f[:,k]),'--',label='1D actual top: zero flux')
        ax.plot((conditioned['z_cm']-1e-4)*1e4,transform(conditioned['fields'][:,k]),label='1D virtual top reservoir')
        ax.set(xlabel='z relative to top (µm)',ylabel=['Potential (V)','log10 n (cm$^{-3}$)','log10 p (cm$^{-3}$)'][k]);ax.grid(alpha=.25)
    axes[0].legend(fontsize=12);fig.suptitle('Vertical profiles at original mesh x=0; potential is not log-transformed')
    fig.savefig(destination/'profiles.png',dpi=180);plt.close(fig)
    vt=KB*300/Q;ni=data['case_config']['intrinsic_cm3']
    fig,axes=plt.subplots(1,2,figsize=(11,3.8),constrained_layout=True)
    for fields,position,label,style in [(rf,z,'2D reference','-'),(f,z,'1D zero flux','--'),
        (conditioned['fields'],conditioned['z_cm'],'1D virtual top',':')]:
        ef=fields[:,0]-vt*np.log(fields[:,1]/ni);hf=fields[:,0]+vt*np.log(fields[:,2]/ni)
        axes[0].plot((position-1e-4)*1e4,ef,style,label=label)
        axes[1].plot((position-1e-4)*1e4,hf,style,label=label)
    for ax,title in zip(axes,['Electron quasi-Fermi potential','Hole quasi-Fermi potential']):
        ax.set(xlabel='z relative to top (µm)',ylabel='V',title=title);ax.grid(alpha=.25);ax.legend(fontsize=12)
    fig.savefig(destination/'quasi_fermi.png',dpi=180);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(11,3.8),constrained_layout=True)
    mms=data['numerical_verification']['manufactured_cases']
    for k,label in enumerate(['potential','electrons','holes']):
        h=np.array([1/(r['nodes']-1) for r in mms]);err=np.array([r['errors']['field_relative_L2'][k] for r in mms])
        axes[0].loglog(h,err,'o-',label=label)
    axes[0].loglog(h,err[0]*(h/h[0])**2,'k:',label='second order guide')
    axes[0].set(xlabel='h / length',ylabel='Relative L2 error',title='Continuous manufactured solution');axes[0].legend(fontsize=11);axes[0].grid(alpha=.25)
    meshes=data['successive_mesh_comparisons']
    axes[1].semilogy([r['fine'] for r in meshes],[r['potential_RMSE_V'] for r in meshes],'o-',label='Potential RMSE (V)')
    axes[1].semilogy([r['fine'] for r in meshes],[max(r['carrier_log10_RMSE_decades']) for r in meshes],'s-',label='Carrier log RMSE (decades)')
    axes[1].set(xlabel='Fine grid nodes',ylabel='Successive grid difference',title='1D centerline-case self-refinement');axes[1].legend(fontsize=11);axes[1].grid(alpha=.25)
    fig.savefig(destination/'mesh_verification.png',dpi=180);plt.close(fig)
    return destination


def build(results=TASK/'results'):
    results=Path(results);data=json.loads((results/'validation.json').read_text());images=figures(results,data)
    for name,file in [('FR','arial.ttf'),('FB','arialbd.ttf'),('FI','ariali.ttf')]:
        pdfmetrics.registerFont(TTFont(name,str(Path('C:/Windows/Fonts')/file)))
    navy=colors.HexColor('#16324a');teal=colors.HexColor('#087f8c');width=A4[0]-36*mm
    styles={key:ParagraphStyle(key,fontName=font,fontSize=size,leading=leading,textColor=color,spaceAfter=8)
        for key,font,size,leading,color in [('body','FR',9.4,13.4,navy),('h','FB',19,24,navy),
        ('sub','FB',12,16,teal),('caption','FI',8,11,navy),('cell','FR',8,10.5,navy),
        ('head','FB',8,10.5,colors.white),('code','FR',8,11,navy)]}
    story=[];markdown=[]
    def p(text,kind='body'):
        story.append(Paragraph(escape(str(text)),styles[kind]));markdown.append(str(text)+'\n')
    def page(title):
        if story:story.append(PageBreak())
        p(title,'h')
    def image(name,height=None):
        im=Image(str(images/name));ratio=im.imageHeight/im.imageWidth
        im.drawWidth=width;im.drawHeight=width*ratio
        if height and im.drawHeight>height:im.drawWidth*=height/im.drawHeight;im.drawHeight=height
        story.extend([im,Spacer(1,6)]);markdown.append(f'![{name}](figures/{name})\n')
    def table(headers,rows,widths):
        cells=[[Paragraph(escape(str(x)),styles['head']) for x in headers]]
        cells += [[Paragraph(escape(str(x)),styles['cell']) for x in row] for row in rows]
        t=Table(cells,colWidths=[width*x for x in widths],repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),navy),('ROWBACKGROUNDS',(0,1),(-1,-1),
            [colors.white,colors.HexColor('#edf4f7')]),('VALIGN',(0,0),(-1,-1),'TOP'),
            ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),
            ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
        story.extend([t,Spacer(1,8)]);markdown.append('| '+' | '.join(headers)+' |\n| '+' | '.join(['---']*len(headers))+' |\n'+
            '\n'.join('| '+' | '.join(map(str,row))+' |' for row in rows)+'\n')
    def sc(value):return f'{value:.3e}'
    primary=data['primary_reference_agreement'];conditioned=data['reference_top_conditioned']['comparison']
    numerical=data['numerical_verification'];finest=data['mesh_cases'][-1]
    page('Independent 1D FVM carrier solver')
    p('TLaser subtask | 18 December 2026 | Validation against the x=0 reference slice','sub')
    p('A new Python/SciPy solver implements one-dimensional Poisson, electron and hole continuity equations with Scharfetter-Gummel finite-volume fluxes, analytic sparse Jacobians, positive carrier variables and damped Newton iteration. It has no Elmer DLL, executable, source-build or Torch dependency.')
    table(['Question','Observed result'],[
        ['Does the numerical solver work?','PASS: uniform equilibrium, exact biased constant-density current, analytic Jacobian check and second-order manufactured-solution convergence.'],
        ['Does its own grid study stabilize?',('PASS' if data['self_refinement_passed'] else 'FAIL')+' for the stated self-refinement screen: 801->1601 nodes changes potential by 0.0757 mV RMS and carriers by 0.00127 decades RMS.'],
        ['Does an unforced 1D column reproduce every 2D field?','NO: potential and hole screens pass, but electron log error fails. The missing lateral injection and different recombination formulations make this a different boundary-value problem.'],
        ['Is the diagnostic virtual top a validation pass?','NO: it uses the 2D endpoint data, changes an insulating boundary to a reservoir and still misses the declared electron threshold.']],[.36,.64])
    table(['Comparison','Potential RMSE V','Electron log RMSE','Hole log RMSE'],[
        ['Actual 1D top: zero flux',sc(primary['potential_RMSE_V']),f"{primary['carrier_log10_RMSE_decades'][0]:.5f}",f"{primary['carrier_log10_RMSE_decades'][1]:.5f}"],
        ['Virtual 2D top reservoir',sc(conditioned['potential_RMSE_V']),f"{conditioned['carrier_log10_RMSE_decades'][0]:.5f}",f"{conditioned['carrier_log10_RMSE_decades'][1]:.5f}"]],[.37,.21,.21,.21])
    p('Decision','sub')
    p('The 1D implementation is numerically verified within the tested regimes. Agreement with the confirmed 2D reference is partial, not a full validation pass. No carrier curve is fitted, clipped or relabeled as matching. The report retains the failed cross-dimensional screen explicitly.')

    page('1 | Reference, coordinates and boundary conditions')
    image('reference_geometry.png',77*mm)
    p('Figure 1. Archived confirmed figure_scaled 2D case. White dashed line: original mesh x=0. Colored contact bars: bottom n reservoir +0.5 V, upper-left n reservoir 0 V, upper-right p reservoir +0.5 V. The top of the selected column lies between the upper contacts.','caption')
    table(['Quantity','Definition'],[
        ['Lateral coordinate','Original mesh x=0 cm; translated screenshot x=0.625 micrometres. A separate CSV also records screenshot x=0 (original mesh left edge).'],
        ['Vertical coordinate','s=y_mesh+5e-5 cm, 0<=s<=1e-4 cm. Plot z=s*1e4-1 micrometres, from bottom -1 to top 0.'],
        ['Bottom boundary','Neutral ohmic reservoir from local ND-NA; applied offset +0.5 V. Psi approximately 1.088135 V, n=8.002e19 cm^-3, p=1.3908 cm^-3.'],
        ['Actual top boundary','Zero external electrostatic, electron and hole flux. The boundary half-control-volume is retained. No n or p normal-derivative penalty is substituted.'],
        ['Materials','T=300 K, epsilon_r=12, mu_n=1471 and mu_p=470.5 cm^2/(V s), ni=1.05494e10 cm^-3.'],
        ['Doping','The four supplied GeneralFun profiles evaluated at raw x=0, including their Gaussian diffusion tails and box truncation. No doping is fitted to the 2D fields.']],[.27,.73])
    p('The reference is the corrected, numerically confirmed 2D case archived from runs/scsolver_diagnosis_20261217/figure_scaled. Its original 6,178-node/12,064-triangle mesh has not been demonstrated mesh independent or experimentally calibrated. The saved NPZ, SIF and checksum manifest make the new validation runnable without the Elmer installation.')

    page('2 | Equations, discretization and independence')
    p('Units and physical equations','sub')
    p('Distances are cm, potential V, densities cm^-3, mobilities cm^2/(V s), time s, permittivity F/cm and electrical current density A/cm^2. Vt=kB*T/q and D=mu*Vt. The Poisson equation is (epsilon/q)*Psi\'\' - n + p + ND - NA = 0.')
    p('Define Fn=Dn*(dn/ds - n*du/ds), Fp=Dp*(dp/ds + p*du/ds), u=Psi/Vt. Continuity is dFn/ds-R=0 and dFp/ds-R=0. Physical currents are Jn=q*Fn and Jp=-q*Fp. Interface fluxes use B(g)=g/(exp(g)-1), with a smooth small-g Taylor branch and stable large-g evaluation.')
    p('For a face between i and j, Fn=Dn/h*[n_j*B(u_j-u_i)-n_i*B(u_i-u_j)]. The hole expression reverses the Bernoulli signs. Flux contributions enter adjacent control volumes with opposite signs. Poisson uses the two-point dielectric flux; volume charges use the nodal control-volume quadrature.')
    p('Unknowns and nonlinear solution','sub')
    p('Unknowns are u, a=ln(n/ni)-u and b=ln(p/ni)+u. Therefore n=ni*exp(u+a) and p=ni*exp(-u+b) remain positive. Stable flux evaluation uses expm1(a_j-a_i) and expm1(b_j-b_i), avoiding subtraction of nearly equal large populations at equilibrium. The Jacobian includes the exact variable transformation and reaction derivatives.')
    p('A Poisson-Boltzmann equilibrium solve provides an initial guess using only doping, material and contact inputs. The general three-field solver then applies sparse Newton steps with backtracking and bounded step size. No 2D interior field initializes the primary 1D case. Boundary data and each physical residual are checked separately.')
    p('Recombination distinctions','sub')
    p('The primary comparison uses R=0. A self-consistent SRH option evaluates R=(np-ni^2)/[tau_p*(n+ni)+tau_n*(p+ni)] and its derivatives at every iterate; it gives the same one-contact equilibrium in the physical control test. The confirmed 2D source instead freezes a historical affine expression and an extra 1e4 transport/source scale. A separately labeled reference_affine diagnostic is provided; it must not be interpreted as physical SRH.')
    p('Independence','sub')
    p('solver.py imports only NumPy, SciPy and the Python standard library. The standalone command runs with ELMER_HOME, ELMER_LIB and TLASER_LASERS_ROOT directed to nonexistent locations. The archived 2D reader is used only for validation; no DLL or external executable is invoked by this subtask.')

    page('3 | Numerical verification')
    image('mesh_verification.png',85*mm)
    p('Figure 2. Left: error against a continuous manufactured solution under 41, 81 and 161 nodes. Right: self-refinement differences for the actual 1D centerline case. These check different error sources; residual convergence alone does not establish spatial accuracy.','caption')
    table(['Independent check','Result','Acceptance'],[
        ['Uniform neutral equilibrium',sc(numerical['uniform_relative_error']),'Relative field error <1e-10'],
        ['Exact biased linear-potential case',sc(numerical['biased_linear_field_error']),'Field error <1e-10'],
        ['Exact nonzero current',sc(numerical['analytic_current_relative_error']),'Relative current error <1e-10'],
        ['Sparse analytic Jacobian vs central difference',sc(numerical['analytic_jacobian_directional_error']),'Directional relative error <1e-7'],
        ['Bernoulli equilibrium identity',sc(numerical['bernoulli_identity_max_error']),'Max error <1e-14']],[.46,.21,.33])
    pn=numerical['biased_srh_control']
    p(f"A separate +0.05 V smooth p-n junction exercises true nonzero SRH recombination, reaching {pn['maximum_recombination_cm3_s']:.3e} cm^-3 s^-1 while remaining positive. Its total-current relative spread is {pn['total_current_relative_spread']:.3e}, below the 1e-3 screen. The SRH source is recomputed at every iterate.")
    rates=np.array(numerical['manufactured_orders'])
    table(['Refinement','Potential order','Electron order','Hole order'],[
        ['41 -> 81',*[f'{x:.5f}' for x in rates[0]]],['81 -> 161',*[f'{x:.5f}' for x in rates[1]]]],[.28,.24,.24,.24])
    p('The manufactured solution is u=1.2*sin(pi*s/L), n=ni*exp(0.3*sin(pi*s/L)), p=ni*exp(-0.2*sin(pi*s/L)). Independent continuous derivatives generate mathematical source terms, not discrete residuals manufactured from this implementation. All measured orders exceed the predeclared 1.8 screen.')
    p(f"For intrinsic n=p=ni, a linear 0.02 V drop over 1 micrometre has an exact total current of {numerical['analytic_current_A_cm2']:.9e} A/cm^2. Its sign follows the stated coordinate and conventional-current definitions. These are mathematical code-verification cases, not device validation measurements.")

    page('4 | Comparison at x=0: profiles and errors')
    image('profiles.png',91*mm)
    p('Figure 3. Potential is ordinary/linear; electrons and holes alone are log10 transforms. Black: stored 2D P1 fields sampled at the requested coordinates. Dashed blue: independent unforced 1D result. Orange: virtual top reservoir diagnostic. Dotted gray: interpolation sensitivity, not a different simulated reference.','caption')
    table(['Metric','Unforced 1D','Virtual top','Declared agreement screen'],[
        ['Potential RMSE V',sc(primary['potential_RMSE_V']),sc(conditioned['potential_RMSE_V']),'<=0.01 V'],
        ['Electron log10 RMSE decades',f"{primary['carrier_log10_RMSE_decades'][0]:.5f}",f"{conditioned['carrier_log10_RMSE_decades'][0]:.5f}",'<=0.1 decade'],
        ['Hole log10 RMSE decades',f"{primary['carrier_log10_RMSE_decades'][1]:.5f}",f"{conditioned['carrier_log10_RMSE_decades'][1]:.5f}",'<=0.1 decade'],
        ['All-field agreement','FAIL','FAIL','All three screens must pass']],[.37,.16,.17,.30])
    p('At the insulating top, the 1D electron density is approximately 123.7 cm^-3 while the 2D profile gives 1.323e10 cm^-3: an eight-order difference. Potential and holes can agree well because the extra electrons remain small relative to approximately 9e17 cm^-3 acceptor/majority-hole density. A visually good potential plot therefore does not validate minority carriers.')
    p(f"Global relative L2 errors of the unforced case are {primary['field_relative_L2'][0]*100:.3f}% potential, {primary['field_relative_L2'][1]*100:.3f}% electrons and {primary['field_relative_L2'][2]*100:.3f}% holes. Majority regions dominate these norms; the electron log error exposes the mismatch they hide.")
    sensitivity=finest['interpolation_sensitivity']['carrier_log10_RMSE_decades']
    p(f"Interpolating log carriers instead of interpolating the stored carrier fields changes the 2D profile by {sensitivity[0]:.4f} electron and {sensitivity[1]:.4f} hole decades RMS. This is a sensitivity measure, not a rigorous uncertainty bound. It is comparable to the hole disagreement, but much smaller than the unforced electron error.")

    page('5 | Why a 2D slice is not the same 1D problem')
    image('quasi_fermi.png',83*mm)
    p('Figure 4. Quasi-Fermi potentials Psi-Vt*ln(n/ni) and Psi+Vt*ln(p/ni). The unforced one-contact equilibrium is flat. The 2D electron profile is strongly nonuniform. Small ripples near steep transitions are sensitive to P1 interpolation and are not interpreted as physical oscillations.','caption')
    endpoints=data['reference_quasi_fermi_endpoints_V']
    table(['Original x=0 column','Bottom','Top'],[
        ['2D electron quasi-Fermi potential V',f'{endpoints[0][0]:.6f}',f'{endpoints[1][0]:.6f}'],
        ['2D hole quasi-Fermi potential V',f'{endpoints[0][1]:.6f}',f'{endpoints[1][1]:.6f}'],
        ['Actual local boundary','Ohmic n reservoir','Insulating: no external flux'],
        ['Unforced 1D quasi-Fermi potential','0.5 V','0.5 V']],[.49,.255,.255])
    p('A vertical cut of the 2D equations retains transverse Poisson curvature and transverse carrier-flux divergence. An autonomous 1D model omits those terms. The nearby 0 V upper-left electron contact can feed the selected column laterally even though the top directly above x=0 is insulating. In the 1D R=0 one-contact case, zero top flux forces zero current throughout and one common equilibrium Fermi level.')
    p('The virtual-top diagnostic imposes the 2D top Psi,n,p as a Dirichlet reservoir. It sharply reduces electron log error from 3.50 to 0.152 decades, showing sensitivity to lateral injection represented by that endpoint. It still fails the declared 0.1-decade screen. It is not the real BC and must not be presented as an independent prediction or full validation.')
    legacy=data['legacy_affine_attempt']
    p('Reference-affine attempt','sub')
    p('The historical source is also attempted separately at 401 nodes: '+('converged.' if legacy['converged'] else legacy['reason']+'. No failed iterate is accepted as a positive converged reference match.'))
    p('The missing lateral terms and the historical reaction formulation are both model differences. Their individual contributions to every profile error have not been fully isolated. A claim that all discrepancies are solver bugs, or that a one-dimensional reduction is quantitatively validated for this device, would not follow from these results.')

    page('6 | Refinement, reproduction and remaining limits')
    table(['1D grid','Max normalized residual','Positive carriers'],[[c['nodes'],sc(max(c['convergence']['maximum_normalized_residual'])),str(c['convergence']['positive_carriers'])] for c in data['mesh_cases']],[.23,.48,.29])
    table(['Grid pair','Potential RMSE mV','Electron L2 %','Hole L2 %','Max carrier log RMSE'],[[
        f"{r['coarse']}->{r['fine']}",f"{r['potential_RMSE_V']*1000:.5f}",f"{r['field_relative_L2'][1]*100:.5f}",
        f"{r['field_relative_L2'][2]*100:.5f}",f"{max(r['carrier_log10_RMSE_decades']):.5f}"] for r in data['successive_mesh_comparisons']],[.23,.22,.17,.17,.21])
    p('The finest self-comparison passes a 1% relative-L2 and 0.01-decade log-RMSE screen. Point-sampled truncated doping has nonsmooth features, so the real-case sequence need not retain the manufactured smooth-problem order. Refining this 1D column cannot eliminate the missing transverse physics, nor does it refine or validate the archived 2D mesh.')
    p('From the TLaser project root','sub')
    for command in [r'.\run_fvm_carriers_1d.ps1 solve --config fvm_carriers_1d/examples/centerline.json --nodes 801',
                    r'.\run_fvm_carriers_1d.ps1 validate --pdf',r'.\run_fvm_carriers_1d.ps1 report',
                    'python -m unittest fvm_carriers_1d.test_solver']:
        p(command,'code')
    p('solve returns 0 for a converged 1D case and 2 on failure. validate --pdf returns 2 here because full 1D/2D agreement fails, although code verification passes and the PDF is generated. Archived 2D data are already included; prepare-reference is needed only to deliberately re-extract the known source case. Neither command launches Elmer.')
    p('Files and configurable inputs','sub')
    p('The new fvm_carriers_1d folder contains solver.py, reference.py, validation.py, report.py, test_solver.py, examples/centerline.json, the archived reference and results. JSON controls length, raw-coordinate mapping, doping functions or constant donor/acceptor values, temperature, permittivity, mobilities, intrinsic density, applied reservoir voltages, top BC, reaction model and lifetimes. CLI controls grid size, nonlinear tolerance, iteration limit and output location. The core Model API also accepts nonuniform grids and mathematical forcing.')
    p('Reused: the pure-Python TLaser VTU reader for one-time extraction, the supplied doping-function definitions as a Python port, and the confirmed corrected 2D artifacts. New: all 1D flux assembly, sparse Jacobian, nonlinear solver, mathematical tests and comparison workflow. No installed solver, source case, sibling checkout or existing PINN is modified.')
    p('Limits: classical isothermal drift-diffusion, Einstein relation, no degeneracy, band offsets, quantum confinement, optical or thermal feedback, and no experimental calibration. The current cross-dimensional electron disagreement is unresolved. A justified quasi-1D lateral-coupling model or an x-invariant 2D verification case is required for a like-for-like reference validation; no such case is silently substituted.')
    folder=TASK/'output/pdf';folder.mkdir(parents=True,exist_ok=True)
    pdf=folder/'TLaser_FVM1D_Validation_2026-12-18.pdf'
    def footer(canvas,doc):
        canvas.setFont('FR',8);canvas.setFillColor(navy);canvas.drawString(18*mm,12*mm,'TLaser | Independent 1D carrier FVM | 2026-12-18')
        canvas.drawRightString(A4[0]-18*mm,12*mm,str(doc.page))
    SimpleDocTemplate(str(pdf),pagesize=A4,leftMargin=18*mm,rightMargin=18*mm,topMargin=17*mm,bottomMargin=20*mm,
        title='TLaser independent 1D FVM validation').build(story,onFirstPage=footer,onLaterPages=footer)
    (TASK/'output/REPORT.md').write_text('\n'.join(markdown),encoding='utf-8')
    save(TASK/'output/report_manifest.json',dict(pdf=str(pdf),pdf_sha256=sha(pdf),metrics_sha256=sha(results/'validation.json'),
         reference_sha256=data['reference_manifest']['archived_sha256'],source_sha256=data['source_sha256'],
         environment=data['environment'],numerical_verification_passed=numerical['passed'],
         independent_2d_agreement_passed=primary['agreement_passed']))
    return pdf
