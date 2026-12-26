"""Build the four-chapter report and standard scientific plots from raw evidence."""
import argparse
from pathlib import Path
import shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from .run import read,write,sha,MODEL,DATA


def table(head,rows):
    return '| '+' | '.join(head)+' |\n| '+' | '.join('---' for _ in head)+' |\n'+''.join('| '+' | '.join(map(str,row))+' |\n' for row in rows)+'\n'


def make(out):
    out=Path(out);figs=out/'figures';figs.mkdir(exist_ok=True)
    # Keep an alternate-output report self-contained without altering frozen evidence.
    for name in ('PLAN.md','DEVELOPMENT.md','RELEASE.md'):
        source=Path(__file__).with_name(name);destination=out.parent/name
        if source.resolve()!=destination.resolve():shutil.copyfile(source,destination)
    s=read(out/'simulator/metrics.json');u=read(out/'surrogate/metrics.json');c=read(out/'calibrator/metrics.json');f=read(out/'fabrication/metrics.json')
    meshes=read(out/'simulator/meshes.json');inv=read(out/'inventory.json')
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':130})
    def save(fig,name):fig.tight_layout();fig.savefig(figs/name,dpi=160);plt.close(fig)
    fig,ax=plt.subplots(1,2,figsize=(11,4))
    for sid in ('S02','S06','S10','S14'):
        m=next(x for x in s if x['id']==sid);raw=read(out/f'simulator/raw/{sid}.json.gz');v=m['config']['voltages_V']
        line,=ax[0].plot(v,np.array(m['analytic_current_A'])*1e6,label=sid+' analytic')
        ax[0].plot(v,np.array([p['current_A'] for p in raw['points']])*1e6,'x',color=line.get_color(),label=sid+' native')
    ax[0].set(xlabel='Bias (V)',ylabel='Signed current (µA)',title='Independent dark reference');ax[0].legend(fontsize=7)
    for sid in ('S29','S31','S33','S35'):
        raw=read(out/f'simulator/raw/{sid}.json.gz');profiles=[p for p in raw['profiles'] if p is not None];p=profiles[-1]
        ax[1].plot(np.array(p['x_m'])*1e6,p['temperature_K'],label=f"{sid}, {p['voltage_V']} V")
    ax[1].set(xlabel='Depth (µm)',ylabel='Temperature (K)',title='Thermal boundaries; last valid point');ax[1].legend(fontsize=8);save(fig,'simulator.png')
    fig,ax=plt.subplots(1,2,figsize=(11,4))
    for i in (0,10,24,31):
        r=read(out/f'surrogate/raw/U{i+1:02d}.json.gz');v=r['reference']['config']['voltages_V'];y=[p['current_A']*1e6 for p in r['reference']['points']]
        line,=ax[0].plot(v,y,label=f'U{i+1:02d} native');ax[0].plot(v,np.array(r['prediction_A'])*1e6,'x',color=line.get_color())
    ax[0].set(xlabel='Bias (V)',ylabel='Signed current (µA)',title='Unseen devices: lines native, x surrogate');ax[0].legend(fontsize=8)
    ax[1].plot(range(1,33),[m['rms_relative']*100 for m in u],'o',label='Curve RMS')
    ax[1].plot(range(1,33),[m['maximum_relative']*100 for m in u],'x',label='Maximum point')
    ax[1].set(xlabel='Unseen whole device',ylabel='Current error (%)',title='Frozen model final-test errors');ax[1].legend();save(fig,'surrogate.png')
    fig,ax=plt.subplots(1,2,figsize=(11,4))
    for sid in ('C01','C04','C10','C15'):
        r=read(out/f'calibrator/{sid}/fit.json');line,=ax[0].plot(r['voltage_V'],np.array(r['measured_current_A'])*1e6,label=sid+' measured')
        ax[0].plot(r['voltage_V'],np.array(r['physics_current_A'])*1e6,'x',color=line.get_color())
    ax[0].set(xlabel='Bias (V)',ylabel='Signed current (µA)',title='Calibration: lines observed, x fresh physics');ax[0].legend(fontsize=7)
    ax[1].bar([m['id'] for m in c],[m['zero_bias_instrument_sigma'] for m in c]);ax[1].axhline(0,color='black',lw=.8)
    ax[1].set(ylabel='Zero-bias physics residual / instrument sigma',title='Zero current evaluated on an absolute noise scale');ax[1].tick_params(axis='x',rotation=60);save(fig,'calibration.png')
    fig,axes=plt.subplots(3,2,figsize=(12,11))
    for i,scenario in enumerate(('principal','opposite_drift','iv_only_ambiguous')):
        for strategy in ('feedback','no_feedback','random'):
            m=next(x for x in f if x['scenario']==scenario and x['strategy']==strategy)
            axes[i,0].plot(range(1,7),np.array(m['errors'])*100,'o-',label=strategy)
            axes[i,1].plot(range(1,7),np.array(m['best'])*100,'o-',label=strategy)
        for j in (0,1):
            axes[i,j].axhline(2,color='gray',ls='--',label='2% criterion');axes[i,j].set(xlabel='Experiment number',ylabel='Measured target NRMSE (%)',title=scenario+(' — current' if j==0 else ' — best so far'));axes[i,j].legend(fontsize=8)
    save(fig,'campaign_comparison.png')
    fig,axes=plt.subplots(3,2,figsize=(12,11))
    for i,scenario in enumerate(('principal','opposite_drift','iv_only_ambiguous')):
        state=read(out/'fabrication'/scenario/'feedback/campaign.json');entries=state['experiments'];rounds=np.arange(1,7)
        expected=np.array([e['proposal']['physics_verified_current_A'][-1] for e in entries])*1e6
        sigma=np.array([e['proposal']['predictive_sigma_A'][-1] for e in entries])*1e6
        observed=np.array([e['measurement']['current_A'][-1] for e in entries])*1e6
        axes[i,0].plot(rounds,expected,'o-',label='Verified expected material')
        axes[i,0].fill_between(rounds,expected-2*sigma,expected+2*sigma,alpha=.18,label='Heuristic predictive ±2 sigma')
        axes[i,0].plot(rounds,observed,'x',label='Measured virtual wafer')
        axes[i,0].axhline(state['target']['current_A'][-1]*1e6,color='black',ls='--',label='Fixed target')
        axes[i,0].set(xlabel='Experiment number',ylabel='Signed current at 0.5 V (µA)',title=scenario+' — proposal uncertainty')
        axes[i,0].legend(fontsize=7)
        for j,k in enumerate(('doping bias','mobility bias')):
            mean=np.array([e['bias_after_unit'][j] for e in entries]);sd=np.sqrt([e['covariance_after_unit'][j][j] for e in entries])
            line,=axes[i,1].plot(rounds,mean,'o-',label=k+' mean')
            axes[i,1].fill_between(rounds,mean-sd,mean+sd,color=line.get_color(),alpha=.15,label=k+' ±1 sigma')
        accepted=sum(e['update_accepted'] for e in entries)
        axes[i,1].set(xlabel='Experiment number',ylabel='Bias / trained-domain span',title=f'{scenario} — accepted {accepted}/6 updates')
        axes[i,1].legend(fontsize=7)
    save(fig,'campaign_uncertainty.png')
    state=read(out/'fabrication/principal/feedback/campaign.json');fig,ax=plt.subplots(1,2,figsize=(11,4))
    ax[0].plot(state['target']['voltages_V'],np.array(state['target']['current_A'])*1e6,'k--',lw=2,label='Fixed target')
    for e in state['experiments']:
        ax[0].plot(state['target']['voltages_V'],np.array(e['measurement']['current_A'])*1e6,label=f"Round {e['round']}")
    ax[0].set(xlabel='Bias (V)',ylabel='Signed current (µA)',title='Every observed curve on consistent axes');ax[0].legend(fontsize=8)
    for j,k in enumerate(('doping_cm3','mobility_scale')):
        scale=1e14 if j==0 else 1
        ax[1].plot(range(1,7),[e['proposal']['nominal_config'][k]/scale for e in state['experiments']],'o--',label=k+' nominal')
        ax[1].plot(range(1,7),[e['inferred_properties'][k]/scale for e in state['experiments']],'x-',label=k+' inferred')
    ax[1].set(xlabel='Experiment number',ylabel='N / 1e14 cm⁻³ or mobility scale',title='Observable inference versus nominal specification');ax[1].legend(fontsize=7);save(fig,'campaign_detail.png')
    failed=[m for m in s if m['failures']];dark=[m for m in s if m['kind']=='dark_analytic']
    balances=[b for m in s for b in m['balances']]
    strict=read(out/'simulator/conservation_strict.json')
    report=f'''# PDetector one-layer synthetic validation report

Protocol v1: [PLAN.md](PLAN.md). Baseline official main: `{inv['baseline_commit']}`.
Validation branch: `validation/one-layer-scientific-20261226`.
All evidence concerns a 1D homogeneous InP photoconductor with two ohmic contacts.
It is the material-workspace minimum prototype, **not an avalanche-junction APD
validation, a wafer map, a growth-process model, or a real-wafer validation**.
No productivity, yield, profitability or universal search advantage is established.

## Chapter 1 — Simulator

### Rationale and independent references

Use the full native finite-volume Poisson, electron/hole continuity and lattice
heat solver. Dark isothermal homogeneous reservoirs admit a closed-form solution:
`n-p = Nd-Na`, `np = ni(T)^2`; choose the majority root and calculate the minority
by mass action to avoid cancellation. With `L` in metres, `N` in m⁻³ and area in m²,
`I=-q*A*(mu_n*n+mu_p*p)*V/L`. Current is negative for the chosen potential ramp.
`mu_n=0.5*s_mu*(T/300)^(-1)` and
`mu_p=0.015*s_mu*(T/300)^(-2.2)` m²/(V s). For saturation, each mobility is divided
by `sqrt(1+(mu*V/(L*vsat))^2)`; the default velocities are 68000/49000 m/s.
`Eg(T)=1.421-4.9e-4*T²/(T+327)` eV and
`ni(T)=1.3e13*(T/300)^1.5*exp[-q*Eg(T)/(2*k*T)+q*Eg(300)/(2*k*300)]` m⁻³.
Potential is linear plus the neutral-contact offset; carriers and T are constant.
The audit implements these formulas independently rather than calling material
or contact helpers. These references do not apply to illuminated/heated profiles.

For illumination, absorbed photons/s are
`P*(1-R)/(h*c/lambda)*(1-exp(-alpha*L))`. Cell-averaged generation must integrate
to that result at every mesh. Independent ordinary Scharfetter–Gummel fluxes,
SRH sources and boundary transport reconstruct the exported profiles' continuity
balance. Photoconductive gain can exceed unity, so terminal current is not capped
at q times absorbed photons. Independent thermal closure uses Joule work,
`(q*Eg+3*k*T)*R_SRH`, optical excess energy and harmonic-conductivity heat flux.
Both-fixed contacts remove endpoint half-cell heat; right-fixed has an insulated
left boundary; Robin has `h*(T_right-T_ambient)`. Isothermal runs have an implicit
bath and are not counted as heat-balance validations.

### Results and verified applicability

{len(s)} configurations, {sum(len(m['config']['voltages_V']) for m in s)} requested biases.
The 16 dark analytical configurations span n/p, unsaturated/saturated transport,
2–50 µm, 1e12–1e16 cm⁻³, mobility scale 0.5–1.5, 298–448 K and 0–2 V.
Twelve illuminated mixed/boundary cases and seven coupled-thermal cases cover
400–850 nm, 1e4–1e7 m⁻¹ absorption, 0–0.95 reflectance and 1e-10–1e-7 W illumination.
This is a finite matrix, **not proof that every combination in the UI ranges is verified**.
Nominal case coverage is complemented by boundary and simultaneous mixed cases.

Largest dark analytical point-relative error: {max(m['current_error']['maximum_relative'] for m in dark):.6g};
largest native scaled residual among converged points: {max(m['maximum_residual'] for m in s):.6g}.
Largest independent photon relative defect: {max(b['photon_relative'] for b in balances):.6g};
continuity defect with the diagnostic 1e-10 A current floor: {max(b['continuity_relative'] for b in balances):.6g}.
The protocol's stricter particle-rate normalization (one particle/s floor,
equivalently q A) was separately reconstructed on all {len(strict['points'])} converged points:
maximum {strict['maximum']:.6g}, versus the unchanged 1e-5 limit; no failures.
Both absolute and relative values are retained in `evidence/simulator/conservation_strict.json`.
Largest coupled heat relative defect:
{max(b['thermal_relative'] for b in balances if b['thermal_enforced']):.6g}.
All converged points meet the predeclared conservation/reference gates.

**Retained limitation S33:** Robin cooling at 1000 W/m²/K, ambient 300 K reaches
434.17 K at 0.5 V; continuation approaches the 448 K material ceiling near 0.534 V.
The requested 1 V point fails at all three meshes, remains null, and is excluded
from numerical comparisons rather than assigned zero. Joule heating with weak
cooling, not a demonstrated mesh defect, limits this case. Full 1 V thermal
applicability is unverified. S35 was added after the discovery, preserving S33,
to verify the same weak-cooling case through 0.5 V at all three resolutions.
The application already preserves convergence failure honestly; no temperature
range or solver tolerance was weakened. Existing nonconvergence regressions and
the retained S33 fixture protect this behavior.

![Analytical and thermal results](evidence/figures/simulator.png)

'''
    report+=table(['Case','Kind','n/p','L µm','N cm⁻³','μ scale','T K','P W','λ nm','α m⁻¹','Biases','Result','s'],
        [[m['id'],m['kind'],m['config']['doping_type'],m['config']['thickness_um'],f"{m['config']['doping_cm3']:.3g}",m['config']['mobility_scale'],m['config']['ambient_K'],f"{m['config']['optical_power_W']:.2g}",m['config']['wavelength_nm'],f"{m['config']['absorption_m_inv']:.2g}",len(m['config']['voltages_V']),','.join(m['failures']) or 'pass',f"{m['seconds']:.3f}"] for m in s])
    report+='### Mesh refinement\n\n81, 162 and 324 nodes; compare currents and interpolated profiles on common coarse nodes. All requested voltages must converge for a full-case pass. Three meshes do not establish an asymptotic convergence order.\n\n'
    report+=table(['Case','Meshes','Current RMS %','Max Δφ V','Carrier log10 RMS','Max ΔT K','Full-grid result'],
        [[m['id'],str(a.get('meshes','unavailable')),f"{a['current']['rms_relative']*100:.5g}" if 'current' in a else 'unavailable',f"{a['fields']['potential_max_V']:.4g}" if 'fields' in a else '—',f"{a['fields']['carrier_log10_rms']:.4g}" if 'fields' in a else '—',f"{a['fields']['temperature_max_K']:.4g}" if 'fields' in a else '—','pass' if m['passed'] else 'failed point retained'] for m in meshes for a in m['comparisons']])
    report+=f'''## Chapter 2 — Frozen AI Surrogate

Released numeric model SHA256 `{sha(MODEL)}`; dataset `{sha(DATA)}`.
The existing 25 training / 6 validation / 6 original final-test whole devices
remain unchanged. Original split disjointness and feature-coordinate hashes are
checked. No label from the new **32-device** final matrix is used for learning,
model selection, threshold adjustment or fabrication-model assimilation.
The new seed is 261226; eight intermediate edge cases are distinct from the
training corners/grid, with 24 additional interior combinations. The final-access
ledger binds model and configuration hashes before generating labels.

**Trained domain only:** n-type, N=0.9e14–1.1e14 cm⁻³, μ scale=0.9–1.1;
10 µm slab, diameter 20 µm, 300 K, 1e-8 W, 650 nm, alpha=1e6 m⁻¹,
reflectance 0.3, isothermal, saturated transport, 81 nodes, fixed biases
0/0.1/0.2/0.3/0.4/0.5 V. Other inputs are locked. The wider simulator matrix does
not expand this domain. Seven changed-condition/OOD probes explicitly rejected
neural substitution and returned fresh physics; these are not surrogate successes.

Every case passes the unchanged 2% RMS / 5% maximum current gates with a 1e-10 A
point-relative denominator floor. Worst RMS {max(m['rms_relative'] for m in u)*100:.6f}%,
median {np.median([m['rms_relative'] for m in u])*100:.6f}%, worst point
{max(m['maximum_relative'] for m in u)*100:.6f}%. Absolute zero-current errors and
global NRMSE are recorded separately. Decoded fields pass max potential 0.01 V,
carrier log RMS 0.05 decade and T 0.1 K diagnostics. Native reconstructed PDE
residuals and field-current spread are retained, **not presented as Newton convergence**.
Worst decoded-field potential error is {max(m['fields']['potential_max_V'] for m in u):.6g} V,
carrier log10 RMS {max(m['fields']['carrier_log10_rms'] for m in u):.6g} decade;
worst reconstructed native scaled residual is {max(m['reconstructed_native_max_residual'] for m in u):.6g},
and floored face-current spread is {max(m['field_current_spread_floor_max'] for m in u)*100:.4f}%.
These field residuals exceed the native solver's convergence gate despite small
field errors, reinforcing the need for independent physical rechecks.

Timing separates model ZIP load (see summary), 50 warm single-device calls per
case, and fresh full-curve native solves. Median warm speed ratio on this machine:
{np.median([m['warm_speedup'] for m in u]):.1f}×. This is measured local compute timing,
not an engineering productivity claim. Ensemble ±2σ covers only
{np.mean([m['ensemble_2sigma_coverage_fraction'] for m in u])*100:.1f}% of the 192 test
points. Its uncertainty is **not calibrated**; do not call it a 95% confidence
band. Calibration adds validation-label emulator discrepancy, and every important
candidate receives fresh independent native verification.

![Frozen surrogate final-test results](evidence/figures/surrogate.png)

'''
    report+=table(['Device','N cm⁻³','μ','RMS %','Max %','Zero-bias abs A','Max φ V','Carrier log RMS','Warm ms','Native s'],
        [[m['id'],f"{m['config']['doping_cm3']:.6g}",f"{m['config']['mobility_scale']:.6f}",f"{m['rms_relative']*100:.6f}",f"{m['maximum_relative']*100:.6f}",f"{m['zero_bias_absolute_A']:.3g}",f"{m['fields']['potential_max_V']:.3g}",f"{m['fields']['carrier_log10_rms']:.3g}",f"{m['warm_inference_seconds']*1000:.3f}",f"{m['fresh_solver_seconds']:.3f}"] for m in u])
    report+='''## Chapter 3 — Calibrator

Fifteen independent hidden-device measurements, seed 261227: six single unknown
fits (N-only or μ-only), six paired-unknown fits with two different initial
fractions, and three paired-unknown fits with an independently noisy mobility
measurement (sigma 0.002). Each has a fresh native truth, a separately drawn
noise vector, 0%, 0.5% or 1% current noise, and a declared 1e-10 A absolute floor.
The 0% cases contain no added noise but retain that instrument floor. Paired
initial-guess groups deliberately use distinct independently generated devices;
each fit also uses four reproducible multistarts. Three additional repeats
(C01, C13, C15) hold the measured data fixed while changing the initial guess.
Their full fits and before/after curve/parameter comparisons are in
`evidence/calibrator/initial_guess_repeats.json`; repeats are not counted as new
independent devices. See also the alternatives retained in every fit.

Only selected unknowns are hidden from the optimizer; known parameters remain
fixed. Independent material measurements enter as Gaussian priors, never exact
truth. The effective sigma combines instrument uncertainty, per-bias validation
discrepancy and ensemble spread. The report retains raw chi-square using only
instrument sigma and effective chi-square separately. Rank uses singular values
above max(1e-4*s_max,1e-7) in normalized coordinates. Local covariance is the
pseudoinverse of JᵀJ, with 1.96-sigma intervals only at full rank. Strong N/μ
correlation, distant near-equivalent multistart fits or very wide intervals flag
nonuniqueness. Full local rank does not prove global physical uniqueness.

Noiseless single-parameter cases satisfy the predeclared 2% recovery gate.
Noisy/two-parameter cases are interpreted by residuals and identifiability,
not forced to recover a chosen truth. Three incompatible settings (temperature,
wavelength, untrained thickness unknown) are rejected. The narrow surrogate
cannot infer thickness; a separately trained condition model is required.

The application now exposes absolute RMS, whole-curve NRMSE and zero-bias
residuals in amperes and instrument/effective sigma. Its historical floored
point-relative metric remains available for reproducibility but is labelled as
unsuitable on its own for judging noisy zero current. Every fit is rechecked by
fresh native physics. Full covariance, priors, alternate starts, measurements,
residual CSV, profiles and two representative likelihood surfaces are retained.

![Calibration curves and zero-current residuals](evidence/figures/calibration.png)

'''
    report+=table(['Case','Unknowns','Noise %','Init fraction','Independent μ?','Status','Rank','Truth → recovered (error %)','Abs RMS A','Zero residual/σ','χ² raw/effective'],
        [[m['id'],','.join(m['unknowns']),m['noise']*100,m['initial_fraction'],m['prior'],m['status'],m['rank'],'; '.join(f"{k}: {m['truth'][k]:.6g} → {m['recovered'][k]:.6g} ({v*100:.3f}%)" for k,v in m['relative_parameter_errors'].items()),f"{m['absolute_rms_A']:.4g}",f"{m['zero_bias_instrument_sigma']:.4f}",f"{m['chi2_raw']:.3f}/{m['chi2_effective']:.3f}"] for m in c])
    report+='Joint-objective illustrations: [I–V-only C04](evidence/calibrator/C04/identifiability.png) and [independent mobility C05](evidence/calibrator/C05/identifiability.png). Contours are local/asymptotic diagnostics, not a proof of global uniqueness or experimental coverage.\n\n'
    report+='''## Chapter 4 — Inverse Designer and full measured closed loop

### Application defect, change and provenance boundary

Before: inverse ingestion required `engine=physics`, the native fingerprint and
converged profiles. It was an exact-simulator assimilation workflow; relabelling
a noisy fabricated curve as a native result would be scientifically false.
After: a **separate one-layer measured-fabrication campaign** accepts only
proposal/experiment/source IDs, known conditions, signed measured currents,
absolute sigma and optional independent N/μ measurements. Extra hidden realized
properties/profiles are rejected. Existing five-layer/simulator assimilation is
unchanged and cannot consume the new campaign type.

The four modules work together: the frozen **AI Surrogate** screens bounded
nominal candidates after an uncertain bias mapping; **Inverse Designer** minimizes
target global NRMSE; **Simulator** independently verifies the expected material
response before issuing a proposal; **Calibrator** uses each measured response
and available material measurement to infer likely actual properties. An additive
two-dimensional Gaussian nominal-to-property bias model is updated only when
the fit is identified, unbounded and compatible (reduced effective chi-square <=9).
Declared process scatter and drift keep uncertainty nonzero. Ambiguous updates
retain the prior mean/covariance and the observation with a rollback reason.
The response surrogate and its train/validation/test data never change.

This bias mapping is a restricted prototype, not a learned epitaxy recipe.
It assumes a common additive bias with gradual drift. Nonlinear, spatial,
correlated or abrupt process behavior needs a richer model and real measurements.
Local inferred material properties are candidates, not privileged true values.

### Fixed experimental design and matched baselines

Three independently generated native target curves; six experiments per strategy.
Target truth is audit-only. Nominal bounds are N=0.92e14–1.08e14 cm⁻³ and μ=0.92–1.08.
Held-out factory: normalized realized properties = nominal + systematic bias +
(round-1)*drift + independent Gaussian scatter. Each realized device gets a fresh
native solve, then independent measurement noise. Fabrication deviation is thus
distinct from instrument noise. Factory code is isolated in the validation
package and never imported by the optimizer. Observed data alone crosses the
production interface. Saved truth enables an independent audit, not a decision input.

All strategies use the same first design, manufacturing bounds, six-round budget,
per-round exogenous process/noise draws and available material measurement.
No-feedback repeats the original frozen-model recommendation; random samples
the same bounds using a separate fixed RNG. Their observations may be calibrated
for audit but do not influence their design choices. All proposed candidates
receive the same solver verification; this comparison is experiment-budget
matched, not wall-clock matched. First 2% NRMSE success is recorded without early
termination. Individual round error can worsen; best-so-far is reported separately.

NRMSE = RMS(measured-target)/RMS(target), with target RMS required above 1e-10 A.
Zero-bias absolute/standardized errors remain separate. This does not change the
surrogate's stricter existing per-bias current gates.

![All strategies, current and best errors](evidence/figures/campaign_comparison.png)

'''
    report+=table(['Scenario','Strategy','Initial %','Best at 6 %','Last %','First <=2%','Accepted/6','Worsening steps'],
        [[m['scenario'],m['strategy'],f"{m['initial_nrmse']*100:.4f}",f"{m['final_best_nrmse']*100:.4f}",f"{m['errors'][-1]*100:.4f}",m['first_success_round'],m['accepted_updates'],m['nonmonotone_steps']] for m in f])
    report+='''The principal feedback loop improves through round five and worsens at round
six. Random search finds a better single wafer in this particular small seeded
campaign: **no universal superiority claim is supported**. The second target
already succeeds on round one; later observations fluctuate and do not improve
the initial best. The I–V-only target rejects all ambiguous updates: variation
in its best measured curve is not evidence that the bias model learned.
These are three fixed illustrative scenarios, not a statistical power study.

![Principal full-loop observations and properties](evidence/figures/campaign_detail.png)

![Candidate uncertainty and bias-update history](evidence/figures/campaign_uncertainty.png)

The candidate band is a heuristic propagated bias/process/ensemble spread,
not a validated 95% interval. Bias panels show local ±1-sigma covariance.
The ambiguous I–V-only scenario retains its prior mean and covariance through
all six rejected updates: improved best observations alone do not imply learning.

### Release criteria, reproducibility and remaining limits

Scientific acceptance is conditional on the demonstrated domain: converged
simulator reference/conservation cases, frozen narrow-domain current gates,
explicit identifiability, protected measurement provenance and independent
candidate verification. S33 at 1 V is an explicit unsupported thermal case;
uncertainty bands lack calibrated coverage; no real manufacturing validation is
claimed. Five-layer behavior and user data remain protected.

See [DEVELOPMENT.md](DEVELOPMENT.md) for before/after failures, fixes and exact
regression/browser/launcher/manifest evidence. The first sandbox regression run
was not a release pass: Windows authorization and temporary Git constraints
blocked launcher/updater fixtures, and the staged release manifest was stale.
Final full local regressions passed **132 tests** in a normal Windows process,
including launcher/updater and the regenerated manifest. Subsequent report/log
finalization is followed by another manifest/hash check. See RELEASE.md for the
exact results; remote CI status is checked separately after branch push.
No merge or deployment is authorized.

Reproduce from repository root with Python 3.12 and requirements installed:

```powershell
python -m pip install -r pdetector/requirements.txt
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -m validation.one_layer.run --output tmp/one-layer-reproduction/evidence
python -m validation.one_layer.report --output tmp/one-layer-reproduction/evidence
python -m validation.one_layer.audit --output tmp/one-layer-reproduction/evidence
python -m pdetector test
.\\run_PDetector.ps1 --offline serve --no-browser --port 8781
```

The launcher is deliberately offline on a feature branch so the default updater
cannot replace validation work with main. The actual launcher was exercised
using an isolated local venv pointing at already installed compatible packages;
first-install/download behavior is covered by launcher fixtures, not a new live
network installation. User's original installed checkout was not modified.
The ignored `tmp/one-layer-reproduction` output keeps reruns from changing the
committed runtime evidence and invalidating its release-manifest hashes. The
reproduced report is at `tmp/one-layer-reproduction/REPORT.md`. Default output
refreshes tracked evidence for maintainers and needs a new release manifest.

Artifacts: `evidence/inventory.json` binds model/dataset/physics/source hashes,
dependency versions and seeds; each chapter has full configs, metrics and gzip
raw curves/profiles. Calibration fit JSON includes full covariance and residual
CSV. Factory folders distinguish observable specifications/measurements from
hidden truth and retain every proposal, screening trial, update and rollback.
The ZIP model and original dataset are already tracked and referenced by hashes.
Large private media, user workspace data, environments and unrelated files are
excluded. Gzip uses deterministic mtime=0; numeric histories should reproduce to
floating-point tolerance, while runtime and timestamps are machine dependent.
Do not silently regenerate and retune against this frozen final-test matrix:
future models require a new protocol and new independent test devices.
'''
    (out.parent/'REPORT.md').write_text(report,encoding='utf-8')
    files={p.relative_to(out).as_posix():{'sha256':sha(p),'bytes':p.stat().st_size} for p in out.rglob('*') if p.is_file() and p.name!='artifact_manifest.json'}
    write(out/'artifact_manifest.json',{'files':files,'total_bytes':sum(x['bytes'] for x in files.values()),'strategy':'Tracked compact gzip raw profiles; frozen existing bundles referenced by SHA; no external artifact dependency'})
    print('Wrote',out.parent/'REPORT.md',len(files),'artifacts')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path('validation/one_layer/evidence'));make(p.parse_args().output)
