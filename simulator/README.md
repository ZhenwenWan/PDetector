# APD simulator, surrogate and I-V calibrator

Run from the APD project root:

```powershell
.\run_simulator.ps1
```

The launcher opens the local interface at `http://127.0.0.1:8765`. Keep its
terminal running; Ctrl+C stops it. No cloud service, account or additional web
framework is needed. It uses the existing `.venv` and scientific dependencies
in `apd1dsolver/requirements.txt`. Portable equivalent:

```powershell
.\.venv\Scripts\python.exe -m simulator serve
```

[Acceptance evidence](results/ACCEPTANCE.md) records the completed baseline,
held-out surrogate comparison, synthetic recovery, ambiguity test and high-bias
fallback checks, with the remaining numerical limitations retained explicitly.

Open **Simulator**, change optical power from `0.00001` to `0.000012` W, then
click **Run physics**. The report plots I-V and the last accepted bias's electric
field, electron/hole densities, potential and lattice temperature. Download
`iv.csv`, `result.json`, depth/field CSVs, the input JSON and `report.html`.
All accepted biases have individual depth profiles in JSON/CSV. Reports are
self-contained HTML with vector plots. The browser workflow was exercised with
this exact input change and a successful CSV download.

## Configure a stack

[three_layer.json](examples/three_layer.json) is the runnable default. Array
order is physical order, from the p anode at 0 V to the n cathode at positive
reverse bias. The UI supports adding, removing and moving layers. Negative
signed doping denotes acceptors; positive denotes donors. Each layer has an
explicit material. **InP is the only supported material**: other materials and
heterojunctions are rejected because band offsets are not implemented.

| Input | Default | Supported range / meaning |
| --- | --- | --- |
| `layers` | anode / multiplication / substrate | 3-8 ordered all-InP layers; p first, n last |
| layer `thickness_um` | 0.8 / 1.28 / 10 um | 0.05-150 um each; at least 4 smoothing lengths |
| layer `doping_cm3` | -1e16 / 1e15 / 1e17 cm^-3 | -1e18 to 1e18 cm^-3; zero allows intrinsic layers |
| `voltages_V` | 0,10,20,40,60,70,75,80,85 V | 1-301 strictly increasing points in 0-100 V |
| `ambient_K` | 300 K | 298-448 K (ionization table interval) |
| `optical_power_W` | 1e-5 W | 0-5e-5 W |
| `wavelength_nm` | 800 nm | 400-850 nm, above the InP bandgap when illuminated |
| `diameter_um` | 30 um | 5-100 um; circular area |
| `reflectance` | 0.30 | 0-0.95 fraction |
| `absorption_m_inv` | 1e6 m^-1 | 1e4-1e7 m^-1 |
| `ionization_scale` | 1 | 0-2; multiplies both local coefficients |
| `avalanche` | true | boolean local avalanche control |
| `isothermal` | false | boolean; otherwise insulated anode, fixed-temperature cathode |
| `nodes_per_layer` | 64 | integer 24-256; tanh clustering at both layer ends |
| `smoothing_um` | 0.015 um | 0.001-0.1 um; tanh doping transitions |

These are accepted input ranges, **not an experimentally validated domain**.
The broader stack space has not been exhaustively checked for mesh independence
or steady convergence. Internal transport, field and heat quantities use SI.
Current is signed in the positive depth direction; reverse photocurrent is
negative. I-V plots display its magnitude, while exports preserve the sign.

The adapter inherits the existing reference's transport, local ionization,
conservative source terms, four-field Newton solve and diagnostics. It adds
ordered mesh/doping and contact/optical setup without editing the original
solver files. Its dimensionless maximum residual tolerance is `1e-10`, with
adaptive bias continuation from zero. The initial `1e-11` adapter trial stalled
at the discretization's numerical residual floor in a few training points;
those aborted data were regenerated using the frozen final tolerance.
Original baseline solvers retain their original tolerances.

The final mesh map clusters nodes at layer interfaces. A nested 32/64/128/256
node-per-layer study at 0, 40 and 85 V is preserved in
[refinement.json](results/mesh/refinement.json). The default 64-node terminal
current differs from the 256-node reference by at most 0.166%; peak field by
0.014%; peak temperature by 0.000304 K. Carrier-density log RMS is 0.02416
decades, which **misses** the additional 0.02-decade profile criterion. Use 128
nodes/layer when that profile accuracy is needed (0.00510 decades here). That
mesh change uses physics rather than the fixed-mesh surrogate. The study is
limited to the default device; it is not full-domain mesh validation.

```powershell
.\run_simulator.ps1 mesh-check
```

`mesh-check` returns 2 for the retained default carrier-profile criterion
failure, while its terminal-current, field, heat and conservation checks pass.

Failed requested points have `status: nonconverged`, `current_A: null`, a reason,
and no profile. CSV current is empty. The curve has a gap and a red failure
marker at the plot baseline. Such markers carry no valid current. Continuation
attempts are logged; failed points are never interpolated into accepted data.

CLI examples:

```powershell
.\run_simulator.ps1 solve --config simulator/examples/three_layer.json --output simulator/results/my_device
.\run_simulator.ps1 config --output simulator/results/edit_me.json
```

Edit `edit_me.json` and pass it to `solve --config`. CLI exit code 2 means invalid
inputs, an unsuccessful workflow, or an explicitly nonconverged curve.

## Reproduce the baseline

The initial reproduction is preserved in
[reproduction.json](results/baseline/reproduction.json), with every numerical
case, reference and pass criterion in [gates.json](results/baseline/gates.json)
and the three exact per-suite validation JSON files.

| Existing suite | Independently rerun result |
| --- | --- |
| Combined historical regression tests | 24/24 passed |
| APD1DSolver manufactured/analytic/mesh/electrothermal gates | 31/31 passed |
| Reference avalanche/depletion/conservation/mesh/operating-control gates | 37/37 passed |
| Legacy 1D numerical tests and self-refinement | Passed |
| Legacy 1D versus archived 2D central profile | Failed, as originally reported |

The legacy electron log-density RMS mismatch is about 3.498 decades (limit 0.1).
A passing numerical solver does not establish agreement with that 2D problem.
This command repeats the complete baseline into a separate directory and
records the expected legacy failure (underlying legacy exit code 2):

```powershell
.\run_simulator.ps1 baseline --output simulator/results/baseline_rerun
.\run_simulator.ps1 test
.\run_simulator.ps1 verify
```

Untested: measured-device accuracy, heterojunctions, nonlocal avalanche,
tunneling, Geiger/transient response, the entire accepted configuration space,
sub-floor dark current, and global inverse-problem uniqueness. Numerical
reproduction does not independently validate experimental physics. The
existing animation/media deliverables were not re-rendered for this task.

## Train and use the surrogate

```powershell
.\run_simulator.ps1 train
.\run_simulator.ps1 solve --surrogate simulator/results/surrogate/model.json --output simulator/results/prediction
```

Default training uses 36 device configurations (6 x 6) and 12 reproducible
Latin-hypercube held-out configurations. Every voltage of a device remains in
one split. There is no voltage-point leakage between train/test sets and no
hyperparameter search on the held-out curves. The algorithm is cubic radial
basis kernel regression of signed `asinh(I / 1e-10 A)` curves. The artifact is
numeric JSON, with source fingerprint and complete fixed inputs.

| Varying feature | Training / tested range |
| --- | --- |
| multiplication-layer thickness, `layers.1.thickness_um` | 1.18-1.38 um |
| `ionization_scale` | 0.9-1.1 |
| Bias grid | 0,10,20,40,60,70,75,80,85 V |

Every other default input, including materials, doping, mesh, power, temperature
and layer order, is fixed. This is intentionally a small certified surrogate
domain. Physics remains the default. A `--domain` JSON can select one to three
supported continuous parameter paths for a separately generated model.

The user agreed to **2% RMS relative curve error and 5% maximum point error**
before substitution. Every held-out curve must pass both limits, all requested
training/held-out configurations must converge, and physics source files must
remain unchanged. Relative error divides by `max(abs(I_reference), 1e-10 A)`;
this floor prevents unresolved dark-current digits from dominating the score.
See [validation.json](results/surrogate/validation.json) and
[comparison plots](results/surrogate/report.html) for actual measured metrics.

The delivered 36/12 configuration split achieved **0.1412% worst-curve RMS** and
**0.4170% maximum point error**. The identical 12-device, nine-bias workload took
143.158 s with physics and 0.2164 s with guarded predictions: **661.6x** measured
speedup. These are local development wall-clock timings, not an isolated
hardware benchmark.

End-to-end speedup uses the same held-out configurations and requested voltage
points. Prediction timing includes JSON loading, domain/fingerprint checks,
model reconstruction and curve creation. Physics timing includes validation,
continuation and complete field solves. Both exclude CSV/HTML export; surrogate
depth profiles are not available. Failed certification reports experimental
kernel latency separately and does not claim substitution speedup.

The public prediction path falls back to physics for missing/invalid/stale
models, out-of-range features, any changed fixed input, or untested voltages.
It accepts tested grid subsets but does not silently interpolate a steep I-V
branch at untested voltages. Numerical nonconvergence during training is
recorded and prevents certification rather than silently shrinking the domain.

The delivered high-bias challenge includes 90, 95 and 100 V, with independent
avalanche-off controls. At 100 V the default synthetic device has a steep,
self-heated avalanche rise. These near-breakdown-region cases remain on the
physics path: the delivered surrogate is not certified above 85 V. No measured
breakdown threshold, stable Geiger branch or nonlocal avalanche is claimed.

## Calibrate a measured curve

Use the browser's **I-V calibration** tab, or:

```powershell
.\run_simulator.ps1 synthetic --output simulator/results/synthetic
.\run_simulator.ps1 calibrate --measurement simulator/results/synthetic/synthetic_measurement.json --output simulator/results/my_fit
```

The measurement JSON contains:

```json
{
  "config": {"layers": ["supply complete layer objects; see the example"]},
  "conditions": {"ambient_K": 300, "wavelength_nm": 800},
  "voltages_V": [0,20,40,65,75,85],
  "current_A": ["signed measured currents in A"],
  "sigma_A": ["positive absolute 1-sigma uncertainties in A"],
  "unknowns": [
    {"name":"optical_power_W", "bounds":[0.000006,0.000018], "initial":0.00001},
    {"name":"ionization_scale", "bounds":[0.8,1.2], "initial":0.95}
  ]
}
```

This sketch shows the fields; use the complete runnable
[synthetic measurement](results/calibration/synthetic_measurement.json).
Alternatively import a CSV with `voltage_V,current_A,sigma_A` columns through
the browser, or pass `--csv measured.csv` alongside the specification JSON.
CSV arrays replace the three arrays in the specification.

Measurement ambient temperature and wavelength are mandatory. `conditions`
may also lock known optical power, diameter and reflectance. A condition cannot
also be selected as an unknown. All unselected values in `config` stay fixed.
Select **exactly two or three** supported continuous parameter paths, each with
physical bounds within the input limits. Supported paths are the continuous
operating inputs above or `layers.<zero-based-index>.thickness_um/doping_cm3`.
Bounds that produce invalid contact polarity/geometry or nonconvergence abort
that start; they never become accepted residual values.

The objective is `sum(((I_fit - I_measured) / sigma_A)^2)`. It uses physics,
dimensionless bound scaling, multiple reproducible starts, and a final fresh
physics recheck. Results include parameter values/bounds/local 1-sigma errors,
weighted/unweighted residuals, chi-square, overlays, singular values, rank,
alternative candidates, convergence failures and timing. Rank uses a `1e-4`
relative singular-value threshold. Poor fits, bound-limited fits and weak or
non-unique fits are flagged separately; local rank is not a global uniqueness
proof. Input uncertainties must include the measurement errors you want to fit.

The noise-free synthetic recovery test hides optical power `1.24e-5 W` and
ionization scale `1.06`, assigning 0.5% absolute measurement uncertainties. Its
truth is separate from the fitting specification, and both are recovered using
only the measured curve and fixed configuration. See
[recovery report](results/calibration/report.html).

[ambiguous_measurement.json](examples/ambiguous_measurement.json) instead frees
optical power and reflectance. They enter the solver only as `P*(1-R)`, so I-V
cannot distinguish them. The calibrator flags non-uniqueness and recommends an
independent incident-power or reflectance measurement, rather than presenting
one arbitrary candidate as a unique answer. A second uncalibrated optical
power curve alone does not remove this exact degeneracy.

The calibrator fits an existing device. Inverse design from a desired curve is
outside this development task.
