# Round-2 validation and report protocol - registered before execution

Date: 2026-12-26. Parent: `e7b6a97455634759f560d385d861393ff20e3d8c`.
Branch: `validation/one-layer-scientific-r2-20261226`.

## Preservation and review boundary

The independent UTF-8 review `../ANTIGRAVITY_REVIEW_R2.md` was read in full.
It concerns repository material at 304544e, with later changes acknowledged.
Its content contains repository paths, scientific results and public GitHub
references, with no unrelated/private source material identified. Preserve it
unchanged as reviewer provenance, not as unquestioned scientific authority.

Keep `../evidence`, the R1 protocol/report, all frozen models/datasets, native
solver source, thresholds and held-out configurations unchanged. R2 files live
under this directory. Existing English/Chinese PDFs remain separate. The frozen
physics fingerprint includes one_layer.py and workspaces.py: changing even trace
logging there would invalidate the released model. Therefore richer S33 traces
will use validation-only instrumentation of the same solver, with no numerical
algorithm/source change, and this deviation from the suggested implementation
will be recorded explicitly.

## P0: report contract

Each of four chapters must contain, in order: (1) Method/algorithm, equations,
implementation references and actual parameters; (2) case configuration, purpose,
inputs/outputs and unchanged criteria; (3) quantitative results and interpretation,
readable tables/figures and failures; (4) precise validated/not-validated conclusions.
Generate English and Chinese Markdown and self-contained PDFs from the same data.
Never mistake a local covariance ellipse or ensemble band for calibrated coverage.

## P1: predeclared calibration fix and paired replay

Reproduce the initial-dependent weights on C01 using original and changed starts
before changing production code. Replay the 15 saved R1 measurements and three
same-observation repeats verbatim after the fix; do not generate favorable new
truths or alter gates. Preserve original C01 interval miss and C14 boundary fit.

New fixed-weight rule, independently of initial/optimum/final-test labels:

    r_k = RMS_val[(Ihat-Iref)/max(abs(Iref), 1e-10 A)]
    a_k = RMS_val[Ihat-Iref]
    e_k = RMS_val[ensemble_std]
    d_k = max(a_k, max(abs(Iobserved_k), 1e-10 A)*r_k)
    sigma_emulator_k^2 = d_k^2 + e_k^2
    sigma_effective_k^2 = sigma_instrument_k^2 + sigma_emulator_k^2

This is a fixed empirical error-budget approximation using validation data only,
not an exact Gaussian error model or calibrated confidence procedure. The maximum
retains the larger absolute/relative discrepancy estimate; the ensemble component
is validation-RMS, not a value chosen at the optimization initial guess. Weights
must be identical for repeated initial guesses. Preserve all original 2%/5%
model-reference and 2% noiseless single-parameter gates.

Keep rank/alternate-solution/interval-size uniqueness logic unchanged. Add separate
high-correlation (abs off-diagonal rho > .95), ill-conditioning (cond(J) > 20), and
bound-limited co-flags. Correlation is a warning, not sufficient proof of
nonidentifiability. Local full rank is not proof of global physical uniqueness.

## P2: fabrication and independent conservation replay

Replay all three R1 scenario definitions, seeds, budgets and paired exogenous draws
into a new R2 evidence tree using the corrected calibrator. Save every result,
including worse rounds, out-of-domain actual material and rejected updates.
Baseline observations may be calibrated for audit but shall not update the bias
model when feedback is disabled. Record calibration eligibility, filter updates
actually applied, and whether later proposals used those updates separately.

Latent next-device covariance includes bias covariance, elapsed random-walk drift
Q and process scatter. Add optional, validated process assumptions and instrument
noise plan at creation. Keep latent sigma separate from prospective observation
sigma (latent plus declared instrument plan). At ingestion retain a conditional
observation sigma using the actual supplied instrument uncertainty; this is not
available to the prior proposal. Rejection retains the saved prior; elapsed Q
accumulates for the next forecast/update. No hidden realized properties enter the
optimizer. Report empirical coverage separately for clean/latent and measured/
observation comparisons, all rounds and rounds 2-6; correlated points and finite
seeds prohibit a calibrated-coverage claim.

Reconstruct control-volume boundaries/widths and Beer-Lambert generation directly
from exported x and config, not native volume/generation arrays. Recompute strict
one-particle/s continuity, photon and thermal closure on all 183 converged R1
profiles, retaining the current-floor diagnostic. Isothermal energy balance is
not enforced. Log native S33 attempts and peak T, admissibility rejection counts
and actual stopping reason on meshes 1/2/4 using validation-only instrumentation.
Temperature proximity is evidence of an admissibility-limited attempt, not proof
that the unconstrained physical solution would exceed 448 K.

## P3: bounded fresh diagnostics (not a powered superiority study)

Fresh seeds are disjoint from R1 seeds. Register the following before execution:

* 24 new whole devices, uniform unit coordinates in [.02,.98]^2, seed 261327,
  rejected if within 1e-8 of any original split or U01-U32. Compare released model,
  its stored polynomial trend only, and an isolated pure-data clone trained with
  original train/validation data and identical settings except physics_steps=0.
  Never replace the released bundle or select a winner for production.
* Four additional simulator configurations with unchanged defaults except:
  T36: p, L=5 um, N=1e15 cm-3, nonisothermal Robin h=1000,
  biases [0,.1,.3,.5]; T37: n, L=20 um, N=1e14, same Robin/biases;
  T38: n, L=50 um, N=1e16, nonisothermal right_fixed,
  biases [0,.1,.5,1,2]; T39: n, L=7 um, D=33 um, N=3.7e13,
  mobility=.83, illuminated 1e-8 W, saturation=False, biases [0,.1,.5,1,2].
  Use meshes 1/2/4 on T36/T37/T39; retain failures, never retune settings.
  Add dark S06 clones at meshes 2/4 as diagnostic exact-reference checks.
* Interface/robustness regressions: CSV roundtrip and rejection, duplicated
  compatible observations through the multi-measurement path (not new condition
  generalization), linear/Huber/soft-L1 responses to a controlled outlier, and
  incompatible/poor-fit rejection. These are API safety checks, not coverage studies.
* A fresh noncanceling manufacturing scenario with target [1.023e14,1.017],
  bias [-.12,-.14], drift [-.003,-.002], scatter [.012,.015], current noise .005,
  independent mobility sigma .002, budget 6, paired seeds 261328 and 261329.
  Compare feedback, fixed/no-feedback, random and an audit-only oracle benchmark.
  Oracle may access true mean bias/drift to choose a nominal design but still
  sees scatter/noise; its truth-aware decision code stays in validation only.
  These two seeded examples cannot support statistical superiority. A powered
  20-30 seed study, calibrated uncertainty, distinct-condition models and external
  heat validation remain explicit next-round gaps rather than implied results.

## Verification/release

Add regression tests for each correctness fix; run affected suites before full
native/one-layer/five-layer/Windows regression and UI contracts. Audit saved
observables versus hidden truth, hashes, equal budgets and independent candidate
verification. Refresh the release manifest only for intended production edits.
Test the actual offline PowerShell launcher and the browser workflow where feasible.
Inspect rendered pages of both final PDFs, equations, tables, plots and captions.
Commit/push this branch only; check remote commit/CI; never merge or deploy.

Every finding S-1..S-11/U-1..U-8/C-1..C-10/F-1..F-10 receives a disposition with
evidence or a justified deferral in REVIEW_RESOLUTION_R2.md. If a new test fails,
preserve the failure and report it, rather than weakening a gate or hiding a case.
