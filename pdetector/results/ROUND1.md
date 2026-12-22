# PDetector Round 1 engineering results

Implemented and verified: **73/73 regression tests** (48 existing + 25 new), **16/16 fresh delivered-evidence checks**, and unchanged SHA256 hashes for all three protected solver sources. The fresh legacy live benchmark measured 295.9x speedup; timing includes shared-host scheduling.

**No new model is promoted.** All 24 predeclared v2 ablation trials failed the unchanged validation gate (2% worst curve RMS and 5% maximum point error). Test results are post-freeze reporting only, even when they are better than validation. The archived 25/8 model remains separate legacy evidence, with its original selection-leakage limitation.

## Split isolation and final access

- Whole-device split: 25 train, 10 validation, 14 test; eight biases per device. Validation/test use independent LHS seeds 4719/91731, with near-corner thin/high-ionization and thick/low-ionization coverage. Training grid physics curves were reused only after matching config and physics fingerprint; the other 24 devices were newly solved.
- Train reads train/validation labels only. The test feature identities are retained solely for exclusion. Array fitting, update, inverse proposal and ingestion reject reserved feature matches at inclusive 1e-8 L-infinity tolerance.
- Legacy train/heldout manifests remain supported; their heldout labels are validation, never relabeled untouched test.
- Models and dataset SHA hashes were frozen before the one-time test batch. The dataset-level access record was created before opening labels and now records successful completion plus the report SHA. Repeated final evaluation and overwriting a complete v2 dataset are rejected.
- Warm updates retain the parent polynomial trend, preserving residual-network targets. Rejected trial IDs advance through sibling trial metadata; campaign model paths are repo-relative where possible.

[Split summary](dataset_v2/SPLIT.md) · [SHA access record](dataset_v2/final_test_access.json) · [All per-device val/test results](ablation/final/FINAL.md)

## Controlled physics ablation

A0: pure data, Adam 1600 + L-BFGS 350 per ensemble member, then 80 data-only Adam steps. A1: the delivered 30*data_loss + 0.03*PDE objective, 80 Adam steps at 1e-5, six fixed pairs. A2: initial gradient-norm balancing and broader collocation over every training device at boundary/middle/high biases, with consistent reference-state scaling. Every arm uses the same three run seeds and three-member ensembles. Both 25-device and nine-device training regimes share the exact same validation/test devices.

A0_wall is an additional pure-data control, receiving the larger measured A1/A2 wall allowance for its paired regime/seed and spending the remaining time on data-only L-BFGS. It matched allowances to within 0.05 s in this run. Equal-step and wall-budget comparisons are both reported; hardware scheduling and closure granularity remain timing limitations.

All residuals use the same comprehensive 49-device x 8-bias set (392 pairs per model), even in the nine-device regime. Native dimensionless FVM scales come from the same reference fields for every arm. Out-of-sample field errors are per-device relative L2 norms in physical potential, n, p, T; carrier-log normalized RMS is also supplied. Those global norms can hide local/contact-dominated error.

Values below are mean ± sample standard deviation over three run seeds. Adjacent run seeds partially overlap member initialization seeds (seed + member); this is descriptive variation, not independent-replicate inference or a significance test.

| Regime | Arm | Val worst RMS % | Val median RMS % | Val max point % | Test worst RMS % | Test median RMS % | Test max point % |
|---|---|---:|---:|---:|---:|---:|---:|
| full | A0 | 2.4353 ± 0.0281 | 0.6754 ± 0.1339 | 6.6504 ± 0.1536 | 1.3344 ± 0.2323 | 0.4956 ± 0.2052 | 3.7029 ± 0.6516 |
| full | A1 | 2.4352 ± 0.0282 | 0.6754 ± 0.1339 | 6.6503 ± 0.1536 | 1.3343 ± 0.2322 | 0.4956 ± 0.2052 | 3.7027 ± 0.6515 |
| full | A2 | 2.4365 ± 0.0282 | 0.6755 ± 0.1337 | 6.6538 ± 0.1545 | 1.3318 ± 0.2308 | 0.4973 ± 0.2058 | 3.6956 ± 0.6475 |
| full | A0_wall | 2.4354 ± 0.0281 | 0.6754 ± 0.1339 | 6.6509 ± 0.1535 | 1.3343 ± 0.2320 | 0.4958 ± 0.2051 | 3.7027 ± 0.6508 |
| low9 | A0 | 2.7615 ± 0.0317 | 1.2140 ± 0.0517 | 7.3967 ± 0.1215 | 2.5789 ± 0.2568 | 0.7381 ± 0.0203 | 7.2523 ± 0.7131 |
| low9 | A1 | 2.7615 ± 0.0317 | 1.2140 ± 0.0517 | 7.3967 ± 0.1216 | 2.5788 ± 0.2568 | 0.7381 ± 0.0203 | 7.2520 ± 0.7130 |
| low9 | A2 | 2.7537 ± 0.0369 | 1.2143 ± 0.0539 | 7.3806 ± 0.1394 | 2.5827 ± 0.2561 | 0.7331 ± 0.0223 | 7.2627 ± 0.7111 |
| low9 | A0_wall | 2.7615 ± 0.0317 | 1.2140 ± 0.0517 | 7.3967 ± 0.1216 | 2.5789 ± 0.2568 | 0.7381 ± 0.0203 | 7.2522 ± 0.7130 |

**Verdict:** no consistent practical improvement over pure data is demonstrated. Full-data A1 reduces mean test worst RMS by only about 0.000085 percentage points versus A0, and A2 by about 0.00252 points, against about 0.23 points of between-run variation. A2 increases the comprehensive residual norm and worsens low-data test accuracy and most field errors. The wall-budget controls lead to the same qualitative conclusion. Lower means on selected metrics do not establish a general physics-regularization benefit.

[Complete mean ± std table, fields, residuals, wall times and metric-by-metric verdict](ablation/COMPARISON.md) · [Frozen plan and provenance](ablation/plan.json)

## Measurements, outliers and identifiability

27 fits cover three draws for each of six Gaussian noise/floor combinations (0.5%, 1%, 2%; 1e-10/1e-8 A floor), heteroscedastic knee noise, and a 10% single-point glitch with WLS versus soft_l1. Each is ingested from voltage_V,current_A,sigma_A CSV plus its JSON sidecar. Every row reports parameter bias, 95% interval coverage, measurement-only chi2_raw, emulator-inflated chi2_effective, and an independent physics recheck RMS. Effective uncertainty uses per-bias validation error plus ensemble spread, rather than one global worst-curve RMS.

Gaussian coverage ranged from 2/3 to 3/3; three draws cannot validate nominal 95% coverage. In outlier cases, soft_l1 reduced mean ionization-scale bias from -0.06981 to -0.04203, but both methods covered truth in 0/3 intervals. Robust loss alone is insufficient for outlier-safe or real-device uncertainty claims.

| Joint fit | Jacobian condition number | n-layer / ionization correlation | Local Gaussian 95% area |
|---|---:|---:|---:|
| single | 67.9288 | 0.998862 | 0.0103578 |
| geometry_prior | 7.9153 | 0.633490 | 0.0003514129 |

An independent synthetic n-layer prior of 1.23 ± 0.002 um shrank the local confidence area to 3.39% of its unconstrained size (96.61% reduction). The unconstrained two-parameter fit is flagged non_unique. Joint objective contours expose the curved valley; local Gaussian area is an approximation, not the integrated bounded confidence region.

Shared-parameter multi-condition fitting is implemented with separately compatible condition models. The demonstrated degeneracy-breaking route is the geometric prior; no claim is made that two I-V temperatures alone resolve the ambiguity. The stress benchmark uses the archived validated surrogate, because none of the new v2 trials passed its gate. There is still no measured-device validation.

[Stress table, coverage and diagnostics](calibration_stress/STRESS.md) · [Joint contour comparison](calibration_stress/identifiability/comparison.png) · [Lab CSV/metadata template and readiness checklist](../examples/LAB_READINESS.md)

## Exact reproduction commands

Use a fresh output directory for a new experiment; this delivered dataset has already completed its one final test access. From the repository root:

```powershell
python -m venv .venv  # fallback when py -3.12 is unavailable
.\.venv\Scripts\python.exe -m pip install -r pdetector/requirements.txt
.\run_PDetector.ps1 dataset --output pdetector/results/repro_dataset_v2 --grid-size 5 --val-count 10 --test-count 14 --reuse-train pdetector/results/dataset
.\run_PDetector.ps1 ablate --dataset pdetector/results/repro_dataset_v2 --output pdetector/results/repro_ablation --seeds 814 815 816
.\run_PDetector.ps1 ablate --dataset pdetector/results/repro_dataset_v2 --output pdetector/results/repro_ablation --wall-baseline
.\run_PDetector.ps1 ablate --dataset pdetector/results/repro_dataset_v2 --output pdetector/results/repro_ablation --final
.\run_PDetector.ps1 calibration-stress --model pdetector/results/pinn/model.zip --truth pdetector/results/validation/hidden_device/result.json --output pdetector/results/repro_stress --repeats 3
.\run_PDetector.ps1 test
.\run_PDetector.ps1 validate --fresh
```

Pure-data CLI smoke command (executed successfully through training; it returns gate-rejection code 2):

```powershell
.\run_PDetector.ps1 train --dataset pdetector/results/dataset_v2 --physics-steps 0 --physics-weight 0 --output pdetector/results/new_cli_data_baseline
.\run_PDetector.ps1 verify-case --heldout-sample 0 --dataset pdetector/results/dataset_v2
.\run_PDetector.ps1 calibrate --csv lab.csv --metadata lab.json --loss soft_l1 --profile
```

For a separately frozen model collection, evaluate --dataset <dir> --models <zip> ... --split test --output <dir> is the alternative final route. Choose one final route per dataset. Default verify-case now explicitly reports in-sample; --heldout-sample uses validation and reports out-of-sample. Lab placeholders intentionally fail until numeric measurements are supplied.

Frozen model predictions are reproducible for fixed numeric settings and environment. Wall-budget polish counts and timings depend on scheduling/hardware; the paired allowances, actual times, seeds and optimizer history are recorded. No model was retrained or promoted after final test access.

## Protected solver hashes

```text
fvm_carriers_1d/solver.py  d93e5f33fb2fc2029eb5504d33f94d23d8936e3706abf355ece3dd40fafc21c9
apd1dsolver/solver.py  c1fef10cf8e51d0d72433c9fc5cbfe0b19c5837edba6383135e5e78c36102d7e
reference/model.py  4748c7e15a4f5b028db3bec7b71dbcf9e1cc53616d2b0c21510d8ff1e61a9c14
```

[Regression log](tests_round1.log) · [Fresh audit](validation/acceptance.json) · [Machine summary](round1_summary.json)
