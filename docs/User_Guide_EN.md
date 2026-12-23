# PDetector

## Language and current version

Select **Language → English / 中文** in the sidebar. Titles, captions,
parameter tables, chart axes and legends, statuses and accessible names update
together. The browser remembers the choice, and changing language preserves edits
and plot settings. The implementation PDF link follows the selected language.
JSON/CSV keys, units, filenames and user-entered names keep their original values.
The language switch sits directly below the PDetector name, above navigation.
Open the versioned localhost URL printed by the launcher after an update; an
older open tab may still show its previous page until refreshed. Frontend files
are served without caching, and the app disables automatic browser translation.
Run `python -m pdetector test` for the complete 112-test regression suite.
See [Round 1](../pdetector/results/ROUND1.md) for updated scientific limitations.


Local browser framework for model-based photodetector design and optimization.
It has four workspaces: **Simulator**, **PINN surrogate**, **Calibrator**, and
**Inverse designer**. All devices have five fixed layer roles in a 1D all-InP
stack. APD1DSolver and the Reference avalanche/optical/thermal model supply the
native numerical physics; their source files are preserved.

From the APD folder, launch:

```powershell
.\run_PDetector.ps1
```

The app opens at http://127.0.0.1:8766. It binds only to localhost. Cases, jobs,
datasets, models and campaign references persist in `pdetector/workspace/`.
Close the terminal with Ctrl+C to stop the app. A restarted app marks unfinished
jobs as interrupted; a campaign resumes from its saved experiment checkpoint.
The server runs one background computation at a time.

Each default launch checks the official GitHub `main` branch and installs newer
code before starting, including for ZIP installations. Stop the app with Ctrl+C
before restarting; refresh the browser with Ctrl+F5 after updates. Saved workspace
data and the virtual environment are retained. Offline launches use the installed
version; local source changes cause the update to be skipped. ZIP updates save
replaced files in `.pdetector-update/backups/`. Git clones must be on a clean
`main` branch with no local commits. Use `.\run_PDetector.ps1 --offline` to skip
the check, or `.\run_PDetector.ps1 update` to update without launching. Numerical
CLI commands such as `test`, `train` and `ablate` do not automatically update.
Older launchers require a one-time upgrade to enable this feature.

The downloaded ZIP does not include `.venv`. Install Python 3.12 or newer, then
run the launcher; it creates the environment and installs CPU PyTorch and the
other dependencies automatically. First installation needs internet access and
may take a few minutes. To install or repair without starting the server, use
`.\run_PDetector.ps1 setup`. Manual setup is also available:

```powershell
python3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r pdetector/requirements.txt
```

## Browser workflows

1. **Simulator:** edit the five layer thicknesses/dopings and operating conditions;
   import/export or save a JSON case. Run the simulator for signed I-V data and
   bias-selectable potential, carrier, temperature and electric-field profiles.
   Inspect convergence and download JSON, CSV, SVG/PNG and self-contained HTML.
   Predict with the active PINN or verify it against a fresh simulator run.
2. **PINN surrogate:** select 1-4 continuous features and bounds, generate whole-device
   training/held-out splits, choose training settings, and train. The delivered
   model uses 25 training devices and 8 held-out devices. Inspect validation curves,
   error and training-loss plots; export/import the numeric `model.zip` bundle.
   Only a model satisfying both acceptance thresholds can drive predictions,
   calibration or inverse design. An unsupported prediction request falls back
   to physics with a recorded reason.
3. **Calibrator:** load the delivered synthetic example or import measured I-V JSON
   or CSV (`voltage_V,current_A,sigma_A`). A measurement specification must include
   its known configuration, ambient temperature and wavelength. Select unknown
   trained options, their bounds and initial values. Unchecked options remain
   fixed to their displayed known values. Run the PINN fit; review residuals,
   local sensitivity/uncertainty and a final independent simulator recheck.
4. **Inverse designer:** load the delivered target, a target JSON, or the last
   simulator result. Specify design bounds inside the trained domain and create
   a campaign. Run 1-10 iterations, optionally propose an explicit option set,
   or ingest a previous simulator result including full profiles. Every new
   experiment is an independent simulator solve. New evidence is assimilated
   into a trial model; only a trial passing held-out validation becomes active.
   The delivered three-experiment campaign can be opened immediately.

History reopens prior completed results. The header links the detailed PDF report.

## Delivered evidence

- `results/dataset/`: all 25 training and 8 held-out physics curves, full fields,
  manifest and source fingerprint. Eight biases: 0,20,40,60,70,75,80,85 V.
- `results/pinn/model.zip`: three-member neural ensemble, 48-unit two-tanh-layer
  networks, current head and 16-mode POD field decoder. Quadratic trend plus
  learned neural correction; trained with native finite-volume residual,
  boundary and terminal-current consistency losses using a custom autograd
  derivative through the original sparse residual Jacobian.
- Held-out worst curve RMS **1.6332%**, maximum point relative error **4.6161%**;
  accepted limits are **2% RMS and 5% maximum** per curve. The numerical current
  denominator floor is 1e-10 A; all delivered held-out currents exceed it.
- Validated feature domain: `n_layer_um=[1.1,1.3]`,
  `ionization_scale=[0.9,1.1]`. All other inputs match the delivered configuration.
- `results/validation/calibration/`: hidden ionization scale 1.045 recovered as
  1.03429 with n-layer thickness known at 1.23 um. The fit is emulator-limited;
  the physics recheck differs from the measured synthetic curve by 1.044% RMS.
- `results/validation/campaign/`: three independent experiments; best verified
  target match 0.1010% RMS, retained candidate count 220 -> 211 -> 209.
  One update accepted, two trial updates rejected for exceeding 5% maximum error.
- `results/validation/acceptance.json`, `results/ACCEPTANCE.md`, `results/tests.log`:
  machine-readable audit and regression evidence. 48 tests pass (33 existing,
  15 new). Fresh timing evidence is in `results/validation/benchmark.json`.

The PINN is a **discrete physics-informed reduced-order field decoder**. It does
not use continuous-coordinate PDE automatic differentiation. Approximate neural
fields are not Newton-converged simulator fields. Physics fine tuning is active
and gradient-tested, but an ablation benefit has not been demonstrated.

## Commands

```powershell
.\run_PDetector.ps1 solve --config pdetector/examples/five_layer.json --output pdetector/results/custom
.\run_PDetector.ps1 dataset --config pdetector/examples/five_layer.json --domain pdetector/examples/domain.json
.\run_PDetector.ps1 train
.\run_PDetector.ps1 verify-case
.\run_PDetector.ps1 calibrate --measurement pdetector/results/validation/measurement.json
.\run_PDetector.ps1 inverse-create --spec pdetector/examples/target.json
.\run_PDetector.ps1 inverse-step --steps 3
.\run_PDetector.ps1 inverse-ingest --campaign pdetector/results/campaign/campaign.json --experiment pdetector/results/validation/hidden_device/result.json
.\run_PDetector.ps1 test
.\run_PDetector.ps1 validate
.\run_PDetector.ps1 report
```

The import command is an alternative to generating a new experiment; use a curve
not already recorded in that campaign. `validate` audits delivered artifacts and
caches a fresh eight-device benchmark. Delete only the benchmark artifact if a
new timing run is desired. It also exercises existing-experiment ingestion.
`report` regenerates `output/pdf/PDetector_Framework_Implementation_Report.pdf`.

Run the complete regression suite:

```powershell
.\.venv\Scripts\python.exe -m unittest fvm_carriers_1d.test_solver apd1dsolver.test_solver reference.test_reference simulator.test_workflows pdetector.test_framework -v
```

## Contracts and limits

Simulation allows a wider validated input schema than the delivered PINN.
Changing a fixed input, mesh, material, voltage grid or physics fingerprint
requires a new dataset/model; extrapolation never silently uses the PINN.
Simulator currents are signed amperes, voltages are reverse-bias magnitudes;
the anode is 0 V and cathode is positive. UI thickness/doping units are um/cm^-3,
whereas exported carrier profiles use m^-3. Input schema lives in `config.py`.

The calibrated sigma combines supplied measurement sigma and held-out emulator
RMS. Local rank and uncertainty do not establish global parameter uniqueness.
Search envelopes combine model error, ensemble spread and distance heuristics;
they can widen and cannot prove infeasibility or global optimality. The same
eight holdouts gate feedback-model selection, so post-selection performance
needs a further independent test set. Only two options are varied in the
delivered model, although generation supports up to four trained features.

There is no heterojunction, tunneling, Geiger/transient, circuit, 2D/3D or measured
device validation. The inherited historical 1D-versus-2D central-profile mismatch
remains documented in the older subtasks. This app is a local scientific prototype,
not an authenticated multi-user deployment. Model files contain numeric arrays
and JSON only; there is no pickle or executable code loading.

## Implementation map

`config.py` schema; `physics.py` native solver adapter; `dataset.py` splitting;
`constraints.py` differentiable native physics; `pinn.py` training/model bundles;
`calibrator.py` inference; `inverse.py` closed-loop search; `store.py` durable
catalog; `server.py` local API/jobs; `web.html` browser interface; `exports.py`
reports; `validation.py` evidence audit; `report.py` detailed PDF builder;
`test_framework.py` regression tests.


[English implementation report](https://zhenwenwan.github.io/Pages/Projects/PDetector/assets/PDetector_Implementation_Report.pdf) · [中文详细实现报告](https://zhenwenwan.github.io/Pages/Projects/PDetector/assets/PDetector_Implementation_Report_CN.pdf)

## One-layer wafer workflow

Select **Material workspace → One-layer wafer** in the sidebar. The same four tools now use a uniform InP slab with two ohmic contacts. Set thickness, uniform doping and n/p type in Simulator; mobility and lifetime scales are under operating conditions. The delivered model fixes thickness at 10 µm, n type, 300 K and 650 nm, and varies doping 0.9–1.1 × 10¹⁴ cm⁻³ and mobility scale 0.9–1.1 at six biases from 0 to 0.5 V.

In Surrogate, inspect the delivered **Uniform-wafer PINN** and **25/6/6 split**, or generate and train a new compatible model. In Calibrator, **Load delivered example** fits doping with mobility known and includes a fresh physics recheck. In Inverse Designer, **Load delivered target**, select the delivered wafer campaign and **Open campaign** to inspect its two simulator experiments. Material targets require a process engineer's mapping before fabrication. Cases and evidence persist separately by workspace; unsaved form edits survive switching within the session.

The [detailed task and validation record](One_Layer_Workspace.md) includes reproduction, numerical results, limitations and the [narrated demonstration](https://splain.it/x/x42789c). The existing PDF reports describe the earlier five-layer delivery; this task record is the current one-layer supplement. No measured fabrication-yield improvement is claimed.
