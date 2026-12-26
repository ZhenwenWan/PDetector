# One-layer scientific validation protocol — frozen before execution

Protocol v1, 2026-12-26. Baseline: official ZhenwenWan/PDetector main
`431a89d7c37bc56fe4a8e350aa656628b86569a2`. Work branch:
`validation/one-layer-scientific-20261226`. Synthetic evidence only.

## Separation and references

Keep the released physical solver, five-layer behavior, dataset and model frozen.
Freeze hashes in the run inventory. Whole configurations, including all their
biases, stay together. The new final-test matrix is generated once with seed
261226, checked against train/validation/original-test coordinates, and never
used to train or select a model. Validation-label error may inform emulator
uncertainty; final-test labels may not. Do not equate an ensemble spread with a
calibrated confidence interval.

At least 32 simulator configurations cover both carrier types, dark unsaturated
and saturated transport, temperature, dimensions, concentration, mobility,
illumination, absorption, wavelength and coupled thermal boundaries. Three mesh
levels (81, 162, 324 nodes) are used on challenging optical/thermal cases.
Dark homogeneous isothermal reference: neutral mass-action carriers, Varshni
intrinsic density, temperature-dependent mobilities, and
I = -q A (mu_n n + mu_p p) V/L. Saturated mobilities are divided by
sqrt(1+(mu E/vsat)^2). This reference is inapplicable to illuminated or heated
nonuniform carriers. Independent cell-integrated Beer–Lambert photons and
reconstructed continuity/heat balances test those cases instead. Photoconductive
gain is allowed: terminal current is not limited to q times absorbed photons.

## Gates declared before running

* Converged native scaled maximum residual <= 1e-8; finite physical fields.
* Dark analytic current: <=1e-6 relative where |I|>1e-10 A, otherwise <=1e-12 A
  absolute. Uniform carrier relative error <=1e-5; potential <=1e-6 V;
  isothermal temperature <=1e-8 K. Current face spread <=1e-5 using 1e-10 A floor.
* Photon integral relative error <=1e-11. Reconstructed continuity relative
  defect <=1e-5 using max(source, transported current/q, 1) normalization.
  Coupled thermal balance relative defect <=1e-4 using max(heat scale, 1e-12 W).
  Isothermal heat is removed by an implicit bath and is not an energy-balance test.
* Mesh: last two resolutions <=1% I–V RMS using 1e-10 A floor, potential
  interpolation max <=0.01 V, carrier log10 RMS <=0.05 decade, T max <=0.1 K.
  Report coarse-to-fine as well; three meshes alone do not prove asymptotic order.
* Frozen surrogate: >=24 unseen full devices; existing 2% curve RMS and 5%
  maximum point relative current gates, 1e-10 A floor. Also report absolute/NRMSE
  and zero-bias errors. Field diagnostic gates: max potential <=0.01 V,
  log-carrier RMS <=0.05 decade, max T <=0.1 K; positive carriers and native
  residual diagnostics are separately reported. Fields remain approximate,
  not Newton solutions. Reject changed conditions and outside-domain features.
* Calibrator: >=12 independent cases, 0%, 0.5%, 1% Gaussian noise, absolute
  1e-10 A instrument floor, independently seeded truth and noise. Six single
  unknown cases, six two-unknown cases at two starts, three with an independent
  mobility measurement (Gaussian prior, sigma 0.002). Report recovery and local
  95% intervals, rank/correlation, raw/effective chi-square, absolute/weighted
  zero-bias residuals, and fresh native rechecks. Single unknown noiseless
  recovery <=2%; noisy cases and two-unknown cases judged by residuals and honest
  identifiability, not forced parameter accuracy. Reject incompatible conditions.
* Fabrication: three fixed targets; 6 experiments per strategy (feedback,
  frozen/no-feedback, random), same initial design and matched exogenous random
  numbers by scenario/round, independent solver for every virtual wafer.
  Fixed-budget stopping; first 2% global current NRMSE crossing is recorded but
  all 6 rounds are retained. Objective = RMS(I_measured-I_target)/RMS(I_target),
  avoiding point-relative amplification at zero. No guaranteed improvement gate.
  Release requires faithful nonmonotone history, honest failures, and provenance.
  Systematic property bias, drift, round scatter and measurement noise are distinct.
  Optional independent mobility measurement is available equally to all methods.
  Optimizer receives only nominal designs, measured I–V, conditions, and declared
  independent measurements; hidden properties and clean responses are audit-only.
  Reject/rollback ambiguous or inconsistent calibration. No measured curve may
  be relabelled as a converged solver field or enter frozen train/test data.

## Application and release acceptance

Expose a separate one-layer fabrication-feedback campaign in the browser, without
changing legacy simulator-assimilation semantics. Verify all four browser actions
and a complete proposed-design/measurement/next-proposal loop. Full native and
five-layer regression inventory, Windows launcher/updater tests, JS syntax,
release-manifest hashes and an isolated actual launcher smoke test must pass.
Record defects and before/after regressions. Numerical scientific gate failures
must be retained and explained; unresolved applicability limits restrict claims.
Push only this branch after checks; never merge or deploy automatically.

## Artifacts and reproduction

Run `python -m validation.one_layer.run --output validation/one_layer/evidence`.
The runner stores deterministic JSON gzip raw curves/profiles, configs, metrics,
truth, histories, hashes, plots and runtime/version logs. Compact evidence is
tracked; existing model/dataset bundles are referenced by SHA256, not duplicated.
All scientific cases are reproducible from scripts and seeds. Runtime and creation
timestamps can differ. The report lists any failed gates and exact commands.
