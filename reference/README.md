# Reference

Registered APD subtask **Reference**: a complete five-layer all-InP, one-dimensional
linear-mode APD example. Potential phi, electron density n, hole density p and
lattice temperature T are solved together. Local impact ionization, optical
generation and high-field velocity saturation extend APD1DSolver.

Deliverables:

- [64-second full-HD animation](output/video/Reference_APD.mp4)
- [Interactive replay](output/Interactive_Replay.html): open locally, play/pause,
  scrub, restart or press Space
- [Eight-page validation report](output/pdf/Reference_APD_Validation.pdf)
- [Reference input JSON](reference_config.json), [sources and assumptions](sources.json)
- [Acceptance table](results/checks.csv), [full validation JSON](results/validation.json)
- [Bias data](results/sweep.csv), field/source CSV and NPZ arrays for every case
- Editable [Hyperframes source](animation/index.html), data, fonts, GSAP and PNG/SVG figures

This is a literature-informed synthetic reference. It is not a measured device
fit, a validated dark-count model, or a Geiger-mode/transient simulation.

## Reference configuration

The coordinate increases from the p contact towards the substrate contact.
Every region is InP; the thin transition grades doping rather than composition.
Heavy/light doping and micrometer active layers follow common APD design scales;
the particular values below are explicit design choices.

| Region | Thickness | Nominal doping |
| --- | ---: | --- |
| p-contact | 0.20 um | NA=2e17 cm^-3 |
| p-doping | 0.60 um | NA=1e16 cm^-3 |
| Thin transition | 0.08 um | Smoothstep from p doping to n doping |
| n-doping / multiplication region | 1.20 um | ND=1e15 cm^-3 |
| Thinned InP substrate | 100 um | ND=1e17 cm^-3 |

The p-contact/p-layer and n-layer/substrate doping steps use 15 nm tanh smoothing;
the thin p-to-n region is independently resolved. No band offsets or unmodeled
heterojunction interface are hidden in the transitional layer. A 100 um substrate
represents a thinned device assumption, not the usual thickness of every raw wafer.

Defaults are a 30 um circular area, 300 K surroundings, 0-85 V reverse bias,
800 nm incident light, 10 uW nominal power, 30% reflection and 1e6/m absorption.
Power controls span 1-50 uW. The nominal p-side thermal end is insulated; the
substrate end is fixed at 300 K. All internal arrays and JSON physics values use
SI except explicitly named `_um`, `_nm` and `_cm3` configuration inputs.

At 85 V and 10 uW, the base mesh gives about **16.93 uA, M=4.13 and 303.04 K**.
At 50 uW the same bias gives about **69.38 uA, M=3.38 and 312.67 K**. M compares
separately solved avalanche-on and avalanche-off photocurrents at the same bias
and incident power. Temperature feedback changes multiplication; no optical
linearity assumption substitutes for the power-control solves.

## Run

From the APD project root:

```powershell
.\run_reference.ps1 test
.\run_reference.ps1 bias-audit
.\run_reference.ps1 validate
.\run_reference.ps1 report
.\run_reference.ps1 animate
.\run_reference.ps1 solve --config reference/reference_config.json --output reference/results/custom
```

`animate` rebuilds the editable composition and interactive replay from the
accepted validation bundle. It refuses a failed validation status. The portable
equivalent is `python -m reference ...`; scientific dependencies are the same as
APD1DSolver. The PowerShell launcher can use `APD_PYTHON`, an intact local venv,
or the runtime recorded in `runtime.json`. It sets BLAS/OpenMP threads to one
inside the child process for this small sparse workload and restores its caller's
environment afterwards. The launcher avoids starting a venv with a missing base
Python runtime.

To render in a normally configured Node/Chrome/FFmpeg environment:

```powershell
cd reference/animation
npm run check
npm run render -- --output C:\ABSOLUTE\OUTPUT\Reference_APD.mp4 --fps 30 --quality high --workers 2
```

The project pins the Hyperframes CLI release used for authoring. `check` includes
a mobile/social craft advisory; this is intentionally a silent desktop scientific
instrument view, with 17+ px chart labels and a brief opening fade. Layout,
runtime and all 505 sampled text contrast checks pass. The anchor QA also checks
65 displayed steady-state anchors and records a maximum numerical interpolation
error below 2e-6 (volts, kelvin or log10 density units, as appropriate). The small
nonzero error is GSAP's sub-microsecond timeline rounding.

`reference/render.ps1` is an alternative launcher that passes explicit encoder
and browser paths and resolves the output to an absolute path. Install FFmpeg
and FFprobe or set their supported `HYPERFRAMES_FFMPEG_PATH` and
`HYPERFRAMES_FFPROBE_PATH` environment overrides before re-rendering.

The uncompressed `animation/assets/steady-data.js` contains 44 bias states and 30
power states. The video visits 44 bias anchors and 21 power anchors (10-50 uW);
the lower-power states remain available in the reproducible data bundle. The
interactive replay is a playback controller, not an on-demand PDE solver.

The current [Chinese I–V and band animation](output/video/Reference_APD_IV_Bands_ZH.mp4)
enlarges the device SVG from 1304×198 to 1792×272 px (about 37%). The full-width
five-layer device sits above the four field plots and growing I–V chart. The
former numerical/text readout panel is removed. Large white holes move left to
the p-side anode; large red conduction electrons move right to the n-side cathode.
Markers start at source-weighted
optical/avalanche generation locations. The anode stays at 0 V; the cathode sweeps
from 0 to +85 V. Counts and speeds are compressed steady-current mappings, with
no transit-time scale. The pulsing glow represents solved avalanche generation,
with its centroid and strength taken from the accepted states. All captions,
diagram labels and replay controls remain Simplified Chinese.

Small red dots depict valence-band occupancy; the mobile conduction-electron
cores have three times their radius. Valence markers have bounded sub-pixel
motion and do not form a second free-electron drift stream. The n plot is labeled
conduction-electron density. No separate quantitative valence-population field
has been added to the four-equation solver. See [OpenStax on band excitation and
holes](https://openstax.org/books/university-physics-volume-3/pages/9-6-semiconductors-and-doping)
for the distinction represented by this schematic.

The growing teal I–V trace uses the accepted 10 µW bias sweep. Its axes are fixed:
0–85 V and 1–100 µA, with a logarithmic current axis labeled explicitly. During
the later optical-power sweep, that trace remains fixed; an amber dashed track
at 85 V shows the separate operating-point trajectory. It is not presented as
part of the constant-power I–V curve. All 65 voltage/current operating anchors
match within 2.8e-7 in their respective displayed units.

The [bias audit](output/qa/Bias_Polarity_Audit.md) checks all 205 delivered Reference
solutions: maximum recovered applied-voltage error is 1.42e-14 V. The nominal
electrostatic potential difference is 86.194882546 V: 85 V applied plus the
1.194882546 V built-in contact offset. The applied-voltage configuration already
had the correct reverse-bias polarity. The model now names the anode/cathode
voltages explicitly, and a regression test protects the convention.

Carrier/figure QA checks contact directions, terminal labels, valence/conduction
sizes and drift distinction, growing I–V data/conditions, enlarged geometry,
removal of the old side panel, source-driven glow, current-dependent traffic,
deterministic seeking, Chinese labels and clearance, plus all 65 steady anchors.
Earlier videos remain available for provenance. In particular,
`Reference_APD_Convergence_ZH.mp4` is the superseded conceptual convergence version
and does not depict reverse-bias collection.

## Physics and numerical method

```text
(epsilon phi')' + q(p-n+ND-NA) = 0; E = -phi'
Jn = q mu_n n E + q Dn n'; Jp = q mu_p p E - q Dp p'
Jn' = q(R_SRH - G_opt - G_ava); Jp' = -q(R_SRH - G_opt - G_ava)
G_ava = [alpha_n(T,|E|)|Jn| + alpha_p(T,|E|)|Jp|]/q
jQ = -kappa(T) T'
jQ' = (Jn+Jp)E + [Eg(T)+3kBT](R_SRH-G_ava) + [h nu-Eg(T)]G_opt
```

Eg is an energy in joules. SRH retains its signed thermal generation. Optical
generation is integrated analytically over each control volume, including half
cells at contacts. Avalanche is evaluated at faces and projected conservatively
to adjacent nodal control volumes. Its pair-energy cost has a negative sign;
optical excess thermalization is counted separately.

The parent solver uses conservative nodal finite volumes, SG transport and a
monolithic sparse Newton solve in positive log/quasi-Fermi variables. Reference
adds a local high-field transport hook and an explicit net pair-rate hook; the
original non-avalanche behavior and its tests are preserved. All four fields,
material coefficients, optical heat and impact ionization update on every
residual/Jacobian evaluation. Failed continuation trials are logged; only
converged fields are accepted or animated.

The low-field mobility scales are 0.50 and 0.015 m^2/(V s), with T^-1 and T^-2.2
powers. A smooth saturation law mu_eff=mu/sqrt[1+(mu E/vsat)^2] bounds drift
speeds at 6.8e4 / 7.0e4 m/s. This approximation omits InP transferred-electron
negative differential mobility and doping-specific mobility calibration.
Permittivity is 12.5; kappa=68(300/T) W/(m K). The conductivity temperature power,
20 ns SRH lifetimes and simplified contacts remain modeling assumptions.

Local ionization uses Quay Table 3.29's 298/373/398/448 K measurements, converted
from cm^-1 and V/cm to SI. At 298 K the electron (A,B) pair is
(9.2e8 /m, 3.44e8 V/m), and the hole pair is (4.3e8 /m, 2.72e8 V/m).
Log A and linear B interpolate between temperatures. The alternative frozen law
uses the 298 K pair throughout. Temperatures outside 298-448 K are rejected;
no parameter extrapolation is presented as measured behavior.

The wavelength must be above the InP bandgap for illuminated runs. In particular,
this all-InP example is not a 1550 nm InGaAs/InP detector. An actual telecom APD
needs its absorber material and heterointerface equations.

## Validation options and limits

**37/37 verification gates and 24 reference/parent/legacy regression tests pass.**

| Validation route | Purpose |
| --- | --- |
| Exact ionization values and zero field | Verify table conversion, signs and limiting behavior |
| Analytic uniform-field avalanche vs independent BVP | Verify feedback and the equal-coefficient limit |
| Independent depletion approximation | Cross-check peak field with separate continuous charge/voltage integrals |
| 417, 833, 1665-node meshes | Check terminal current, field and peak-temperature convergence |
| Avalanche on/off | Isolate multiplied photocurrent at matching bias and power |
| Full electrothermal vs isothermal | Demonstrate actual feedback from solved temperature |
| Substrate sink, both fixed, Robin package | Quantify thermal-boundary sensitivity |
| 300/320 K ambient, frozen ionization, +/-10% coefficients | Expose model and operating sensitivity |
| 1-50 uW power sweep with independent controls | Verify power-dependent current and heating |
| Charge/current/species/photon/lattice ledgers | Audit conservation under the declared closure |

The independent depletion comparison is approximate: it neglects mobile carriers.
The analytic avalanche check tests a drift-only limiting model, not an exact
solution of the whole layered device. Numerical verification and model-option
comparisons do not constitute experimental validation.

The 10 pA absolute current screen marks the unresolved dark-current floor. Relative
current spreads near zero are not accepted as a leakage-accuracy metric. The
model omits tunneling, surface currents, radiative/Auger processes, stochastic
counting, nonlocal dead-space effects, trap occupancy, degeneracy and quenching.

The heat source is the project's **reduced steady/local closure**. Balancing the
lattice equation does not establish a complete device first law: carrier/contact
energy transport and a full optical/radiative ledger are not resolved. A steady
Newton root does not establish dynamic or electrothermal stability. None of the
video's seconds are physical response times.

## Sources

The source registry distinguishes adopted data from chosen device assumptions.
Consulted 18 December 2026:

1. [Ioffe: InP basic parameters](https://www.ioffe.ru/SVA/NSM/Semicond/InP/basic.html).
2. [Ioffe: InP electrical properties](https://www.ioffe.ru/SVA/NSM/Semicond/InP/electric.html).
3. [Ioffe: InP band structure](https://www.ioffe.ru/SVA/NSM/Semicond/InP/bandstr.html).
4. [Ioffe: InP thermal properties](https://www.ioffe.ru/SVA/NSM/Semicond/InP/thermal.html).
5. [Quay: local impact ionization, Table 3.29](https://www.iue.tuwien.ac.at/phd/quay/node45.html).
6. [Petticrew et al.: temperature-dependent InP avalanche](https://eprints.whiterose.ac.uk/id/eprint/152395/16/08873622.pdf).
7. [Verghese et al.: arrays of InP-based APDs](https://sites.williams.edu/materials/files/2019/10/KEJ05_arrays_InP_APDs.pdf).
8. [COMSOL: simplified nonisothermal models](https://doc.comsol.com/6.3/doc/com.comsol.help.semicond/semicond_ug_modeling.5.18.html).
