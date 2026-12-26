# Development and validation log

2026-12-26: inspected original `C:/Users/aw4wz/tests/PDetector`: clean main,
origin https://github.com/ZhenwenWan/PDetector.git, HEAD 431a89d. Inspected official
repository/default branch through connected GitHub API: same HEAD, push access.
Outer APD directory is a separate unborn repository with unrelated untracked
work; left untouched. Cloned official repository into
`APD/validation-worktrees/PDetector`, created validation branch. User workspace
and original installed checkout are untouched. No applicable AGENTS.md found.

Read solver, schema, surrogate split/guards, calibration, inverse ingestion,
browser job routing and launcher. Found missing interface: existing inverse
ingestion deliberately requires native converged profiles and cannot honestly
represent noisy fabrication measurements. Add a separate feedback mode rather
than weakening physics provenance. Protocol PLAN.md written before numerical
execution. Physical source fingerprints and frozen model remain unchanged.

## Numerical findings and changes

1. Missing measured-feedback interface: implemented `pdetector/fabrication.py`
   and separate browser job actions. Kept native result ingestion strict. Tests
   reject hidden truth/profiles, mismatched conditions/proposals, duplicate IDs,
   invalid uncertainty, model mutation and cross-workspace routing. Real noisy
   ambiguity is retained with a rejected update; identified evidence changes the
   next nominal recommendation. Independent solver verification precedes every
   proposal. Frozen model/data bundles remain byte-identical.
2. Noisy zero-current interpretation: C13 has historical floored point-relative
   RMS 40.8235%, but global NRMSE 0.484575% and zero-bias residual 1.30797 instrument
   sigma. It is still non-unique. Added absolute/global/zero-bias diagnostics to
   calibration output and used global NRMSE in the measurement-fit browser card.
   Legacy metrics and strict surrogate gates remain unchanged. Reran all 15
   independent fits; added three same-measurement initial-guess repeats (C01,
   C13, C15), preserving statuses and nearly identical fitted curves.
3. Thermal applicability: S33 weak Robin cooling converges through 0.5 V
   (434.17 K) but continuation approaches the 448 K material ceiling and fails
   at 1 V on meshes 1/2/4. Preserved all failed attempts/null current. This is a
   model-domain limitation, not evidence that tolerance should be relaxed.
   Added S35 through 0.5 V, retaining S33, and reran simulator matrix/refinement
   with independently reconstructed heat sources/fluxes. No production physical
   sources changed. Original failure-regression tests remain active.
4. Browser-discovered bounds reset: entering 0.92e14–1.08e14 and 0.92–1.08 then
   completing a job refreshed the catalog and silently reset the input bounds
   to 0.9e14–1.1e14 and 0.9–1.1. Root cause: selectModel always wrote model.domain.
   Preserve compatible custom bounds; reset only incompatible/empty bounds.
   `node validation/one_layer/ui_contracts.cjs` replays baseline and fixed actual
   functions; the runtime regression also checks a narrower incompatible model.
5. Windows persistence: atomic campaign saves retry transient PermissionError
   without exposing partial writes. A simulated reader-lock regression checks
   old content remains intact until successful replacement.

## Execution and release checks

First run: 129 regressions, scientific/native/five-layer tests passed; sandbox
Windows AuthorizationManager checks blocked 9 launcher fixtures, temporary Git
clone blocked 1 updater fixture, and 6 edited-file manifest hashes were stale.
This was not a release pass. Retained `evidence/development/full-regression-first.log`.
Normal Windows process rerun of 10 launcher/updater fixtures: all passed,
including first-install dependency probes, offline/update/restart arguments,
failure/retry and preservation of user work. No system execution policy changed.

Actual launcher: created an isolated Python 3.12 venv with a .pth reference to
already installed compatible packages and a computed requirements stamp. Ran
`run_PDetector.ps1 --offline serve --no-browser --port 8781` in a normal process.
The sandbox loopback server at 8780 was not reachable by host browsers; stopped
that owned process and used host loopback. No firewall/proxy/security change.
Default online updater was not run on the validation branch (it would reject
feature-branch replacement); its behavior is covered by independent fixtures.

Actual local Chrome review: switched five-layer to one-layer, ran Simulator,
PINN prediction and delivered synthetic Calibrator example; observed completed
physics/PINN engines and identified fit with the new NRMSE label. Created a
measured campaign using the fixed principal target and custom bounds, proposed
and solver-verified a nominal specification, entered the saved observable
synthetic measurement (not hidden properties), calibrated it, and observed
accepted bias update with history/curve/table, then a completed proposal-002
with changed nominal properties and a second independent physics verification.
Browser checks use only the
isolated checkout's ignored workspace. Unrelated browser content/screenshots
are excluded from repository evidence.

Final normal-process full run: **132 tests passed in 199.447 seconds** using the
actual CLI inventory, including five-layer behavior and Windows fixtures.
The updated JS was reloaded in Chrome, custom manufacturing bounds entered,
catalog refreshed from History, and the same bounds were visibly retained.
Closed only the validation tab and restored the previously minimized Chrome.
Scientific plots were inspected; reference/decoded point markers use matching
colors. Log line endings/trailing whitespace are normalized for repository review;
numeric raw JSON/gzip/CSV and all failure messages are retained. The final
artifact and release manifests bind the resulting bytes. Release/CI status is
recorded in RELEASE.md. No main merge or deployment.

Additional conservation audit: distinguished the current-floor diagnostic from
the initial protocol's stricter one-particle/s normalization. Independently
reconstructed all 183 converged bias points using the saved native profiles;
maximum strict relative defect 1.6127588330221984e-7, below the unchanged 1e-5
gate. No failures. Retained per-point absolute/floored/strict values in
`evidence/simulator/conservation_strict.json`; future simulator runs produce it
automatically. Reproduction helper:
`python -c "from pathlib import Path; from validation.one_layer.run import recheck_conservation; recheck_conservation(Path('validation/one_layer/evidence/simulator'))"`.
This adds no solver labels, training or application behavior changes.
