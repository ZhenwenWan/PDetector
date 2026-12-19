"""Rebuild the detailed, evidence-linked PDetector implementation PDF."""
from datetime import datetime
import html
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak,KeepTogether
from reportlab.lib.pagesizes import A4
from .store import ROOT

REPO=ROOT.parent
FIG=ROOT/'results/report_figures'
OUT=REPO/'output/pdf/PDetector_Framework_Implementation_Report.pdf'
NAVY='#163446';TEAL='#087f82';GOLD='#b48b29';PALE='#edf4f5';GREY='#526773'


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def pct(x):return f'{100*x:.3f}%'


def figures(meta,validation,fit,campaign,output=None,translate=None,font_file=None):
    directory=Path(output) if output else FIG
    directory.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,
        'axes.spines.right':False,'axes.labelcolor':NAVY,'text.color':NAVY,'axes.edgecolor':'#9ab0b9',
        'axes.prop_cycle':plt.cycler(color=[TEAL,GOLD,'#567fa7','#bc7667','#6c8c69','#8676a1','#b474a2','#495c6c'])})
    def finish(fig,name):
        if translate:
            from matplotlib.text import Text
            from matplotlib.font_manager import FontProperties
            for item in fig.findobj(Text):
                item.set_text(translate(item.get_text()))
                if font_file:item.set_fontproperties(FontProperties(fname=str(font_file),size=item.get_fontsize(),weight=item.get_fontweight()))
        fig.tight_layout(pad=1.5);fig.savefig(directory/(name+'.png'),dpi=220,bbox_inches='tight',facecolor='white')
        fig.savefig(directory/(name+'.svg'),bbox_inches='tight',facecolor='white');plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,3.8));ax.set(xlim=(0,10),ylim=(0,4));ax.axis('off')
    boxes=[(.1,2.4,'1 / SIMULATOR','Five-layer case\nNative coupled physics'),(2.6,2.4,'2 / SURROGATE','Whole-device dataset\nDiscrete PINN + validation'),(5.1,2.4,'3 / CALIBRATOR','Measured I-V + knowns\nInfer unknown options'),(7.6,2.4,'4 / INVERSE DESIGN','Target I-V + bounds\nPropose design options')]
    for x,y,title,body in boxes:
        ax.add_patch(FancyBboxPatch((x,y),2.25,1.2,boxstyle='round,pad=.07',facecolor=PALE,edgecolor=TEAL))
        ax.text(x+.11,y+.95,title,fontsize=8,fontweight='bold');ax.text(x+.11,y+.48,body,fontsize=8,va='center')
    for x in [2.4,4.9,7.4]:ax.annotate('',xy=(x+.1,3),xytext=(x-.08,3),arrowprops={'arrowstyle':'->','color':TEAL})
    ax.plot([8.7,8.7,1.2],[2.25,1.95,1.95],color=GOLD,lw=1.5)
    ax.annotate('',xy=(1.2,2.25),xytext=(1.2,1.95),arrowprops={'arrowstyle':'->','color':GOLD,'lw':1.5})
    ax.text(5,1.55,'Simulator experiments -> checkpoint -> trial PINN update -> acceptance gate',ha='center',fontsize=9)
    ax.text(5,.6,'Persistent cases | datasets | numeric model bundles | jobs | campaigns | evidence exports',ha='center',fontsize=9)
    finish(fig,'architecture')
    manifest=read(ROOT/'results/dataset/dataset.json')
    fig,ax=plt.subplots(figsize=(8,4.1));a=np.array([r['features'] for r in manifest['train']]);b=np.array([r['features'] for r in manifest['heldout']])
    ax.scatter(1.1+.2*a[:,0],.9+.2*a[:,1],label='Training: 25 devices',s=42)
    ax.scatter(1.1+.2*b[:,0],.9+.2*b[:,1],label='Held out: 8 devices',marker='x',s=65,color=GOLD)
    ax.set(xlabel='n-layer thickness (um)',ylabel='Ionization scale',xlim=(1.085,1.315),ylim=(.885,1.115));ax.legend(loc='lower right');ax.grid(alpha=.15)
    finish(fig,'split')
    nominal=read(ROOT/'results/dataset/train/0012.json');profile=nominal['profiles'][-1]
    fig,axs=plt.subplots(1,2,figsize=(9,3.6));x=np.array(profile['x_m'])*1e6
    axs[0].semilogy(x,np.array(profile['electron_m3'])/1e6,label='Electrons');axs[0].semilogy(x,np.array(profile['hole_m3'])/1e6,label='Holes')
    axs[0].set(xlim=(0,2.3),xlabel='Depth (um), active stack',ylabel='Carrier density (cm^-3)');axs[0].legend()
    axs[1].plot(x,profile['temperature_K']);axs[1].set(xlabel='Depth (um), full device',ylabel='Lattice temperature (K)')
    for a in axs:a.grid(alpha=.15)
    finish(fig,'profiles')
    from .pinn import load
    model=load(ROOT/'results/pinn/model.zip');prediction=model.predict_units(model.arrays['heldout_x'])[0];v=meta['base_config']['voltages_V']
    fig,axs=plt.subplots(1,2,figsize=(9,3.7))
    for i,(ref,p) in enumerate(zip(model.arrays['heldout_current'],prediction)):
        line,=axs[0].semilogy(v,abs(ref)*1e6,label=f'Device {i}')
        axs[0].semilogy(v,abs(p)*1e6,'--',color=line.get_color())
    axs[0].set(xlabel='Reverse bias (V)',ylabel='Current magnitude (uA)');axs[0].legend(ncol=2,fontsize=7)
    e=validation['heldout_errors'];ids=np.arange(len(e));axs[1].bar(ids-.17,[100*r['rms_relative'] for r in e],.34,label='Curve RMS')
    axs[1].bar(ids+.17,[100*r['maximum_relative'] for r in e],.34,label='Maximum point')
    axs[1].axhline(2,color=TEAL,ls=':',label='2% RMS gate');axs[1].axhline(5,color=GOLD,ls=':',label='5% max gate')
    axs[1].set(xlabel='Held-out device',ylabel='Relative error (%)',ylim=(0,5.7));axs[1].legend(fontsize=7)
    for a in axs:a.grid(alpha=.15)
    finish(fig,'heldout')
    fig,axs=plt.subplots(1,2,figsize=(9,3.3))
    for m in meta['physics_training']:
        h=m['history'];axs[0].semilogy([r['step'] for r in h],[r['data_loss'] for r in h],marker='.',label=f'Member {m["member"]+1}')
        axs[1].semilogy([r['step'] for r in h],[r['physics_loss'] for r in h],marker='.')
    axs[0].set(xlabel='Joint physics training step',ylabel='Normalized data MSE');axs[0].legend(fontsize=8)
    axs[1].set(xlabel='Joint physics training step',ylabel='Native constraint loss')
    finish(fig,'training')
    fig,axs=plt.subplots(1,2,figsize=(9,3.7));v=fit['voltage_V']
    for key,label,style in [('measured_current_A','Synthetic measurement','o-'),('fitted_current_A','PINN fit','--'),('physics_current_A','Physics recheck',':')]:
        axs[0].plot(v,abs(np.array(fit[key]))*1e6,style,label=label)
    axs[0].set(xlabel='Reverse bias (V)',ylabel='Current magnitude (uA)');axs[0].legend(fontsize=8)
    axs[1].bar(v,fit['weighted_residual'],width=2.2);axs[1].axhline(0,color=GREY,lw=.6);axs[1].set(xlabel='Reverse bias (V)',ylabel='PINN residual / effective sigma')
    for a in axs:a.grid(alpha=.15)
    finish(fig,'calibration')
    fig,axs=plt.subplots(1,2,figsize=(9,3.7));v=campaign['target']['voltages_V'];axs[0].plot(v,abs(np.array(campaign['target']['current_A']))*1e6,'k-',lw=2,label='Target')
    for e in campaign['experiments']:axs[0].plot(v,abs(np.array(e['observed_current_A']))*1e6,'--',label=f'Experiment {e["iteration"]}')
    axs[0].set(xlabel='Reverse bias (V)',ylabel='Current magnitude (uA)');axs[0].legend(fontsize=8)
    h=campaign['history'];axs[1].plot([0]+[r['iteration'] for r in h],[campaign['initial_summary']['retained_count']]+[r['retained_count'] for r in h],'o-')
    axs[1].set(xlabel='Simulator experiment iteration',ylabel='Retained candidate options',xticks=[0,1,2,3]);axs[1].grid(alpha=.15)
    finish(fig,'campaign')
    fig,ax=plt.subplots(figsize=(8,4));pool=np.array(campaign['pool']);_,mean,std,error,margin,retain,distance=__import__('pdetector.inverse',fromlist=['analyze']).analyze(campaign,load(campaign['model_path']))
    ax.scatter(1.1+.2*pool[:,0],.9+.2*pool[:,1],s=7,color='#d0dce1',label='Tested search pool')
    ax.scatter(1.1+.2*pool[retain,0],.9+.2*pool[retain,1],s=10,color=TEAL,label='Retained heuristic options')
    for e in campaign['experiments']:ax.scatter(e['config']['n_layer_um'],e['config']['ionization_scale'],marker='*',s=110,color=GOLD)
    ax.scatter(1.23,1.045,marker='x',s=80,color=NAVY,label='Hidden synthetic target design')
    ax.set(xlabel='n-layer thickness (um)',ylabel='Ionization scale');ax.legend(fontsize=8,loc='lower right');ax.grid(alpha=.15)
    finish(fig,'envelope')


def build():
    meta=read(ROOT/'results/pinn/metadata.json');validation=read(ROOT/'results/validation/acceptance.json')
    fit=read(ROOT/'results/validation/calibration/fit.json');campaign=read(ROOT/'results/validation/campaign/campaign.json')
    dataset=read(ROOT/'results/dataset/dataset.json');benchmark=validation['benchmark'];env=validation['environment']
    figures(meta,validation,fit,campaign)
    for name,file in [('Arial','arial.ttf'),('ArialBold','arialbd.ttf'),('ArialItalic','ariali.ttf'),('Consolas','consola.ttf')]:
        if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(next(p for p in [Path('C:/Windows/Fonts')/file,Path('/usr/share/fonts/truetype/dejavu')/dict(Arial='DejaVuSans.ttf',ArialBold='DejaVuSans-Bold.ttf',ArialItalic='DejaVuSans-Oblique.ttf',Consolas='DejaVuSansMono.ttf')[name],Path(__import__('reportlab').__file__).parent/'fonts'/dict(Arial='Vera.ttf',ArialBold='VeraBd.ttf',ArialItalic='VeraIt.ttf',Consolas='Vera.ttf')[name]] if p.exists()))))
    pdfmetrics.registerFontFamily('Arial',normal='Arial',bold='ArialBold',italic='ArialItalic',boldItalic='ArialBold')
    styles={
        'title':ParagraphStyle('title',fontName='ArialBold',fontSize=34,leading=39,textColor=colors.HexColor(NAVY),spaceAfter=18),
        'h1':ParagraphStyle('h1',fontName='ArialBold',fontSize=23,leading=28,textColor=colors.HexColor(NAVY),spaceAfter=16),
        'h2':ParagraphStyle('h2',fontName='ArialBold',fontSize=12,leading=16,textColor=colors.HexColor(TEAL),spaceBefore=12,spaceAfter=7),
        'body':ParagraphStyle('body',fontName='Arial',fontSize=10.2,leading=14.5,textColor=colors.HexColor(NAVY),spaceAfter=9),
        'small':ParagraphStyle('small',fontName='Arial',fontSize=8.5,leading=11.5,textColor=colors.HexColor(GREY),spaceAfter=7),
        'cell':ParagraphStyle('cell',fontName='Arial',fontSize=8.8,leading=12,textColor=colors.HexColor(NAVY)),
        'code':ParagraphStyle('code',fontName='Consolas',fontSize=8.4,leading=12,textColor=colors.HexColor(NAVY),backColor=colors.HexColor(PALE),borderPadding=9,spaceBefore=4,spaceAfter=12)}
    story=[];sections=[]
    def p(text,style='body'):story.append(Paragraph(text,styles[style]))
    def section(title):
        if story:story.append(PageBreak())
        sections.append(title);p(f'{len(sections):02d} / IMPLEMENTATION REPORT','small');p(title,'h1')
    def sub(title):p(title,'h2')
    def table(headers,rows,widths=None):
        allrows=[[Paragraph('<b>'+html.escape(str(x))+'</b>',styles['cell']) for x in headers]]
        allrows += [[Paragraph(html.escape(str(x)).replace('\n','<br/>'),styles['cell']) for x in row] for row in rows]
        t=Table(allrows,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(PALE)),('VALIGN',(0,0),(-1,-1),'TOP'),
            ('LINEBELOW',(0,0),(-1,0),.7,colors.HexColor(TEAL)),('LINEBELOW',(0,1),(-1,-1),.3,colors.HexColor('#dce5e9')),
            ('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
        story.append(t);story.append(Spacer(1,10))
    def pic(name,caption,width=480):
        im=Image(str(FIG/(name+'.png')));iw,ih=im.imageWidth,im.imageHeight
        im.drawWidth=width;im.drawHeight=width*ih/iw;story.append(im);p(caption,'small')
    def code(text):p(html.escape(text).replace('\n','<br/>'),'code')
    # CONTENT
    section('PDetector')
    p('A browser framework for closed-loop photodetector design and optimization','title')
    p('Detailed implementation and validation report<br/>APD project | 19 December 2026','small')
    p('PDetector connects four working components: a native simulator, a physics-informed neural surrogate, a trained-model calibrator, and a persistent inverse designer. The current prototype uses a one-dimensional five-layer all-InP photodetector.')
    table(['Delivered outcome','Measured evidence'],[
        ['Browser application','Four workspaces, durable history, saved cases, numeric model import/export and campaign checkpoints'],
        ['PINN acceptance',f'25 training / 8 held-out devices; worst curve RMS {pct(meta["worst_curve_rms_relative"])}; maximum point error {pct(meta["maximum_relative"])}'],
        ['Fresh same-workload timing',f'{benchmark["speedup"]:.1f}x aggregate speedup; model loading included; 64 requested bias points'],
        ['Closed-loop target match',f'{pct(campaign["best_experiment"]["objective_rms"])} RMS verified by the native simulator; three experiments recorded'],
        ['Regression and evidence','48 tests pass; original solver source hashes preserved; acceptance audit passes']], [143,355])
    p('The delivered model is deliberately bounded: two learned design options, eight discrete voltages and fixed remaining conditions. Calibration and target matching are demonstrated against simulator-generated curves. These results establish a functioning numerical workflow; measured-device accuracy, global uniqueness and global optimality remain unestablished.','small')

    section('Requirements and delivery map')
    p('The latest user clarification governs this implementation: develop a browser app under APD, restrict the current device representation to a five-layer 1D prototype, and name the framework PDetector. The earlier three-layer workspace remains historical. This report describes the new framework and its actual neural model.')
    table(['Requested component','Implemented behavior and evidence'],[
        ['1. Simulator','Five-layer geometry and operating controls; original APD1DSolver/Reference backend; continuation; convergence statuses; I-V and depth plots; saved/imported cases and exports.'],
        ['2. Surrogate','Physics-generated cases; whole-device training/holdout split; neural ensemble plus reduced-order field decoder; governing-equation/BC/current losses; configurable training, verification, plots and portable model bundles.'],
        ['3. Calibrator','Measured I-V plus known inputs; selected unknown trained options and physical bounds; weighted multistart optimization with the active PINN; rank/uncertainty diagnostics and independent physics recheck.'],
        ['4. Inverse designer','Target I-V and option bounds; iterative proposal and simulator experiments; evidence assimilation; accepted/rejected model versions; retained-option visualization and resumable campaigns.'],
        ['Detailed PDF','This report, reproducible builder, separate high-resolution PNG/SVG figures and machine-readable supporting artifacts.']], [125,373])
    sub('Acceptance rule retained from the conversation')
    p('A model is enabled only when every held-out curve has at most 2% RMS and 5% maximum point relative error. The documented denominator floor is 1e-10 A. Every reported delivered held-out current is above this floor; no near-zero current accuracy claim is made.')
    sub('What is demonstrated')
    p('The framework is exercised end to end using the same native simulator as the experimental oracle specified by the user. The delivered PINN covers n-layer thickness and ionization scale. The pipeline can generate other supported continuous-feature domains, but those require their own data, training and acceptance evidence.')

    section('Architecture and data ownership')
    pic('architecture','The four browser workspaces share a local scientific backend and durable evidence. The inverse loop returns actual simulator experiments to the learning pipeline.')
    p('A standard-library HTTP server serves the application on 127.0.0.1:8766. The interface is plain HTML/CSS/JavaScript with responsive cards, SVG charts, bias/field selectors and numerical details. One background worker runs expensive jobs so requests can poll progress without blocking the interface.')
    p('Each job receives a separate run directory. The catalog records cases, datasets, model bundles, jobs and campaigns. A model stores the base configuration, feature domain, exact voltage grid, normalizers, POD basis, neural parameters, validation results and solver fingerprint. The original solver modules are reused without source changes.')
    sub('Closed-loop evidence contract')
    p('A design proposal becomes an experiment only after an independent native physics solve succeeds. The experimental curve and fields are saved before trial retraining. A new model version becomes active only if it passes the held-out error gate; a failed trial remains inspectable while the accepted model is retained.')
    p('Changing physics sources invalidates the dataset/model fingerprint. Changing an input fixed during training invalidates PINN compatibility. A prediction request then uses the simulator and records the fallback reason. Calibration and inverse design require a compatible accepted model rather than silently switching the optimizer to a different engine.')

    section('Five-layer device and native physics')
    table(['Layer role','Thickness (um)','Doping (cm^-3)'],[
        ['p-contact',.2,'NA = 2e17'],['p-layer',.6,'NA = 1e16'],['graded transition',.08,'Smooth p-to-n transition'],['n-multiplication layer',1.2,'ND = 1e15'],['n-substrate',100,'ND = 1e17']], [215,113,170])
    p('All five regions are InP. These fixed roles retain the existing Reference geometry, smoothing and graded substrate mesh. At mesh factor 1 the device has 417 nodes; mesh factors 1-4 are supported by the simulator schema. The delivered neural model is specific to factor 1 and its fixed interface smoothing.')
    p('The backend jointly solves electrostatic potential, electron and hole transport, and lattice temperature. It uses conservative finite-volume balances, Scharfetter-Gummel carrier fluxes, a coupled Newton solve, optical generation, local field-dependent impact ionization, velocity saturation and the existing steady thermal closure. The cathode is at positive reverse bias relative to the zero-volt anode; terminal current is exported with its native sign.')
    table(['Nominal operating input','Value'],[
        ['Optical power / wavelength','10 uW / 800 nm'],['Diameter / reflectance / absorption','30 um / 0.3 / 1e6 m^-1'],['Ambient / thermal boundary','300 K / substrate sink'],['Requested reverse biases','0, 20, 40, 60, 70, 75, 80, 85 V'],['Default ionization scale','1.0; existing temperature-table law']], [239,259])
    p('This remains a reduced steady local-avalanche model. No heterojunction band offsets, nonlocal avalanche, tunneling, Geiger/transient response or external circuit dynamics are introduced. A wide simulator schema is not evidence that every point in that schema has been experimentally or mesh-independently validated.','small')

    section('Simulator workflow and numerical behavior')
    p('The simulator workspace exposes each layer thickness and role-specific doping, optical/thermal controls, mesh and voltage grid. A five-segment stack schematic makes the current geometry visible. Cases can be reset, saved, imported from JSON or exported before solving.')
    p('Each curve starts at equilibrium/zero bias and advances with at most 5 V continuation steps, carrying forward the previous fields. Failed steps are bisected recursively, up to depth 8 with a 0.01 V minimum step. Requested points use the original coupled solve at tolerance 1e-10 and at most 120 Newton iterations. Failed attempts remain in the continuation trace.')
    pic('profiles','Native 85 V profiles for the nominal training-grid center. The carrier plot focuses on the active stack; the temperature plot includes the substrate.')
    p('The default 85 V terminal current is approximately -16.9341 uA and the peak temperature approximately 303.042 K, matching the archived five-layer reference within the regression tolerance. The UI plots current magnitude for readability while exported JSON/CSV preserve signed amperes. Carrier profiles are stored in m^-3; the layer editor uses cm^-3.')
    p('A nonconverged point is explicitly marked and its current is null. It cannot enter training, calibration evidence or experimental truth as a fabricated zero. Bias-selectable potential, carrier, lattice-temperature and electric-field plots distinguish converged physics fields from neural current predictions, which do not claim Newton convergence.')

    section('Dataset generation and scope')
    pic('split','The delivered tensor grid contains 25 complete training devices; eight Latin-hypercube devices are held out. Every device carries all eight bias points and its full fields.')
    p('The delivered domain is n-layer thickness 1.1-1.3 um and ionization scale 0.9-1.1. All other design and operating inputs are fixed at the nominal configuration. Training uses a 5 by 5 tensor grid; the eight holdouts use a seeded Latin hypercube (seed 4719). No holdout voltage from a given device leaks into its training split.')
    p(f'All 33 configurations converged with no exclusions. Generation took {dataset["seconds"]:.1f} seconds on this machine, including native solves and artifact writes. The manifest retains normalized feature coordinates, curve filenames, exact configuration, split policy and source fingerprint. Dataset readers reject stale or incomplete generation runs.')
    p('The configurable pipeline supports one to four continuous trained features, 3-9 grid points per feature, 4-40 held-out devices and at most 250 training configurations per generation run. These controls limit local workload. A four-feature domain is a supported training request, not a prevalidated four-feature model.')
    p('The current model emits the eight verified bias values directly. Requests for subsets of this grid are supported; untrained voltages require native physics. Learning a continuous-voltage response or a much wider design/condition domain is future work.')

    section('Discrete PINN model and training')
    p('PDetector implements a discrete physics-informed neural reduced-order model. Inputs are normalized design features. Outputs are the eight transformed terminal currents plus coefficients of a full-field POD decoder. A quadratic trend is fitted on training devices, and a trainable two-hidden-layer tanh network learns the correction. Three independently seeded members form the delivered ensemble; each hidden layer has 48 units.')
    p('POD uses only training fields. Potential is scaled by 87 V, carrier logarithms by 30, and temperature rise by 10 K. Sixteen retained modes reconstruct the stacked four-field/eight-bias vector, with retained training variance 0.9999999999991681. This is training reconstruction quality, not an independent neural-field accuracy guarantee.')
    code('z_I = asinh(I / 1e-10 A)\nq(theta) = quadratic_trend(theta) + MLP(theta)\nfields(theta) = field_mean + POD_coefficients(theta) @ basis\nL_joint = 30 L_data + 0.03 L_physics\nL_physics = mean(four equation losses) + 0.2 L_BC + 0.01 L_current')
    p('The field decoder maps back to the original solver unknowns. The physics objective evaluates the actual APD1DSolver finite-volume residual, including contact rows, plus terminal-current consistency against the current head. Residuals use an asinh transform to temper scale disparities. Boundary rows are additionally weighted in the loss.')
    table(['Training stage','Delivered setting'],[['Data fitting','Adam: 1600 epochs, learning rate 0.004'],['Data refinement','L-BFGS: at most 350 iterations'],['Joint physics/data stage','80 Adam steps, learning rate 1e-5; physics weight 0.03'],['Precision / execution','CPU float64; one PyTorch thread'],['Measured training time',f'{meta["training_seconds"]:.3f} seconds, excluding dataset generation']], [235,263])
    p('Physics collocation uses the first, middle and last training devices at the middle and final bias: six fixed device/bias combinations. This is a finite discrete constraint set, not continuous random coordinate collocation.','small')

    section('Differentiable physics and evidence limits')
    p('The custom PyTorch autograd operation evaluates the original native residual in its forward pass. Its backward pass multiplies the incoming adjoint by the native sparse residual Jacobian transpose and the derivative of asinh. The backend builds this Jacobian with centered finite differences; terminal-current derivatives similarly perturb the two adjacent face nodes. PyTorch carries the resulting gradient through the field decoder and neural parameters. Species-row scales are fixed from the corresponding training target fields, rather than differentiated as state-dependent normalizers.')
    p('This is discrete differentiation through the existing finite-volume equations. It does not claim continuous-coordinate automatic differentiation of PDE derivatives. A regression test compares the custom adjoint directional derivative against a finite difference of the complete constraint output, using a 1% relative tolerance; the test passes.')
    pic('training','Recorded joint-stage data and native constraint losses. Collocation cycles through six states, so adjacent values are not evaluations of one fixed residual sample.')
    table(['Ensemble member','Mean physics loss before','Mean physics loss after'],[[m['member']+1,f'{m["physics_loss_before"]:.3e}',f'{m["physics_loss_after"]:.3e}'] for m in meta['physics_training']], [130,184,184])
    p('Physics losses are already very small after supervised field fitting, and two members increase slightly during the joint stage. The loss is active and its gradient is tested, but these data do not establish that physics fine tuning improves generalization. A data-only ablation and wider collocation study would be needed for that claim.')

    section('Held-out accuracy and model acceptance')
    pic('heldout','Solid curves: native physics. Dashed curves: PINN ensemble mean. Acceptance is checked separately on every held-out device, rather than only on a pooled average.')
    table(['Held-out device','Curve RMS error','Maximum point error'],[[i,pct(r['rms_relative']),pct(r['maximum_relative'])] for i,r in enumerate(validation['heldout_errors'])], [160,169,169])
    p('Relative error is |I_PINN - I_physics| / max(|I_physics|, 1e-10 A); curve RMS is the square root of the mean squared relative error over its eight bias values. All delivered held-out reference currents exceed the floor. Worst curve RMS is 1.633%, and the maximum point error is 4.616%, so both agreed thresholds pass.')
    p('The eight holdouts gate initial acceptance and trial feedback-model selection. They are never added to training. Reusing them for model selection still introduces selection dependence; a new independent post-selection test set is required to estimate the final adaptive model performance without that dependence.','small')

    section('Prediction timing and operational guards')
    p(f'A fresh benchmark reran all eight held-out configurations with the native continuation solver, then independently loaded the exported model and predicted the same eight-point curves. Total native solve time was {benchmark["physics_seconds"]:.3f} seconds; total model load plus prediction time was {benchmark["prediction_seconds"]:.3f} seconds. The aggregate ratio was {benchmark["speedup"]:.1f}x. Artifact export, dataset generation and training are excluded from both timed paths.')
    table(['Device','Native physics (s)','Load + PINN (s)','Speedup'],[[r['heldout_device'],f'{r["physics_seconds"]:.3f}',f'{r["prediction_seconds"]:.4f}',f'{r["speedup"]:.1f}x'] for r in benchmark['rows']], [80,140,150,128])
    p('These are local single-run wall-clock observations on one machine, with other desktop work possible during measurement. They are not a latency service-level guarantee or a multi-run statistical benchmark. The benchmark includes model reconstruction/loading for each curve rather than quoting only an already-loaded forward pass.')
    table(['Guard condition','Operational behavior'],[
        ['Missing, invalid or unaccepted model','Prediction records a reason and runs physics'],['Changed native physics fingerprint','Require fresh data/model; no stale prediction'],['Feature outside learned bounds','Run physics; no silent extrapolation'],['Fixed geometry, material, mesh or condition changed','Run physics; regenerate a matching dataset to use a PINN'],['Voltage not in verified grid','Run physics; no unverified interpolation'],['Calibration / inverse model incompatible','Reject the request with an actionable message']], [237,261])
    p(f'Environment: Python {env["python"]}, NumPy {env["numpy"]}, SciPy {env["scipy"]}, PyTorch {env["torch"]}; Windows CPU execution, one PyTorch thread. Processor: {html.escape(env["processor"])}.','small')

    section('Calibrator: inference from a measured curve')
    p('The calibrator consumes a signed I-V curve, positive absolute current uncertainties, the known configuration and explicit ambient/wavelength conditions. The user selects unknown trained design options with bounds and initial values. All unselected design and operating inputs remain fixed. The interface can load the last simulator experiment, the delivered example, a complete JSON specification, or a voltage/current/sigma CSV.')
    p('Five seeded multistart bounded least-squares optimizations use the accepted PINN for every forward fit evaluation. Parameter coordinates are normalized to their selected bounds. The objective weights each residual by an effective sigma that combines supplied measurement sigma and the model worst held-out RMS error.')
    code('sigma_eff,i^2 = sigma_measured,i^2 + (|I_measured,i| * e_model,RMS)^2\nr_i = (I_PINN(theta)_i - I_measured,i) / sigma_eff,i\nminimize sum_i r_i^2 within selected physical/trained bounds')
    p('The fitted weighted sensitivity matrix is analyzed by singular-value decomposition. Scaled rank, condition number, nearby multistart alternatives, bound proximity and local covariance are reported. Rank deficiency or broad/equivalent solutions can mark the result non-unique or candidate-only. These checks are local diagnostics and do not prove global identifiability.')
    p('A final independent simulator run at the fitted design compares PINN-versus-physics and physics-versus-measurement. If model discrepancy exceeds the accepted 2% RMS or 5% maximum limit, the result is flagged as a candidate. The optimizer never receives the hidden synthetic truth values as additional observations.')
    table(['Synthetic demonstration','Result'],[['Known n-layer thickness','1.23 um'],['Hidden ionization scale','1.045'],['Recovered ionization scale',f'{fit["parameters"]["ionization_scale"]["value"]:.9f}'],['Local 1-sigma',f'{fit["parameters"]["ionization_scale"]["local_1sigma"]:.6f}'],['Local rank / status','1 of 1 / identified']], [237,261])

    section('Calibration result and uncertainty')
    pic('calibration','The PINN fits the synthetic measurement, followed by a fresh native physics recheck. Residuals on the right use the combined measurement/emulator effective sigma.')
    table(['Diagnostic','Value'],[['PINN versus physics at fitted design',f'RMS {pct(fit["model_vs_physics"]["rms_relative"])}; maximum {pct(fit["model_vs_physics"]["maximum_relative"])}'],['Physics recheck versus measurement',f'RMS {pct(fit["physics_vs_measurement"]["rms_relative"])}; maximum {pct(fit["physics_vs_measurement"]["maximum_relative"])}'],['Weighted chi-squared / degrees of freedom',f'{fit["chi_squared"]:.6f} / {fit["degrees_of_freedom"]}'],['Total calibration time',f'{fit["seconds"]:.3f} seconds, including final physics recheck']], [237,261])
    p('The recovered ionization scale differs from the hidden value by about 1.025%. This is a successful constrained model-based workflow, but it is not exact parameter recovery. The supplied synthetic measurement sigma is 0.5%; emulator approximation dominates the effective weighting and shifts the optimum. The local 1-sigma interval does not cover every possible model-form or systematic error.')
    p('The weighted residuals are small partly because the effective sigma includes the held-out emulator RMS. A low weighted chi-squared therefore cannot be interpreted as measured-device agreement or proof that the supplied experimental noise was correctly estimated. The simulator recheck and signed residual export are the more direct evidence for this demonstration.')
    p('The output directory contains the fitted configuration, measurement specification, fit diagnostics, physics-rechecked curve, residual CSV and a self-contained HTML report. The browser displays the parameter table, known inputs, alternative solutions and measured/PINN/physics curves.')

    section('Inverse designer: closed-loop algorithm')
    p('A campaign begins with a target I-V curve, target RMS tolerance, known configuration, selected design-option bounds and a compatible accepted PINN. It uses the complete verified voltage grid. The delivered target is a separate simulator-generated curve with hidden design n-layer thickness 1.23 um and ionization scale 1.045; the search is given only its target current and option bounds.')
    p('The initial pool contains 768 Latin-hypercube candidates (seed 2026). Predicted target mismatch, ensemble spread, held-out model RMS and distance from observed experiments form a heuristic retention margin. The first proposed design is obtained by bounded multistart optimization of the PINN target objective and is appended to the pool. Later steps alternate target exploitation and uncertain-envelope exploration.')
    code('Retain a candidate if predicted target RMS <= target tolerance + margin.\nmargin = 2 * heldout_RMS + 2 * relative_ensemble_spread\n         + 0.03 * nearest_observation_distance / sqrt(feature_count)')
    code('1. Propose a design inside selected and trained bounds.\n2. Independently solve the simulator at that design.\n3. Save the experimental curve, full fields and pending-update checkpoint.\n4. Warm-train a trial PINN using accumulated new experiments.\n5. Recheck the unchanged held-out set.\n6. Accept only a passing model; otherwise keep the prior model.\n7. Recompute the retained pool, ranges and best verified target error.')
    p('A trial update uses shorter warm training: 300 Adam epochs, up to 120 L-BFGS iterations and 30 physics steps. New physics fields project onto the existing training POD basis; held-out configurations are explicitly forbidden from assimilation. The trial model is saved even if it is rejected.')
    p('Experiments are saved before retraining. If interrupted after the solve, restart finishes the pending update without generating a duplicate experiment. Users may instead import a current PDetector simulator result with full fields. Provenance, fixed conditions, domain, grid and duplicate checks apply before that evidence enters the campaign.')
    p('The retention margin is an acquisition heuristic. Candidate counts can narrow or widen after updates; an empty retained set cannot certify global infeasibility, and a good target match cannot establish a unique design or global optimum.','small')

    section('Three-experiment design demonstration')
    pic('campaign','Independent simulator experiments compared with the target, and retained candidate counts after feedback. Initial filtered pool: 266 of 768; the first optimized proposal increases the raw pool to 769.')
    table(['Iteration','Tested RMS','Retained','Trial max error','Model action'],[[h['iteration'],pct(h['tested_rms']),h['retained_count'],pct(h['new_model_max_error']),'Accept v2' if h['updated_model_accepted'] else 'Reject; retain v2'] for h in campaign['history']], [65,96,77,115,145])
    best=campaign['best_experiment']
    p(f'The first independent experiment achieved {pct(best["objective_rms"])} RMS against a target tolerance of 2%. Its design was n-layer thickness {best["config"]["n_layer_um"]:.9f} um and ionization scale {best["config"]["ionization_scale"]:.9f}. This differs from the hidden target design while matching its curve closely, illustrating design ambiguity rather than exact truth recovery.')
    p('The first feedback model passed acceptance and became version 2. Two subsequent exploratory experiments were run to demonstrate continued evidence collection and envelope refinement after finding a target match. Their trial models exceeded the 5% maximum-error gate and were rejected. The prior accepted version 2 remained active; trial version labels do not imply acceptance.')
    p('Best verified error remains 0.101% RMS through all three iterations. Later tested candidates have about 1.912% and 2.162% target RMS. The campaign stores all observations rather than displaying only its best result.','small')

    section('What was narrowed, and what was not')
    pic('envelope','Final retained candidate pool under accepted model version 2. Gold stars are independent simulator experiments; the cross is hidden target truth shown only for retrospective analysis.')
    table(['Selected option','Original bounds','Final retained envelope'],[[k,' to '.join(f'{v:.6f}' for v in b),' to '.join(f'{v:.6f}' for v in campaign['latest_summary']['ranges'][k])] for k,b in campaign['options'].items()], [170,154,174])
    p('After the initial model filter, 266 candidates were retained. Feedback produced counts 220, 211 and 209. The n-layer envelope narrowed primarily at its upper edge. The ionization-scale envelope still spans almost its full original interval. Its broad range is substantive evidence: this target curve does not uniquely constrain both options under the present error margin and search method.')
    p('The candidate envelope is bounded by the sampled pool and heuristic acquisition/retention logic. It is not a posterior credible region, simultaneous confidence set or certified elimination of all other designs. A different pool, stronger measurements or a different uncertainty model may change it. Correlated geometry and avalanche changes can produce similar I-V behavior.')
    p('Useful next experiments would change independently informative conditions, such as a second optical power or temperature, after building and validating a surrogate over those conditions. The delivered model fixes them, so the current application correctly requires new training before using such a multi-condition design inference workflow.')

    section('Browser workflow and durable artifacts')
    table(['Workspace','Practical sequence'],[['Simulator','Edit the five-layer stack -> save/import case -> run -> inspect I-V and selected-bias field profiles -> export or verify PINN.'],['PINN surrogate','Select feature intervals -> generate dataset -> choose dataset and learning settings -> train -> inspect held-out curves/errors/losses -> export/import active model.'],['Calibrator','Load example or measured specification -> select unknowns and known values -> fit -> review parameters, residuals, rank and native recheck.'],['Inverse designer','Load target -> set option bounds -> create campaign -> run one or more experiments or ingest a saved simulator result -> inspect range/history/model decisions.'],['History','Reopen completed jobs and saved evidence after navigation or a server restart.']], [119,379])
    p('The active model selector is shared across workspaces. Its badge distinguishes accepted from experimental models. The delivered model, dataset, nominal saved case and three-experiment demonstration campaign are registered automatically. Training/generation run in background jobs with progress logs; workflow buttons are disabled while a browser-submitted job is active.')
    p('Model ZIPs contain JSON metadata and numeric NPZ arrays only; loading uses allow_pickle=False. File count, uncompressed size, format, member count, width and finite arrays are checked. Local artifact routes enforce path containment. Cross-origin mutation requests are rejected and request sizes are capped. This is a localhost scientific prototype rather than an authenticated multi-user service.')
    p('Catalog writes use atomic replacement with bounded retry for transient Windows file locks, which were encountered during browser testing in the OneDrive-backed workspace. Interrupted jobs are marked explicitly on restart. Campaign checkpoints remain durable and can be resumed. The retry behavior is covered in the persistence regression test.')
    p('Exports include JSON configuration/results, signed I-V and residual/history CSV, self-contained HTML, plot artifacts and portable models. Numerical details remain inspectable without forcing scientific implementation terminology into the primary editing flow.')

    section('Verification and acceptance evidence')
    p('The complete regression command passes 48 tests: 33 pre-existing numerical/workflow tests plus 15 PDetector tests. New coverage checks strict five-layer configuration, nominal reference parity, a real zero-bias native solve, nonconvergence handling, exact native residual use, custom gradient correctness, numeric model roundtrip, compatibility/fallback rules, whole-device split exclusion, calibration contracts, inverse checkpoints, persistence and HTTP artifact scope.')
    table(['Evidence group','Result'],[['Native numerical regression','Original tests retained; default five-layer reference parity passes'],['Physics-informed learning','Native residual identity and adjoint directional-gradient tests pass'],['Data/model contracts','Train/holdout disjointness, stale/domain guards, fallback and roundtrip pass'],['Workflow integrity','Known input locks; pending update recovery; catalog restart and transient-lock retry pass'],['End-to-end audit',f'{len(validation["checks"])} checks pass, including fresh PINN verification and imported simulator-experiment assimilation'],['Source preservation','SHA256 of all three original solver sources matches the archived baseline manifest']], [210,288])
    p('The prior baseline reproduction separately records 31/31 coupled-solver gates and 37/37 five-layer Reference gates. It also retains the historical failed 1D-versus-2D central-profile electron-density comparison. That known failure has not been reclassified as a pass. These archived gates provide context and do not replace fresh validation over every possible editable geometry.')
    sub('Important separation of evidence')
    p('The new 1.633%/4.616% PINN errors and 290x timing are measured for this five-layer neural framework. They are not the earlier three-layer RBF surrogate statistics. The acceptance audit does not claim measured-device validation, universal domain-wide mesh independence, global parameter uniqueness or a proven benefit from the physics-training stage.')
    p('Machine-readable evidence: pdetector/results/validation/acceptance.json; fresh timings: benchmark.json; regression log: pdetector/results/tests.log; concise audit: pdetector/results/ACCEPTANCE.md.','small')

    section('Reproduction, source map and API')
    code('.\\run_PDetector.ps1\n# Browser: http://127.0.0.1:8766\n.\\run_PDetector.ps1 verify-case\n.\\run_PDetector.ps1 test\n.\\run_PDetector.ps1 validate\n.\\run_PDetector.ps1 report')
    p('The delivered .venv contains the required CPU packages. A fresh setup can create a Python 3.12 environment and install pdetector/requirements.txt; PyTorch is obtained from its official CPU package index. The launcher constrains BLAS/OpenMP threads for predictable local runs. The report builder reads saved evidence; it does not regenerate or silently improve the fitted models.')
    table(['Implementation files','Responsibility'],[['config.py / physics.py','Strict five-layer schema; untouched native solver integration and source fingerprint'],['dataset.py / constraints.py / pinn.py','Whole-device generation; custom native autograd; neural training, guards, export and updates'],['calibrator.py / inverse.py','Known/unknown model fitting; persistent proposal-experiment-learning loop'],['server.py / store.py / web.html','Local API/jobs, durable catalog and four browser workspaces'],['exports.py / validation.py / report.py','Portable outputs, acceptance audit, figures and this PDF'],['test_framework.py / examples/','Regression coverage; nominal config, domain and synthetic target']], [247,251])
    p('GET routes expose schema, catalog, job results, active-model evidence and campaign state. POST /api/jobs accepts solve, predict, dataset, train, verify, calibrate, campaign_create, campaign_step and campaign_ingest. Separate POST routes save cases and import numeric models. /files/ serves contained artifacts; /report serves this PDF.')
    p('Detailed commands, file formats and limits are in pdetector/README.md. Rebuilding the initial data/model uses the dataset and train commands; the delivered calibration measurement and target specifications reproduce their workflows with calibrate and inverse-create/inverse-step. The validation command reuses its saved timing artifact unless a new benchmark is explicitly requested by removing that one artifact.','small')

    section('Limitations and technical references')
    p('PDetector is a functioning closed-loop numerical prototype with a deliberately narrow accepted surrogate. Its next scientific step is independent validation: measured I-V curves, a new post-selection test set, wider condition coverage, domain-specific mesh refinement and a controlled physics-loss ablation. More collocation states and a refreshed field basis may be needed when assimilated designs depart from the initial reduced manifold.')
    p('Uncertainty remains approximate. Ensemble disagreement is not a calibrated probability distribution; held-out RMS is a practical emulator-error allowance. Local calibration covariance omits possible model-form/systematic errors, and correlated design variables can remain ambiguous. Candidate filtering cannot certify global exclusion or global optimality. A close I-V match can correspond to a physically different design.')
    p('The present physics has five fixed all-InP layer roles, steady local avalanche and reduced lattice heating. Heterojunctions, tunneling, nonlocal ionization, Geiger/transient operation, circuit loading and 2D/3D effects require additional model development. No accuracy claim is made for absolute dark currents below the numerical floor.')
    sub('References and provenance')
    p('1. APD project: APD1DSolver source and validation, Reference five-layer model and its source register (reference/sources.json), archived numerical baseline (simulator/results/baseline/reproduction.json). These are the direct physics/provenance sources for this implementation.','small')
    p('2. M. Raissi, P. Perdikaris and G. E. Karniadakis, Physics-informed neural networks: A deep learning framework for solving forward and inverse problems involving nonlinear partial differential equations, Journal of Computational Physics 378 (2019), 686-707. DOI: <link href="https://doi.org/10.1016/j.jcp.2018.10.045" color="#087f82">10.1016/j.jcp.2018.10.045</link>. This motivates physics-constrained learning; PDetector uses the discrete native-residual construction documented here.','small')
    p('3. PyTorch documentation: <link href="https://docs.pytorch.org/docs/stable/autograd.html" color="#087f82">Automatic differentiation package</link>, for the custom autograd interface; <link href="https://docs.pytorch.org/get-started/locally/" color="#087f82">official local installation guidance</link>, for the CPU build. Implementation environment versions are recorded in acceptance.json.','small')
    sub('Evidence identity')
    p('Physics fingerprint (native sources plus adapter/configuration):','small')
    code(validation['solver_fingerprint'][:32]+'\n'+validation['solver_fingerprint'][32:])
    p('This fingerprint checks artifact compatibility. It is a provenance mechanism, not a scientific validation result or a substitute for the numerical tests and held-out comparisons described in this report.','small')

    OUT.parent.mkdir(parents=True,exist_ok=True)
    class Doc(SimpleDocTemplate):
        def afterFlowable(self,flowable):
            if isinstance(flowable,Paragraph) and flowable.style.name=='h1':
                key='section_'+str(self.page);self.canv.bookmarkPage(key);self.canv.addOutlineEntry(flowable.getPlainText(),key,0)
    def decorate(canvas,doc):
        canvas.saveState();w,h=A4;canvas.setFillColor(colors.HexColor(TEAL));canvas.rect(42,h-31,w-84,3,fill=1,stroke=0)
        canvas.setFont('Arial',8);canvas.setFillColor(colors.HexColor(GREY));canvas.drawString(44,29,'PDetector | Five-layer 1D design framework | 19 December 2026')
        canvas.drawRightString(w-44,29,str(doc.page));canvas.restoreState()
    doc=Doc(str(OUT),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=49,bottomMargin=48,
        title='PDetector - Detailed Framework Implementation Report',author='APD project / Codex',subject='Simulator, discrete PINN, calibrator and closed-loop inverse designer')
    doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
    from pypdf import PdfReader
    pages=len(PdfReader(OUT).pages)
    if pages!=len(sections):raise RuntimeError(f'Report overflow: {len(sections)} planned sections, {pages} pages. Inspect layout.')
    return OUT


if __name__=='__main__':print(build())
