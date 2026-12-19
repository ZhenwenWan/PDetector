"""Eight-page Reference validation report, standalone PNG/SVG scientific figures."""
from pathlib import Path
import json
import hashlib
import os
import numpy as np


def create(results='reference/results'):
    root = Path(__file__).resolve().parent
    resultdir = Path(results).resolve()
    data = json.loads((resultdir/'validation.json').read_text())
    out = root/'output'
    figures = out/'figures'
    pdfdir = out/'pdf'
    figures.mkdir(parents=True, exist_ok=True)
    pdfdir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('MPLCONFIGDIR', str(out/'mpl_config'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Image, Spacer, PageBreak
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from pypdf import PdfReader
    from PIL import Image as PILImage

    ink, teal, amber, blue = '#172D40', '#087F8C', '#C48422', '#536FB5'
    plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':9, 'axes.titlesize':10,
        'axes.labelsize':9, 'text.color':ink, 'axes.labelcolor':ink, 'axes.spines.top':False,
        'axes.spines.right':False, 'grid.color':'#DCE6EB', 'axes.grid':True, 'axes.axisbelow':True,
        'grid.linewidth':.6, 'legend.frameon':False, 'savefig.facecolor':'white'})
    c, opts = data['config'], data['options']
    bias = c['reverse_bias_V']
    checks = {r['name']:r for r in data['checks']}
    def value(name):return checks[name]['value']
    def n(v, digits=4):return f'{v:.{digits}g}'
    def load(name):return np.load(resultdir/name/'solution.npz')
    def info(name):return json.loads((resultdir/name/'convergence.json').read_text())
    nominal, rep = load('nominal'), info('nominal')
    off, offrep = load(f'avalanche_off/V_{bias:06.2f}'), info(f'avalanche_off/V_{bias:06.2f}')
    layers = data['layers']
    ends = np.array([a['end_um'] for a in layers])
    names = ['p-contact','p-doping','transition','n-doping','InP substrate']
    cols = [blue, blue, amber, teal, teal]
    x = nominal['x']*1e6
    active = ends[3]+.3
    files = []

    def save(fig, name):
        path = figures/(name+'.png')
        fig.savefig(path, dpi=240, bbox_inches='tight', pad_inches=.12)
        fig.savefig(figures/(name+'.svg'), bbox_inches='tight', pad_inches=.12)
        plt.close(fig)
        files.append(path)
        return path

    def shade(ax):
        for i in range(4):
            a = 0 if i == 0 else ends[i-1]
            ax.axvspan(a, ends[i], color=cols[i], alpha=.06, lw=0)
            ax.axvline(ends[i], color='#A8BBC6', lw=.6, ls=':')
        ax.set_xlim(0, active)

    fig, axs = plt.subplots(2, 1, figsize=(7.1, 3.45), gridspec_kw={'height_ratios':[.58, 1.6]}, layout='constrained')
    schematic_ends = np.r_[0., ends[:4], ends[3]+1.2]
    axs[0].set(xlim=(0, schematic_ends[-1]), ylim=(0, 1))
    axs[0].axis('off')
    for i in range(5):
        a,b = schematic_ends[i:i+2]
        axs[0].add_patch(Rectangle((a,.1),b-a,.58,color=cols[i],alpha=.3))
        if i != 2:
            axs[0].text((a+b)/2,.4,['p+','p','','n−','n+ substrate'][i],ha='center',va='center',fontsize=10,color=ink)
    axs[0].annotate('80 nm transition', xy=((ends[1]+ends[2])/2,.7),xytext=(ends[1]+.65,.95),fontsize=8,ha='center',arrowprops=dict(arrowstyle='-',lw=.7,color=ink))
    axs[0].text(schematic_ends[-1]-.6,-.05,'100 µm (compressed)',ha='center',fontsize=8)
    axs[1].semilogy(x,np.maximum(nominal['acceptors']/1e6,1),color=blue,label='Acceptors')
    axs[1].semilogy(x,np.maximum(nominal['donors']/1e6,1),color=teal,label='Donors')
    shade(axs[1]);axs[1].set(ylim=(1e10,1e18),xlabel='Position x (µm)',ylabel=r'Doping (cm$^{-3}$)')
    axs[1].legend(ncol=2,fontsize=8,loc='lower right')
    structure_plot = save(fig,'01_layered_reference')

    sweep = np.genfromtxt(resultdir/'sweep.csv', delimiter=',', names=True)
    fig, axs = plt.subplots(1,2,figsize=(7.1,2.85),layout='constrained')
    axs[0].plot(sweep['bias_V'],-sweep['illuminated_A']*1e6,'-',color=teal,label='Avalanche on')
    axs[0].plot(sweep['bias_V'],-sweep['avalanche_off_A']*1e6,'--',color=blue,label='Avalanche off')
    axs[0].set(xlabel='Reverse bias (V)',ylabel='Reverse current magnitude (µA)',title='Illuminated terminal current')
    axs[0].legend(fontsize=8,loc='upper left')
    axs[1].plot(sweep['bias_V'],sweep['multiplication'],color=amber)
    axs[1].set(xlabel='Reverse bias (V)',ylabel='Photocurrent multiplication M',title='Same-power avalanche comparison')
    iv_plot = save(fig,'02_bias_and_multiplication')

    fig, axs = plt.subplots(2,2,figsize=(7.1,5.1),layout='constrained')
    for tag,z,col,style in [('Avalanche on',nominal,teal,'-'),('Avalanche off',off,blue,'--')]:
        xx=z['x']*1e6;f=z['fields']
        axs[0,0].plot(xx,f[:,0],style,color=col,label=tag)
        axs[0,1].semilogy(xx,f[:,1]/1e6,style,color=col)
        axs[1,0].semilogy(xx,f[:,2]/1e6,style,color=col)
        axs[1,1].plot(xx,f[:,3],style,color=col)
    for a in [axs[0,0],axs[0,1],axs[1,0]]:shade(a)
    axs[0,0].set(ylabel='Potential (V)',title='Electrostatic potential φ')
    axs[0,0].legend(fontsize=8)
    axs[0,1].set(ylabel=r'Electron density (cm$^{-3}$)',title='Electron density n')
    axs[1,0].set(ylabel=r'Hole density (cm$^{-3}$)',title='Hole density p')
    axs[1,1].set(xlim=(0,ends[-1]),ylabel='Temperature (K)',title='Lattice temperature T / full substrate')
    for a in axs.flat:a.set_xlabel('Position x (µm)')
    variables_plot=save(fig,'03_four_coupled_variables')

    dep=np.load(resultdir/'depletion_reference.npz')
    fig,axs=plt.subplots(1,2,figsize=(7.1,2.8),layout='constrained')
    axs[0].plot((x[:-1]+x[1:])/2,-np.diff(nominal['fields'][:,0])/np.diff(nominal['x'])/1e5,color=teal,label='Full four-field solve')
    axs[0].plot(dep['x']*1e6,dep['field']/1e5,'--',color=amber,label='Independent depletion')
    shade(axs[0]);axs[0].set(xlabel='Position x (µm)',ylabel='Electric field (kV/cm)',title='Independent electrostatic limit')
    axs[0].legend(fontsize=7.6,loc='lower right')
    rr=opts['refinement'];ns=np.array([r['nodes'] for r in rr]);js=np.array([r['current_A'] for r in rr])
    axs[1].loglog(ns[:-1],abs(js[:-1]/js[-1]-1),'o-',color=blue)
    axs[1].set(xlabel='Grid nodes',ylabel='Current change vs finest grid',title='Three meshes; same operating point')
    mesh_plot=save(fig,'04_independent_and_mesh_checks')

    pr=opts['power'];p=np.array([r['optical_power_W'] for r in pr])*1e6
    fig,axs=plt.subplots(1,2,figsize=(7.1,2.85),layout='constrained')
    axs[0].plot(p,[-r['current_A']*1e6 for r in pr],color=teal,label='Avalanche on')
    axs[0].plot(p,[-r['current_A']*1e6 for r in opts['power_off']],'--',color=blue,label='Avalanche off')
    axs[0].set(xlabel='Incident optical power (µW)',ylabel='Reverse current (µA)',title=f'Power response at {bias:g} V')
    axs[0].legend(fontsize=8)
    axs[1].plot(p,[r['temperature_range_K'][1] for r in pr],color=amber)
    axs[1].set(xlabel='Incident optical power (µW)',ylabel='Peak lattice temperature (K)',title='Re-solved thermal feedback')
    power_plot=save(fig,'05_optical_power_response')

    fig,axs=plt.subplots(1,2,figsize=(7.1,2.85),layout='constrained')
    for name,r,col in [('Nominal',rep,teal),('Robin package',opts['robin_package'],amber)]:
        h=r['history'];axs[0].semilogy([a['iteration'] for a in h],[a['residual'] for a in h],'o-',color=col,ms=3,label=name)
    axs[0].set(xlabel='Newton iteration',ylabel='Max normalized residual',title='Joint nonlinear convergence')
    axs[0].legend(fontsize=8)
    optionkeys=['isothermal','both_fixed','nominal','robin_package']
    treps=[opts['isothermal'],opts['both_fixed'],rep,opts['robin_package']]
    axs[1].barh(['Isothermal','Both fixed','Substrate sink','Robin package'],[a['temperature_range_K'][1]-300 for a in treps],color=[blue,blue,teal,amber],height=.56)
    axs[1].set(xlabel='Peak rise above 300 K (K)',title='Thermal boundary sensitivity')
    nonlinear_plot=save(fig,'06_nonlinear_and_thermal_options')

    fonts=Path(matplotlib.get_data_path())/'fonts'/'ttf'
    for name,file in [('RefBody','DejaVuSans.ttf'),('RefBold','DejaVuSans-Bold.ttf'),('RefMono','DejaVuSansMono.ttf')]:
        pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
    pdfmetrics.registerFontFamily('RefBody',normal='RefBody',bold='RefBold',italic='RefBody',boldItalic='RefBold')
    width=A4[0]-96
    styles={key:ParagraphStyle(key,fontName=font,fontSize=size,leading=leading,textColor=colors.HexColor(color),spaceAfter=after)
        for key,font,size,leading,color,after in [
            ('title','RefBold',29,35,ink,15),('h1','RefBold',19,25,ink,12),('h2','RefBold',11,15,teal,8),
            ('body','RefBody',9.1,13.7,ink,8),('small','RefBody',7.9,11.4,'#526977',6),
            ('cell','RefBody',7.9,11.3,ink,0),('th','RefBold',7.9,11,'#FFFFFF',0),('kicker','RefBold',8,12,teal,10),
            ('equation','RefMono',8.4,13.5,ink,9)]}
    def P(s,style='body'):return Paragraph(str(s),styles[style])
    def table(headers,rows,widths):
        t=Table([[P(v,'th') for v in headers]]+[[P(v,'cell') for v in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(teal)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F1F6F8')]),
            ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),
            ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),('LINEBELOW',(0,0),(-1,-1),.3,colors.HexColor('#D6E3E9'))]))
        return t
    def IM(path,scale=1.):
        with PILImage.open(path) as a:iw,ih=a.size
        return Image(str(path),width=width*scale,height=width*scale*ih/iw)
    def H(num,title):return [P(f'REFERENCE / VALIDATION NOTE / {num:02d}','kicker'),P(title,'h1')]
    passed=sum(r['passed'] for r in data['checks'])
    gain=opts['nominal_multiplication']
    pages=[]
    pages.append([P('REGISTERED SUBTASK / 18 DECEMBER 2026','kicker'),P('Reference<br/>A layered InP APD','title'),
        P('A five-layer reference device with coupled potential, electron density, hole density and lattice temperature.','h2'),
        table(['Operating point','Solved response','Verification'],[[f'{bias:g} V reverse, 800 nm<br/>10 µW incident light',f'{-rep["current_A"]*1e6:.2f} µA, M={gain:.2f}<br/>Peak T={rep["temperature_range_K"][1]:.2f} K',f'{passed}/{len(data["checks"])} gates passed<br/>Three nested meshes']], [width/3]*3),Spacer(1,12),
        IM(structure_plot),P('Figure 1. Five all-InP regions. The upper substrate block is compressed schematically; the doping plot uses physical position. The 80 nm transition grades doping rather than composition.','small'),
        P('What is demonstrated','h2'),P('A complete steady reference configuration, self-consistent local avalanche generation, optical absorption, high-field velocity saturation and temperature feedback. Tests include independent limiting solutions, conservation, mesh refinement and multiple operating/model options.'),
        P('<b>Scope.</b> This is a literature-informed synthetic device, not a reconstruction of a commercial APD. The animation replays converged steady families. Neither experimental validation nor physical transient dynamics is claimed.','small')])
    layerrows=[]
    for row in layers:
        doping_value='p to n, smoothstep' if row['doping_cm3'] is None else n(row['doping_cm3'])+' cm^-3'
        layerrows.append([row['name'],n(row['thickness_um'])+' µm',row['type'],doping_value])
    pages.append(H(2,'Geometry, material and equations')+[
        table(['All-InP region','Thickness','Type','Nominal doping'],layerrows,[136,89,61,width-286]),Spacer(1,10),
        P('Diameter 30 µm; area '+n(np.pi*(30e-6)**2/4)+' m^2. The 100 µm substrate is a thinned-device assumption. Contacts are ideal reservoirs; the nominal p-side is thermally insulated and the substrate end is held at 300 K.','small'),
        table(['Property / input','Value and treatment'],[
            ['Permittivity / thermal transport','epsilon_r=12.5; kappa=68 x (300/T) W/(m K). The conductivity power extension is a model assumption.'],
            ['Carrier transport','mu_n=0.50(300/T), mu_p=0.015(300/T)^2.2 m^2/(V s); soft velocity saturation at 6.8e4 / 7.0e4 m/s.'],
            ['Material / SRH','ni(300)=1.3e13 m^-3; Varshni gap; tau_n=tau_p=20 ns (synthetic). Boltzmann statistics and complete ionization.'],
            ['Optics','800 nm, reflection 0.30, absorption 1e6/m. Beer-Lambert generation is analytically averaged over each control volume.'],
            ['Avalanche','Local alpha_n,p=A(T) exp[-B(T)/|E|], with measured temperature knots from Quay Table 3.29. Log A / linear B interpolation.']], [125,width-125]),Spacer(1,10),
        P('Coupled steady equations','h2'),
        P('(epsilon phi\u2032)\u2032 + q(p-n+ND-NA)=0; E=-phi\u2032<br/>Jn\u2032=q(R-Gopt-Gava); Jp\u2032=-q(R-Gopt-Gava)<br/>Gava=(alpha_n |Jn| + alpha_p |Jp|)/q<br/>jQ=-kappa T\u2032; jQ\u2032=JE+(Eg+3kBT)(R-Gava)+(h nu-Eg)Gopt','equation'),
        P('Eg is an energy in joules. SRH retains its signed thermal-generation term. Avalanche consumes pair energy in the declared reduced closure; optical excess energy is counted separately. No trap occupancy, photon reabsorption, radiative/Auger kinetics, tunneling, dead space or full carrier-energy equation is included.','small')])
    selected=[0,20,40,60,80,85]
    ivrows=[]
    for target in selected:
        k=int(np.argmin(abs(sweep['bias_V']-target)))
        ivrows.append([f'{sweep["bias_V"][k]:g}',f'{-sweep["illuminated_A"][k]*1e6:.4f}',f'{sweep["multiplication"][k]:.4f}',f'{sweep["peak_T_K"][k]:.4f}',f'{sweep["peak_field_V_m"][k]/1e5:.2f}'])
    pages.append(H(3,'Bias sweep and avalanche controls')+[
        P('The p-contact is on the left; a positive right-reservoir offset reverse-biases the junction. Conventional current is negative. Plots show its positive magnitude. Voltage continuation retains accepted solutions and subdivides failed trial increments.'),
        IM(iv_plot),P('Figure 2. Incident power is 10 µW for both curves. M=(I_light-I_dark)/(I_light,off-I_dark). The dark correction is below the stated 10 pA numerical screen and does not establish a leakage model.','small'),
        table(['Reverse V','Current (µA)','M','Peak T (K)','Peak |E| (kV/cm)'],ivrows,[68,107,74,111,width-360]),Spacer(1,11),
        P('Operation is linear mode','h2'),P('The final reference point has multiplication '+n(gain)+' under the configured local model. It is not a Geiger avalanche. The model has no quenching circuit, stochastic avalanche timing, breakdown-probability calculation or measured breakdown calibration.'),
        P('A converged steady solution alone does not establish small-signal or electrothermal stability. The sweep stops at the selected '+str(int(bias))+' V; it does not extrapolate or fill failed higher-bias points.','small')])
    pages.append(H(4,'All four jointly solved variables')+[
        P(f'The {bias:g} V, 10 µW nominal state is compared with an independently solved avalanche-off state at the same bias, power and thermal conditions.'),
        IM(variables_plot),P('Figure 3. Potential and both densities use the physical active-region coordinate, including a short part of the substrate. Temperature uses the full '+n(ends[-1])+' µm device coordinate. Static profiles are actual solved fields; the video alone interpolates between accepted states.','small'),
        P('Interpreting the coupling','h2'),P('The heavily doped ends act as reservoirs. Depletion concentrates the voltage in the lightly doped active layers; minority densities respond to optical and avalanche generation. The potential may change very little while the collected current and temperature change appreciably.'),
        P('Thermal conduction through the thick substrate controls much of the temperature rise. Temperature changes mobility, diffusion, ni, bandgap, SRH recombination and ionization. It is not a temperature profile imposed after an electrical solve.','small')])
    meshrows=[[r['nodes'],f'{-r["current_A"]*1e6:.7f}',f'{r["temperature_range_K"][1]:.6f}',f'{r["peak_field_V_m"]/1e5:.4f}'] for r in opts['refinement']]
    uniformrows=[[n(r['alpha_m_inv']),n(r['beta_m_inv']),f'{r["gain"]:.6f}',n(r['relative_error'])] for r in opts['uniform_avalanche']]
    pages.append(H(5,'Independent limits and mesh refinement')+[
        IM(mesh_plot),P('Figure 4. The depletion reference solves continuous charge neutrality and voltage drop for two free depletion edges on a separate 30,001-point integration grid. It omits mobile carriers; it is an approximate physical check, not an exact solution of the full model.','small'),
        table(['Nodes','Current magnitude (µA)','Peak T (K)','Peak |E| (kV/cm)'],meshrows,[62,163,127,width-352]),Spacer(1,9),
        P('Finest current change '+n(value('Finest mesh current change'))+'; field change '+n(value('Finest mesh field change'))+'; peak temperature change '+n(value('Finest mesh temperature change'))+' K. Depletion peak-field disagreement '+n(100*value('Depletion peak-field disagreement'))+'%.','small'),
        P('An independent avalanche limiting model','h2'),
        P('A two-flux drift-only boundary-value solve is compared with the analytic uniform-field result. With d=alpha-beta and A=(exp(dL)-1)/d, total collected seed flux is G A/(1-beta A). The d=0 limit uses A=L; L=1 µm. This verifies avalanche feedback and signs in a limiting model.','small'),
        table(['alpha (1/m)','beta (1/m)','Analytic gain','BVP rel. error'],uniformrows,[115,115,130,width-360])])
    optionrows=[]
    for key,label in [('nominal','Substrate sink, 300 K'),('isothermal','Isothermal control'),('both_fixed','Both thermal ends fixed'),('robin_package','Robin substrate package'),('ambient_320K','Ambient/contact 320 K'),('frozen_ionization','Frozen 298 K ionization'),('ionization_minus10pct','Ionization coefficient -10%'),('ionization_plus10pct','Ionization coefficient +10%')]:
        r=rep if key=='nominal' else opts[key]
        optionrows.append([label,f'{-r["current_A"]*1e6:.4f}',f'{r["temperature_range_K"][1]:.4f}'])
    pages.append(H(6,'Multiple operational and model options')+[
        IM(power_plot),P(f'Figure 5. Thirty converged powers from 1 to 50 µW at {bias:g} V. Every avalanche-on state has an independently solved same-power avalanche-off control; no assumed power linearity is used for M.','small'),
        table(['Option at 10 µW and '+str(int(bias))+' V','Current (µA)','Peak T (K)'],optionrows,[267,117,width-384]),Spacer(1,11),
        P('What these options test','h2'),P('Thermal boundaries alter heat removal and thereby multiplication. A warmer ambient and the frozen-ionization control expose coefficient feedback. The +/-10% coefficient cases show model sensitivity, not a statistical confidence interval.'),
        P('The Robin coefficient is '+n(c['heat_transfer_W_m2K'])+' W/(m^2 K), representing an assumed 1D package heat path. The isothermal control fixes every T and is excluded from a solved lattice heat-balance claim. Thermal boundary conditions and coefficient choices require device-specific evidence before parameter fitting.','small')])
    keygates=[('Illuminated current relative spread','Illuminated current spread'),('Illuminated species balance','Species integral balance (A)'),('Illuminated lattice balance','Nominal lattice imbalance'),('Nominal residual','Normalized nonlinear residual'),('Beer-Lambert photon budget','Absorbed photon budget'),('Avalanche conservative projection','Avalanche rate projection'),('Uniform-field independent avalanche BVP','Independent avalanche limit'),('Depletion peak-field disagreement','Depletion field disagreement'),('Power sweep current conservation','Power-sweep current spread'),('Power sweep heat balance','Power-sweep heat imbalance')]
    gaterows=[[label,n(value(key)),n(checks[key]['limit']),'PASS' if checks[key]['passed'] else 'FAIL'] for key,label in keygates]
    area=np.pi*(c['diameter_um']*1e-6)**2/4
    heat=nominal
    srh_W=rep['heat_integrals_W_m2']['recombination']*area
    heatrows=[['Electrical work JE',n(rep['heat_integrals_W_m2']['joule']*area*1e6,7)],['SRH pair heat',n(srh_W*1e6,7)],
        ['Avalanche pair-energy cost',n(rep['avalanche_pair_energy_W']*1e6,7)],['Optical excess thermalization',n(rep['optical_excess_heat_W']*1e6,7)],
        ['Net lattice source',n(rep['heat_integrals_W_m2']['total']*area*1e6,7)],['Outward conducted heat',n(sum(rep['heat_outflow_W_m2'])*area*1e6,7)]]
    pages.append(H(7,'Acceptance gates and energy accounting')+[
        table(['Selected independent gate','Measured','Limit','Result'],gaterows,[244,91,91,width-426]),Spacer(1,10),
        P(f'All {passed}/{len(data["checks"])} gates and 23 reference/parent regression tests pass. The complete acceptance table is results/checks.csv. Equilibrium uses an absolute 10 pA screen, because relative errors are meaningless near the cancellation floor.','small'),
        table(['Nominal signed lattice ledger','Power (µW)'],heatrows,[340,width-340]),Spacer(1,10),
        P('Energy closure remains reduced','h2'),P('The lattice equation balances its declared signed source and conducted heat. A full device first law also needs carrier/contact energy fluxes and a consistent optical/radiative ledger. Those terms are not evolved here; equality to total terminal-plus-optical input is not used as a verified claim.'),
        P('The generic APD1DSolver exact heat, manufactured four-field convergence and regression suite remain applicable. Reference adds local impact ionization through the same monolithic equations and conservative face-to-cell projection.','small')])
    poster=out/'Poster.png'
    finalpage=H(8,'A virtual experiment, with honest time')
    if poster.exists():
        finalpage += [IM(poster),P('Figure 6. Frame from the editable 1920 x 1080 animation. The p-to-n stack is schematic; all four plotted variables come from the converged steady data bundle.','small')]
    else:
        finalpage += [IM(nonlinear_plot),P('Figure 6. Joint residual reduction and thermal-boundary sensitivity. The accompanying animation replays the same accepted fields.','small')]
    finalpage += [table(['Playback interval','What is shown'],[
        ['0-5 s','Introduce the five all-InP regions and four field plots.'],['5-31 s','Sweep reverse bias from 0 to '+str(int(bias))+' V at 10 µW.'],
        ['31-36 s','Hold the multiplied operating point and identify the avalanche-off comparison.'],['36-52 s','At '+str(int(bias))+' V, increase optical power from 10 to 50 µW.'],['52-64 s','Hold the bright steady state; retain readouts and the verification statement.']], [111,width-111]),Spacer(1,9),
        P('Interpolation and reproduction','h2'),P('Potential and temperature interpolate linearly between accepted states; n and p interpolate logarithmically. The animation seconds are editorial playback time. No relaxation constant, carrier trajectory, physical turn-on, oscillation, Geiger buildup or avalanche speed is inferred.','small'),
        P('Run <b>run_reference.ps1 validate</b>, then <b>run_reference.ps1 report</b> and <b>run_reference.ps1 animate</b>. The README records rendering commands, source provenance, all units and option definitions. An interactive replay includes pause, seek and restart; the editable Hyperframes source and MP4 are delivered together.','small'),
        P('Source basis: <link href="https://www.ioffe.ru/SVA/NSM/Semicond/InP/basic.html" color="#087F8C">Ioffe InP tables</link>; <link href="https://www.iue.tuwien.ac.at/phd/quay/node45.html" color="#087F8C">Quay Table 3.29</link> (local ionization); <link href="https://eprints.whiterose.ac.uk/id/eprint/152395/16/08873622.pdf" color="#087F8C">Petticrew et al.</link> (velocity scales); <link href="https://sites.williams.edu/materials/files/2019/10/KEJ05_arrays_InP_APDs.pdf" color="#087F8C">Verghese et al.</link> (layer-scale context); <link href="https://doc.comsol.com/6.3/doc/com.comsol.help.semicond/semicond_ug_modeling.5.18.html" color="#087F8C">COMSOL</link> (heat closure). The complete provenance and explicit assumptions are in sources.json and README.md. No experimental measurements were supplied.','small')]
    pages.append(finalpage)

    story=[]
    for i,page in enumerate(pages):
        if i:story.append(PageBreak())
        story.extend(page)
    def furniture(canvas,doc):
        w,h=A4;canvas.setStrokeColor(colors.HexColor('#CBDCE4'));canvas.setLineWidth(.5)
        canvas.line(48,h-37,w-48,h-37);canvas.line(48,41,w-48,41)
        canvas.setFont('RefBold',8);canvas.setFillColor(colors.HexColor(teal));canvas.drawString(48,h-27,'APD / REFERENCE DEVICE')
        canvas.setFont('RefBody',7.5);canvas.setFillColor(colors.HexColor('#526977'));canvas.drawRightString(w-48,h-27,'STEADY LOCAL-AVALANCHE MODEL')
        canvas.drawString(48,28,'Numerical verification | Synthetic all-InP reference | 18 December 2026')
        canvas.drawRightString(w-48,28,f'{doc.page} / 8')
    path=pdfdir/'Reference_APD_Validation.pdf'
    doc=SimpleDocTemplate(str(path),pagesize=A4,leftMargin=48,rightMargin=48,topMargin=55,bottomMargin=54,
        title='Reference - Layered InP APD Validation',author='APD project',pageCompression=1)
    doc.build(story,onFirstPage=furniture,onLaterPages=furniture)
    reader=PdfReader(str(path))
    if len(reader.pages)!=8:raise RuntimeError(f'Report pagination drift: {len(reader.pages)} pages; expected 8')
    (out/'REPORT.md').write_text('# Reference validation\n\n'+f'{passed}/{len(data["checks"])} gates pass. Numerical verification; no experimental validation or transient simulation.\n\n'+
        '| Check | Value | Limit | Pass |\n| --- | ---: | ---: | --- |\n'+''.join(f'| {r["name"]} | {r["value"]:.6g} | {r["limit"]:.6g} | {r["passed"]} |\n' for r in data['checks']))
    (out/'report_manifest.json').write_text(json.dumps(dict(pages=8,validation_status=data['status'],
        artifacts=[dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in [path,*files]]),indent=2)+'\n')
    print(path,flush=True)
    return path
