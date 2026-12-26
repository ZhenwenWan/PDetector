# R2 development and validation record

## Baseline and control

Inspected the actual worktree and official `ZhenwenWan/PDetector` remote before
editing. Started from `e7b6a97455634759f560d385d861393ff20e3d8c` on the separate
`validation/one-layer-scientific-r2-20261226` branch. The full UTF-8 60,826-byte
Antigravity review was read and retained after checking its project scope. The
review targeted older `304544e`; the later parent's strict continuity audit was
preserved and independently extended, not falsely reported missing.

The protocol/review commit `c161ac3` preceded new numerical execution. Main and the
original `C:\Users\aw4wz\tests\PDetector` installation remain clean at
`431a89d7c37bc56fe4a8e350aa656628b86569a2`. No unrelated checkout, workspace data,
frozen dataset/model, held-out devices, original evidence or gates were overwritten.

## Reproduced defects and fixes

1. **Initial-dependent calibration weights:** exact saved C01 observations with
   initial unit fractions .25/.85 changed effective uncertainty by up to 5.8672%.
   Replaced guess-dependent ensemble weights with a fixed validation-derived
   absolute/relative discrepancy budget plus validation-RMS ensemble spread and
   supplied instrument variance. Restored the 1e-10 A conversion floor. The budget
   is an empirical engineering approximation, not an exact calibrated likelihood.
   Three fixed-observation repeats now have exactly identical effective weights.
2. **Diagnostic conflation:** high correlation, ill-conditioning and bound proximity
   now coexist independently of the original nonunique status. A full-rank narrow
   local interval can remain locally identified despite high correlation; it does
   not prove global uniqueness. C14 retains both nonunique and boundary flags.
3. **Manufacturing uncertainty:** forecast includes elapsed random-walk Q since the
   last actually applied update. Device uncertainty, instrument noise, prospective
   observations and observation-conditional uncertainty have separate semantics.
   Optional validated process scatter/drift and instrument-plan API inputs added.
4. **Accepted versus applied feedback:** fixed/random baseline calibration can be
   eligible without mutating an unused filter. Saved counts distinguish eligible
   calibrations, applied updates and later proposals that use an applied update.
   The production observation schema still excludes hidden truth/config/profiles.

These changes, dedicated regressions and release manifest were committed/pushed as
`b9d125354fd3f90bbad5fc9b34dd5dd85c300d61`. Nine frozen numerical/model sources are
unchanged. No application changes were made solely to improve report scores.

## Retained and new scientific evidence

- Independently reconstructed 183 converged R1 profiles from exported coordinates,
  configuration and fields: control volumes, Beer-Lambert generation, SG fluxes,
  SRH and thermal accounting. Strict continuity maximum 1.61276e-7 passes 1e-5.
  Isothermal heat is explicitly not assessed. Original 667 evidence files preserved.
- Traced S33 on meshes 1/2/4 without editing fingerprinted physics. Last converged
  bias .533984375 V; peak temperature about447.988 K; temperature-bound rejections
  accompany a Newton-limit stop. No physical nonexistence conclusion is drawn.
- Preregistered T36/T37/T39 extend heating, p-type and illuminated geometry cases.
  T36/T37 produce about74/79 K heating and converge. **T38 fails at initialization**
  in all five requested points and remains null/unsupported. Exploratory controls
  show dark and lower-doping convergence, but isothermal still fails. Two minority
  finite-difference rows lose own-log-density sensitivity under large optical
  forcing; structural rank remains full. This is a conditioning/initialization
  limitation, not absence of a physical solution. Recovery requires separately
  fingerprinted solver/setup qualification and cannot be smuggled into this round.
- Rechecked 32 frozen unseen surrogate devices and seven fallback probes. Added
  24 preregistered disjoint devices for released/polynomial-only/pure-data component
  diagnostics. Pure-data slightly wins current error in this seed. No general PINN
  benefit or production replacement is claimed. Decoded native residuals do not
  pass Newton convergence despite small field discrepancies.
- Replayed all15 original calibration measurements/truths verbatim. Eleven locally
  identified/four nonunique; three repeat weights identical. Preserved original
  C01 interval miss and scoped R2 inclusion as descriptive, not coverage proof.
  Linear/Huber/soft-L1 controlled outlier fits all remain correctly poor_fit; CSV,
  concatenated compatible observations and incompatible-condition guards checked.
- Replayed54 manufacturing observations; added48 observations across two paired
  noncanceling seeds including an audit-only mean-bias oracle. All102 proposals
  independently verified under unchanged2%/5% gates. Principal feedback learns
  synthetic bias but its last round worsens and random search wins one wafer.
  Ambiguous case rejects all updates. Review's byte-identity claim is corrected:
  max observed difference3.176e-13 A, with no learned filter change. Prediction
  coverage is reported against the correct latent/observed quantity, not certified.

Every review ID has an individual resolution or reasoned limitation in
`REVIEW_RESOLUTION_R2.md`. Numerical runs, raw profiles, seeds, all curves and logs
are retained. The20-30-seed powered comparison, calibrated covariance/coverage,
distinct operating-condition models, external-heat workspace qualification and
real-wafer/process validation remain explicit gaps.

## Software tests and actual browser

- Affected suite: **15 passed in20.858 s** (`affected-regression.log`).
- First full run failed **only five manifest subchecks**: the index-based manifest
  had been generated before staging edits. Retained `full-regression-before-manifest.log`.
  Staged intended files, rebuilt manifest, reran: **140 passed in120.974 s**
  (`full-regression.log`), including native/five-layer/one-layer and Windows fixtures.
- UI contracts and JavaScript syntax checks passed.
- Actual `.\run_PDetector.ps1 --offline serve --no-browser --port8783` worked in a
  normal Windows process; sandboxed8782 was not reachable and was not claimed valid.
  HTTP200; desktop ChatGPT in-app browser exercised native solving, PINN verification,
  single-unknown fit, two-unknown nonunique/co-flags, custom-bound measured campaign,
  accepted/applied update and a changed independently verified next proposal.
  English/Chinese labels and bounds retained. Browser fixture reused a delivered
  synthetic curve as target/observation; it proves interface operation, not gains.
  No comprehensive mobile study or Chrome-profile test was performed.
- Official application CI run51985162761 passed `tests` and `windows-launcher`.
  Final branch/PDF publication verification is recorded separately in `RELEASE_R2.md`.

## Document rebuild and quality corrections

The original52-page English and49-page Chinese PDFs were inspected before rewriting;
their SHA256 values remain unchanged. The new common document model has34 paired
scientific figures and55 tables, consistent chapter sections and case IDs. Report
text now gives algorithms/settings, full contrasting configurations and criteria,
individual numerical results, uncertainty, negative results and chapter limits.

Report-authoring failures were corrected before delivery: a mathtext fraction
syntax, unstable TOC bookmark keys, heading-only pages, a final-row table orphan,
and the missing Chinese superscript6 glyph. Added automated glyph-coverage checks
against both embedded weights, identifier/figure/section checks and all-page Poppler
renders. Final page-by-page visual review and PDF hashes are recorded in
`PDF_VISUAL_REVIEW_R2.md` and `pdf_checks.json`. Intermediate renders stay ignored.

No real manufacturing accuracy, yield, savings, profitability, broad process/PIC
platform or complete avalanche-junction APD qualification is inferred.
