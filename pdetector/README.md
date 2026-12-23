# PDetector

Round 1 engineering results and exact reproduction commands are in
[results/ROUND1.md](results/ROUND1.md). The 25/8 model and campaign below are archived
legacy evidence. New experiments use the independent 25/10/14 whole-device dataset
and a one-time SHA-recorded final evaluation.
All 24 new ablation trials failed the unchanged validation gate; none is promoted.
Physics regularization showed no consistent practical advantage over pure-data controls.

Local browser framework for model-based photodetector design and optimization.
Each material workspace has four tools: **Simulator**, **PINN surrogate**, **Calibrator**, and
**Inverse designer**. Use the sidebar to select a five-layer 1D all-InP stack or an ideal one-layer uniform InP wafer. The new wafer workflow and measured scope are documented in [the task and delivery record](../docs/One_Layer_Workspace.md). The following original examples describe the five-layer workspace unless specified. APD1DSolver and the Reference avalanche/optical/thermal model supply the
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

The Windows launcher checks GitHub `main` before each default launch and updates
ZIP installations or clean Git checkouts automatically. Saved workspace data and
`.venv` are retained; ZIP replacements have backups in `.pdetector-update/backups/`.
Local edits block updates, and offline launches use the installed version. Stop
the server with Ctrl+C before restarting. Use `--offline` to skip the update
check or `update` to update without starting the app. Numerical CLI commands do
not automatically update. See [updating](../docs/Updating.md).

The ZIP contains no `.venv`. With Python 3.12+ installed, `.\run_PDetector.ps1`
automatically creates the local environment and installs dependencies on first
launch. Use `.\run_PDetector.ps1 setup` for installation or repair only. CPU
PyTorch is included in the requirements; the first install may take a few minutes.
Manual setup is also supported:

```powershell
python3.12 -m venv .venv
# If Python 3.12+ is installed as python instead of python3.12:
# python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r pdetector/requirements.txt
```

## Browser workflows

1. **Simulator:** edit the five layer thicknesses/dopings and operating conditions;
   import/export or save a JSON case. Run the simulator for signed I-V data and
   bias-selectable potential, carrier, temperature and electric-field profiles.
   Inspect convergence and download JSON, CSV, SVG/PNG and self-contained HTML.
   Predict with the active PINN or verify it against a fresh simulator run.
2. **PINN surrogate:** select 1-4 continuous features and bounds, generate whole-device
   train/validation/test splits, choose training settings (zero physics steps is pure data), and train. The archived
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
and gradient-tested. Round 1 compares it with both equal-step and wall-budget
pure-data controls; see results/ablation/COMPARISON.md for the measured verdict.
No general accuracy, field-consistency or low-data benefit is claimed.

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
caches an eight-device benchmark. Use `validate --fresh` to rerun live physics,
all regression tests and experiment ingestion without trusting the committed test log. It also exercises existing-experiment ingestion.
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

Calibration reports measurement-only chi2_raw separately from chi2_effective, which
uses supplied sigma, per-bias validation error and ensemble spread. Robust loss,
shared-condition parameters and independent geometry priors are supported. Local
rank and uncertainty do not establish global parameter uniqueness.
Search envelopes combine model error, ensemble spread and distance heuristics;
they can widen and cannot prove infeasibility or global optimality. The archived
eight holdouts gate its feedback-model selection; new dataset_v2 uses validation
for selection and freezes test labels until explicit final evaluation. Only two options are varied in the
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


## Round 1 workflows

```powershell
.\run_PDetector.ps1 dataset --output pdetector/results/new_dataset --val-count 10 --test-count 14
.\run_PDetector.ps1 train --dataset pdetector/results/new_dataset --physics-steps 0 --physics-weight 0 --output pdetector/results/new_A0
.\run_PDetector.ps1 ablate --dataset pdetector/results/new_dataset --output pdetector/results/new_ablation
.\run_PDetector.ps1 ablate --dataset pdetector/results/new_dataset --output pdetector/results/new_ablation --wall-baseline
# Freeze all arms and complete validation-only selection before opening test labels:
.\run_PDetector.ps1 ablate --dataset pdetector/results/new_dataset --output pdetector/results/new_ablation --final
# Alternative: a single final batch of pre-frozen models (one access per dataset):
.\run_PDetector.ps1 evaluate --dataset pdetector/results/new_dataset --models pdetector/results/new_A0/model.zip --split test --output pdetector/results/new_final
.\run_PDetector.ps1 calibration-stress --output pdetector/results/new_stress
.\run_PDetector.ps1 calibrate --csv lab.csv --metadata lab.json --loss soft_l1 --profile
.\run_PDetector.ps1 verify-case --heldout-sample 0 --dataset pdetector/results/dataset_v2
.\run_PDetector.ps1 test-all
.\run_PDetector.ps1 validate --fresh
```

Choose one final-evaluation route per dataset. A second test evaluation is rejected;
reuse the recorded report. Complete v2 datasets cannot be overwritten by generation.
Verification labels its case in-sample or out-of-sample; --heldout-sample selects
validation, never frozen test. Training exits with code 2 when a trial fails the
unchanged 2% RMS / 5% point gate, including a successfully trained pure-data model.

[Lab template and checklist](examples/LAB_READINESS.md) describe CSV and JSON metadata,
strict numerical parsing, known operating conditions and independent priors.
For joint calibration, supply a JSON object with measurements (each with config,
conditions, voltage/current/sigma arrays and an optional compatible model_path),
a shared unknowns list, and optional priors. Different temperatures or illumination
require condition-compatible models; the archived 300 K model does not extrapolate.
The stress benchmark demonstrates the prior-constrained route, not a claim that
two temperatures alone resolve the ambiguity.


## Interface language / 界面语言

Use **Language** in the sidebar to select **English** or **中文**. The choice is
saved in this browser. Navigation, titles, captions, form labels, parameter names,
table headers, chart axes/legends, workflow statuses and accessible names switch
together, including results already on screen. Changing language keeps edited
inputs, selected model/dataset and current plot options. The implementation PDF
link selects the matching English or Chinese report.

在侧栏的“语言”中选择 English 或中文。浏览器会保存此选择。
导航、标题、说明、表格、图表与无障碍标签随所选语言统一切换，切换时保留
已编辑输入与图表选项。实现说明链接会打开相应语言的 PDF。

Physical units, user-entered names, filenames and JSON/CSV schema keys retain their
original meaning and values. Original technical diagnostics are identified as
such when no reviewed translation exists. Translations are local, with no external
translation service or added browser dependency. Node is optional for the runtime
translation unit test; all normal app workflows run with Python and a browser.


When upgrading an existing test copy, stop its running server before restarting
from the updated checkout, then refresh the page. A server launched from an older
copy keeps serving that copy. The sidebar must show both **English** and **中文**
buttons; exactly one is active and the interface follows that selection.
