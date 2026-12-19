"""Reproducible, publication-style moderate validation report and PNG/SVG plots."""
from pathlib import Path
import hashlib
import json
import os
import numpy as np


def create_report(results='apd1dsolver/results'):
    root = Path(__file__).resolve().parent
    resultdir = Path(results).resolve()
    data = json.loads((resultdir/'validation.json').read_text())
    output = root/'output'
    figures = output/'figures'
    pdfdir = output/'pdf'
    figures.mkdir(parents=True, exist_ok=True)
    pdfdir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('MPLCONFIGDIR', str(output/'mpl_config'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    from matplotlib.mathtext import math_to_image
    from matplotlib.font_manager import FontProperties
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Image, Spacer, PageBreak, KeepTogether
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from pypdf import PdfReader

    ink, teal, amber, blue, red = '#172D40', '#087F8C', '#D18B23', '#536FB5', '#B44C57'
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.titlesize': 10,
        'axes.labelsize': 9, 'axes.spines.top': False, 'axes.spines.right': False,
        'axes.labelcolor': ink, 'text.color': ink, 'axes.edgecolor': '#9CAEB9',
        'xtick.color': '#4E6472', 'ytick.color': '#4E6472', 'grid.color': '#DCE6EB',
        'grid.linewidth': .6, 'axes.grid': True, 'axes.axisbelow': True,
        'legend.frameon': False, 'savefig.facecolor': 'white', 'figure.facecolor': 'white'})

    def load(name):
        return np.load(resultdir/name/'solution.npz')

    def info(name):
        return json.loads((resultdir/name/'convergence.json').read_text())

    figure_paths = []

    def save(fig, name):
        fig.savefig(figures/(name+'.png'), dpi=220, bbox_inches='tight', pad_inches=.12)
        fig.savefig(figures/(name+'.svg'), bbox_inches='tight', pad_inches=.12)
        plt.close(fig)
        figure_paths.append(figures/(name+'.png'))
        return figures/(name+'.png')

    f = data['details']['feedback']
    fig, ax = plt.subplots(1, 2, figsize=(7.1, 2.65), layout='constrained')
    volts = np.array(f['voltage_V'])
    ax[0].plot(volts, -np.array(f['isothermal_current_A_m2'])/1e7, '--', color=blue, label='Isothermal 300 K')
    ax[0].plot(volts, -np.array(f['coupled_current_A_m2'])/1e7, 'o-', color=teal, ms=3, label='Fully coupled')
    ax[0].set(xlabel='Right reservoir voltage (V)', ylabel=r'$-J$ ($10^7$ A m$^{-2}$)', title='Current responds to self-heating')
    ax[0].legend(fontsize=8, loc='upper left')
    ax[1].plot(volts, f['peak_temperature_K'], 'o-', color=amber, ms=3)
    ax[1].set(xlabel='Right reservoir voltage (V)', ylabel='Peak lattice temperature (K)', title='Heat feeds back into transport')
    feedback_plot = save(fig, '01_electrothermal_feedback')

    fig, ax = plt.subplots(1, 2, figsize=(7.1, 2.8), layout='constrained')
    for tag, col, label in [('fixed', teal, 'Fixed endpoints'), ('robin', amber, 'Robin endpoints')]:
        r = load('exact_'+tag)
        x, t = r['x'], r['fields'][:, 3]
        length = x[-1]-x[0]
        heat = -data['details']['exact']['current_A_m2']/length
        exact = 300+heat*x*(length-x)/(2*68)+(heat*length/(2*2e6) if tag == 'robin' else 0)
        ax[0].plot(x*1e6, exact, color=col, label=label+' exact')
        ax[0].plot(x[::5]*1e6, t[::5], 'o', ms=3, mfc='white', color=col)
        ax[1].plot(x*1e6, (t-exact)*1e9, color=col, label=label)
    ax[0].set(xlabel=r'$x$ ($\mu$m)', ylabel='Temperature (K)', title='Analytic solution and numerical nodes')
    ax[1].set(xlabel=r'$x$ ($\mu$m)', ylabel='Numerical - analytic (nK)', title='Absolute thermal error')
    ax[0].legend(fontsize=7.6)
    ax[1].legend(fontsize=8)
    exact_plot = save(fig, '02_exact_thermal_benchmarks')

    mm = data['details']['manufactured']
    fig, ax = plt.subplots(figsize=(7.1, 3.05), layout='constrained')
    h = 1/(np.array(mm['nodes'])-1)
    errors = np.array(mm['relative_L2'])
    for i, (name, col, marker) in enumerate(zip(['Potential', 'Electrons', 'Holes', 'Temperature'], [ink, teal, amber, blue], ['o', 's', '^', 'D'])):
        ax.loglog(h, errors[:, i], marker+'-', ms=4, color=col, label=name)
    ax.loglog(h, errors[0, 0]*(h/h[0])**2, ':', color=red, label=r'$O(h^2)$ guide')
    ax.set(xlabel='Maximum spacing / device length', ylabel='Volume-weighted relative L2 error', title='All four fields approach second order')
    ax.legend(ncol=3, fontsize=8, loc='lower right')
    mms_plot = save(fig, '03_manufactured_convergence')

    jr = load('junction_V0.80')
    je = load('junction_equilibrium')
    x, u = jr['x']*1e6, jr['fields']
    xf = (x[:-1]+x[1:])/2
    fig, ax = plt.subplots(2, 2, figsize=(7.1, 5.2), layout='constrained')
    ax[0, 0].plot(x, je['fields'][:, 0], '--', color=blue, label='Equilibrium')
    ax[0, 0].plot(x, u[:, 0], color=teal, label='0.8 V')
    ax[0, 0].set(xlabel=r'$x$ ($\mu$m)', ylabel='Potential (V)', title='Built-in electrostatics')
    ax[0, 0].legend(fontsize=8)
    ax[0, 1].semilogy(x, u[:, 1]/1e6, color=teal, label='Electrons')
    ax[0, 1].semilogy(x, u[:, 2]/1e6, color=amber, label='Holes')
    ax[0, 1].set(xlabel=r'$x$ ($\mu$m)', ylabel=r'Carrier density (cm$^{-3}$)', title='Positive carrier populations')
    ax[0, 1].legend(fontsize=8)
    jn, jp = jr['fluxes'][:, 1], jr['fluxes'][:, 2]
    ax[1, 0].plot(xf, jn/1e4, color=teal, label=r'$J_n$')
    ax[1, 0].plot(xf, jp/1e4, color=amber, label=r'$J_p$')
    ax[1, 0].plot(xf, (jn+jp)/1e4, '--', color=ink, label='Total')
    ax[1, 0].set(xlabel=r'$x$ ($\mu$m)', ylabel=r'Current (A cm$^{-2}$)', title='SRH redistributes carrier currents')
    ax[1, 0].legend(fontsize=8, ncol=3, loc='upper right')
    ax[1, 1].plot(x, jr['heat_joule']/1e9, color=blue, label='JE')
    ax[1, 1].plot(x, jr['heat_recombination']/1e9, color=amber, label='SRH heat')
    ax[1, 1].plot(x, jr['heat_total']/1e9, '--', color=ink, label='Total')
    ax[1, 1].axhline(0, color='#9CAEB9', lw=.7)
    ax[1, 1].set(xlabel=r'$x$ ($\mu$m)', ylabel=r'Signed heat (GW m$^{-3}$)', title='Reduced closure retains cooling signs')
    ax[1, 1].legend(fontsize=7, ncol=3, loc='lower right')
    junction_plot = save(fig, '04_junction_fields')

    fig, ax = plt.subplots(1, 2, figsize=(7.1, 2.8), layout='constrained')
    for tag, name, col in [('junction_V0.80', 'Junction, 0.8 V', teal), ('coupled_V2.50', 'Resistor, 2.5 V', amber)]:
        history = info(tag)['history']
        ax[0].semilogy([q['iteration'] for q in history], [q['residual'] for q in history], 'o-', color=col, ms=3, label=name)
    ax[0].set(xlabel='Newton iteration', ylabel='Max normalized residual', title='Coupled residual reduction')
    ax[0].xaxis.set_major_locator(MaxNLocator(integer=True))
    ax[0].legend(fontsize=8)
    for key, name, col in [('refinement', 'Resistor', amber), ('junction_refinement', 'Junction', teal)]:
        rows = data['details'][key]
        ns = np.array([row['nodes'] for row in rows])
        js = np.array([row['current_A_m2'] for row in rows])
        ax[1].loglog(ns[:-1], abs(js[:-1]/js[-1]-1), 'o-', color=col, ms=3, label=name)
    ax[1].set(xlabel='Nodes', ylabel='Current change vs 321-node result', title='Independent mesh refinement')
    ax[1].legend(fontsize=8)
    convergence_plot = save(fig, '05_nonlinear_and_mesh_convergence')

    hot = load('coupled_V2.50')
    fig, ax = plt.subplots(1, 2, figsize=(7.1, 2.8), layout='constrained')
    ax[0].plot(hot['x']*1e6, hot['fields'][:, 3], color=amber, lw=2)
    ax[0].set(xlabel=r'$x$ ($\mu$m)', ylabel='Temperature (K)', title='Coupled resistor, 2.5 V')
    ax[1].plot(x, (u[:, 3]-300)*1e6, color=blue, lw=2)
    ax[1].set(xlabel=r'$x$ ($\mu$m)', ylabel='Temperature - 300 K (microkelvin)', title='Junction: small signed cooling')
    temperature_plot = save(fig, '06_temperature_profiles')

    # PDF typography and reusable components.
    fonts = Path(matplotlib.get_data_path())/'fonts'/'ttf'
    for name, file in [('APDBody', 'DejaVuSans.ttf'), ('APDBold', 'DejaVuSans-Bold.ttf')]:
        pdfmetrics.registerFont(TTFont(name, str(fonts/file)))
    pdfmetrics.registerFontFamily('APDBody', normal='APDBody', bold='APDBold', italic='APDBody', boldItalic='APDBold')
    w, hpage = A4
    width = w-96
    styles = {name: ParagraphStyle(name, fontName=font, fontSize=size, leading=leading, textColor=colors.HexColor(color),
                spaceAfter=after) for name, font, size, leading, color, after in [
        ('title', 'APDBold', 30, 36, ink, 15), ('h1', 'APDBold', 20, 25, ink, 13),
        ('h2', 'APDBold', 11, 15, teal, 8), ('body', 'APDBody', 9.2, 13.8, ink, 8),
        ('small', 'APDBody', 8, 11.6, '#526977', 6), ('cell', 'APDBody', 8, 11.5, ink, 0),
        ('th', 'APDBold', 8, 11, '#FFFFFF', 0), ('kicker', 'APDBold', 8, 12, teal, 10)]}

    def p(text, style='body'):
        return Paragraph(text, styles[style])

    def table(headers, rows, widths):
        cells = [[p(str(s), 'th') for s in headers]]+[[p(str(s), 'cell') for s in row] for row in rows]
        t = Table(cells, colWidths=widths, repeatRows=1, hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(teal)),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F1F6F8')]),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8), ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LINEBELOW', (0, 0), (-1, -1), .35, colors.HexColor('#D6E3E9'))]))
        return t

    def im(path, fraction=1.):
        from PIL import Image as PILImage
        with PILImage.open(path) as a:
            iw, ih = a.size
        return Image(str(path), width=width*fraction, height=width*fraction*ih/iw)

    def equation(expr):
        name = 'eq_'+hashlib.sha256(expr.encode()).hexdigest()[:10]+'.png'
        path = figures/name
        math_to_image('$'+expr+'$', str(path), prop=FontProperties(size=11), dpi=300, color=ink)
        from PIL import Image as PILImage
        with PILImage.open(path) as a:
            iw, ih = a.size
        target = min(width-8, iw*72/300)
        return Image(str(path), width=target, height=target*ih/iw, hAlign='LEFT')

    def heading(n, title):
        return [p(f'APD1DSOLVER / VALIDATION NOTE / {n:02d}', 'kicker'), p(title, 'h1')]

    def num(value, digits=3):
        return f'{value:.{digits}g}'

    passed = sum(c['passed'] for c in data['checks'])
    status = data['status'].upper()
    checkmap = {c['name']: c for c in data['checks']}
    def cv(name):
        return checkmap[name]['value']

    jrinfo = info('junction_V0.80')
    hotinfo = info('coupled_V2.50')
    pages = []
    pages.append([
        p('REGISTERED SUBTASK / 18 DECEMBER 2026', 'kicker'),
        p('APD1DSolver<br/>Coupled electrothermal<br/>validation', 'title'),
        p('A steady one-dimensional semiconductor solver for potential, electrons, holes and lattice temperature.', 'h2'),
        p('The four fields are solved jointly. Conservative drift-diffusion transport is coupled to heat conduction, signed electrical work and SRH energy exchange. Temperature feeds back into the material and reaction laws.'),
        table(['Verification status', 'Thermal response', 'Mesh evidence'], [[f'<b>{passed}/{len(data["checks"])} gates {status.lower()}</b>',
            f'<b>{f["peak_temperature_K"][-1]:.2f} K</b> at 2.5 V<br/>{100*f["current_reduction_fraction"]:.2f}% current reduction',
            '<b>Second order</b> in all four fields<br/>21 to 161 nodes']], [width/3]*3), Spacer(1, 13),
        im(feedback_plot), p('Figure 1. Illustrative InP resistor: 100 micrometers, ND=2e22 m^-3, both lattice contacts at 300 K. Lines join converged continuation points; current is shown with its sign reversed for readability.', 'small'),
        p('What this report establishes', 'h2'),
        p('Independent exact solutions, analytically forced four-field solutions, junction conservation, nonlinear convergence and mesh refinement verify the implemented reduced equations. Numerical outputs, thresholds and plots are reproducible.'),
        p('<b>Physical validation remains open.</b> No measured I-V or temperature data were supplied. This release uses a provisional steady/local heat closure and illustrative InP coefficients. It does not validate APD avalanche, hot-carrier energy or transient thermodynamics.', 'small'),
    ])
    pages.append(heading(2, 'Model and numerical coupling')+[
        p('Conventional current is positive along +x. Donors and acceptors are fully ionized; material is homogeneous and nondegenerate. G is prescribed external pair generation. All solver inputs and outputs use SI units.'),
        equation(r'(\varepsilon\phi^{\prime})^{\prime}+q(p-n+N_D-N_A)=0,\qquad E=-\phi^{\prime}'), Spacer(1, 9),
        equation(r'J_n=q\mu_n nE+qD_n n^{\prime},\qquad J_p=q\mu_p pE-qD_p p^{\prime}'), Spacer(1, 9),
        equation(r'J_n^{\prime}=q(R-G),\qquad J_p^{\prime}=-q(R-G),\qquad D=\mu k_B T/q'), Spacer(1, 9),
        equation(r'R=\frac{np-n_i(T)^2}{\tau_p[n+n_i(T)]+\tau_n[p+n_i(T)]}'), Spacer(1, 9),
        equation(r'j_Q=-\kappa T^{\prime},\quad j_Q^{\prime}=Q_L,\quad Q_L=JE+(E_g+3k_BT)R+Q_{\rm ext}'), Spacer(1, 12),
        table(['Block', 'Discretization and coupling'], [
            ['Poisson / carriers', 'Nodal finite volumes; Scharfetter-Gummel face currents. Temperature and mobility evaluated at the mean face temperature.'],
            ['Heat', 'Harmonic thermal conductivity; face JE work is shared equally by adjacent control volumes. Signed SRH energy uses Eg in joules.'],
            ['Joint nonlinear solve', 'Four logarithmic/quasi-Fermi variables per node. Sparse 12-color central-difference Jacobian; direct linear solve, Armijo damping and voltage continuation.'],
            ['Acceptance', 'Normalized residual 2e-13 to 1e-11 by case, plus explicit conservation and mesh gates. No clipping of accepted n, p or T.']], [112, width-112]), Spacer(1, 10),
        p('Boundary and energy accounting', 'h2'),
        p('Two electrical Dirichlet reservoirs fix the gauge and injection. Thermal ends may be fixed, Robin or insulated; a thermal sink is required. Endpoint half cells remain in the lattice ledger. Fixed-temperature exterior heat fluxes include the endpoint half-cell heat.'),
        p('The right reservoir voltage offset is distinct from the electrostatic contact-potential difference. Electrical terminal input is -J V. The JE lattice term need not equal terminal input in a junction with carrier/contact energy transport.', 'small'),
    ])
    pages.append(heading(3, 'Material assumptions and cases')+[
        table(['InP starting parameter', 'Value / law', 'Status / source'], [
            ['Relative permittivity', '12.5', 'Tabulated static value [1]'],
            ['Thermal conductivity', '68 W/(m K), constant', '300 K starting value [2]; no fitted T law'],
            ['Electron mobility', '0.50 m^2/(V s) x (300/T)', 'Near-300 K low-field range [3]'],
            ['Hole mobility', '0.015 m^2/(V s) x (300/T)^2.2', 'Illustrative use of Hall law [3]'],
            ['Intrinsic density', '1.3e13 m^-3 at 300 K', 'Normalized DOS/bandgap law [4]'],
            ['Bandgap, eV', '1.421 - 4.9e-4 T^2/(T+327)', 'Tabulated temperature relation [4]'],
            ['SRH lifetimes', 'tau_n = tau_p = 20 ns', 'Synthetic, configurable; no sample calibration'],
            ['Temperature guard', '250 to 450 K', 'Numerical bound; not a validated material interval']], [126, 181, width-307]), Spacer(1, 12),
        p('Cases isolate different questions', 'h2'),
        table(['Case', 'Question addressed'], [
            ['Exact resistor', 'Does nonzero electrical work yield the analytic temperature and current, with fixed/Robin boundaries and stretched mesh?'],
            ['Manufactured solution', 'Do all four coupled continuum equations converge at the expected rate? Synthetic ni=1e19 m^-3 activates the reaction coupling.'],
            ['Smooth n-p junction', 'Are equilibrium, nonzero SRH, current conservation and depleted-carrier mesh behavior reproduced?'],
            ['Self-heated resistor', 'Does a solved temperature change transport and current, compared with an explicitly isothermal control?']], [126, width-126]), Spacer(1, 11),
        p('Sources and applicability', 'h2'),
        p('[1] Ioffe, <link href="https://www.ioffe.ru/SVA/NSM/Semicond/InP/basic.html" color="#087F8C">InP basic parameters</link>. [2] Ioffe, <link href="https://www.ioffe.ru/SVA/NSM/Semicond/InP/thermal.html" color="#087F8C">thermal properties</link>. [3] Ioffe, <link href="https://www.ioffe.ru/SVA/NSM/Semicond/InP/electric.html" color="#087F8C">electrical properties</link>. [4] Ioffe, <link href="https://www.ioffe.ru/SVA/NSM/Semicond/InP/bandstr.html" color="#087F8C">band structure</link>. Consulted 18 December 2026.', 'small'),
        p('[5] <link href="https://doc.comsol.com/6.3/doc/com.comsol.help.semicond/semicond_ug_modeling.5.18.html" color="#087F8C">COMSOL 6.3, Nonisothermal Models</link> describes the simplified heat source for uniform nongraded material. [6] <link href="https://www.iue.tuwien.ac.at/phd/ayalew/node52.html" color="#087F8C">Ayalew, Lattice Heat Flow Equation</link> explains dependence on the transport model. The local project formulation supplies the scope and accounting conventions.', 'small'),
    ])
    exact_rows = []
    for key, title in [('fixed', 'Fixed T'), ('robin', 'Robin heat transfer'), ('stretched', 'Robin / stretched mesh')]:
        exact_rows.append([title, num(cv('Exact '+key+' current')), num(cv('Exact '+key+' temperature')), num(cv('Exact '+key+' heat balance'))])
    pages.append(heading(4, 'Exact electrothermal benchmarks')+[
        p('The resistor has constant mobility and conductivity, no recombination, fixed neutral carrier densities and linear potential. These choices give an independent exact nonzero current and uniform electrical work.'),
        equation(r'J=-\sigma V/L,\quad Q=\sigma(V/L)^2,\quad \sigma=q(\mu_n n+\mu_p p)'), Spacer(1, 9),
        equation(r'T(x)=T_c+\frac{Q}{2\kappa}x(L-x)+\frac{QL}{2h}'), Spacer(1, 7),
        p('The last term applies only to symmetric Robin ends. Fixed-temperature ends omit it. Here L=100 micrometers, V=1 V, ND=1e21 m^-3, kappa=68 W/(m K), and Robin h=2e6 W/(m^2 K).', 'small'),
        im(exact_plot), p('Figure 2. Open circles are numerical temperatures; solid lines are analytic solutions. The right panel resolves roundoff-scale differences. All profiles use 81 nodes.', 'small'),
        table(['Boundary / mesh', 'Max current rel. error', 'Max T error (K)', 'Heat balance rel.'], exact_rows, [154, 116, 112, width-382]), Spacer(1, 10),
        p('Gates: current relative error <=1e-8; temperature error <=2e-6 K; relative lattice imbalance <=1e-7. The stretched mesh has a sinusoidally varied cell size. An additional unit test checks a fixed/insulated end pair against its exact parabola.'),
        p('Zero-bias junction equilibrium independently gives built-in potential, np=ni^2 to relative error '+num(cv('Equilibrium mass action'))+', maximum carrier current '+num(cv('Equilibrium current'))+' A/m^2, and temperature deviation '+num(cv('Equilibrium lattice temperature'))+' K.', 'small'),
    ])
    mms_rows = [[name, *[num(v) for v in errors[:, i]], f'{np.array(mm["orders"])[-1, i]:.4f}'] for i, name in enumerate(['Potential', 'Electrons', 'Holes', 'Temperature'])]
    pages.append(heading(5, 'Four-field continuum verification')+[
        p('Smooth exact fields are inserted into the continuum differential equations. Analytic first and second derivatives define the forcing before the finite-volume stencil is assembled. The Newton initial state is perturbed from the exact fields.'),
        p('With s=x/L and L=2 micrometers: phi=0.02 sin(pi s)+0.01s V; n=1e20 exp[0.15 sin(pi s)+0.12s] m^-3; p=2e19 exp[0.10 cos(pi s)-0.08s] m^-3; T=300+8 sin(pi s)+2s K. The thermal-conductivity power exponent is 0.8.', 'small'),
        im(mms_plot), p('Figure 3. Volume-weighted relative L2 errors on successive uniform grids. The dotted line is a second-order guide, not a fitted solution.', 'small'),
        table(['Field', '21 nodes', '41 nodes', '81 nodes', '161 nodes', 'Final order'], mms_rows,
              [86, 82, 82, 82, 84, width-416]), Spacer(1, 10),
        p('The acceptance gate requires final order >=1.85 for each field. All four approach 2.000. On the additional 81-node stretched grid, the largest field relative L2 error is '+num(cv('Stretched manufactured worst relative L2'))+' (gate 0.002).'),
        p('The independent directional Jacobian error is '+num(cv('Coupled Jacobian directional error'))+' (gate 2e-6). This comparison perturbs every field at once and checks the full sparse colored matrix against one separate central directional difference. A temperature perturbation also produces a nonzero electrical residual response.', 'small'),
    ])
    pages.append(heading(6, 'Junction transport and signed heat')+[
        p('A smooth n-left/p-right junction spans 2 micrometers with 1e21 m^-3 end doping and a 0.1-micrometer transition width. Nine voltage-continuation points reach +0.8 V at the right reservoir. Both lattice endpoints are at 300 K.'),
        im(junction_plot), p('Figure 4. Potential, densities, species currents and heat at 0.8 V. Density and current plots use familiar cm-based display units; saved data remain SI. Separate electron and hole currents vary through SRH exchange while their sum stays constant.', 'small'),
        table(['Diagnostic', 'Computed value', 'Gate'], [
            ['Mean signed current', num(jrinfo['current_mean_A_m2'])+' A/m^2', 'Reported, not fitted'],
            ['Total-current relative spread', num(jrinfo['current_relative_spread']), '<=1e-4'],
            ['Lattice relative imbalance', num(jrinfo['lattice_balance_relative']), '<=2e-5'],
            ['161-to-321 current change', num(cv('Junction finest current mesh change')), '<=1e-3'],
            ['Carrier mesh RMS, worst species', num(cv('Junction carrier mesh log10 RMS'))+' decades', '<=0.01 decades']], [211, 155, width-366]), Spacer(1, 8),
        p('Negative local JE is retained. The implemented reduced closure predicts slight lattice cooling here. It passes a signed lattice balance but is not a validated prediction of total junction heat.', 'small'),
    ])
    remaining = -jrinfo['current_mean_A_m2']*.8-jrinfo['heat_integrals_W_m2']['total']
    pages.append(heading(7, 'Thermal feedback and energy limits')+[
        im(temperature_plot), p('Figure 5. The resistor heats by almost 18 K; the short junction cools by about 10 microkelvin under the chosen reduced closure. Different length and source scales explain the very different temperature amplitudes.', 'small'),
        table(['Lattice ledger, W/m^2', 'Resistor / 2.5 V', 'Junction / 0.8 V'], [
            ['Integrated electrical JE', num(hotinfo['heat_integrals_W_m2']['joule'], 6), num(jrinfo['heat_integrals_W_m2']['joule'], 6)],
            ['Integrated nonradiative SRH heat', num(hotinfo['heat_integrals_W_m2']['recombination']), num(jrinfo['heat_integrals_W_m2']['recombination'], 6)],
            ['Total lattice source', num(hotinfo['heat_integrals_W_m2']['total'], 6), num(jrinfo['heat_integrals_W_m2']['total'], 6)],
            ['Total outward conducted heat', num(sum(hotinfo['heat_outflow_W_m2']), 6), num(sum(jrinfo['heat_outflow_W_m2']), 6)],
            ['Signed balance difference', num(hotinfo['lattice_balance_W_m2']), num(jrinfo['lattice_balance_W_m2'])],
            ['Terminal electrical input -JV', num(-hotinfo['current_mean_A_m2']*2.5, 6), num(-jrinfo['current_mean_A_m2']*.8, 6)]], [211, 144, width-355]), Spacer(1, 11),
        p('A lattice ledger is narrower than a device first law', 'h2'),
        p('In the resistor, electrical work and terminal input agree to numerical accuracy. In the junction, terminal input minus the lattice source is '+num(remaining, 6)+' W/m^2. The model does not resolve the carrier/contact energy fluxes needed to interpret or close that remainder. It must not be reported as a verified total energy budget.'),
        p('The closure is QL=JE+(Eg+3kBT)R, as proposed in the project formulation and simplified reference [5]. Thermoelectric driving, diffusion-related energy flux, band-edge gradients, carrier/trap energy storage and photon transport are absent. An improved energy model is needed before interpreting junction cooling, fitting thermal parameters or extrapolating to avalanche.'),
        p('For the resistor, the solved thermal feedback reduces current by '+f'{100*f["current_reduction_fraction"]:.2f}%'+'. The isothermal control holds all nodes at 300 K and is explicitly excluded from the solved heat-balance claim.', 'small'),
    ])
    refrows = []
    for a, b in zip(data['details']['refinement'], data['details']['junction_refinement']):
        refrows.append([a['nodes'], num(-a['current_A_m2'], 8), f'{a["peak_K"]:.6f}', num(-b['current_A_m2'], 8), num(b['peak_field_V_m'], 7)])
    pages.append(heading(8, 'Convergence and reproducibility')+[
        im(convergence_plot), p('Figure 6. Final continuation steps reduce the joint residual; independently repeated mesh sweeps show stable terminal current. Mesh curves use the 321-node numerical result as a reference, not as an exact solution.', 'small'),
        table(['Nodes', 'Resistor -J (A/m^2)', 'Peak T (K)', 'Junction -J (A/m^2)', 'Peak |E| (V/m)'], refrows,
              [47, 127, 91, 128, width-393]), Spacer(1, 10),
        p('Finest resistor current change: '+num(cv('Finest current mesh change'))+'; peak-temperature change: '+num(cv('Finest peak temperature mesh change'))+' K. Finest junction field change: '+num(cv('Junction finest field mesh change'))+'. All specified gates pass.'),
        p('Reproduce from the APD project root', 'h2'),
        p('1. <font face="APDBold">.\\run_apd1dsolver.ps1 validate --report</font><br/>2. <font face="APDBold">.\\.venv\\Scripts\\python.exe -m unittest apd1dsolver.test_solver fvm_carriers_1d.test_solver</font><br/>3. Use <font face="APDBold">solve --config apd1dsolver/examples/inp_resistor.json</font> or the junction example.', 'small'),
        p('The validation command writes every acceptance gate to results/checks.csv and results/validation.json, and each accepted field to solution.npz, fields.csv, faces.csv and convergence.json. It returns nonzero on failed gates. PNG and editable SVG figures accompany this report. Source and artifact hashes are recorded in output/manifest.json.', 'small'),
        p('Scope of the next validation step', 'h2'),
        p('Supply measured I-V and temperature data, a device layer/contact specification and applicable transport/reaction coefficients. Extend the energy closure and high-field physics before APD breakdown claims. This release verifies a working steady electrothermal solver; it does not supply experimental calibration, avalanche kinetics, heterojunctions or transients.', 'small'),
        p('Environment: Python '+data['details']['environment']['python'].split()[0]+', NumPy '+data['details']['environment']['numpy']+', SciPy '+data['details']['environment']['scipy']+'.', 'small'),
    ])

    story = []
    for index, page in enumerate(pages):
        if index:
            story.append(PageBreak())
        story.extend(page)

    def furniture(c, doc):
        c.setStrokeColor(colors.HexColor('#CCDCE4'))
        c.setLineWidth(.5)
        c.line(48, hpage-37, w-48, hpage-37)
        c.line(48, 41, w-48, 41)
        c.setFillColor(colors.HexColor(teal))
        c.setFont('APDBold', 8)
        c.drawString(48, hpage-27, 'APD / SCIENTIFIC COMPUTING')
        c.setFillColor(colors.HexColor('#526977'))
        c.setFont('APDBody', 7.5)
        c.drawRightString(w-48, hpage-27, 'STEADY COUPLED SOLVER')
        c.drawString(48, 28, 'Numerical verification | Illustrative InP | 18 December 2026')
        c.drawRightString(w-48, 28, f'{doc.page} / 8')

    pdfpath = pdfdir/'APD1DSolver_Validation.pdf'
    doc = SimpleDocTemplate(str(pdfpath), pagesize=A4, rightMargin=48, leftMargin=48, topMargin=55, bottomMargin=54,
        title='APD1DSolver - Coupled Electrothermal Validation', author='APD project', pageCompression=1)
    doc.build(story, onFirstPage=furniture, onLaterPages=furniture)
    pdf = PdfReader(str(pdfpath))
    if len(pdf.pages) != 8:
        raise RuntimeError(f'Report pagination drift: {len(pdf.pages)} pages; expected 8. Adjust layout before delivery.')
    if any(len(page.extract_text()) < 350 for page in pdf.pages):
        raise RuntimeError('Unexpected sparse report page')
    markdown = '# APD1DSolver validation\n\n'+f'{passed}/{len(data["checks"])} numerical verification gates passed. No experimental validation.\n\n'
    markdown += '[PDF report](pdf/APD1DSolver_Validation.pdf) | [Acceptance table](../results/checks.csv)\n\n'
    markdown += '| Check | Value | Limit | Pass |\n| --- | ---: | ---: | --- |\n'
    for check in data['checks']:
        markdown += f'| {check["name"]} | {check["value"]:.6g} | {check["limit"]:.6g} | {check["passed"]} |\n'
    (output/'REPORT.md').write_text(markdown)
    files = [pdfpath, resultdir/'validation.json', resultdir/'checks.csv', *figure_paths, *root.glob('*.py')]
    manifest = dict(subtask='APD1DSolver', report_pages=8, verification_status=data['status'],
        artifacts=[dict(path=str(path.relative_to(root)) if path.is_relative_to(root) else str(path),
                        bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for path in files])
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return str(pdfpath)
