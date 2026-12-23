# PDetector one-layer wafer workspace: task and delivery record

Task ID: PD-WAFER-001 · Delivery date: 23 December 2026

## Objective and acceptance boundary

Add a material workspace alongside the existing five-layer photodetector. A sidebar selector must switch the same four tools—Simulator, Surrogate, Calibrator and Inverse Designer—between the two physical structures. The new workspace should help engineers screen material targets, interpret wafer measurements and plan the next fabrication experiment using traceable numerical evidence.

The delivered material is an **ideal, homogeneous InP slab with uniform n-type or p-type doping and two ohmic contacts**. Homogeneous describes the material coefficients and prescribed doping; solved potential, carrier density and temperature can vary with depth. There is one semiconductor region, no artificial p/n contact layers, no graded transition and no internal junction. The modeled device is a photoconductor. This first release does not provide a generic material database or a fabrication process simulator.

## Requirements and implementation

| ID | Requirement | Delivered behavior and inspection point |
| --- | --- | --- |
| W1 | Parallel workspaces | Sidebar **Material workspace** offers **Five-layer photodetector** and **One-layer wafer**, in English and Chinese. The browser remembers the last workspace. |
| W2 | Preserve work when switching | Device inputs, training domain, training controls, selected artifacts, calibration selections, target, current view and result plot choices are retained separately in the current browser session. Saved cases and evidence persist on disk across restarts. Unsaved form state is session-only. |
| W3 | Genuine one-layer physics | `one_layer.py` constructs one uniform region and calls the existing conservative four-field FVM engine. The original five-layer configuration and physics source files are unchanged. |
| W4 | Wafer Simulator | Edit thickness, doping density/type, mobility and lifetime scales, optical conditions and temperature. Solve I–V and depth profiles; export JSON, signed-current CSV, field CSV and self-contained HTML. |
| W5 | Wafer Surrogate | Generate whole-device train/validation/frozen-test splits. Train the existing discrete neural field decoder with native uniform-device residuals, boundaries and terminal-current consistency. Numeric-only model import/export and guarded physics fallback remain available. |
| W6 | Wafer Calibrator | Fit selected trained material/geometry options from signed I–V JSON or CSV, lock known conditions, report local uncertainty/rank, and independently recheck the inferred material with the native simulator. |
| W7 | Wafer Inverse Designer | Search trained wafer options, run independent simulator experiments, assimilate evidence, validate trial models, retain the prior model if a trial fails, and checkpoint the candidate envelope. |
| W8 | Artifact separation | Catalogs filter cases, models, datasets, jobs and campaigns by workspace. API requests reject mismatched configurations or referenced artifacts before queuing work. Legacy untagged artifacts belong to the five-layer workspace. |
| W9 | Scientific evidence | Deliver a frozen 25/6/6 dataset, accepted model, synthetic measurement, calibration, out-of-sample verification, two-experiment campaign and one-time final test ledger. |
| W10 | Reviewable publication | This task record, bilingual guides, public project pages, machine-readable evidence and a narrated demo accompany the repository release. |

## Physical model and controls

The engine solves coupled Poisson electrostatics, electron/hole drift-diffusion and the existing reduced steady lattice-heat closure. Scharfetter–Gummel face fluxes preserve the native finite-volume conservation structure. Beer–Lambert photogeneration is integrated over control volumes. Mobility saturation, local avalanche and thermal boundary options are inherited; avalanche is off and the slab is isothermal in the delivered example. This is a low-bias material-screening study, not an avalanche detector operating claim.

| Input | Simulator interval | Delivered example |
| --- | --- | --- |
| Thickness | 2–50 µm | 10 µm |
| Uniform doping magnitude | 10¹²–10¹⁶ cm⁻³ | 10¹⁴ cm⁻³, n type |
| Applied bias | 0–2 V, increasing grid | 0, 0.1, 0.2, 0.3, 0.4, 0.5 V |
| Mobility multiplier | 0.5–1.5 | 1; multiplies both carrier mobilities |
| SRH lifetime multiplier | 0.2–5 | 1; multiplies both carrier lifetimes |
| Ambient temperature | 298–448 K | 300 K |
| Incident optical power | 0–10⁻⁷ W | 10⁻⁸ W |
| Wavelength | 400–850 nm | 650 nm |
| Diameter | 5–100 µm | 20 µm |
| Mesh | 81 × refinement nodes; refinement 1–4 | 81 nodes |

Simulator intervals are input limits, not accuracy certification over every combination. Nonconverged points remain unavailable and cannot enter learning as truth. The trained model has a much narrower domain: **doping 0.9–1.1 × 10¹⁴ cm⁻³ and mobility multiplier 0.9–1.1**, at the six delivered biases. Thickness, material type, mesh, temperature, optical conditions, lifetime and other options stay fixed. A changed fixed input, out-of-domain feature, unsupported bias or stale physics fingerprint causes prediction to use physics; calibration and inverse design require a compatible accepted model. A different polarity or thickness needs its own dataset/model.

## Validation evidence and results

All numerical values below come from [acceptance.json](../pdetector/results/one_layer/acceptance.json). Current-error metrics use the unchanged 10⁻¹⁰ A denominator floor; near-zero-bias current is below that floor, so its contribution is effectively an absolute-error test. The very small errors reflect this narrow, smooth example and do not establish comparable performance for other materials or manufacturing conditions.

| Check | Result | Acceptance meaning |
| --- | --- | --- |
| Data splits | 25 train, 6 validation, 6 frozen test; six biases per device | Entire configurations remain in one split; zero excluded cases |
| Base-model validation | Worst curve RMS 0.00809%; maximum point 0.00905% | Passes unchanged 2% RMS / 5% maximum gates |
| Base-model frozen test | Worst RMS 0.0056%; maximum point 0.0064% | One-time evaluation after model/campaign choices froze |
| Final campaign-model frozen test | Worst RMS 0.0145%; maximum point 0.0185% | Reported alongside the base model; no post-test model selection |
| Synthetic calibration | Hidden doping 1.035 × 10¹⁴ → inferred 1.0350363 × 10¹⁴ cm⁻³ | Mobility and all other conditions known; relative doping error about 0.00351% |
| Calibration physics recheck | 0.003203% curve RMS versus synthetic measurement | Fresh simulator solve at inferred material options |
| Independent verification | 0.003239% RMS; 0.003765% maximum | Out-of-sample wafer, prediction engine PINN |
| Same-case timing | 1.0904 s physics / 0.03816 s model load + prediction; 28.6× | Single local observation; excludes dataset generation, training and exports |
| Feedback campaign | Two independent experiments; both updates accepted | Same validation gates applied to each trial |
| Candidate envelope | 116 → 62 → 53 retained of 256 initial sampled options | Heuristic screening, not confidence bounds or proof of uniqueness |
| Best verified target fit | 0.003203% RMS | Independent simulator evidence, not a surrogate-only objective |

Regression coverage includes analytic dark ohmic current for n and p material, equilibrium current, strict schema/domain rejection, uniform doping construction, control-volume photon accounting, mesh refinement, thermal mode, nonconvergence handling, native constraint routing, legacy model compatibility, persistent workspace tagging, catalog separation, pre-queue cross-workspace rejection, and delivered calibration/campaign evidence. The full release suite contains **124 tests**. See the [release validation record](validation/one_layer_release.json) and [full 124-test log](validation/one_layer_tests.log). Released campaign evidence is copied into the user workspace before interactive continuation.

The final test access is SHA logged in `dataset/final_test_access.json`. Final model artifacts were frozen before opening the test labels. Training and campaign feedback use validation only. The final report records both the original and final accepted feedback model, without choosing between them using the test results. The ledger contains original producer-machine paths as provenance; runtime campaign model references are repository-relative.

## Reproduce and inspect

```powershell
.\run_PDetector.ps1 --offline
# Sidebar: Material workspace → One-layer wafer
# Inspect active model; load the delivered calibration example and target;
# open the delivered uniform-wafer campaign.

.\.venv\Scripts\python.exe -m pdetector test
.\.venv\Scripts\python.exe -m pdetector solve --config pdetector/examples/one_layer.json --output pdetector/workspace/wafer-check
# Independent full reproduction: use a NEW output directory.
.\.venv\Scripts\python.exe -m pdetector.wafer_demo --output pdetector/workspace/wafer-reproduction
```

The reproduction script creates 37 independent simulator cases, trains with seed 814, 800 Adam epochs, 200 L-BFGS iterations, 20 physics steps at weight 0.001, three width-32 members, then performs calibration, verification, two feedback experiments and one frozen final evaluation. It checks existing data/model compatibility and resumes the saved campaign; it never reopens a previously accessed final test set. Preserve the output directory and its ledger. Reproduce in a new directory when checking a different implementation or training choice.

Important artifacts:

- [One-layer input](../pdetector/examples/one_layer.json) and [training domain](../pdetector/examples/one_layer_domain.json).
- [Dataset manifest](../pdetector/results/one_layer/dataset/dataset.json), [model metadata](../pdetector/results/one_layer/model/metadata.json) and numeric [model bundle](../pdetector/results/one_layer/model/model.zip).
- [Synthetic measurement](../pdetector/results/one_layer/measurement.json), [calibration report](../pdetector/results/one_layer/calibration/report.html) and [verification report](../pdetector/results/one_layer/verification/report.html).
- [Campaign](../pdetector/results/one_layer/campaign/campaign.json), [history](../pdetector/results/one_layer/campaign/history.csv), and [frozen final report](../pdetector/results/one_layer/final/FINAL.md).
- [Current Chinese immersive demo, 3 minutes 56 seconds](https://zhenwenwan.github.io/Pages/Projects/PDetector/index_CN.html#wafer-film): eight material scans, real surrogate states, exactly two unknowns from one noisy I–V, and eight noisy design-feedback experiments. [Detailed record and reproduction](wafer-demo-cn/README.md). This separate, broader electrothermal demonstration does not overwrite the original baseline results above.
- The earlier [English narrated overview](https://splain.it/x/x42789c) and [editable source](wafer-demo.xml) remain archived.

## Project management review

| Work package | Completion evidence | Review role |
| --- | --- | --- |
| Model definition and scope | Uniform doping construction, analytic-current and conservation tests | Semiconductor modeling lead |
| Shared pipeline adaptation | Accepted one-layer model and end-to-end calibration/campaign evidence | Scientific software lead |
| UI and persistence | Sidebar selector, English/Chinese walkthrough, preserved edits and separated catalogs | Product/QA lead |
| Regression and release | 124-test inventory, manifest checks, repository commit and live-page verification | Release engineer |
| Fabrication handoff | Material parameter envelope, uncertainty and evidence exports | Process engineer |
| Measured benefit study | Open follow-up; requires laboratory data and controlled pilot | Fabrication owner / project manager |

Roles are proposed review responsibilities, not assigned people. No laboratory run, equipment change, recipe execution, measured yield result or budget approval is implied by this software delivery.

## Risks, dependencies and next decisions

| Risk / dependency | Consequence | Mitigation or next decision |
| --- | --- | --- |
| Doping–mobility correlation | Similar I–V curves can fit different material options | Use independent mobility/Hall or geometry metrology; inspect local rank and uncertainty; retain candidate alternatives |
| Ideal contacts and homogeneous depth model | Real contact resistance, defects and spatial nonuniformity can dominate | Compare measured residual structure before adopting inferred material values; plan explicit model extensions when needed |
| Illustrative InP coefficients | Small surrogate error measures emulator agreement, not material truth | Calibrate constitutive data against controlled measurements and document provenance |
| Low-bias, narrow accepted domain | Current model cannot certify other thicknesses, polarity or conditions | Generate a separate compatible dataset/model and preserve its own validation/test split |
| Finite candidate pool | A retained envelope is heuristic and can widen | Independently simulate selected candidates; do not treat an empty pool as a global infeasibility result |
| No process-to-property mapping | Material targets are not deposition, doping or annealing recipes | Process engineer defines an empirical or validated mapping and equipment constraints |
| No measured fabrication benefit | Numerical screening cannot substantiate yield or cost savings | Run a controlled pilot with baseline and acceptance criteria fixed in advance |

The next fabrication milestone should collect signed I–V with measurement uncertainty, illumination and temperature metadata, independent thickness and mobility estimates, and lot/wafer traceability. Select a small feasible set of material candidates, map them to process settings, and compare the resulting measured response with a baseline. Predefine response error, within-wafer/wafer-to-wafer variability, yield, experiment count and turnaround time as pilot outcomes. The current release establishes the computational loop; those manufacturing outcomes remain to be measured.

## Release and rollback

The release changes only the new adapter and shared application routing/UI/workflow integration; native solver sources and the original five-layer adapter are preserved. Existing untagged cases remain five-layer cases. The new workspace is additive and uses explicit configuration keys and source fingerprints.

After passing the full suite in the publication checkout, stage all intended files, regenerate `pdetector-release.json`, verify the manifest, commit and push to the official repository. Publish the English and Chinese project pages with direct links to this record, the evidence and demo, then verify the live URLs. The release log records the commit and publication status. The existing updater applies the release at the next launch and retains saved workspace data. Stop old servers and refresh the browser after updating. Roll back code using a known prior release or the updater backup while preserving `pdetector/workspace/`; newer one-layer artifacts require the matching implementation and should not be opened by old code.
